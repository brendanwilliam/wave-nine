"""The phone view: only linked phones get in, and they can only look."""

import http.client
import json
import socket
import tempfile
import unittest

from wavenine import qr, server
from wavenine.__main__ import App
from wavenine.phone import Phone
from wavenine.store import Store


class PhoneView(unittest.TestCase):
    def setUp(self):
        self.app = App(Store(tempfile.mkdtemp()), True)
        with socket.socket() as s:
            s.bind(("", 0))
            self.port = s.getsockname()[1]
        self.phone = self.app.phone = Phone(self.app, self.port, address=lambda: "192.168.1.20")
        self.addCleanup(lambda: self.phone.turn(False))

    def ask(self, path, method="GET", cookie=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            c.request(method, path, body, {"Cookie": cookie, "Content-Type": "application/json"} if cookie else {})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()

    def test_closed_until_turned_on(self):
        self.assertEqual(self.phone.info(), {"on": False})
        with self.assertRaises(OSError):
            self.ask("/")

    def test_only_a_linked_phone_gets_in(self):
        self.phone.turn(True)
        for path in ("/", "/api/state", "/api/reps", "/api/export.csv", "/art/melee", "/wrong", "/%C3%A9"):
            self.assertEqual(self.ask(path)[0], 403, path)
            self.assertEqual(self.ask(path, cookie="wavenine=wrong")[0], 403, path)
        status, headers, _ = self.ask(self.phone.info()["url"].split(str(self.port))[1])
        self.assertEqual((status, headers["Location"]), (303, "/"))
        cookie = headers["Set-Cookie"].split(";")[0]
        self.assertEqual(self.ask("/", cookie=cookie)[0], 200)
        state = json.loads(self.ask("/api/state", cookie=cookie)[2])
        self.assertTrue(state["remote"])
        self.assertIsNone(state["phone"])            # the key isn't handed out again

    def test_a_phone_cannot_change_anything(self):
        self.phone.turn(True)
        cookie = "wavenine=" + self.phone.key
        for path, body in (("/api/settings", '{"lane": "side"}'), ("/api/settings", '{"phone": false}'), ("/api/reps/1/delete", "{}")):
            self.assertEqual(self.ask(path, "POST", cookie, body)[0], 403)
        self.assertEqual(self.app.tracker.lane_choice, "auto")

    def test_link_lasts_until_turned_off(self):
        self.phone.turn(True)
        old = self.phone.key
        self.phone.httpd.shutdown()                  # Wave Nine quits, and is started again
        self.phone.httpd.server_close()
        self.phone = Phone(self.app, self.port, address=lambda: "192.168.1.20")
        self.assertEqual(self.ask("/", cookie="wavenine=" + old)[0], 200)
        self.phone.turn(False)
        self.phone.turn(True)
        self.assertNotEqual(self.phone.key, old)
        self.assertEqual(self.ask("/", cookie="wavenine=" + old)[0], 403)

    def test_says_when_there_is_no_network(self):
        self.phone.address = lambda: None
        self.phone.turn(True)
        self.assertIn("Wi-Fi", self.phone.info()["problem"])

    def test_home_addresses(self):
        for address, home in (("192.168.1.5", True), ("10.0.0.7", True), ("8.8.8.8", False), ("", False)):
            self.assertEqual(server.is_home(address), home, address)


class Code(unittest.TestCase):
    def test_size_and_corners(self):
        grid = qr.make("http://192.168.1.20:5200/abcdefghijkl")
        self.assertEqual(len(grid), 29)
        for row in (grid[0][:7], grid[0][-7:], grid[-1][:7]):
            self.assertTrue(all(row))
        with self.assertRaises(ValueError):
            qr.make("x" * 200)


if __name__ == "__main__":
    unittest.main()
