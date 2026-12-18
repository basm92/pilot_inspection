"""Load the pilot's saved slices or reproduce them from Delpher's article zoning."""
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from threading import Lock
from time import monotonic, sleep
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

from PIL import Image, features
import requests

OAI = "https://services.kb.nl/mdo/oai"
RESOLVER = "https://resolver.kb.nl/resolve"
DC_IDENTIFIER = "{http://purl.org/dc/elements/1.1/}identifier"


class ScanError(Exception):
    pass


class Scans:
    def __init__(self, work):
        self.work = work
        self.lock = Lock()
        self.next_request = 0
        self.cooldown = 0
        self.issue = lru_cache(maxsize=32)(self.issue)
        self.page = lru_cache(maxsize=4)(self.page)
        self.slices = lru_cache(maxsize=12)(self.slices)

    def download(self, url, params):
        if self.cooldown > monotonic():
            minutes = int((self.cooldown - monotonic()) / 60) + 1
            raise ScanError(f"Delpher is rate limiting downloads. Try again in about {minutes} min.")
        sleep(max(0, self.next_request - monotonic()))
        self.next_request = monotonic() + 1.5
        try:
            response = requests.get(url, params=params, timeout=(10, 30),
                                    headers={"User-Agent": "pilot-inspection/0.1 (Delpher research)"})
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                self.cooldown = monotonic() + (int(retry_after) if retry_after.isdecimal() else 3600)
                raise ScanError("Delpher is rate limiting downloads. Try again after its cooldown.")
            response.raise_for_status()
        except requests.HTTPError as error:
            raise ScanError(f"Delpher returned HTTP {error.response.status_code}.") from error
        except requests.RequestException as error:
            raise ScanError("Could not reach Delpher. Try again or open the source record.") from error
        return response.content

    def issue(self, issue_id):
        params = {"verb": "GetRecord", "identifier": issue_id, "metadataPrefix": "didl"}
        if self.work:
            url = OAI + "?" + urlencode(params)
            cached = self.work / "kb" / hashlib.sha256(url.encode()).hexdigest()
            if cached.is_file():
                return ET.fromstring(cached.read_bytes())
        return ET.fromstring(self.download(OAI, params))

    def page(self, page_id):
        if not features.check("jpg_2000"):
            raise ScanError("This Pillow installation needs JPEG 2000 support to open Delpher scans.")
        with Image.open(BytesIO(self.download(RESOLVER, {"urn": page_id + ":image"}))) as image:
            return image.convert("L")

    def saved(self, article_id):
        if self.work is None:
            return ()
        key = hashlib.sha256(f"article:{article_id}".encode()).hexdigest()[:24]
        folder = self.work / "records" / key
        source = folder / "source.json"
        if not source.is_file():
            return ()
        names = [entry.rsplit("/", 1)[-1] for entry in json.loads(source.read_text(encoding="utf-8"))["images"]]
        paths = tuple(folder / "crops" / name for name in names)
        return paths if all(path.is_file() for path in paths) else ()

    def get(self, article_id, issue_id):
        # Serialize cache fills and KB requests across browser tabs.
        with self.lock:
            try:
                return self.slices(article_id, issue_id)
            except (ET.ParseError, OSError, TypeError, KeyError, ValueError) as error:
                raise ScanError("Delpher's scan or article coordinates could not be read.") from error

    def slices(self, article_id, issue_id):
        if paths := self.saved(article_id):
            return paths, "Saved pilot slices"
        if not issue_id:
            raise ScanError("The pilot record has no Delpher issue identifier.")

        issue = self.issue(issue_id)
        zoning = next((node for node in issue.iterfind(".//{*}Component")
                       if node.get(DC_IDENTIFIER) == f"{article_id}:zoning"), None)
        parts = [] if zoning is None else zoning.findall(".//{*}article-part")
        if not parts:
            raise ScanError("Delpher has no scan coordinates for this article.")

        tiles = []
        for part in sorted(parts, key=lambda node: int(node.get("order", "0"))):
            page_id = part.get("pageid")
            for area in part.iterfind("./{*}coordinates/{*}area"):
                x, y, width, height = (int(area.attrib[key]) for key in ("hpos", "vpos", "width", "height"))
                if not page_id:
                    raise ScanError("Delpher returned coordinates without a page identifier.")
                tiles.extend(crop_tiles(self.page(page_id), x, y, width, height))
        if not tiles:
            raise ScanError("Delpher has no scan coordinates for this article.")
        return tuple(tiles), "Slices from Delpher"


def crop_tiles(page, x, y, width, height):
    # Match the pilot's padding, overlap, resolution and JPEG quality.
    left, top = max(x - 15, 0), max(y - 12, 0)
    right, bottom = min(x + width + 15, page.width), min(y + height + 12, page.height)
    if width <= 0 or height <= 0 or right <= left or bottom <= top:
        raise ScanError("Delpher returned invalid scan coordinates.")
    tile_height = max(1200, (right - left) * 2)
    while top < bottom:
        end = min(top + tile_height, bottom)
        with page.crop((left, top, right, end)) as tile, BytesIO() as buffer:
            tile.thumbnail((1450, 2450))
            tile.save(buffer, "JPEG", quality=92)
            yield buffer.getvalue()
        if end == bottom:
            break
        top += tile_height - 90
