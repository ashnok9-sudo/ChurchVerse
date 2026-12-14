import json
import os
from pathlib import Path

DEFAULTS = {
    "audio_device": "", "audio_channel": 0, "model": "base.en", "primary": "KJV", "secondary": "",
    "auto_refs": True, "auto_quotes": True, "sync": True, "host": "", "port": 5506,
    "password": "", "scripture_id": "", "follow": True, "voice_cmds": True, "streaming": True,
    "semantic": True, "semantic_threshold": 0.66, "aliases": {}, "hold": False,
}


def folder():
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    p = Path(base) / "ChurchVerse"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        self.path = folder() / "settings.json"
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.update({k: v for k, v in data.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])})
        except (OSError, ValueError, AttributeError):
            pass

    def set(self, **kw):
        self.update(kw)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
