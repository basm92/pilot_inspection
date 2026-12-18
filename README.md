# Pilot inspection

Inspect the second Delpher mortgage-advertisement pilot one ad at a time. The
browser shows newspaper scan slices alongside amounts, interest rates, loan
terms, parties, locations and checks from the pilot's Parquet export. Use the
search box, filters, Previous and Next buttons, or the ad number to navigate.
Click a slice to open the full-size image.

## Get the app

Clone this private GitHub repository over SSH using a GitHub account with
access. You can also fork it on GitHub and use your fork's SSH URL.

```sh
git clone git@github.com:basm92/pilot_inspection.git
cd pilot_inspection
```

The repository includes the pilot Parquet. The app opens it by default and
fetches scan slices from Delpher as you browse.

## Install

On **Linux or macOS**, install uv from your terminal.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

On **Windows**, install uv from PowerShell.

```powershell
winget install --id=astral-sh.uv -e
```

See the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)
for other installation methods. If your terminal cannot find `uv` after
installation, open a new terminal.

From the `pilot_inspection` folder, run this on any of the three platforms. uv
installs Python 3.12 if needed and creates the app's virtual environment.

```sh
uv sync --locked --python 3.12
```

## Run

```sh
uv run --locked app.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Stop the app with Ctrl+C.
Use `--open` to open your default browser automatically or `--port 8767` to
choose a different port.

### Using another local export

Use `--parquet` to open a different copy of the pilot export. Forward slashes
in this relative path work on Windows too.

```sh
uv run --locked app.py --parquet "../hypotheekdata/data/pilot-2/data/advertisements.parquet"
```

With a full pilot checkout, the app can also use saved scan slices from
`.work/pilot-2` and show the ad excerpt and selected article transcription from
`data/local/pilot-2`. It finds these folders automatically if the export is
from that checkout or if a sibling `hypotheekdata` checkout has an identical
export. To supply those directories explicitly, use `--work-dir PATH` and
`--local-dir PATH`.

### Using Hugging Face

Use `--hugging-face` to download the Parquet from
[`hypotheken/delpher-mortgage-ads`](https://huggingface.co/datasets/hypotheken/delpher-mortgage-ads).
Sign in with an account that can read the private dataset. Use a read token
when prompted, or set `HF_TOKEN` in your environment.

```sh
uv run --locked hf auth login
uv run --locked app.py --hugging-face
```

The Hugging Face release contains the extracted fields. The transcription and
excerpt panes require the local pilot files.

## How scans are matched

The Parquet identifies Delpher articles and individual extracted ads within
each article. Delpher supplies the image coordinates for the entire article,
so one series of slices can show several ads. Open the **Delpher article** or
**Full page** link for the surrounding newspaper context.

When the saved pilot slices are available, the app uses them directly.
Otherwise it fetches the article's zoning metadata and page images on demand
from [the KB's Delpher newspaper services](https://www.kb.nl/en/research-find/kb-datasets/delpher-newspapers)
and applies the pilot's crop and tiling rules. A first load can take a few
seconds. If Delpher will not serve a scan, the extracted fields and source
links are still available.
