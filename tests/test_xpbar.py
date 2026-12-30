"""The XP bar reader, on a drawn stand-in for the HUD."""
import io
import math
import tempfile
import unittest

from wavenine.xpbar import CENTER_LEFT, CENTER_UP, EMPTY_AT, FULL_AT, TOO_LOW, Frame, XpBar
from wavenine.xpreader import XpReader

GOLD, DARK, PURPLE, SCENERY = (45, 80, 110, 255), (4, 5, 4, 255), (226, 26, 130, 255), (120, 110, 100, 255)


def draw(fill, hud=1.0, height=1440, empty=False, width=None, bar=0):
    width, scale = width or height * 16 // 9, hud * (height - 2 * bar) / 1440
    left, top = round(width / 2 - 0.36 * height), round(height - 0.21 * height)
    w, h = round(0.27 * height), round(0.21 * height)
    cx, cy = width / 2 - CENTER_LEFT * scale, height - bar - CENTER_UP * scale
    edge = EMPTY_AT - fill * (EMPTY_AT - FULL_AT)
    data = bytearray()
    for y in range(h):
        for x in range(w):
            mix = [0, 0, 0, 0]
            for sx, sy in ((-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)):
                dx, dy = x + sx + left - cx, y + sy + top - cy
                r, a = math.hypot(dx, dy) / scale, math.degrees(math.atan2(dy, dx))
                c = SCENERY if y + top < height - bar else (0, 0, 0, 255)
                if not empty and -58 < a < 41:
                    if 52 < r < 57.7 or 66.2 < r < 70.5:
                        c = GOLD
                    elif 57.7 <= r <= 66.2:
                        c = PURPLE if 59 < r < 65 and edge < a < 39.4 else DARK
                mix = [m + v / 4 for m, v in zip(mix, c)]
            data += bytes(int(v) for v in mix)
    return Frame(bytes(data), w, h, width, height, left, top)


class Reading(unittest.TestCase):
    def test_reads_the_fill(self):
        for height, hud in ((1440, 1.0), (1080, 1.0), (1440, 0.75)):
            bar = XpBar()
            for fill in (0.12, 0.33, 0.6, 0.95):
                with self.subTest(height=height, hud=hud, fill=fill):
                    self.assertAlmostEqual(bar.read(draw(fill, hud, height)), fill, delta=0.012)

    def test_laptop_screens(self):
        screens = {"16-inch Retina": dict(width=2475, height=1600), "14-inch": dict(width=1512, height=982),
                   "Air": dict(width=1470, height=956), "ultrawide": dict(width=3440, height=1440),
                   "14-inch with black bars": dict(width=1512, height=982, bar=66),
                   "14-inch Retina with black bars": dict(width=2464, height=1600, bar=107)}
        for name, screen in screens.items():
            with self.subTest(screen=name):
                self.assertAlmostEqual(XpBar().read(draw(0.4, **screen)), 0.4, delta=0.012)

    def test_moving_between_displays(self):
        bar = XpBar()
        for screen in (dict(height=1440), dict(width=1512, height=982), dict(width=1512, height=982, bar=66), dict(height=1440)):
            self.assertAlmostEqual(bar.read(draw(0.4, **screen)), 0.4, delta=0.012)

    def test_nearly_empty_and_missing(self):
        self.assertEqual(XpBar().read(draw(0.0)), TOO_LOW)
        self.assertIsNone(XpBar().read(draw(0.5, empty=True)))


class Pipe(unittest.TestCase):
    def test_follows_the_grabber(self):
        f = draw(0.4)
        head = f"FRAME {f.width} {f.height} {f.window_width:.1f} {f.window_height:.1f} {f.left:.1f} {f.top:.1f}\n"
        reader = XpReader(tempfile.mkdtemp())
        reader.wanted = True
        reader.follow(io.BytesIO(b"STATUS capturing\n" + head.encode() + f.data))
        self.assertAlmostEqual(reader.value, 0.4, delta=0.012)
        self.assertEqual(reader.state, "reading")
        reader.follow(io.BytesIO(b"WINDOW League | id | title | 1512x982 at 0,0\n"))
        self.assertIn("1512x982", (reader.folder / "xp-status.log").read_text())
        reader.follow(io.BytesIO(b"STATUS permission\n"))
        self.assertIsNone(reader.value)
        self.assertIn("Screen Recording", reader.message())
        reader.follow(io.BytesIO(b"STATUS error it broke\n"))
        self.assertEqual(reader.message(), "XP bar: it broke")
        reader.save_picture()
        self.assertTrue((reader.folder / "xp-view.png").read_bytes().startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
