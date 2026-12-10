"""Download public-domain Bibles and build data/bible.db (run once, at build time).

Usage: python tools/build_db.py [folder-with-KJV.json-etc]
"""
import json
import re
import sqlite3
import sys
import urllib.request
from pathlib import Path

COMMIT = "59b18c5af5845728c275d5b7178ad0d024172b1f"
URL = f"https://raw.githubusercontent.com/scrollmapper/bible_databases/{COMMIT}/formats/json/{{}}.json"
TRANSLATIONS = ["KJV", "BBE", "ASV"]


def main():
    root = Path(__file__).resolve().parent.parent
    out = root / "data" / "bible.db"
    out.parent.mkdir(exist_ok=True)
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.execute("CREATE TABLE verses(id INTEGER PRIMARY KEY, t TEXT, book INT, chapter INT, verse INT, text TEXT)")
    for name in TRANSLATIONS:
        if len(sys.argv) > 1:
            raw = (Path(sys.argv[1]) / f"{name}.json").read_bytes()
        else:
            print("Downloading", name)
            raw = urllib.request.urlopen(URL.format(name), timeout=120).read()
        books = json.loads(raw.decode("utf-8-sig"))["books"]
        assert len(books) == 66, f"{name}: expected 66 books, got {len(books)}"
        db.executemany(
            "INSERT INTO verses(t, book, chapter, verse, text) VALUES(?,?,?,?,?)",
            [(name, b, c["chapter"], v["verse"], re.sub(r"\s+", " ", re.sub(r"[\[\]{}¶]", "", v["text"])).strip())
             for b, book in enumerate(books, 1) for c in book["chapters"] for v in c["verses"]])
    db.execute("CREATE INDEX ix ON verses(t, book, chapter, verse)")
    db.execute("CREATE VIRTUAL TABLE fts USING fts5(text, content='', tokenize=\"unicode61 remove_diacritics 2\")")
    db.execute("INSERT INTO fts(rowid, text) SELECT id, replace(replace(text, '''', ''), '’', '') FROM verses")
    db.commit()
    db.execute("VACUUM")
    db.close()
    print("Wrote", out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
