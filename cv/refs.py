"""Turn typed or spoken text into Bible references."""
import re
from dataclasses import dataclass
from difflib import get_close_matches

from .books import ALIASES, AMBIGUOUS, NAMES

UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
TENS = {w: i * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
ORDINAL = {"first": "1", "second": "2", "third": "3", "1st": "1", "2nd": "2", "3rd": "3",
           "i": "1", "ii": "2", "iii": "3"}
NUMBERED = {"samuel", "kings", "chronicles", "corinthians", "corinthian", "thessalonians", "timothy", "peter",
            "john", "cor", "sam", "chron", "thess", "tim", "pet", "kgs"}
CHAPTER_WORDS = {"chapter", "chapters", "chap"}
VERSE_WORDS = {"verse", "verses", "vs", "v"}
RANGE_WORDS = {"to", "through", "thru", "-"}


@dataclass(frozen=True)
class Ref:
    book: int
    chapter: int
    verse: int = 0      # 0 = whole chapter
    end: int = 0

    def label(self):
        s = f"{NAMES[self.book - 1]} {self.chapter}"
        if self.verse:
            s += f":{self.verse}"
            if self.end > self.verse:
                s += f"-{self.end}"
        return s


def normalize(text):
    """Lower-case tokens with spoken numbers turned into digits."""
    text = text.lower().replace("–", "-").replace("—", " ")
    text = re.sub(r"(\d)\s*[:.]\s*(?=\d)", r"\1 verse ", text)
    text = re.sub(r"(\d)\s*-\s*(?=\d)", r"\1 to ", text)
    raw = re.findall(r"\d+(?:st|nd|rd|th)?|[a-z']+", text)
    out, i = [], 0
    while i < len(raw):
        w = raw[i]
        nxt = raw[i + 1] if i + 1 < len(raw) else ""
        # "first corinthians", "i john", "second book of kings"
        if w in ORDINAL:
            j = i + 1
            while j < len(raw) and raw[j] in ("book", "of", "epistle", "letter"):
                j += 1
            if j < len(raw) and raw[j] in NUMBERED:
                out.append(ORDINAL[w])
                i = j
                continue
        if w in TENS or w in UNITS:
            value = None
            if w in UNITS and 0 < UNITS[w] < 10 and nxt == "hundred":
                value, i = UNITS[w] * 100, i + 2
                if i < len(raw) and raw[i] == "and":
                    i += 1
                if i < len(raw) and raw[i] in TENS:
                    value += TENS[raw[i]]
                    i += 1
                    if i < len(raw) and 0 < UNITS.get(raw[i], 0) < 10:
                        value += UNITS[raw[i]]
                        i += 1
                elif i < len(raw) and raw[i] in UNITS:
                    value += UNITS[raw[i]]
                    i += 1
            elif w in TENS:
                value, i = TENS[w], i + 1
                if i < len(raw) and 0 < UNITS.get(raw[i], 0) < 10:
                    value += UNITS[raw[i]]
                    i += 1
            else:
                value, i = UNITS[w], i + 1
            out.append(str(value))
            continue
        out.append(w)
        i += 1
    return out


def _match_book(tokens, i):
    for n in (5, 4, 3, 2, 1):
        if i + n <= len(tokens):
            book = ALIASES.get(" ".join(tokens[i:i + n]))
            if book:
                return book, n
    return None, 0


LONG_NAMES = [a for a in ALIASES if len(a) >= 6 and a.isalpha()]


def _skeleton(w):
    """Consonant skeleton: 'exodis', 'oxidus' and 'exodus' all become 'xds'."""
    w = w.replace("ph", "f").replace("ck", "k")
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyhw]", "", w))


_SKEL = {}
for _a in LONG_NAMES:
    _SKEL.setdefault(_skeleton(_a), set()).add(ALIASES[_a])
_SKEL = {k: next(iter(v)) for k, v in _SKEL.items() if len(v) == 1 and len(k) >= 3}


def _sounds_like(tokens, i):
    """A misheard book name, accepted only when 'chapter N' or 'N verse M' follows."""
    w = tokens[i]
    rest = tokens[i + 1:i + 4]
    clear = (len(rest) > 1 and rest[0] in CHAPTER_WORDS and rest[1].isdigit()) or \
            (len(rest) > 2 and rest[0].isdigit() and rest[1] in VERSE_WORDS and rest[2].isdigit())
    if not clear or len(w) < 5 or not w.isalpha():
        return None, 0
    if i and tokens[i - 1] in ("1", "2", "3"):
        return None, 0
    close = get_close_matches(w, LONG_NAMES, n=1, cutoff=0.78)
    if close:
        return ALIASES[close[0]], 1
    book = _SKEL.get(_skeleton(w))
    return (book, 1) if book else (None, 0)


def _num(tokens, i):
    if i < len(tokens) and tokens[i].isdigit():
        return int(tokens[i])
    return None


def find_refs(text, bible, typed=False):
    """All valid references in `text`, in order. `typed` relaxes the guards used for speech."""
    t = normalize(text)
    found, i = [], 0
    while i < len(t):
        book, n = _match_book(t, i)
        if not book and not typed:
            book, n = _sounds_like(t, i)
        if not book:
            i += 1
            continue
        ref, used = _after_book(t, i + n, book, bible, typed)
        if ref:
            found.append(ref)
        i += n + used
    return found


def _after_book(t, start, book, bible, typed):
    i = start
    while i < len(t) and t[i] in ("the", "of", "book"):
        i += 1
    said_chapter = i < len(t) and t[i] in CHAPTER_WORDS
    if said_chapter:
        i += 1
    lead_verse = bible.chapter_count(book) == 1 and i < len(t) and t[i] in VERSE_WORDS  # "Jude verse 4"
    if lead_verse:
        i += 1
    first = _num(t, i)
    if first is None:
        return None, 0
    i += 1
    said_verse = False
    while i < len(t) and (t[i] in VERSE_WORDS or t[i] in ("and", "the", "from")):
        if t[i] in VERSE_WORDS:
            said_verse = True
        elif not (i + 1 < len(t) and (t[i + 1] in VERSE_WORDS or said_verse)):
            break
        i += 1
    second = _num(t, i)
    if second is not None:
        i += 1
    end = 0
    if second is not None and i < len(t) and t[i] in RANGE_WORDS | {"and"}:
        j = i + 1
        if j < len(t) and t[j] in VERSE_WORDS:
            j += 1
        third = _num(t, j)
        if third is not None and third > second and (t[i] != "and" or third == second + 1):
            end, i = third, j + 1

    chapters = bible.chapter_count(book)
    chapter, verse = first, second or 0
    if chapters == 1:  # "Jude 4", "Obadiah verse 3"
        if second is None:
            chapter, verse = 1, first
        elif first != 1:
            chapter, verse, end = 1, first, second if second > first else 0
    elif second is not None and not bible.verse_exists(book, first, second):
        joined = int(f"{first}{second}")  # "psalm one nineteen"
        if joined <= chapters and not said_verse:
            chapter, verse = joined, 0
    elif second is None and first > max(chapters, 99) and not said_chapter:  # "John 316"
        s = str(first)
        for cut in (len(s) - 2, len(s) - 1):
            if cut > 0 and bible.verse_exists(book, int(s[:cut]), int(s[cut:])):
                chapter, verse = int(s[:cut]), int(s[cut:])
                break

    if not typed and book in AMBIGUOUS and not (said_chapter or said_verse):
        return None, i - start
    if not 1 <= chapter <= chapters:
        return None, i - start
    if verse and not bible.verse_exists(book, chapter, verse):
        return None, i - start
    if end and not bible.verse_exists(book, chapter, end):
        end = 0
    return Ref(book, chapter, verse, end), i - start


def find_bare_verse(text):
    """'... look at verse 17' -> 17 (used with the chapter currently on screen)."""
    t = normalize(text)
    for i in range(len(t) - 2, -1, -1):
        if t[i] in ("verse", "verses") and t[i + 1].isdigit():
            return int(t[i + 1])
    return None
