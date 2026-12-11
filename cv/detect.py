"""Streaming detection over successive transcript chunks."""
import time
from dataclasses import dataclass

from .refs import Ref, find_bare_verse, find_refs, normalize


@dataclass
class Detection:
    ref: Ref
    kind: str    # "reference" | "quote"
    sure: bool


class Detector:
    REPEAT_SECONDS = 25
    JOIN_SECONDS = 12    # a reference may be split by a short pause

    def __init__(self, bible):
        self.bible = bible
        self.reset()

    def reset(self):
        self.tail, self.tail_time, self.seen = "", 0.0, {}

    def feed(self, text, current=None, now=None):
        now = time.monotonic() if now is None else now
        tail = self.tail if now - self.tail_time <= self.JOIN_SECONDS else ""
        joined = f"{tail} {text}".strip()
        old = set(find_refs(tail, self.bible))
        refs = [r for r in find_refs(joined, self.bible) if r not in old or r in find_refs(text, self.bible)]
        out = []
        if refs:
            ref = refs[-1]
            out.append(Detection(ref, "reference", True))
        else:
            verse = find_bare_verse(text)
            if verse and current and self.bible.verse_exists(current.book, current.chapter, verse):
                out.append(Detection(Ref(current.book, current.chapter, verse), "reference", True))
            else:
                hit = self.bible.match_quote(joined if len(text.split()) < 8 else text)
                if hit:
                    out.append(Detection(hit[0], "quote", hit[2] == "high"))
                if not hit or hit[2] != "high":
                    near = self.bible.match_similar(text)
                    if near and not (hit and near[0] == hit[0]):
                        out.append(Detection(near[0], "similar", False))
        self.tail = " ".join(text.split()[-14:])
        self.tail_time = now
        fresh = [d for d in out if now - self.seen.get(d.ref, -1e9) > self.REPEAT_SECONDS]
        for d in fresh:
            self.seen[d.ref] = now
        return fresh
