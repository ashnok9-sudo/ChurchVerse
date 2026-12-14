"""Detection over successive transcript chunks (final or still-in-progress)."""
import time
from dataclasses import dataclass

from .refs import Ref, find_bare_verse, find_refs


@dataclass
class Detection:
    ref: Ref
    kind: str    # "reference" | "quote" | "similar" | "meaning"
    sure: bool


class Detector:
    REPEAT_SECONDS = 25
    JOIN_SECONDS = 12    # a reference may be split by a short pause

    def __init__(self, bible, semantic=None):
        self.bible, self.semantic = bible, semantic
        self.reset()

    def reset(self):
        self.tail, self.tail_time, self.seen = "", 0.0, {}

    def _analyse(self, text, current, now, quotes, semantic):
        tail = self.tail if now - self.tail_time <= self.JOIN_SECONDS else ""
        joined = f"{tail} {text}".strip()
        old = set(find_refs(tail, self.bible))
        here = find_refs(text, self.bible)
        refs = [r for r in find_refs(joined, self.bible) if r not in old or r in here]
        out = []
        if refs:
            out.append(Detection(refs[-1], "reference", True))
            return out
        verse = find_bare_verse(text)
        if verse and current and self.bible.verse_exists(current.book, current.chapter, verse):
            out.append(Detection(Ref(current.book, current.chapter, verse), "reference", True))
            return out
        if not quotes:
            return out
        phrase = joined if len(text.split()) < 8 else text
        hit = self.bible.match_quote(phrase)
        if not hit or hit[2] != "high":
            # A verse is recognised from its opening words, without waiting for the sentence to finish.
            early = self.bible.match_opening(phrase)
            if early and (not hit or early[2] == "high"):
                hit = early
        if hit:
            out.append(Detection(hit[0], "quote", hit[2] == "high"))
        if not hit or hit[2] != "high":
            near = self.bible.match_similar(text)
            if near and not (hit and near[0] == hit[0]):
                out.append(Detection(near[0], "similar", False))
            if semantic and self.semantic and not any(d.ref == near[0] for d in out if near):
                found = self.semantic.best(phrase)
                if found and all(found[0] != d.ref for d in out):
                    out.append(Detection(found[0], "meaning", False))
        return out

    def _fresh(self, found, now):
        return [d for d in found if now - self.seen.get(d.ref, -1e9) > self.REPEAT_SECONDS]

    def peek(self, text, current=None, now=None, quotes=True, semantic=False):
        """Analyse without remembering anything (used for speech still in progress)."""
        now = time.monotonic() if now is None else now
        return self._fresh(self._analyse(text, current, now, quotes, semantic), now)

    def feed(self, text, current=None, now=None, quotes=True, semantic=True):
        now = time.monotonic() if now is None else now
        fresh = self._fresh(self._analyse(text, current, now, quotes, semantic), now)
        self.mark(fresh, now)
        self.touch(text, now)
        return fresh

    def mark(self, dets, now):
        for d in dets:
            self.seen[d.ref] = now

    def touch(self, text, now):
        self.tail = " ".join(text.split()[-14:])
        self.tail_time = now
