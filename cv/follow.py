"""Follow-the-reader: while the pastor reads a passage aloud, move to the verse he is reading."""
from .bible import STOP, meaning, words
from .refs import Ref


class Follower:
    MIN_COMMON, MIN_RARE, SHARE = 3, 7.0, 0.5

    def __init__(self, bible):
        self.bible = bible
        self.cache = {}

    def _verses(self, t, book, chapter):
        key = (t, book, chapter)
        if key not in self.cache:
            if len(self.cache) > 40:
                self.cache.clear()
            self.cache[key] = {v: {meaning(w): w for w in words(text) if w not in STOP}
                               for v, text in self.bible.chapter(t, book, chapter)}
        return self.cache[key]

    def _score(self, heard, total, live, n):
        """How much of what was heard is explained by verse n (best of all translations)."""
        best = 0.0
        for t in self.bible.translations:
            content = self._verses(t, live.book, live.chapter).get(n)
            if not content:
                continue
            common = heard.keys() & content.keys()
            if len(common) < self.MIN_COMMON:
                continue
            rare = sum(self.bible._weight(heard[s]) for s in common)
            if rare >= self.MIN_RARE:
                best = max(best, rare / total)
        return best

    def check(self, spoken, live):
        """-> ('advance', Ref) | ('hold', None) | None"""
        if not live or not live.verse:
            return None
        heard = {meaning(w): w for w in words(spoken)[-40:] if w not in STOP}
        if len(heard) < self.MIN_COMMON:
            return None
        total = sum(self.bible._weight(w) for w in heard.values()) or 1.0
        last = max(live.end, live.verse)
        here = max(self._score(heard, total, live, n) for n in range(live.verse, last + 1))
        ahead = {n: self._score(heard, total, live, n) for n in (last + 1, last + 2)
                 if self.bible.verse_exists(live.book, live.chapter, n)}
        if ahead:
            n = max(ahead, key=lambda k: (ahead[k], k))
            if ahead[n] >= self.SHARE and ahead[n] >= here:
                return "advance", Ref(live.book, live.chapter, n)
        return ("hold", None) if here >= self.SHARE else None
