"""Timing tests of the rolling recogniser (use a fake speech model). Run with CV_FULL_TESTS=1."""
import os
import time

import numpy as np
import pytest

from cv.audio import RATE
from cv.stt import Recognizer

pytestmark = pytest.mark.skipif(not os.environ.get("CV_FULL_TESTS"), reason="timing test; run locally")


def speak(rec, seconds):
    tone = 0.2 * np.sin(np.linspace(0, 3000, int(RATE * seconds))).astype(np.float32)
    for i in range(0, len(tone), RATE // 10):
        rec.feed(tone[i:i + RATE // 10])
        time.sleep(0.1)


def test_partials_arrive_while_speaking_and_final_after_pause():
    got = []
    rec = Recognizer("", "fake", lambda *a: None, lambda *a: got.append(a),
                     loader=lambda r, n: "m", decode=lambda m, a: f"{len(a) / RATE:.1f}s heard")
    speak(rec, 3.2)
    assert [g for g in got if g[4]], "no partial results while still speaking"
    first_partial = next(g for g in got if g[4])
    assert not [g for g in got if not g[4]], "final must wait for the pause"
    for _ in range(10):
        rec.feed(np.zeros(RATE // 10, np.float32))
        time.sleep(0.1)
    time.sleep(0.4)
    rec.stop()
    finals = [g for g in got if not g[4]]
    assert len(finals) == 1 and finals[0][3] == first_partial[3]       # same phrase number
    assert float(finals[0][0].split("s")[0]) >= 3.0                      # the final saw all the audio
    lengths = [float(g[0].split("s")[0]) for g in got if g[4]]
    assert lengths == sorted(lengths) and lengths[0] <= 2.0              # first partial within ~2 s


def test_busy_pc_pauses_streaming():
    got, states = [], []

    def slow(m, a):
        time.sleep(2.0)
        return "slow"
    rec = Recognizer("", "fake", lambda s, m: states.append(s), lambda *a: got.append(a),
                     loader=lambda r, n: "m", decode=slow)
    speak(rec, 5.0)
    rec.stop()
    assert "info" in states and len([g for g in got if g[4]]) <= 2
