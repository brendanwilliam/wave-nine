"""Keeps the in-game overlay running. Mac only for now, and off until you turn it on."""

import subprocess
import sys
import threading
import time
from pathlib import Path

from . import mactool

SOURCE = Path(__file__).parent / "mac" / "waveoverlay.swift"
SHOWS = {"off": None, "score": (430, 122), "waves": (430, 206)}      # size over a 1440-tall game
SPOTS = ("tl", "tc", "tr", "bl")

MESSAGES = {
    "off": "",
    "starting": "Overlay: starting",
    "building": "Overlay: building it, about a minute the first time",
    "waiting": "Overlay: waiting for the League window",
    "covered": "Overlay: hidden while another window covers that part of the game",
    "showing": "",
    "behind": "Overlay: League is covering it. Try Borderless in League's video settings",
    "not_mac": "Overlay: only works on a Mac so far",
    "no_swift": "Overlay: needs Apple's command line tools. Run xcode-select --install, then turn this on again",
    "failed": "Overlay: it didn't build. Details are in ~/.wavenine/overlay-build.log",
    "stopped": "Overlay: it keeps stopping. Details are in ~/.wavenine/overlay-status.log",
}


class Overlay:
    def __init__(self, folder, port, store, demo=False):
        self.folder, self.port, self.store, self.demo = Path(folder), port, store, demo
        self.show, self.spot = store.get("overlay", "off"), store.get("overlay_spot", "tl")
        self.state, self.process, self.turn = "off", None, 0
        self.lock = threading.Lock()
        self.history = []
        self._start()

    def info(self):
        return {"show": self.show, "spot": self.spot, "message": MESSAGES[self.state]}

    def set(self, show=None, spot=None):
        show, spot = show or self.show, spot or self.spot
        if show not in SHOWS or spot not in SPOTS:
            raise ValueError("unknown overlay setting")
        if (show, spot) != (self.show, self.spot):
            self.store.put("overlay", show)
            self.store.put("overlay_spot", spot)
            self.show, self.spot = show, spot
            self._start()

    def close(self):
        with self.lock:
            self.turn += 1
            if self.process:
                self.process.terminate()
            self.process, self.state = None, "off"

    def _start(self):
        self.close()
        if self.show != "off":
            self.state = "starting"
            threading.Thread(target=self._run, args=(self.turn, self.show, self.spot), daemon=True).start()

    def _set(self, turn, state, detail=""):
        with self.lock:
            if turn == self.turn:                # a newer choice may have replaced this one
                self.state = state
                self.history = self.history[-99:] + [f"{time.strftime('%H:%M:%S')} {state} {detail}".rstrip()]
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / "overlay-status.log").write_text("\n".join(self.history) + "\n")

    def _run(self, turn, show, spot):
        if sys.platform != "darwin":
            return self._set(turn, "not_mac")
        try:
            tool = mactool.build(SOURCE, self.folder, self.folder / "overlay-build.log",
                                 lambda: self._set(turn, "building"), SOURCE.with_suffix(".plist"))
        except mactool.CantBuild as err:
            return self._set(turn, err.reason)
        except OSError as err:
            return self._set(turn, "failed", str(err))
        width, height = SHOWS[show]
        command = [str(tool), f"http://localhost:{self.port}/overlay?show={show}&at={spot}", spot, str(width), str(height),
                   "demo" if self.demo else "game"]
        for _ in range(5):
            with self.lock:
                if turn != self.turn:
                    return
                process = self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                          stderr=subprocess.DEVNULL, text=True)
            self.follow(turn, process.stdout)
            process.wait()
            if turn != self.turn:
                return
            time.sleep(2)
        self._set(turn, "stopped", f"code {process.returncode}")

    def follow(self, turn, pipe):
        for line in pipe:
            word, _, rest = line.strip().partition(" ")
            state, _, detail = rest.partition(" ")
            if word == "STATUS" and state in MESSAGES:
                self._set(turn, state, detail)
            elif word == "PAGE":
                self._set(turn, self.state, "page " + rest)
