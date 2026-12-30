"""Runs the screen grabber and keeps the latest XP reading. Mac only for now."""

import hashlib
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .xpbar import Frame, XpBar

SOURCE = Path(__file__).parent / "mac" / "xpgrab.swift"
LOOK_AGAIN = 1.0             # seconds between searches, which cost far more than a reading
LOST_AFTER = 5.0             # seconds without finding the bar before saying so

MESSAGES = {
    "off": "",
    "starting": "XP bar: starting",
    "building": "XP bar: building the screen reader, about a minute the first time",
    "reading": "XP bar: reading",
    "no_window": "XP bar: waiting for a game",
    "capturing": "XP bar: looking for it on screen",
    "not_found": "XP bar: can't find it on screen, so misses are estimated by time",
    "permission": "XP bar: allow Screen Recording for the app you started Wave Nine from (usually Terminal) in "
                  "System Settings, Privacy & Security. Then quit that app and start Wave Nine again",
    "not_mac": "XP bar: only works on a Mac so far",
    "no_swift": "XP bar: needs Apple's command line tools. Run xcode-select --install, then turn this on again",
}


class XpReader:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.state, self.detail = "off", ""
        self.value = None            # 0 to 1, xpbar.TOO_LOW, or None
        self.frame = None
        self.process = None
        self.wanted = False
        self.playing = True          # False while no game is running, so nothing is looked for
        self.lock = threading.Lock()
        self.bar = XpBar()
        self.history = []            # when the reader gained or lost sight of the bar

    # --- on and off -----------------------------------------------------------
    def turn(self, on):
        with self.lock:
            if on == self.wanted:
                return
            self.wanted = on
            if on:
                self.state, self.detail = "starting", ""
                threading.Thread(target=self._run, daemon=True).start()
            else:
                self.state, self.value = "off", None
                if self.process:
                    self.process.terminate()

    def message(self):
        if self.state == "no_window" and self.playing:
            return "XP bar: can't see the League window right now, so misses are estimated by time"
        if self.state == "error":
            return f"XP bar: {self.detail}"
        return MESSAGES[self.state]

    def _set(self, state, detail=""):
        if self.wanted and (state, detail) != (self.state, self.detail):
            self.state, self.detail = state, detail
            self._note(f"{state} {detail}".rstrip())

    def _note(self, text):
        self.history = self.history[-199:] + [f"{time.strftime('%H:%M:%S')} {text}"]
        (self.folder / "xp-status.log").write_text("\n".join(self.history) + "\n")

    # --- the grabber -------------------------------------------------------------
    def build(self):
        """Compile the grabber once for each version of its source. Returns its path."""
        if sys.platform != "darwin":
            self._set("not_mac")
            return None
        name = "xpgrab-" + hashlib.sha256(SOURCE.read_bytes()).hexdigest()[:12]
        target = self.folder / "bin" / name
        if target.exists():
            return target
        # The swiftc stub exists even without the tools, so ask xcrun for the real one.
        if not shutil.which("xcrun") or subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
            self._set("no_swift")
            return None
        self._set("building")
        target.parent.mkdir(parents=True, exist_ok=True)
        made = subprocess.run(["xcrun", "swiftc", "-O", "-swift-version", "5", str(SOURCE), "-o", str(target) + ".new"],
                              capture_output=True, text=True)
        (self.folder / "xp-build.log").write_text(made.stderr)
        if made.returncode:
            self._set("error", f"the screen reader didn't build. Details are in {self.folder / 'xp-build.log'}")
            return None
        for old in target.parent.glob("xpgrab-*"):
            if not old.name.endswith(".new"):
                old.unlink()
        Path(str(target) + ".new").rename(target)
        return target

    def _run(self):
        try:
            tool = self.build()
        except OSError as err:
            self._set("error", str(err))
            return
        while tool and self.wanted:
            self.process = subprocess.Popen([str(tool)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if not self.wanted:
                self.process.terminate()
            self.follow(self.process.stdout)
            self.process.wait()
            self.value = None
            if self.wanted:
                self._set("error", "the screen reader stopped. Trying again")
                time.sleep(3)

    def follow(self, pipe):
        """Read the grabber's output until it ends."""
        found = saved = time.monotonic()
        searched, shape = 0.0, None
        while self.wanted:
            line = pipe.readline()
            if not line:
                return
            word, *rest = line.decode("utf-8", "replace").split() or [""]
            if word == "STATUS":
                self.value = None
                known = rest and rest[0] in MESSAGES
                self._set(rest[0] if known else "error", "" if known else " ".join(rest[1:]))
                found = time.monotonic()
            elif word == "WINDOW":           # noted so a display that doesn't work can be looked into
                self._note(line.decode("utf-8", "replace").strip())
            elif word == "FRAME":
                width, height = int(rest[0]), int(rest[1])
                body = pipe.read(width * height * 4)
                if len(body) < width * height * 4:
                    return
                self.frame = Frame(body, width, height, *(float(v) for v in rest[2:6]))
                if not self.playing:
                    self.value, found = None, time.monotonic()
                    self._set("no_window")
                    continue
                now = time.monotonic()
                if self.bar.place is None and shape == self.frame.shape() and now - searched < LOOK_AGAIN:
                    self.value = None
                    continue
                if self.bar.place is None or shape != self.frame.shape():
                    searched, shape = now, self.frame.shape()
                value = self.bar.read(self.frame)
                self.value = value
                if value is not None:
                    found = now
                    self._set("reading")
                elif now - found > LOST_AFTER:
                    self._set("not_found")
                    if now - saved > 60 or saved <= found:       # keep one picture to work out why
                        saved = now
                        self.save_picture()

    def save_picture(self):
        if self.frame:
            (self.folder / "xp-view.png").write_bytes(self.frame.png())
