"""The dashboard's web server. It listens on this computer only."""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).parent / "web" / "index.html"


def make(app, port):
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, body, kind="application/json", status=200, extra=()):
            if not isinstance(body, bytes):
                body = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _ok_host(self):
            # Stops other websites from reaching the dashboard through your browser.
            if self.headers.get("Host") in allowed:
                return True
            self._send({"error": "Unknown host"}, status=403)
            return False

        def do_GET(self):
            if not self._ok_host():
                return
            if self.path == "/":
                self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(app.state())
            elif self.path == "/api/reps":
                self._send(app.store.reps())
            elif self.path == "/api/export.csv":
                self._send(app.store.csv(), "text/csv; charset=utf-8",
                           extra=[("Content-Disposition", 'attachment; filename="wave-nine-reps.csv"')])
            else:
                self._send({"error": "Not found"}, status=404)

        def do_POST(self):
            if not self._ok_host():
                return
            if self.headers.get("Content-Type") != "application/json":
                return self._send({"error": "Send JSON"}, status=415)
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 10000)
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self._send({"error": "Bad JSON"}, status=400)
            hit = re.fullmatch(r"/api/reps/(\d+)/(style|delete)", self.path)
            if hit and hit[2] == "delete":
                app.store.delete(int(hit[1]))
            elif hit and body.get("style") in ("autos", "abilities"):
                app.store.set_style(int(hit[1]), body["style"])
            elif self.path == "/api/settings" and isinstance(body.get("include_six_wave"), bool):
                app.set_include_six_wave(body["include_six_wave"])
            elif self.path == "/api/settings" and body.get("lane") in ("auto", "mid", "side"):
                app.set_lane(body["lane"])
            else:
                return self._send({"error": "Not found"}, status=404)
            self._send({"ok": True})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
