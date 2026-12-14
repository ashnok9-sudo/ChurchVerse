"""Offline Bible database: SQLite + FTS5, plus quote / paraphrase matching."""
import math
import re
import sqlite3
import threading
from pathlib import Path

from .refs import Ref

STOP = set("""a an and are as at be been but by can come did do does for from had has have he her him his i if in into
is it its let me my no not of on one or our out said say shall she so that the thee their them then there these they
thing thou thy to unto up us was we were what when which who will with ye you your all also am any because get go
going how just like may more now other over than this those very would about know look""".split())


# Words that mean the same across Bible versions and everyday preaching.
SIMILAR = [g.split() for g in (
    "you thee thou ye yourself", "your thy thine yours", "everything everythings", "anything nothing",
    "worry anxious careful cares troubled", "strength strong strengthen strengtheneth power",
    "lean depend rely", "give gave giveth given gives", "love loved loveth loves charity", "only begotten",
    "perish destruction die", "everlasting eternal forever", "believe believeth believes faith",
    "afraid fear fearful dismayed", "help helper", "forgive forgiven pardon", "heal healed healeth healing",
    "request requests desires", "plans thoughts purpose", "prosper prosperity peace welfare",
    "boldly confidence", "weary tired labour", "burdened heavy laden weighted", "rest comfort",
    "new renew renewed", "wait hope trust", "enemy adversary devil", "righteous upright just",
    "can able", "need needs", "supply provide", "through by", "who which", "shall will",
)]
CANON = {stem_word: group[0] for group in SIMILAR for stem_word in group}


def words(text):
    return re.findall(r"[a-z]+", text.lower().replace("'", "").replace("’", ""))


def stem(w):
    for suf in ("eth", "est", "ing", "ed", "es", "th", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[:-len(suf)]
            break
    return w[:-1] if w.endswith("e") and len(w) > 3 else w


def meaning(w):
    return CANON.get(w) or stem(w)


class Bible:
    def __init__(self, path):
        uri = Path(path).resolve().as_uri() + "?mode=ro"  # correct for Windows paths with spaces
        self.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self.lock = threading.Lock()
        self.translations = [r[0] for r in self._q("SELECT DISTINCT t FROM verses ORDER BY t")]
        if "KJV" in self.translations:
            self.translations.remove("KJV")
            self.translations.insert(0, "KJV")
        self.max_verse = {(b, c): v for b, c, v in
                          self._q("SELECT book, chapter, MAX(verse) FROM verses GROUP BY book, chapter")}
        self.chapters = {}
        for b, c in self.max_verse:
            self.chapters[b] = max(c, self.chapters.get(b, 0))
        self.total = self._q("SELECT COUNT(*) FROM verses")[0][0]
        self._df = {}
        self._phrases = {}

    def _q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def chapter_count(self, book):
        return self.chapters.get(book, 0)

    def verse_exists(self, book, chapter, verse):
        return 1 <= verse <= self.max_verse.get((book, chapter), 0)

    def chapter(self, t, book, chapter):
        return self._q("SELECT verse, text FROM verses WHERE t=? AND book=? AND chapter=? ORDER BY verse",
                       (t, book, chapter))

    def text(self, t, ref):
        rows = self._q("SELECT text FROM verses WHERE t=? AND book=? AND chapter=? AND verse BETWEEN ? AND ? "
                       "ORDER BY verse", (t, ref.book, ref.chapter, ref.verse, max(ref.end, ref.verse)))
        return " ".join(r[0] for r in rows if r[0])

    def _freq(self, w):
        if w not in self._df:
            self._df[w] = self._q("SELECT COUNT(*) FROM fts WHERE fts MATCH ?", (f'"{w}"',))[0][0]
        return self._df[w]

    def _weight(self, w):
        return math.log((self.total + 1) / (self._freq(w) + 1))

    def _candidates(self, ws, limit=60):
        keys = sorted({w for w in ws if w not in STOP and len(w) > 2 and self._freq(w)},
                      key=self._freq)[:14]
        if not keys:
            return []
        query = " OR ".join(f'"{w}"' for w in keys)
        return self._q("SELECT v.t, v.book, v.chapter, v.verse, v.text FROM fts JOIN verses v ON v.id = fts.rowid "
                       "WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?", (query, limit))

    def search(self, phrase, t, limit=25):
        """Operator phrase search: exact phrase first, then best word overlap."""
        ws = words(phrase)
        if not ws:
            return []
        exact = self._q("SELECT v.book, v.chapter, v.verse FROM fts JOIN verses v ON v.id = fts.rowid "
                        "WHERE fts MATCH ? ORDER BY (v.t != ?), v.id LIMIT ?", ('"' + " ".join(ws) + '"', t, limit * 3))
        hits = [Ref(*r) for r in exact]
        hits += [Ref(b, c, v) for _, b, c, v, _ in self._candidates(ws)]
        return list(dict.fromkeys(hits))[:limit]

    def match_similar(self, spoken):
        """Same idea in different words -> (Ref, score) or None. Only ever a suggestion."""
        ws = words(spoken)[-30:]
        said = {meaning(w) for w in ws if w not in STOP}
        if len(said) < 4:
            return None
        extra = [s for w in ws if w not in STOP and w in CANON for g in SIMILAR if w in g for s in g]
        best = None
        for _, book, chapter, verse, text in self._candidates(ws, 150) + self._candidates(extra, 150):
            content = {meaning(w): w for w in words(text) if w not in STOP}
            common = said & content.keys()
            if len(common) < 4:
                continue
            rare = sum(self._weight(content[s]) for s in common)
            share = len(common) / len(said)
            if share >= 0.55 and rare >= 13:
                score = share + rare / 100
                if not best or score > best[1]:
                    best = (Ref(book, chapter, verse), score)
        return best

    def _phrase_hit(self, gram):
        """Do these consecutive words occur in exactly ONE verse (any translation)? -> (Ref, position in verse) or None."""
        key = " ".join(gram)
        if key in self._phrases:
            return self._phrases[key]
        rows = self._q("SELECT v.book, v.chapter, v.verse, v.text FROM fts JOIN verses v ON v.id = fts.rowid "
                       "WHERE fts MATCH ? LIMIT 12", ('"' + key + '"',))
        found = None
        if rows and len({r[:3] for r in rows}) == 1:
            found = (Ref(*rows[0][:3]), min(_find(words(r[3]), gram) for r in rows))
        if len(self._phrases) > 3000:
            self._phrases.clear()
        self._phrases[key] = found
        return found

    def match_opening(self, spoken):
        """Recognise a verse from just its first few words, long before the sentence is finished.
        'for God so loved' is enough: if those words appear in exactly one verse of the whole Bible, that is the verse.
        Words that open a verse are trusted for automatic display; a run from the middle of a verse needs to be longer.
        -> (Ref, score 0..1, 'high'|'maybe') or None"""
        ws = words(spoken)[-12:]
        for n in (8, 7, 6, 5, 4):                      # longest first
            for end in range(len(ws), n - 1, -1):      # newest words first
                gram = ws[end - n:end]
                content = [w for w in gram if w not in STOP and len(w) > 2]
                if len(content) < (2 if n == 4 else 1) or not all(self._freq(w) for w in content):
                    continue                           # nothing distinctive in these words
                hit = self._phrase_hit(gram)
                if hit:
                    ref, at = hit
                    opening = at <= 2                  # the speaker is starting the verse from its beginning
                    level = "high" if opening or n >= 6 else "maybe"
                    return ref, min(1.0, 0.5 + 0.06 * n + (0.1 if opening else 0.0)), level
        return None

    def match_quote(self, spoken):
        """Best verse for a stretch of speech -> (Ref, score 0..1, 'high'|'maybe') or None."""
        ws = words(spoken)[-40:]
        if len(ws) < 5:
            return None
        heard = [stem(w) for w in ws]
        heard_content = {stem(w) for w in ws if w not in STOP}
        if len(heard_content) < 3:
            return None
        scored = {}
        for _, book, chapter, verse, text in self._candidates(ws):
            vw = words(text)
            vs = [stem(w) for w in vw]
            content = {stem(w): w for w in vw if w not in STOP}
            common = [s for s in content if s in heard_content]
            if len(common) < 3:
                continue
            run, run_words = _longest_run(heard, vs)
            rare = sum(self._weight(content[s]) for s in common)
            total = sum(self._weight(w) for w in content.values()) or 1
            coverage = rare / total
            run_content = sum(1 for w in vw[run_words:run_words + run] if w not in STOP)
            high = ((run >= 6 and run_content >= 3 and rare >= 12) or
                    (run >= 4 and coverage >= 0.6 and rare >= 18) or
                    (len(common) >= 6 and coverage >= 0.75))
            maybe = (run >= 4 and rare >= 10) or (coverage >= 0.4 and rare >= 14)
            if not (high or maybe):
                continue
            score = min(1.0, 0.6 * coverage + 0.4 * min(run, 10) / 10)
            level = "high" if high else "maybe"
            key = (book, chapter, verse)
            if key not in scored or (high, score) > (scored[key][1] == "high", scored[key][0]):
                scored[key] = (score, level)
        if not scored:
            return None
        ranked = sorted(scored.items(), key=lambda kv: (kv[1][1] == "high", kv[1][0]), reverse=True)
        key, (score, level) = ranked[0]
        # Parallel passages that tie are not safe to project automatically.
        if len(ranked) > 1 and level == "high" and ranked[1][1][1] == "high" and score - ranked[1][1][0] < 0.04:
            level = "maybe"
        return Ref(*key), score, level


def _longest_run(a, b):
    """Longest run of consecutive identical words -> (length, start index in b)."""
    best, start = 0, 0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best, start = cur[j], j - cur[j]
        prev = cur
    return best, start


def _find(hay, needle):
    """Index where the word list `needle` starts inside `hay` (99 if it cannot be located)."""
    n = len(needle)
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return 99
