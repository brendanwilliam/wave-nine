"""The phone view: a second, view-only web server for your own Wi-Fi. Off until you turn it on."""

import secrets
import socket
import subprocess
import sys
import threading
import time

from . import qr, server

LOOK_AGAIN = 10.0            # seconds before checking whether this computer's address changed


def wifi_address():
    """This computer's address on the home network, or None when it has none."""
    if sys.platform == "darwin":                 # ask for Wi-Fi by name, since a VPN can hide it
        for port in ("en0", "en1"):
            try:
                found = subprocess.run(["ipconfig", "getifaddr", port], capture_output=True, text=True, timeout=2).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                break
            if server.is_home(found):
                return found
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))          # sends nothing: it only picks the route
            found = s.getsockname()[0]
        except OSError:
            return None
    return found if server.is_home(found) else None


class Phone:
    def __init__(self, app, port, address=wifi_address):
        self.app, self.port, self.address = app, port, address
        self.key = app.store.get("phone_key", "")        # kept, so your phone still works tomorrow
        self.httpd, self.problem = None, ""
        self.lock = threading.Lock()
        self.looked, self.url, self.code = 0.0, None, None
        if self.key:
            self._open()

    def turn(self, on):
        with self.lock:
            if on and not self.httpd:
                self.key = self.key or secrets.token_urlsafe(9)
                self.app.store.put("phone_key", self.key)
                self._open()
            elif not on:
                self.key = ""                            # the old link never works again
                self.app.store.put("phone_key", "")
                self.problem = ""
                if self.httpd:
                    self.httpd.shutdown()
                    self.httpd.server_close()
                    self.httpd = None

    def _open(self):
        self.looked = 0.0
        try:
            self.httpd = server.make(self.app, self.port, key=self.key)
            self.problem = ""
        except OSError:
            self.problem = f"Port {self.port} is busy. Turn this off, close whatever is using it, then turn it on again."
            return
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def info(self):
        with self.lock:
            if not self.key:
                return {"on": False}
            if self.problem:
                return {"on": True, "problem": self.problem}
            if time.monotonic() - self.looked > LOOK_AGAIN or not self.looked:
                self.looked = time.monotonic()
                where = self.address()
                url = where and f"http://{where}:{self.port}/{self.key}"
                if url != self.url:
                    grid = url and qr.make(url)
                    self.url, self.code = url, grid and {"size": len(grid), "path": qr.path(grid)}
            if not self.url:
                return {"on": True, "problem": "This computer isn't on Wi-Fi or a home network."}
            return {"on": True, "url": self.url, "code": self.code}
