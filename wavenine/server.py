"""The dashboard's web server.

The full dashboard listens on this computer only. The phone view (see phone.py) is the same page
with a key: it answers only devices on the home network that have the link, and can't change anything.
"""

import hmac
import ipaddress
import json
import re
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import overlay
from .art import MAX_BYTES

WEB = Path(__file__).parent / "web"


def is_home(address):
    try:
        return ipaddress.ip_address(address).is_private
    except ValueError:
        return False


def make(app, port, key=None):
    """With a key, this is the phone view. Without one, it's the full dashboard."""
    remote = key is not None
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *args):
            pass

        def _send(self, body, kind="application/json", status=200, extra=(), cache="no-store"):
            if not isinstance(body, bytes):
                body = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _ok_phone(self):
            if not is_home(self.client_address[0]):
                self._send({"error": "Not on this network"}, status=403)
                return False
            if hmac.compare_digest(self.path[1:].encode(), key.encode()):      # the link itself: remember this phone
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie", f"wavenine={key}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            try:
                given = SimpleCookie(self.headers.get("Cookie", "")).get("wavenine")
            except CookieError:
                given = None
            if given and hmac.compare_digest(given.value.encode(), key.encode()):
                return True
            self._send("This phone isn't linked. Scan the code on your computer again.", "text/plain; charset=utf-8", 403)
            return False

        def _ok_host(self):
            if remote:
                return self._ok_phone()
            # Stops other websites from reaching the dashboard through your browser.
            if self.headers.get("Host") in allowed:
                return True
            self._send({"error": "Unknown host"}, status=403)
            return False

        def do_GET(self):
            if not self._ok_host():
                return
            if self.path == "/":
                self._send((WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/minions.js":
                self._send((WEB / "minions.js").read_bytes(), "text/javascript; charset=utf-8")
            elif self.path.split("?")[0] == "/overlay" and not remote:
                self._send((WEB / "overlay.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(dict(app.state(), remote=remote, phone=None if remote else app.phone.info(),
                                overlay=None if remote else app.overlay.info()))
            elif self.path == "/api/reps":
                self._send(app.store.reps())
            elif self.path == "/api/export.csv":
                self._send(app.store.csv(), "text/csv; charset=utf-8",
                           extra=[("Content-Disposition", 'attachment; filename="wave-nine-reps.csv"')])
            elif self.path.startswith("/art/"):
                image = app.art.read(self.path[5:].split("?")[0])
                if image:
                    self._send(image[0], image[1], extra=[("X-Content-Type-Options", "nosniff")], cache="max-age=86400")
                else:
                    self._send({"error": "Not found"}, status=404)
            else:
                self._send({"error": "Not found"}, status=404)

        def do_POST(self):
            if remote:                   # phones look, and never change anything
                self.close_connection = True
                return self._send({"error": "View only"}, status=403)
            if not self._ok_host():
                return
            upload = re.fullmatch(r"/api/art/(caster|cannon|melee)", self.path)
            if upload and self.headers.get("Content-Type") in ("image/png", "image/jpeg", "image/webp"):
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= MAX_BYTES:
                    self.close_connection = True
                    return self._send({"error": "Pictures can be up to 8 MB."}, status=413)
                if app.art.save(upload[1], self.rfile.read(size)):
                    return self._send({"ok": True})
                return self._send({"error": "That file isn't a PNG, JPG or WebP picture."}, status=400)
            if self.headers.get("Content-Type") != "application/json":
                return self._send({"error": "Send JSON"}, status=415)
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 10000)
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self._send({"error": "Bad JSON"}, status=400)
            drop = re.fullmatch(r"/api/art/(caster|cannon|melee)/delete", self.path)
            if drop:
                app.art.remove(drop[1])
                return self._send({"ok": True})
            hit = re.fullmatch(r"/api/reps/(\d+)/(style|delete)", self.path)
            if hit and hit[2] == "delete":
                app.store.delete(int(hit[1]))
            elif hit and body.get("style") in ("autos", "abilities"):
                app.store.set_style(int(hit[1]), body["style"])
            elif self.path == "/api/settings" and isinstance(body.get("include_six_wave"), bool):
                app.set_include_six_wave(body["include_six_wave"])
            elif self.path == "/api/settings" and isinstance(body.get("read_xp"), bool):
                app.set_read_xp(body["read_xp"])
            elif self.path == "/api/settings" and isinstance(body.get("phone"), bool):
                app.phone.turn(body["phone"])
            elif self.path == "/api/settings" and body.get("overlay") in overlay.SHOWS:
                app.overlay.set(show=body["overlay"])
            elif self.path == "/api/settings" and body.get("overlay_spot") in overlay.SPOTS:
                app.overlay.set(spot=body["overlay_spot"])
            elif self.path == "/api/settings" and body.get("lane") in ("auto", "mid", "side"):
                app.set_lane(body["lane"])
            else:
                return self._send({"error": "Not found"}, status=404)
            self._send({"ok": True})

    return ThreadingHTTPServer(("" if remote else "127.0.0.1", port), Handler)
