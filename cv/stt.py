"""Cut live audio into phrases and transcribe them offline with faster-whisper (CPU, int8)."""
import collections
import os
import queue
import sys
import threading
import time

import numpy as np

from .audio import RATE

MODELS = ["tiny.en", "base.en"]
PROMPT = "A church sermon quoting the Holy Bible: Genesis, Psalms, Isaiah, Matthew, Romans, Corinthians, chapter, verse."


class Segmenter:
    """Energy-based phrase splitter with an adaptive noise floor."""
    BLOCK = RATE // 10

    def __init__(self, max_seconds=5.0, silence=0.4):
        self.max_blocks, self.quiet_blocks = int(max_seconds * 10), int(silence * 10)
        self.buf = np.zeros(0, np.float32)
        self.history = collections.deque(maxlen=100)  # last 10 s of loudness
        self.pre = collections.deque(maxlen=3)
        self.seg, self.loud, self.quiet = [], [], 0

    def feed(self, chunk):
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
            out.append(np.concatenate(self.seg[:cut]))
        self.seg, self.loud = self.seg[cut:], self.loud[cut:]  # the remainder starts the next phrase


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
    """start() loads the model in the background; callbacks arrive on the worker thread."""

    def __init__(self, root, name, on_state, on_text):
        self.root, self.name, self.on_state, self.on_text = root, name, on_state, on_text
        self.audio = queue.Queue()
        self.phrases = collections.deque(maxlen=3)  # if the PC falls behind, drop the oldest
        self.stopped = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def feed(self, chunk):
        self.audio.put(chunk)

    def stop(self):
        self.stopped.set()

    def _split(self):
        seg = Segmenter()
        while not self.stopped.is_set():
            try:
                chunk = self.audio.get(timeout=0.2)
            except queue.Empty:
                continue
            for phrase in seg.feed(chunk):
                self.phrases.append((time.monotonic(), phrase))

    def _run(self):
        try:
            self.on_state("loading", f"Loading {self.name}…")
            model = load_model(self.root, self.name)
        except Exception as e:
            self.on_state("error", str(e))
            return
        if self.stopped.is_set():
            return
        threading.Thread(target=self._split, daemon=True).start()
        self.on_state("ready", "Listening")
        while not self.stopped.is_set():
            if not self.phrases:
                time.sleep(0.05)
                continue
            started, phrase = self.phrases.popleft()
            try:
                text = transcribe(model, phrase)
            except Exception as e:
                self.on_state("error", f"Speech recognition failed: {e}")
                return
            if text and not self.stopped.is_set():
                self.on_text(text, started, time.monotonic() - started)
