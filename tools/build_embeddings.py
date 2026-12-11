"""Build the optional 'meaning search' data: download a small open model, embed KJV + BBE verses.

Never fails the build: if anything goes wrong the app simply runs without meaning search."""
import shutil
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CANDIDATES = [("Xenova/all-MiniLM-L6-v2", "onnx/model_quantized.onnx"),
              ("Xenova/all-MiniLM-L6-v2", "onnx/model.onnx"),
              ("sentence-transformers/all-MiniLM-L6-v2", "onnx/model.onnx")]
TRANSLATIONS = ("KJV", "BBE")


def fetch_model():
    from huggingface_hub import hf_hub_download
    out = ROOT / "models" / "embed"
    out.mkdir(parents=True, exist_ok=True)
    for repo, filename in CANDIDATES:
        try:
            shutil.copy(hf_hub_download(repo, filename), out / "model.onnx")
            shutil.copy(hf_hub_download(repo, "tokenizer.json"), out / "tokenizer.json")
            print("Embedding model:", repo, filename)
            return out
        except Exception as e:
            print("Could not get", repo, filename, "-", e)
    return None


def main():
    out = fetch_model()
    if not out:
        print("Meaning search skipped: model not available.")
        return
    from cv.semantic import OnnxEmbedder
    embed = OnnxEmbedder(str(out / "model.onnx"), str(out / "tokenizer.json"), threads=4)
    db = sqlite3.connect(ROOT / "data" / "bible.db")
    rows = db.execute("SELECT id, text FROM verses WHERE t IN (?, ?) AND length(text) > 0", TRANSLATIONS).fetchall()
    rows.sort(key=lambda r: len(r[1]))      # similar lengths together = less padding = faster
    ids = np.array([r[0] for r in rows], np.int32)
    vectors = None
    for i in range(0, len(rows), 128):
        batch = embed([t for _, t in rows[i:i + 128]])
        if vectors is None:
            vectors = np.zeros((len(rows), batch.shape[1]), np.float16)
        vectors[i:i + 128] = batch
        if (i // 128) % 50 == 0:
            print(f"  embedded {i}/{len(rows)}", flush=True)
    # Sanity gate: a near-exact quote must find its verse, otherwise ship nothing rather than junk.
    q = embed(["For God so loved the world, that he gave his only begotten Son"])[0]
    best = ids[np.argsort(-(vectors.astype(np.float32) @ q))[:3]]
    top3 = {db.execute("SELECT book, chapter, verse FROM verses WHERE id=?", (int(i),)).fetchone() for i in best}
    if (43, 3, 16) not in top3:
        print("Sanity check FAILED, meaning search not installed:", top3)
        return
    np.save(ROOT / "data" / "vec.npy", vectors)
    np.save(ROOT / "data" / "vec_ids.npy", ids)
    print("Meaning search ready:", vectors.shape)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("Meaning search skipped:", e)
