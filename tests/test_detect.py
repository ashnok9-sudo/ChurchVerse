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
