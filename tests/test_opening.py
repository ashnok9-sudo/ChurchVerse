"""Early quote detection ('for God so loved' is enough). Uses a tiny built-in Bible, so it needs no download."""
import re
import sqlite3

import pytest

from cv.bible import Bible
from cv.detect import Detector

# (translation, book number, chapter, verse, text)
VERSES = [
    ("KJV", 43, 3, 16, "For God so loved the world, that he gave his only begotten Son, that whosoever believeth in him should not perish, but have everlasting life."),
    ("BBE", 43, 3, 16, "For God had such love for the world that he gave his only Son, so that whoever has faith in him may not come to destruction but have eternal life."),
    ("KJV", 43, 3, 17, "For God sent not his Son into the world to condemn the world; but that the world through him might be saved."),
    ("KJV", 62, 4, 11, "Beloved, if God so loved us, we ought also to love one another."),
    ("KJV", 19, 23, 1, "The LORD is my shepherd; I shall not want."),
    ("KJV", 19, 27, 1, "The LORD is my light and my salvation; whom shall I fear? the LORD is the strength of my life; of whom shall I be afraid?"),
    ("KJV", 19, 18, 2, "The LORD is my rock, and my fortress, and my deliverer; my God, my strength, in whom I will trust."),
    ("KJV", 50, 4, 13, "I can do all things through Christ which strengtheneth me."),
    ("KJV", 16, 8, 10, "Then he said unto them, Go your way, eat the fat, and drink the sweet, and send portions unto them for whom nothing is prepared: for this day is holy unto our Lord: neither be ye sorry; for the joy of the LORD is your strength."),
    ("KJV", 20, 3, 5, "Trust in the LORD with all thine heart; and lean not unto thine own understanding."),
    ("KJV", 1, 1, 1, "In the beginning God created the heaven and the earth."),
    ("KJV", 43, 1, 1, "In the beginning was the Word, and the Word was with God, and the Word was God."),
    ("KJV", 2, 9, 1, "Then the LORD said unto Moses, Go in unto Pharaoh, and tell him, Thus saith the LORD God of the Hebrews, Let my people go."),
    ("KJV", 2, 10, 21, "And the LORD said unto Moses, Stretch out thine hand toward heaven, that there may be darkness over the land of Egypt."),
    ("KJV", 2, 17, 14, "And the LORD said unto Moses, Write this for a memorial in a book, and rehearse it in the ears of Joshua."),
    ("KJV", 2, 8, 1, "And the LORD spake unto Moses, Go unto Pharaoh, and say unto him, Thus saith the LORD, Let my people go, that they may serve me."),
    ("KJV", 40, 6, 9, "After this manner therefore pray ye: Our Father which art in heaven, Hallowed be thy name."),
    ("KJV", 19, 119, 105, "Thy word is a lamp unto my feet, and a light unto my path."),
    ("KJV", 45, 8, 28, "And we know that all things work together for good to them that love God, to them who are the called according to his purpose."),
    ("KJV", 24, 29, 11, "For I know the thoughts that I think toward you, saith the LORD, thoughts of peace, and not of evil, to give you an expected end."),
]


@pytest.fixture(scope="module")
def bible(tmp_path_factory):
    path = tmp_path_factory.mktemp("mini") / "bible.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE verses(id INTEGER PRIMARY KEY, t TEXT, book INT, chapter INT, verse INT, text TEXT)")
    db.executemany("INSERT INTO verses(t, book, chapter, verse, text) VALUES(?,?,?,?,?)", VERSES)
    db.execute("CREATE INDEX ix ON verses(t, book, chapter, verse)")
    db.execute("CREATE VIRTUAL TABLE fts USING fts5(text, content='', tokenize=\"unicode61 remove_diacritics 2\")")
    db.execute("INSERT INTO fts(rowid, text) SELECT id, replace(replace(text, '''', ''), '’', '') FROM verses")
    db.commit()
    db.close()
    return Bible(path)


@pytest.mark.parametrize("said,expected", [
    ("for God so loved", "John 3:16"),                                           # four words are enough
    ("so brothers and sisters tonight for God so loved", "John 3:16"),           # started in the middle of a sentence
    ("the Lord is my shepherd", "Psalms 23:1"),
    ("I can do all things", "Philippians 4:13"),
    ("in the beginning God created", "Genesis 1:1"),
    ("in the beginning was the word", "John 1:1"),
    ("for God had such love for the world", "John 3:16"),                        # another Bible version
])
def test_verse_recognised_from_its_opening(bible, said, expected):
    ref, _, level = bible.match_opening(said)
    assert ref.label() == expected and level == "high"


@pytest.mark.parametrize("said", [
    "for God so",                                       # too short to be sure
    "the Lord is my",                                   # opens several different verses
    "and the Lord said unto Moses",                     # opens several different verses
    "good morning church it is so good to be here today",
    "please open your bibles and turn to the book we looked at last week",
    "I want to thank everyone who helped with the youth programme",
])
def test_not_enough_to_decide(bible, said):
    assert bible.match_opening(said) is None


def test_a_phrase_from_the_middle_is_only_a_suggestion(bible):
    ref, _, level = bible.match_opening("the joy of the Lord")
    assert ref.label() == "Nehemiah 8:10" and level == "maybe"


def test_detector_acts_on_the_opening_words(bible):
    found = Detector(bible).feed("for God so loved", now=0)
    assert len(found) == 1
    assert found[0].ref.label() == "John 3:16" and found[0].kind == "quote" and found[0].sure
    det = Detector(bible)
    assert det.peek("and so for God so loved", now=0)[0].ref.label() == "John 3:16"
    # once shown, the rest of the same verse does not fire again
    det = Detector(bible)
    det.feed("for God so loved", now=0)
    assert det.feed("for God so loved the world that he gave his only begotten son", now=3) == []


def test_ordinary_sentences_stay_quiet(bible):
    for said in ["welcome everybody it is good to see you in the house of the Lord today",
                 "I want you to know that God loves you and he is working things out for good"]:
        assert not [d for d in Detector(bible).feed(said, now=0) if d.sure]
