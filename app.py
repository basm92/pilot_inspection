"""Browse pilot ad occurrences beside Delpher scan slices."""
import argparse
from io import BytesIO
from pathlib import Path
import webbrowser

from flask import Flask, abort, jsonify, render_template, request, send_file, url_for
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import HfHubHTTPError
import pyarrow.parquet as pq

from scans import ScanError, Scans

REPO = "hypotheken/delpher-mortgage-ads"
PARQUET = Path("data/pilot-2/data/advertisements.parquet")
ROOT = Path(__file__).resolve().parent
SIBLING = ROOT.parent / "hypotheekdata"


def read_index(path, key, columns=None):
    if path and path.is_file():
        return {row[key]: row for row in pq.read_table(path, columns=columns).to_pylist()}
    return {}


def number(value):
    if value is None:
        return "—"
    return format(value, "f").rstrip("0").rstrip(".") if value.as_tuple().exponent < 0 else str(value)


def create_app(parquet, work=None, local=None):
    app = Flask(__name__)
    app.jinja_env.filters["number"] = number
    ads = pq.read_table(parquet).to_pylist()
    article_issues = {row["article_id"]: row["issue_id"] for row in ads}
    evidence = read_index(local / "evidence.parquet" if local else None, "occurrence_id")
    transcriptions = read_index(local / "transcriptions.parquet" if local else None, "article_id",
                                ["article_id", "selected_ocr"])
    scans = Scans(work.resolve() if work else None)
    types = sorted({kind for row in ads for kind in row["ad_types"] or []})
    years = sorted({str(row["date"].year) for row in ads if row["date"]})
    search_text = [" ".join([
        row["occurrence_id"], row["newspaper"] or "", str(row["date"] or ""),
        *(row["locations"] or []),
        *(party["name"] or "" for party in row["parties"] or []),
        *(row["checks"] or []),
    ]).casefold() for row in ads]

    @app.get("/")
    def index():
        filters = {name: request.args.get(name, "") for name in ("q", "year", "kind", "subset")}
        terms = filters["q"].casefold().split()
        matches = [
            row for row, text in zip(ads, search_text)
            if all(term in text for term in terms)
            and (not filters["year"] or str(row["date"])[:4] == filters["year"])
            and (not filters["kind"] or filters["kind"] in (row["ad_types"] or []))
            and (filters["subset"] != "flagged" or row["checks"])
            and (filters["subset"] != "rejected" or row["rejected_check"])
        ]
        count = len(matches)
        position = min(max(request.args.get("n", 1, type=int), 1), max(count, 1))
        row = matches[position - 1] if matches else None
        excerpt = evidence.get(row["occurrence_id"]) if row else None
        transcription = transcriptions.get(row["article_id"], {}).get("selected_ocr") if row else None
        return render_template("index.html", row=row, position=position, count=count, total=len(ads),
                               filters=filters, types=types, years=years, excerpt=excerpt,
                               transcription=transcription)

    def slices(article_id):
        if article_id not in article_issues:
            abort(404)
        return scans.get(article_id, article_issues[article_id])

    @app.get("/scans/<article_id>")
    def scan_list(article_id):
        try:
            tiles, source = slices(article_id)
        except ScanError as error:
            return jsonify(error=str(error)), 502
        return jsonify(source=source, images=[url_for("scan_image", article_id=article_id, part=index)
                                             for index in range(len(tiles))])

    @app.get("/scans/<article_id>/<int:part>.jpg")
    def scan_image(article_id, part):
        try:
            tiles, _ = slices(article_id)
        except ScanError:
            abort(502)
        if part >= len(tiles):
            abort(404)
        tile = tiles[part]
        return send_file(BytesIO(tile) if isinstance(tile, bytes) else tile, mimetype="image/jpeg",
                         max_age=3600)

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--parquet", type=Path, help="path to a local advertisements.parquet")
    source.add_argument("--hugging-face", action="store_true", help="use Hugging Face instead of the bundled pilot export")
    parser.add_argument("--work-dir", type=Path, help="pilot work folder containing the saved scan slices")
    parser.add_argument("--local-dir", type=Path, help="folder with the pilot's evidence and transcriptions Parquet files")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open the inspector in the default browser")
    args = parser.parse_args()

    parquet = args.parquet
    if parquet is None and not args.hugging_face:
        for checkout in (ROOT, SIBLING):
            candidate = checkout / PARQUET
            if candidate.is_file():
                parquet = candidate
                break
    work, local = args.work_dir, args.local_dir
    if parquet and parquet.is_file() and parquet.resolve().parts[-4:] == PARQUET.parts:
        checkout = parquet.resolve().parents[3]
        sibling_export = SIBLING / PARQUET
        if checkout == ROOT and sibling_export.is_file() and parquet.read_bytes() == sibling_export.read_bytes():
            checkout = SIBLING
        work = work or checkout / ".work/pilot-2"
        local = local or checkout / "data/local/pilot-2"
    for folder in (args.work_dir, args.local_dir):
        if folder is not None and not folder.is_dir():
            parser.error(f"Directory does not exist: {folder}")

    if parquet is None:
        try:
            parquet = Path(hf_hub_download(REPO, "data/advertisements.parquet", repo_type="dataset"))
        except HfHubHTTPError as error:
            parser.error(f"Hugging Face download failed (HTTP {error.response.status_code}). "
                         "Check dataset access, run 'uv run hf auth login', or pass --parquet PATH.")
        except (OSError, ValueError, RuntimeError) as error:
            parser.error(f"Hugging Face download failed ({type(error).__name__}). Check your connection or pass --parquet PATH.")
    if not parquet.is_file():
        parser.error(f"Parquet file does not exist: {parquet}")

    print(f"Reading {parquet}", flush=True)
    try:
        app = create_app(parquet, work, local)
    except (OSError, ValueError, KeyError) as error:
        parser.error(f"Could not load the pilot files: {error}")
    if args.open:
        from threading import Timer
        timer = Timer(0.7, webbrowser.open, args=(f"http://127.0.0.1:{args.port}/",))
        timer.daemon = True
        timer.start()
    app.run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
