"""Whole-dashboard behaviour (offscreen). Run with CV_FULL_TESTS=1."""
import os
import time

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("CV_FULL_TESTS"), reason="UI test; run locally")


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["APPDATA"] = str(tmp_path_factory.mktemp("appdata"))
    from pathlib import Path

    from PySide6.QtWidgets import QApplication

    from cv.bible import Bible
    from cv.settings import Settings
    from cv.ui import Window
    root = Path(__file__).resolve().parent.parent
    app = QApplication.instance() or QApplication([])
    w = Window(str(root), Bible(root / "data" / "bible.db"), Settings(), start_services=False)
    w.show()
    yield w
    w.close()


def say(w, text, final=True, seq=1):
    (w.handle_speech(text, time.monotonic()) if final else w.handle_partial(text, time.monotonic(), seq))


def test_reference_voice_commands_and_blackout(win):
    say(win, "turn with me to Exodus chapter 20 verse 3")
    assert win.live.label() == "Exodus 20:3"
    say(win, "Read the next verse please", seq=2)
    assert win.live.verse == 4
    time.sleep(0.0)
    win._cmd_at = -1e9
    say(win, "go back one verse")
    assert win.live.verse == 3
    win._cmd_at = -1e9
    say(win, "okay take it down")
    assert win.live is None
    win._cmd_at = -1e9
    say(win, "in the next verse he tells us something wonderful")
    assert win.live is None            # ordinary talk never moves the screen


def test_partial_needs_two_agreeing_reads(win):
    win.blackout()
    say(win, "John chapter 3 verse 16", final=False, seq=7)
    assert win.live is None            # first read alone is not enough
    say(win, "John chapter 3 verse 16 for", final=False, seq=7)
    assert win.live and win.live.label() == "John 3:16"
    say(win, "John chapter 3 verse 16 for God so loved", final=True)   # the final does not repeat it
    assert win.live.label() == "John 3:16"


def test_follow_the_reader_advances(win):
    win.blackout()
    win.project(__import__("cv.refs", fromlist=["Ref"]).Ref(43, 3, 16))
    say(win, "for God sent not his son into the world to condemn the world but that the world through him might be saved")
    assert win.live.verse == 17
    win.s["follow"], win.s["auto_quotes"] = False, False   # with both off, nothing may move
    say(win, "he that believeth on him is not condemned but he that believeth not is condemned already")
    assert win.live.verse == 17
    win.s["follow"], win.s["auto_quotes"] = True, True


def test_teach_report_and_transcript(win):
    from cv import books
    books.add_alias("exit us", 2)
    assert "ChurchVerse" in win.report() and "recent activity" in win.report()
    assert win.transcript.count() > 0
