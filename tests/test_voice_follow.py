from pathlib import Path

import pytest

from cv import commands
from cv.bible import Bible
from cv.follow import Follower
from cv.refs import Ref

DB = Path(__file__).resolve().parent.parent / "data" / "bible.db"


@pytest.mark.parametrize("said,expected", [
    ("Read the next verse", "next"), ("Amen. Can we read the next verse please?", "next"),
    ("next verse", "next"), ("Let's go to the next verse", "next"), ("show us the next verse", "next"),
    ("Go back one verse", "prev"), ("read the previous verse", "prev"),
    ("Take it down", "clear"), ("Okay, take that down.", "clear"), ("Clear the screen", "clear"),
    ("take the scripture down please", "clear"),
])
def test_commands(said, expected):
    assert commands.parse(said) == expected


@pytest.mark.parametrize("said", [
    "in the next verse he tells us that God is faithful", "when we read the next verse we see his love",
    "you need to take it down a notch", "I take it down to the river every sunday", "the next verse is amazing",
    "he did not take the verse down", "please take your seats", "put that down and listen",
])
def test_ordinary_speech_is_not_a_command(said):
    assert commands.parse(said) is None


@pytest.fixture(scope="module")
def bible():
    return Bible(DB)


def test_follow_advances_and_holds(bible):
    f = Follower(bible)
    live = Ref(43, 3, 16)
    assert f.check("for God sent not his son into the world to condemn the world but that the world through "
                   "him might be saved", live) == ("advance", Ref(43, 3, 17))
    assert f.check("for God so loved the world that he gave his only begotten son", live)[0] == "hold"
    assert f.check("and I just want to thank everyone for coming out this morning", live) is None


def test_follow_works_when_pastor_reads_another_version(bible):
    # BBE wording of John 3:17 while the screen shows KJV 3:16
    said = "For God did not send his Son into the world to be the judge of the world, but so that the world might have salvation through him"
    assert Follower(bible).check(said, Ref(43, 3, 16)) == ("advance", Ref(43, 3, 17))


def test_follow_can_skip_a_verse_and_stops_at_chapter_end(bible):
    f = Follower(bible)
    verse18 = "he that believeth on him is not condemned but he that believeth not is condemned already because he hath not believed in the name"
    assert f.check(verse18, Ref(43, 3, 16)) == ("advance", Ref(43, 3, 18))
    last = bible.max_verse[(43, 3)]
    assert f.check("and he that believeth not the son shall not see life but the wrath of God abideth on him", Ref(43, 3, last))[0] != "advance"
