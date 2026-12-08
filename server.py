"""
server.py: shows the dashboard at http://127.0.0.1:8000 and hands it fresh economy numbers from FRED.

Why a server at all: FRED's numbers may never be saved (the owner's rule, docs/plan-next-stages.md stage H),
so dashboard.html can't contain them. Instead, when the page opens it asks this server, and the server asks
FRED right then. The numbers live in this program's memory only and are gone when you stop it (Ctrl+C).

Safety:
  - Only this computer can reach it (127.0.0.1), not others on your Wi-Fi.
  - It serves exactly two things: the dashboard and /api/economy. Nothing else in the folder (like .env).
  - The FRED key stays here. The page gets the numbers, never the key.

Started by: python3 sec_crawler.py --serve
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sources import macro

PORTS = range(8000, 8011)   # the first free one is used
HOLD_SECONDS = 600          # keep FRED's answer in memory for 10 minutes, so refreshing the page doesn't re-ask FRED
HOLD_FAILED_SECONDS = 60    # a failed answer is only kept a minute, so it tries again soon

_lock = threading.Lock()     # two page loads at once shouldn't both ask FRED
_held = {"at": 0.0, "data": None}


def economy():
    """FRED's numbers, from memory if asked in the last few minutes, otherwise fetched fresh."""
    with _lock:
        data, age = _held["data"], time.time() - _held["at"]
        keep = HOLD_SECONDS if data and data["status"] == "ok" else HOLD_FAILED_SECONDS
        if data is None or age > keep:
            data = macro.fetch(say=lambda msg: print(msg))
            _held.update(at=time.time(), data=data)
        return {**data, "notice": macro.NOTICE, "terms": macro.TERMS}


def make_handler(dashboard, port):
    """The code that answers each request. dashboard: the path of dashboard.html."""
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, kind):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")   # the browser shouldn't keep a copy either
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            # a web page from another site can't pretend to be this one (a trick called DNS rebinding)
            if self.headers.get("Host") not in allowed_hosts:
                return self.send(403, b"Forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/dashboard.html"):
                try:   # read the file fresh each time, so a new check shows up on refresh
                    return self.send(200, dashboard.read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    return self.send(503, b"No dashboard yet: run python3 sec_crawler.py once first.", "text/plain")
            if path == "/api/economy":
                return self.send(200, json.dumps(economy()).encode(), "application/json")
            self.send(404, b"Not found", "text/plain")

        def log_message(self, *args):   # don't print a line for every request
            pass

    return Handler


def start(dashboard):
    """Start the server in the background. Returns its address, like http://127.0.0.1:8000/."""
    for port in PORTS:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(dashboard, port))
        except OSError:   # that port is taken: try the next one
            continue
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{port}/"
    raise SystemExit(f"Ports {PORTS.start}-{PORTS.stop - 1} are all in use; close another server and try again.")
