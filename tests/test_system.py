import json
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

from cv import freeshow, web
from cv.audio import RATE, to_mono
from cv.refs import Ref
from cv.stt import Segmenter


class Fake(BaseHTTPRequestHandler):
    log, out = [], {"slide": None}

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body["action"] == "start_scripture":
            Fake.log.append(body)
            Fake.out = {"slide": {"id": "temp"}}
        if body["action"] == "clear_slide":
            Fake.log.append(body)
        data = json.dumps(Fake.out).encode() if body["action"] == "get_output" else b""
        self.send_response(200 if data else 204)
        self.send_header("X-Powered-By", "Express")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def wait(cond, seconds=8):
    end = time.time() + seconds
    while time.time() < end and not cond():
        time.sleep(0.05)
    assert cond()


def test_freeshow_commands():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = {"host": "127.0.0.1", "port": server.server_address[1], "password": "", "sync": True,
                "scripture_id": ""}
    results = []
    link = freeshow.FreeShow(settings, lambda *a: None, lambda ok, m: results.append((ok, m)))
    try:
        wait(lambda: link.connected)
        link.show(Ref(46, 13, 4, 6))
        wait(lambda: any("showing scripture" in m for _, m in results))
        link.clear()
        wait(lambda: len(Fake.log) == 2)
        assert Fake.log == [{"action": "start_scripture", "reference": "46.13.4,5,6"}, {"action": "clear_slide"}]
    finally:
        link.close()
        server.shutdown()


def test_web_views():
    views = web.WebViews(port=0)
    try:
        base = f"http://127.0.0.1:{views.port}"
        for path in ("/obs", "/tv", "/stage"):
            assert b"EventSource" in urllib.request.urlopen(base + path, timeout=3).read()
        views.update(ref="John 3:16", text="For God so loved")
        stream = urllib.request.urlopen(base + "/events", timeout=3)
        assert json.loads(stream.readline()[6:])["ref"] == "John 3:16"
        stream.close()
    finally:
        views.close()


def test_audio_helpers():
    stereo = np.array([[1.0, 0.0], [0.0, 1.0]], np.float32)
    assert list(to_mono(stereo, 0)) == [0.5, 0.5]
    assert list(to_mono(stereo, 2)) == [0.0, 1.0]


def test_segmenter_splits_on_pause():
    seg = Segmenter()
    quiet = np.zeros(RATE, np.float32)
    tone = 0.2 * np.sin(np.linspace(0, 2000, RATE * 2)).astype(np.float32)
    phrases = []
    for part in (quiet, tone, quiet, tone, quiet):
        phrases += [a for _, a in seg.feed(part)]
    assert len(phrases) == 2 and all(2 * RATE <= len(p) <= 3 * RATE for p in phrases)


def test_segmenter_nonstop_speech_loses_nothing():
    seg = Segmenter()
    tone = 0.2 * np.sin(np.linspace(0, 20000, RATE * 20)).astype(np.float32)
    phrases = [a for _, a in seg.feed(tone) + seg.feed(np.zeros(RATE, np.float32))]
    assert all(len(p) <= 5 * RATE for p in phrases)
    assert sum(len(p) for p in phrases) >= 20 * RATE
