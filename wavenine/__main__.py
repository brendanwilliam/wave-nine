"""python3 -m wavenine [--demo] [--port 5190] [--no-browser] | recount | xptest | replay <log>"""

import argparse
import dataclasses
import gzip
import json
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from . import demo, server
from .art import Art
from .live import LiveClient, NotReady
from .overlay import Overlay
from .phone import Phone
from .store import Store
from .tracker import Snapshot, Tracker
from .xpreader import XpReader

POLL = 0.2
GAME_GONE_AFTER = 8.0        # a shorter gap is treated as a hiccup


class App:
    def __init__(self, store, is_demo=False):
        self.store, self.demo = store, is_demo
        self.lock = threading.Lock()
        self.xp = XpReader(Path.home() / ".wavenine")
        self.xp_on = store.get("read_xp", False)
        if self.xp_on and not is_demo:
            self.xp.turn(True)
        self.saved = 0
        self.art = Art(Path.home() / ".wavenine" / "art")
        self.tracker = Tracker(self._save, store.get("include_six_wave", True),
                               store.get("lane", "auto"), store.get("last_lane", "mid"))

    def _save(self, result, samples):
        self.store.add(result, samples)
        self.store.put("last_lane", result["lane"])
        self.saved += 1

    def set_include_six_wave(self, value):
        self.store.put("include_six_wave", value)
        with self.lock:
            self.tracker.include_six_wave = value

    def set_lane(self, choice):
        self.store.put("lane", choice)
        with self.lock:
            self.tracker.set_lane(choice)

    def set_read_xp(self, on):
        self.store.put("read_xp", on)
        self.xp_on = on
        if not self.demo:            # the demo pretends, and never looks at the screen
            self.xp.turn(on)

    def state(self):
        with self.lock:
            state = self.tracker.state()
            state.update(demo=self.demo, saved=self.saved, include_six_wave=self.tracker.include_six_wave,
                         lane_choice=self.tracker.lane_choice, art=self.art.versions(),
                         read_xp=self.xp_on, xp_message=self.xp.message() if not self.demo else "")
            return state

    def run(self):
        client = demo.DemoClient() if self.demo else LiveClient()
        last_ok = time.monotonic()
        while True:
            began = time.monotonic()
            try:
                if self.demo:
                    client.xp_on = self.xp_on
                    snaps = client.read_many()
                else:
                    snaps = [dataclasses.replace(client.read(), xp=self.xp.value)]
                last_ok = time.monotonic()
                self.xp.playing = True
                with self.lock:
                    for snap in snaps:
                        self.tracker.feed(snap)
            except NotReady:
                if time.monotonic() - last_ok > GAME_GONE_AFTER:
                    with self.lock:
                        self.tracker.game_over()
                        self.tracker.wrong_mode = None
                    self.xp.playing = False
                    time.sleep(1)
            except Exception as err:      # keep polling: a bad reply must not end the session
                print(f"Skipped one reading: {err!r}", file=sys.stderr)
            time.sleep(max(0.02, POLL - (time.monotonic() - began)))


def replay(path, include_six_wave=True, lane="mid"):
    """Count a saved raw log again and return its rep, or None."""
    results = []
    tracker = Tracker(lambda r, s: results.append(r), include_six_wave, lane_guess=lane)
    with gzip.open(path, "rt") as rows:
        for line in rows:
            row = json.loads(line)
            row[12], row[13] = tuple(row[12]), tuple(row[13])
            tracker.feed(Snapshot(*row))
    tracker.game_over()
    return results[0] if results else None


def recount(store):
    """Fix saved reps after the counting rules change."""
    done = 0
    old = {r["id"]: r for r in store.reps()}
    for path in sorted(store.logs.glob("rep-*.jsonl.gz")):
        rep_id = int(path.name.split("-")[1].split(".")[0])
        if rep_id in old:
            result = replay(path, old[rep_id]["include_six_wave"], old[rep_id].get("lane", "mid"))
            if result and store.update(rep_id, result):
                print(f"Rep {rep_id}: {old[rep_id]['totals']['cs']} CS before, {result['totals']['cs']} CS now")
                done += 1
    print(f"Recounted {done} rep{'' if done == 1 else 's'}.")


def xp_test():
    """Check the XP bar reader against the game on screen, and save what it sees."""
    reader = XpReader(Path.home() / ".wavenine")
    reader.turn(True)
    said, until = None, time.monotonic() + 120
    while time.monotonic() < until:
        if reader.message() != said:
            said = reader.message()
            print(said)
        if reader.state in ("error", "no_swift", "not_mac"):
            break
        if reader.state in ("reading", "not_found"):
            until = min(until, time.monotonic() + 10)
            value = reader.value
            print("  no reading" if value is None else "  under 6%" if value < 0 else f"  {100 * value:.1f}% of the way to the next level")
            time.sleep(1)
        time.sleep(0.2)
    reader.save_picture()
    if reader.frame:
        print(f"What it saw: {reader.folder / 'xp-view.png'}")
    reader.turn(False)


def main():
    if sys.argv[1:] == ["xptest"]:
        return xp_test()
    if sys.argv[1:2] == ["replay"] and len(sys.argv) == 3:
        return print(json.dumps(replay(sys.argv[2]), indent=2))
    if sys.argv[1:] == ["recount"]:
        return recount(Store(Path.home() / ".wavenine"))
    args = argparse.ArgumentParser(prog="wavenine")
    args.add_argument("--demo", action="store_true", help="play a pretend game, saved nowhere")
    args.add_argument("--port", type=int, default=5190)
    args.add_argument("--no-browser", action="store_true")
    opt = args.parse_args()

    if opt.demo:
        folder = tempfile.mkdtemp(prefix="wavenine-demo-")
    else:
        folder = Path.home() / ".wavenine"
    store = Store(folder)
    if opt.demo:
        for result in demo.sample_history():
            store.add(result, [])
    app = App(store, opt.demo)
    try:
        httpd = server.make(app, opt.port)
    except OSError:
        sys.exit(f"Port {opt.port} is busy. Wave Nine may already be open at "
                 f"http://127.0.0.1:{opt.port}. If not, try --port {opt.port + 1}.")
    app.phone = Phone(app, opt.port + 10)
    app.overlay = Overlay(Path.home() / ".wavenine", opt.port, store, opt.demo)
    threading.Thread(target=app.run, daemon=True).start()
    url = f"http://127.0.0.1:{opt.port}"
    print(f"Wave Nine is running at {url}\nReps are saved in {folder}\nPress Ctrl+C to stop.")
    if not opt.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        app.xp.turn(False)
        app.overlay.close()
        with app.lock:
            app.tracker.game_over()


if __name__ == "__main__":
    main()
