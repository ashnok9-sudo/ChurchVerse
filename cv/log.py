"""Local flight recorder: what was heard and what the app decided. Never leaves this PC."""
import threading
import time

from . import settings


class Recorder:
    MAX = 1_000_000

    def __init__(self):
        self.path = settings.folder() / "session.log"
        self.lock = threading.Lock()
        try:
            if self.path.exists() and self.path.stat().st_size > self.MAX:
                old = self.path.with_suffix(".old")
                old.unlink(missing_ok=True)
                self.path.replace(old)
        except OSError:
            pass
        self.write("start", "ChurchVerse opened")

    def write(self, kind, text):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {kind:<9} {text}\n"
        with self.lock:
            try:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line)
            except OSError:
                pass

    def tail(self, n=150):
        try:
            with self.lock:
                return "".join(self.path.read_text(encoding="utf-8", errors="replace").splitlines(True)[-n:])
        except OSError:
            return ""
