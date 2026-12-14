"""Live speech-to-text, offline (faster-whisper, CPU, int8), with rolling partial results.

While the pastor is still talking, the newest audio is re-transcribed every ~0.7 s so a reference is
caught within about 2 seconds instead of waiting for a pause. Partial results are only acted on after two
consecutive agreeing reads (see ui.handle_partial); the final result always has the last word."""
import collections
import os
import sys
import threading
import time

import numpy as np

from .audio import RATE
from .books import NAMES

MODELS = ["tiny.en", "base.en"]
PROMPT = ("Pastor preaching from the Holy Bible. Scripture references such as Exodus 20 verse 3, John 3:16, "
          "1 Corinthians 13. Books: " + ", ".join(NAMES) + ".")


class Segmenter:
    """Energy-based phrase splitter with an adaptive noise floor. Yields (sequence number, audio)."""
    BLOCK = RATE // 10

    def __init__(self, max_seconds=5.0, silence=0.4):
        self.max_blocks, self.quiet_blocks = int(max_seconds * 10), int(silence * 10)
        self.buf = np.zeros(0, np.float32)
        self.history = collections.deque(maxlen=100)  # last 10 s of loudness
        self.pre = collections.deque(maxlen=3)
        self.seg, self.loud, self.quiet = [], [], 0
        self.seq = 0
        self.lock = threading.Lock()

    def feed(self, chunk):
        with self.lock:
            return self._feed(chunk)

    def _feed(self, chunk):
        self.buf = np.concatenate([self.buf, chunk])
        out = []
        while len(self.buf) >= self.BLOCK:
            block, self.buf = self.buf[:self.BLOCK], self.buf[self.BLOCK:]
            rms = float(np.sqrt(np.mean(block ** 2)))
            self.history.append(rms)
            floor = float(np.percentile(self.history, 10))
            loud = rms > max(0.002, min(floor * 2.5, 0.03))
            if not self.seg:
                self.pre.append(block)
                if loud:
                    self.seg = list(self.pre)
                    self.loud = [False] * (len(self.seg) - 1) + [True]
                    self.quiet = 0
                    self.seq += 1
                    self.pre.clear()
                continue
            self.seg.append(block)
            self.loud.append(loud)
            self.quiet = 0 if loud else self.quiet + 1
            if self.quiet >= self.quiet_blocks:
                self._emit(out, len(self.seg))
            elif len(self.seg) >= self.max_blocks:
                # No pause: cut at the softest moment near the end so words are not chopped in half.
                start = len(self.seg) - 15
                levels = [float(np.mean(b ** 2)) for b in self.seg[start:]]
                self._emit(out, start + int(np.argmin(levels)) + 1)
        return out

    def _emit(self, out, cut):
        if sum(self.loud[:cut]) >= 4:
            out.append((self.seq, np.concatenate(self.seg[:cut])))
        self.seg, self.loud = self.seg[cut:], self.loud[cut:]  # the remainder starts the next phrase
        if self.seg:
            self.seq += 1

    def peek(self):
        """The phrase being spoken right now -> (sequence number, audio so far) or None."""
        with self.lock:
            if not self.seg or sum(self.loud) < 4:
                return None
            return self.seq, np.concatenate(self.seg)


def model_dir(root, name):
    return os.path.join(root, "models", name)


def load_model(root, name, threads=0):
    from faster_whisper import WhisperModel
    path = model_dir(root, name)
    if not os.path.isfile(os.path.join(path, "model.bin")):
        raise FileNotFoundError(f"Speech model '{name}' is missing from {path}")
    # Leave cores free for Cubase and OBS.
    threads = threads or max(1, min(4, (os.cpu_count() or 4) // 2))
    return WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=threads, num_workers=1)


def transcribe(model, audio):
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    if 0.005 < peak < 0.5:  # boost a quiet feed
        audio = audio * min(0.7 / peak, 20.0)
    segments, _ = model.transcribe(audio, language="en", beam_size=1, temperature=0.0, vad_filter=True,
                                   condition_on_previous_text=False, initial_prompt=PROMPT, without_timestamps=True)
    keep = [s.text.strip() for s in segments if not (s.no_speech_prob > 0.6 or s.avg_logprob < -1.1)]
    text = " ".join(keep).strip()
    # On noise, Whisper sometimes repeats its prompt back.
    return "" if text and text.rstrip(".").lower() in PROMPT.lower() and len(text) > 25 else text


def lower_priority():
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL: audio software wins


class Recognizer:
    """start() loads the model in the background; callbacks arrive on the worker thread.

    on_text(text, started, lag, seq, partial)"""
    MIN_PARTIAL, STEP, TOO_SLOW, REST = 1.0, 0.7, 4.0, 6.0   # seconds

    def __init__(self, root, name, on_state, on_text, streaming=lambda: True, loader=None, decode=None):
        self.root, self.name, self.on_state, self.on_text = root, name, on_state, on_text
        self.streaming = streaming
        self.loader, self.decode = loader or load_model, decode or transcribe
        self.audio = collections.deque()
        self.seg = Segmenter()
        self.phrases = collections.deque(maxlen=3)  # if the PC falls behind, drop the oldest
        self.stopped = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def feed(self, chunk):
        self.audio.append(chunk)

    def stop(self):
        self.stopped.set()

    def _split(self):
        while not self.stopped.is_set():
            try:
                chunk = self.audio.popleft()
            except IndexError:
                time.sleep(0.02)
                continue
            for seq, phrase in self.seg.feed(chunk):
                if len(self.phrases) == self.phrases.maxlen:
                    self.on_state("info", "PC is behind, so some speech was skipped. Close other programs or untick Fast streaming")
                self.phrases.append((time.monotonic(), seq, phrase))

    def _run(self):
        try:
            self.on_state("loading", f"Loading {self.name}…")
            model = self.loader(self.root, self.name)
        except Exception as e:
            self.on_state("error", str(e))
            return
        if self.stopped.is_set():
            return
        threading.Thread(target=self._split, daemon=True).start()
        self.on_state("ready", "Listening")
        last_seq, last_len, pause_until, cost = None, 0, 0.0, 0.0
        while not self.stopped.is_set():
            try:
                if self.phrases:
                    started, seq, phrase = self.phrases.popleft()
                    text = self.decode(model, phrase)
                    if text and not self.stopped.is_set():
                        self.on_text(text, started, time.monotonic() - started, seq, False)
                    continue
                peeked = self.seg.peek() if self.streaming() and time.monotonic() >= pause_until else None
                if peeked:
                    seq, audio = peeked
                    grown = len(audio) - (last_len if seq == last_seq else 0)
                    # A slower PC (or a fast talker) gets fewer live guesses, so these never use more than ~40% of the CPU.
                    step = max(self.STEP, 1.5 * cost)
                    if len(audio) >= self.MIN_PARTIAL * RATE and grown >= step * RATE:
                        t0 = time.monotonic()
                        text = self.decode(model, audio)
                        cost = time.monotonic() - t0
                        last_seq, last_len = seq, len(audio)
                        if cost > self.TOO_SLOW:   # this PC is really struggling: rest, to protect Cubase / OBS
                            pause_until = time.monotonic() + self.REST
                            self.on_state("info", "Fast streaming is resting for a few seconds (PC busy). Still listening")
                        if text and not self.phrases and self.seg.seq == seq and not self.stopped.is_set():
                            self.on_text(text, t0, 0.0, seq, True)
                        continue
            except Exception as e:
                self.on_state("error", f"Speech recognition failed: {e}")
                return
            time.sleep(0.03)
