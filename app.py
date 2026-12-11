"""ChurchVerse entry point.  `--selftest result.txt [speech.wav]` checks a packaged build."""
import os
import sys
import traceback

if sys.stdout is None:  # windowed .exe has no console
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def selftest(report, wav=None):
    lines, code = [], 0
    try:
        import numpy as np
        from PySide6.QtWidgets import QApplication

        from cv import audio, stt
        from cv.bible import Bible
        from cv.detect import Detector
        from cv.settings import Settings
        from cv.ui import Window
        bible = Bible(os.path.join(ROOT, "data", "bible.db"))
        lines.append(f"bible ok: {bible.translations}")
        lines.append(f"audio library loaded: {audio.sd is not None}")
        assert audio.sd is not None
        app = QApplication([])
        Window(ROOT, bible, Settings(), start_services=False).close()
        lines.append("window ok")
        from cv.semantic import Semantic
        sem = Semantic.load(ROOT, bible)
        lines.append(f"meaning search: {'ready' if sem else 'not installed in this build'}")
        if sem:
            sem.threshold = 0.0
            sem.trace = lambda m: lines.append("  " + m)
            sem.best("God loved the world so much that he gave his one and only Son")
        speech = None
        if wav:
            import soxr
            import wave
            with wave.open(wav) as w:
                data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
                data = data.reshape(-1, w.getnchannels()).mean(axis=1)
                speech = soxr.resample(data, w.getframerate(), 16000)
        for name in stt.MODELS:
            model = stt.load_model(ROOT, name)
            stt.transcribe(model, np.zeros(16000, np.float32))
            lines.append(f"model {name} ok")
            if speech is not None:
                text = stt.transcribe(model, speech)
                found = [d.ref.label() for d in Detector(bible).feed(text)]
                lines.append(f"  heard: {text!r} -> {found}")
    except Exception:
        lines.append(traceback.format_exc())
        code = 1
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return code


def main():
    if "--selftest" in sys.argv:
        args = sys.argv[sys.argv.index("--selftest") + 1:]
        sys.exit(selftest(*args[:2]))

    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication(sys.argv)
    try:
        from cv import settings, stt
        from cv.bible import Bible
        from cv.ui import Window
        lock = QLockFile(str(settings.folder() / "app.lock"))
        if not lock.tryLock(100):
            QMessageBox.information(None, "ChurchVerse", "ChurchVerse is already open.")
            return
        stt.lower_priority()
        window = Window(ROOT, Bible(os.path.join(ROOT, "data", "bible.db")), settings.Settings())
        window.show()
    except Exception:
        QMessageBox.critical(None, "ChurchVerse could not start", traceback.format_exc())
        sys.exit(1)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
