"""Download the speech models once, at build time, so the app is fully offline."""
from pathlib import Path

from faster_whisper import download_model

root = Path(__file__).resolve().parent.parent / "models"
for name in ("tiny.en", "base.en"):
    download_model(name, output_dir=str(root / name))
    print("ready:", name)
