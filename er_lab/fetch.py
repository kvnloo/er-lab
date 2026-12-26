"""Download the pinned source files and refuse anything whose hash differs."""
import hashlib
import urllib.request
from pathlib import Path

HF = "https://huggingface.co/datasets/Layered-Labs/neiss-injury-data/resolve/155f04bc57596ee53550e945cf995fe8f158d5b6/"
HADLEY = "https://raw.githubusercontent.com/hadley/neiss/09ed9eba12e10732efb83ef82b4213a020521cc5/"
SOURCES = {
    "neiss_all.parquet": (HF + "neiss_all.parquet", "eb8616a43219db24f4cf9500da28982d63db2053a83d0637ba98a7ff04a5b807"),
    "NEISS-formats.xlsx": (HADLEY + "data-raw/NEISS-formats.xlsx", "ccfb64a44cb7fc56633e3884560e54d884a61c48ad47ce1ef60f9317359128d3"),
    "injuries.rda": (HADLEY + "data/injuries.rda", "5e903769575e4d3ec5a2b6298cea22414d0a0216f4527a1428b2876cc81a142f"),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def fetch(raw):
    raw = Path(raw)
    raw.mkdir(parents=True, exist_ok=True)
    for name, (url, want) in SOURCES.items():
        path = raw / name
        if not path.exists():
            part = raw / (name + ".part")
            urllib.request.urlretrieve(url, part)
            part.rename(path)
        got = sha256(path)
        if got != want:
            raise SystemExit(f"{name}: hash is {got}, expected {want}")
        print("ok", name)
