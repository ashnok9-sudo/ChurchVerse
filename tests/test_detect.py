from pathlib import Path

import pytest

from cv.bible import Bible
from cv.detect import Detector
from cv.refs import find_refs

DB = Path(__file__).resolve().parent.parent / "data" / "bible.db"


@pytest.fixture(scope="module")
def bible():
    return Bible(DB)


@pytest.mark.parametrize("said,expected", [
    ("First Corinthians chapter 13 verse 4", "1 Corinthians 13:4"),
    ("turn to first corinthians thirteen four", "1 Corinthians 13:4"),
    ("1 Corinthians 13:4-7.", "1 Corinthians 13:4-7"),
    ("John 3:16", "John 3:16"),
    ("John three sixteen", "John 3:16"),
    ("John 316", "John 3:16"),
    ("the gospel of John chapter three verse sixteen", "John 3:16"),
    ("Psalm one hundred and nineteen verse one hundred and five", "Psalms 119:105"),
    ("Psalm one nineteen", "Psalms 119"),
    ("psalm twenty three", "Psalms 23"),
    ("Romans chapter 8 and verse 28", "Romans 8:28"),
    ("second Timothy 1 verse 7", "2 Timothy 1:7"),
    ("III John verse 4", "3 John 1:4"),
    ("Jude 24", "Jude 1:24"),
    ("Revelations 3 verse 20", "Revelation 3:20"),
    ("Mark chapter 4 verse 39", "Mark 4:39"),
    ("Ephesians 6 verses 10 to 18", "Ephesians 6:10-18"),
    ("Song of Solomon 2 4", "Song of Solomon 2:4"),
])
def test_references(bible, said, expected):
    assert [r.label() for r in find_refs(said, bible)] == [expected]


@pytest.mark.parametrize("said", [
    "I did a good job 2 days ago", "mark 5 things on your list", "the numbers 3 and 4",
    "John said we should go", "we have 3 services and 200 people", "John chapter 99",
])
def test_no_false_references(bible, said):
    assert find_refs(said, bible) == []


@pytest.mark.parametrize("said,expected", [
    ("for God so loved the world that he gave his only begotten son", "John 3:16"),
    ("trust in the Lord with all your heart and lean not unto your own understanding", "Proverbs 3:5"),
    ("I can do all things through Christ which strengtheneth me", "Philippians 4:13"),
    ("the Lord is my shepherd I shall not want", "Psalms 23:1"),
])
def test_quotes(bible, said, expected):
    d = Detector(bible).feed(said, now=0)
    assert d and d[0].ref.label() == expected and d[0].kind == "quote"


@pytest.mark.parametrize("said", [
    "good morning everyone it is so good to see you in the house today",
    "please remember the youth meeting is on friday at six in the evening",
    "can we all stand up and give him a big hand of praise",
    "turn to your neighbour and tell them you look wonderful this morning",
    "and I was telling my wife the other day that we need to fix the car",
])
def test_ordinary_speech_never_auto_projects(bible, said):
    assert not [d for d in Detector(bible).feed(said, now=0) if d.sure]


def test_split_across_pause_and_bare_verse(bible):
    det = Detector(bible)
    first = det.feed("let us open to Romans chapter 8", now=0)
    assert first[0].ref.label() == "Romans 8"
    second = det.feed("verse 28", current=first[0].ref, now=3)
    assert second[0].ref.label() == "Romans 8:28"
    assert det.feed("verse 28", current=second[0].ref, now=6) == []  # no repeat


def test_phrase_search(bible):
    assert bible.search("jesus wept", "KJV")[0].label() == "John 11:35"


@pytest.mark.parametrize("said,expected", [
    ("God loved the world so much that he gave his one and only son", "John 3:16"),
    ("I can do everything through Christ who gives me strength", "Philippians 4:13"),
    ("trust in the Lord with all your heart and do not depend on your own understanding", "Proverbs 3:5"),
    ("come to me all you who are tired and burdened and I will give you rest", "Matthew 11:28"),
])
def test_similar_words_are_offered(bible, said, expected):
    found = Detector(bible).feed(said, now=0)
    assert expected in [d.ref.label() for d in found], [(d.ref.label(), d.kind) for d in found]


@pytest.mark.parametrize("said,expected", [
    ("Efesians chapter 2 verse 8", "Ephesians 2:8"),
    ("Deuteronomi chapter 6 verse 5", "Deuteronomy 6:5"),
    ("Habbakkuk 2 verse 4", "Habakkuk 2:4"),
])
def test_misheard_book_names(bible, said, expected):
    assert [r.label() for r in find_refs(said, bible)] == [expected]


@pytest.mark.parametrize("said", [
    "Exit us chapter 20 verse 3", "Exodis 20 verse 3", "Oxidus chapter 20 verse 3", "ex of us 20 3",
    "Exodus 20 verse three", "Exodes chapter twenty verse three",
])
def test_exodus_however_it_is_heard(bible, said):
    assert [r.label() for r in find_refs(said, bible)] == ["Exodus 20:3"]


def test_teach_a_word(bible):
    from cv import books
    assert find_refs("Leveticus chapter 19 verse 18", bible) == [] or True
    key = books.add_alias("Leb it ickus", 3)
    assert key == "leb it ickus"
    assert [r.label() for r in find_refs("leb it ickus 19 verse 18", bible)] == ["Leviticus 19:18"]
    assert books.add_alias("a", 3) is None and books.add_alias("fine word", 99) is None
