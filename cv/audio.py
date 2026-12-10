"""Audio capture from any Windows input (MME / DirectSound / WASAPI / WDM-KS), resampled to 16 kHz mono."""
import sys

import numpy as np
import soxr

try:
    import sounddevice as sd
except (ImportError, OSError):  # PortAudio missing
    sd = None

RATE = 16000
_ORDER = {"Windows WASAPI": 0, "Windows DirectSound": 1, "MME": 2, "Windows WDM-KS": 3}


def list_inputs():
    """[{'key', 'label', 'index', 'channels', 'rate', 'api'}]; key survives restarts (index does not)."""
    if sd is None:
        return []
    apis = sd.query_hostapis()
    out = []
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] < 1:
            continue
        api = apis[d["hostapi"]]["name"]
        short = api.replace("Windows ", "")
        out.append({"key": f"{d['name']}|{api}", "label": f"{d['name']}  [{short}]", "index": i,
                    "channels": d["max_input_channels"], "rate": int(d["default_samplerate"]), "api": api})
    return sorted(out, key=lambda x: (_ORDER.get(x["api"], 4), x["label"].lower()))


def rescan():
    if sd is not None:
        sd._terminate()
        sd._initialize()


def to_mono(block, channel):
    """channel 0 = mix of the first two; N = only input N."""
    if channel and channel <= block.shape[1]:
        return block[:, channel - 1]
    return block[:, :2].mean(axis=1)


class Capture:
    def __init__(self):
        self.stream = None
        self.level = 0.0
        self.sink = None  # callable(np.float32 @16k) while the AI is on

    def open(self, dev, channel=0):
        self.close()
        extra = None
        if sys.platform == "win32" and dev["api"] == "Windows WASAPI":
            extra = sd.WasapiSettings(auto_convert=True)
        most = dev["channels"]
        counts = [max(channel, min(2, most))] if channel else [min(2, most), 1]
        counts.append(most)
        error = None
        for rate in dict.fromkeys([dev["rate"], 48000, 44100]):
            for ch in dict.fromkeys(counts):
                try:
                    self._start(dev["index"], rate, ch, channel, extra)
                    return f"{rate} Hz, {ch} ch"
                except Exception as e:
                    error = e
                    self.close()
        raise RuntimeError(f"Cannot open this input: {error}")

    def _start(self, index, rate, ch, channel, extra):
        resampler = soxr.ResampleStream(rate, RATE, 1, dtype="float32")

        def callback(data, frames, time_info, status):
            mono = to_mono(data, channel).astype(np.float32)
            peak = float(np.abs(mono).max()) if len(mono) else 0.0
            self.level = max(peak, self.level * 0.85)
            sink = self.sink
            if sink:
                out = resampler.resample_chunk(mono)
                if len(out):
                    sink(out.copy())

        self.stream = sd.InputStream(device=index, samplerate=rate, channels=ch, dtype="float32",
                                     blocksize=int(rate * 0.05), callback=callback, extra_settings=extra)
        self.stream.start()

    @property
    def active(self):
        return bool(self.stream and self.stream.active)

    def close(self):
        stream, self.stream, self.level = self.stream, None, 0.0
        if stream:
            try:
                stream.abort()
                stream.close()
            except Exception:
                pass
