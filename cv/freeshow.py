"""Find FreeShow on the local network and drive it through its API (HTTP, port 5506 or 5505)."""
import ipaddress
import json
import queue
import socket
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PORTS = (5506, 5505)
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never use a system proxy on the LAN


def call(host, port, payload, password="", timeout=3.0):
    """-> (status, headers, body_json_or_None). Raises OSError if unreachable."""
    headers = {"Content-Type": "application/json"}
    if password:
        headers["Authorization"] = f"Bearer {password}"
    req = urllib.request.Request(f"http://{host}:{port}/", json.dumps(payload).encode(), headers)
    try:
        with _opener.open(req, timeout=timeout) as r:
            status, head, raw = r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        status, head, raw = e.code, e.headers, b""
    try:
        body = json.loads(raw) if raw else None
    except ValueError:
        body = None
    return status, head, body


def probe(host, port, password=""):
    """'ok' | 'password' | None"""
    try:
        status, head, _ = call(host, port, {"action": "get_output"}, password, timeout=2.5)
    except (OSError, ValueError):
        return None
    if "express" not in (head.get("X-Powered-By") or "").lower():
        return None
    return "password" if status == 401 else "ok" if status in (200, 204) else None


def local_ips():
    ips = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


def _mdns_hosts(seconds=2.0):
    """FreeShow announces _freeshow._udp when its Remote/Stage servers are on."""
    hosts = []
    try:
        from zeroconf import ServiceBrowser, Zeroconf
        zc = Zeroconf()
    except Exception:
        return hosts
    names = []

    class Listener:
        def add_service(self, zc_, type_, name):
            names.append(name)

        def update_service(self, *a):
            pass

        def remove_service(self, *a):
            pass

    try:
        ServiceBrowser(zc, "_freeshow._udp.local.", Listener())
        time.sleep(seconds)
        for name in names:
            info = zc.get_service_info("_freeshow._udp.local.", name, 1000)
            if info:
                hosts += info.parsed_addresses()
    except Exception:
        pass
    finally:
        zc.close()
    return [h for h in hosts if ":" not in h]


def _open_port(target):
    try:
        with socket.create_connection(target, timeout=0.6):
            return target
    except OSError:
        return None


def discover(password="", last=("", 0)):
    """-> (host, port, 'ok'|'password') or None."""
    if last[0]:
        state = probe(last[0], last[1], password)
        if state:
            return last[0], last[1], state
    hosts = _mdns_hosts()
    for ip in local_ips():
        net = ipaddress.ip_network(f"{ip}/24", strict=False)
        hosts += [str(h) for h in net.hosts()]
    hosts.append("127.0.0.1")
    hosts = list(dict.fromkeys(hosts))
    with ThreadPoolExecutor(128) as pool:
        open_ = [t for t in pool.map(_open_port, [(h, p) for h in hosts for p in PORTS]) if t]
    for host, port in open_:
        state = probe(host, port, password)
        if state:
            return host, port, state
    return None


def scripture_on_screen(node):
    """FreeShow shows scripture as a temporary slide: out.slide.id == 'temp'."""
    if isinstance(node, dict):
        slide = node.get("slide")
        if isinstance(slide, dict) and slide.get("id") == "temp":
            return True
        return any(scripture_on_screen(v) for v in node.values())
    return False


class FreeShow:
    """Background connection: keeps status current and sends only the newest command."""

    def __init__(self, settings, on_status, on_send):
        self.s, self.on_status, self.on_send = settings, on_status, on_send
        self.jobs = queue.Queue()
        self.connected = False
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def show(self, ref):
        verses = ",".join(str(v) for v in range(ref.verse or 1, max(ref.end, ref.verse or 1) + 1))
        payload = {"action": "start_scripture", "reference": f"{ref.book}.{ref.chapter}.{verses}"}
        if self.s["scripture_id"]:
            payload["id"] = self.s["scripture_id"]
        self.jobs.put(("show", payload, ref.label()))

    def clear(self):
        self.jobs.put(("clear", {"action": "clear_slide"}, "Blackout"))

    def find(self):
        self.jobs.put(("find", None, ""))

    def close(self):
        self.stop.set()

    def _connect(self, rescan):
        if rescan:
            self.on_status("searching", "Searching the network for FreeShow…")
        last = (self.s["host"], self.s["port"])
        found = None
        if rescan:
            found = discover(self.s["password"], last)
        elif last[0]:
            state = probe(*last, self.s["password"])
            found = (*last, state) if state else None
        if not found:
            self.connected = False
            self.on_status("off", "FreeShow not found (is its API switched on?)")
            return
        host, port, state = found
        self.s.update(host=host, port=port)
        self.connected = state == "ok"
        if state == "ok":
            self.on_status("ok", f"FreeShow connected: {host}:{port}")
        else:
            self.on_status("password", f"FreeShow at {host} needs its API password")

    def _run(self):
        next_check, next_scan = 0.0, 0.0
        while not self.stop.is_set():
            try:
                job = self.jobs.get(timeout=0.5)
            except queue.Empty:
                job = None
            if not self.s["sync"] and (not job or job[0] != "find"):
                self.connected = False
                continue
            while job and not self.jobs.empty():  # only the newest instruction matters
                newer = self.jobs.get()
                job = newer if newer[0] != "find" or job[0] == "find" else job
            now = time.monotonic()
            try:
                if job and job[0] == "find":
                    self._connect(rescan=True)
                    next_check, next_scan = now + 10, now + 60
                elif job:
                    self._send(*job)
                elif now >= next_check:
                    rescan = not self.connected and now >= next_scan
                    self._connect(rescan)
                    next_check = time.monotonic() + 10
                    if rescan:
                        next_scan = time.monotonic() + 60
            except Exception as e:  # the link must survive anything
                self.on_status("off", f"FreeShow error: {e}")

    def _send(self, kind, payload, label):
        if not self.connected:
            self._connect(rescan=False)
        if not self.connected:
            self.on_send(False, f"NOT sent to FreeShow: {label} (not connected)")
            return
        host, port, pw = self.s["host"], self.s["port"], self.s["password"]
        try:
            status, _, _ = call(host, port, payload, pw)
        except OSError as e:
            self.connected = False
            self.on_status("off", "Lost connection to FreeShow")
            self.on_send(False, f"FAILED to send {label}: {e}")
            return
        if status not in (200, 204):
            self.on_send(False, f"FreeShow refused {label} (HTTP {status})")
            return
        if kind == "clear":
            self.on_send(True, "Blackout sent to FreeShow")
            return
        self.on_send(True, f"Sent to FreeShow: {label}")
        if self.stop.wait(1.5) or not self.jobs.empty():
            return
        try:
            _, _, body = call(host, port, {"action": "get_output"}, pw)
        except OSError:
            return
        if scripture_on_screen(body):
            self.on_send(True, f"✔ FreeShow is showing scripture (sent {label})")
        elif body is not None:
            self.on_send(False, f"Sent {label}, but FreeShow is not showing scripture. Check its Show page, "
                                "bottom drawer and output lock.")
