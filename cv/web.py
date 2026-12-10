"""Read-only browser views (/obs, /tv, /stage), pushed live, announced as churchverse.local."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .freeshow import local_ips

PORT = 8765
HOSTNAME = "churchverse.local"

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChurchVerse %MODE%</title><style>
html,body{margin:0;height:100%;overflow:hidden;font-family:Segoe UI,Ubuntu,sans-serif;color:#fff;background:#000}
body.obs{background:transparent}
#box{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;text-align:center;padding:4vw}
.obs #box{inset:auto 5vw 6vh 5vw;padding:1.6vw 2.4vw;background:rgba(8,14,30,.82);border-radius:1vw;text-align:left}
.obs #box.empty{display:none}
#text{font-size:4.2vw;line-height:1.3}#text2{font-size:3vw;color:#b9c6e4;margin-top:2vh}
#ref{font-size:2.6vw;color:#ffd166;margin-top:2vh;font-weight:600}
.obs #text{font-size:2.3vw}.obs #text2{font-size:1.8vw}.obs #ref{font-size:1.6vw;margin-top:1vh}
#ann{position:absolute;bottom:0;left:0;right:0;background:#1d4ed8;font-size:2.8vw;padding:1.2vh 2vw;text-align:center}
#alert{position:absolute;top:0;left:0;right:0;background:#b91c1c;font-size:3.6vw;font-weight:700;padding:1.5vh 2vw;text-align:center}
#next{position:absolute;bottom:2vh;left:2vw;right:2vw;font-size:2vw;color:#8b95a9}
#clock{position:absolute;right:2vw;top:12vh;font-size:3vw;color:#8b95a9}
.off{display:none!important}</style>
<body class="%MODE%"><div id="alert" class="off"></div><div id="clock" class="off"></div>
<div id="box" class="empty"><div id="text"></div><div id="text2"></div><div id="ref"></div></div>
<div id="next" class="off"></div><div id="ann" class="off"></div><script>
const mode="%MODE%", $=id=>document.getElementById(id);
function set(id,v){$(id).textContent=v||"";$(id).classList.toggle("off",!v)}
new EventSource("/events").onmessage=e=>{const s=JSON.parse(e.data);
 set("text",s.text);set("text2",s.text2);set("ref",s.ref);$("box").classList.toggle("empty",!s.ref);
 if(mode==="tv")set("ann",s.announcement);
 if(mode==="stage"){set("alert",s.alert);set("next",s.next)}};
if(mode==="stage"){$("clock").classList.remove("off");
 setInterval(()=>$("clock").textContent=new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"}),1000)}
</script>"""


class WebViews:
    def __init__(self, port=PORT):
        self.state = {"ref": "", "text": "", "text2": "", "next": "", "announcement": "", "alert": ""}
        self.version = 0
        self.cond = threading.Condition()
        self.zc = None
        self.error = ""
        views = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                path = self.path.split("?")[0].rstrip("/")
                if path == "/events":
                    return self._events()
                if path not in ("/obs", "/tv", "/stage"):
                    return self.send_error(404)
                body = PAGE.replace("%MODE%", path[1:]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _events(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                seen = -1
                try:
                    while True:
                        with views.cond:
                            views.cond.wait_for(lambda: views.version != seen, timeout=15)
                            changed, seen = views.version != seen, views.version
                            data = json.dumps(views.state)
                        self.wfile.write(f"data: {data}\n\n".encode() if changed else b": ping\n\n")
                        self.wfile.flush()
                except OSError:
                    pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False

        try:
            self.server = Server(("0.0.0.0", port), Handler)
        except OSError as e:
            self.server, self.error = None, f"Browser views unavailable (port {port}: {e})"
            return
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._announce, daemon=True).start()

    def _announce(self):
        try:
            from zeroconf import ServiceInfo, Zeroconf
            ips = local_ips()
            if not ips:
                return
            self.zc = Zeroconf()
            self.zc.register_service(ServiceInfo(
                "_http._tcp.local.", "ChurchVerse._http._tcp.local.", port=self.port, server=HOSTNAME + ".",
                addresses=[socket.inet_aton(ip) for ip in ips], properties={"path": "/tv"}),
                allow_name_change=True)
        except Exception:
            pass  # the views still work by IP address

    def update(self, **kw):
        with self.cond:
            self.state.update(kw)
            self.version += 1
            self.cond.notify_all()

    def close(self):
        if self.zc:
            self.zc.close()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
