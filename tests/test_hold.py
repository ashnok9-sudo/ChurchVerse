"""Hold mode: the AI keeps listening and suggesting, but nothing goes on screen by itself.
Runs the real decision code against stand-in objects, so no window is needed."""
import pytest

pytest.importorskip("PySide6")

from cv.detect import Detection
from cv.refs import Ref
from cv.ui import Qt, Window


class FakeList:
    def __init__(self):
        self.rows = []

    def item(self, i):
        return self.rows[i] if i < len(self.rows) else None

    def count(self):
        return len(self.rows)

    def takeItem(self, i):
        self.rows.pop(i)


class Row:
    def __init__(self, label, ref):
        self.label, self.ref = label, ref

    def text(self):
        return self.label

    def data(self, role):
        return self.ref


class Screen:
    """Records what the operator console would have done."""

    def __init__(self, hold, **settings):
        self.s = {"hold": hold, "auto_refs": True, "auto_quotes": True, **settings}
        self.suggestions, self.shown, self.queue, self.steps, self.blackouts, self.events = FakeList(), [], [], [], 0, []
        self.blackout_at, self._cmd_at = 0.0, -1e9
        self.rec = type("Rec", (), {"write": lambda *a: None})()
        self.detector = type("Det", (), {"mark": lambda *a: None})()

    # the pieces _execute calls
    def project(self, ref, record=True):
        self.shown.append(ref.label())

    def open_chapter(self, ref):
        self.queue.append(ref.label())

    def step(self, direction):
        self.steps.append(direction)

    def blackout(self):
        self.blackouts += 1

    def _line(self, ref):
        return ref.label()

    def _event(self, text, kind="heard"):
        self.events.append(text)

    def _add(self, widget, ref, label, top=False):
        widget.rows.insert(0, Row(label, (ref.book, ref.chapter, ref.verse, ref.end)))

    def _suggest(self, ref, label):
        Window._suggest(self, ref, label)

    def run(self, plan):
        Window._execute(self, plan, started=100.0, mark=False)


JOHN = Ref(43, 3, 16)
ROMANS = Ref(45, 8)          # a chapter only


def test_without_hold_a_clear_reference_goes_live():
    s = Screen(hold=False)
    s.run([("det", Detection(JOHN, "reference", True))])
    assert s.shown == ["John 3:16"] and s.suggestions.count() == 0


def test_hold_keeps_everything_off_the_screen():
    s = Screen(hold=True)
    s.run([("det", Detection(JOHN, "reference", True)),
           ("det", Detection(Ref(20, 3, 5), "quote", True)),
           ("follow", Ref(43, 3, 17))])
    assert s.shown == []
    labels = [r.text() for r in s.suggestions.rows]
    assert len(labels) == 3 and all(label.startswith("🔒") for label in labels)


def test_hold_ignores_voice_commands():
    s = Screen(hold=True)
    for name in ("next", "prev", "clear"):
        s._cmd_at = -1e9
        s.run([("cmd", name)])
    assert s.steps == [] and s.blackouts == 0 and len(s.events) == 3


def test_without_hold_voice_commands_work():
    s = Screen(hold=False)
    s.run([("cmd", "next")])
    s._cmd_at = -1e9
    s.run([("cmd", "clear")])
    assert s.steps == [1] and s.blackouts == 1


def test_hold_still_fills_the_queue_for_a_spoken_chapter():
    s = Screen(hold=True)
    s.run([("det", Detection(ROMANS, "reference", True))])
    assert s.queue == ["Romans 8"] and s.shown == []


def test_unsure_matches_are_plain_suggestions_either_way():
    for hold in (True, False):
        s = Screen(hold=hold)
        s.run([("det", Detection(JOHN, "meaning", False))])
        assert s.shown == [] and s.suggestions.rows[0].text() == "meaning: John 3:16"


def test_the_same_suggestion_is_not_listed_twice_in_a_row():
    s = Screen(hold=True)
    for _ in range(4):
        s.run([("follow", Ref(43, 3, 17))])
    assert s.suggestions.count() == 1
    s.run([("follow", Ref(43, 3, 18))])
    assert s.suggestions.count() == 2


def test_blackout_still_stops_late_detections_even_without_hold():
    s = Screen(hold=False)
    s.blackout_at = 200.0                      # the operator blacked out after the words were spoken
    s.run([("det", Detection(JOHN, "reference", True))])
    assert s.shown == [] and s.suggestions.count() == 1


def test_role_constant_exists():
    assert Qt.UserRole is not None
