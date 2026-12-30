"""The overlay's settings and how it follows its window, with a stand-in for the Mac program."""

import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from wavenine import mactool
from wavenine.overlay import MESSAGES, Overlay
from wavenine.store import Store


class OverlayTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.store = Store(self.folder)

    def test_off_until_chosen_and_remembered(self):
        with mock.patch("wavenine.overlay.threading.Thread") as thread:
            overlay = Overlay(self.folder, 5190, self.store)
            thread.assert_not_called()
            overlay.set(show="waves")
            overlay.set(spot="tr")
            self.assertEqual(thread.call_count, 2)
            again = Overlay(self.folder, 5190, self.store)
            self.assertEqual((again.show, again.spot), ("waves", "tr"))
            self.assertRaises(ValueError, overlay.set, show="everything")
            overlay.set(show="off")
            self.assertEqual(overlay.info()["message"], "")

    def test_runs_the_program_and_reads_what_it_says(self):
        tool = self.folder / "tool"
        tool.write_text('#!/bin/sh\necho "$@" > "$0.args"\necho "STATUS waiting"\necho "PAGE loaded"\necho "STATUS showing over 1512x982 at 0,0"\nread end\n')
        tool.chmod(0o755)
        with mock.patch("wavenine.overlay.sys.platform", "darwin"), mock.patch("wavenine.mactool.build", return_value=tool):
            overlay = Overlay(self.folder, 5190, self.store)
            overlay.set(show="score")
            for _ in range(100):
                if overlay.state == "showing":
                    break
                time.sleep(0.05)
            self.assertEqual(overlay.state, "showing")
            process = overlay.process
            overlay.close()
            process.wait(5)
        self.assertEqual((self.folder / "tool.args").read_text().split(), ["http://localhost:5190/overlay?show=score&at=tl", "tl", "430", "122", "game"])
        self.assertIn("1512x982", (self.folder / "overlay-status.log").read_text())
        process.stdin.close(), process.stdout.close()

    def test_an_old_run_cannot_speak_for_a_new_one(self):
        overlay = Overlay(self.folder, 5190, self.store)
        overlay.turn, overlay.state = 2, "showing"
        overlay.follow(1, io.StringIO("STATUS waiting\n"))
        self.assertEqual(overlay.state, "showing")

    def test_works_before_the_folder_exists(self):
        overlay = Overlay(self.folder / "new", 5190, self.store)
        overlay._run(overlay.turn, "score", "tl")
        self.assertTrue((self.folder / "new" / "overlay-status.log").exists())

    def test_says_what_is_missing(self):
        for reason in ("no_swift", "failed"):
            overlay = Overlay(self.folder, 5190, self.store)
            with mock.patch("wavenine.overlay.sys.platform", "darwin"), mock.patch("wavenine.mactool.build", side_effect=mactool.CantBuild(reason)):
                overlay._run(overlay.turn, "score", "tl")
            self.assertEqual(overlay.info()["message"], MESSAGES[reason])


if __name__ == "__main__":
    unittest.main()
