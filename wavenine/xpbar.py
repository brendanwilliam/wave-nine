"""Reads how full the XP arc beside your portrait is, from pixels.

The arc runs around the right side of the portrait. Every measurement below is in
pixels at 2560x1440 with the HUD at its default size, and `scale` stretches them to
whatever size the HUD really is.
"""

import math
import struct
import zlib

CENTER_LEFT = 343.4          # portrait center, left of the window's middle
CENTER_UP = 76.8             # and above its bottom edge
RING = (54.0, 56.0, 68.5)    # gold on both sides of the arc
INNER, OUTER = 57.7, 66.2     # edges of the dark track, where green crosses this:
EDGE_GREEN = 35
TRACK = (60.5, 61.5, 62.5, 63.5)       # inside the XP arc
EMPTY_AT, FULL_AT = 44.0, -56.5        # degrees below horizontal; the level badge hides the start
SEEN_FROM = 38.0
TOO_LOW = -1.0               # the fill is still hidden behind the level badge
GOOD_MATCH = 0.72

# The arc doesn't fill evenly: (how far around it reads, share of the level's XP).
# Measured in a real game from minion deaths with known XP.
CURVE = ((0.03, 0.0), (0.1871, 0.1605), (0.2465, 0.2214), (0.3312, 0.3275), (0.425, 0.4429), (0.4561, 0.4868),
         (0.5188, 0.5684), (0.5843, 0.6500), (0.5941, 0.6643), (0.6502, 0.7316), (0.6941, 0.7750),
         (0.8243, 0.8857), (1.0, 1.0))


def _follow(points, value):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if value <= x1:
            return max(0.0, y0 + (value - x0) * (y1 - y0) / (x1 - x0))
    return points[-1][1]


def xp_share(reading):
    """Share of the level's XP for a reading of the arc."""
    return _follow(CURVE, reading)


def reading_for(share):
    """The other way round, for the demo and the tests."""
    return _follow([(y, x) for x, y in CURVE], share)


class Frame:
    """A BGRA picture of part of the game window. `left` and `top` say which part."""

    def __init__(self, data, width, height, window_width, window_height, left, top):
        self.data, self.width, self.height = data, width, height
        self.window_width, self.window_height, self.left, self.top = window_width, window_height, left, top

    def at(self, x, y):
        """Blended (blue, green, red) at a point in window pixels, or None outside the picture."""
        x, y = x - self.left, y - self.top
        x0, y0 = int(x), int(y)
        if x < 0 or y < 0 or x0 + 1 >= self.width or y0 + 1 >= self.height:
            return None
        fx, fy, d = x - x0, y - y0, self.data
        i = (y0 * self.width + x0) * 4
        j = i + self.width * 4
        a, b, c, e = (1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy
        return tuple(d[i + k] * a + d[i + 4 + k] * b + d[j + k] * c + d[j + 4 + k] * e for k in (0, 1, 2))

    def shape(self):
        return self.width, self.height, self.window_width, self.window_height, self.left, self.top

    def black_bar(self):
        """Rows of solid black at the bottom, as when a 16:9 game fills a taller laptop screen."""
        rows = 0
        for y in range(self.height - 1, -1, -1):
            row = self.data[y * self.width * 4:(y + 1) * self.width * 4]
            if max(max(row[c::28]) for c in (0, 1, 2)) > 10:       # every 7th pixel is plenty
                break
            rows += 1
        return rows if rows < self.height / 2 else 0

    def png(self):
        rows = []
        for y in range(self.height):
            row = self.data[y * self.width * 4:(y + 1) * self.width * 4]
            rgb = bytearray(self.width * 3)
            rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
            rows.append(b"\0" + bytes(rgb))

        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def _is_gold(p):
    blue, _, red = p
    return red > 65 and red > blue + 20


def _is_purple(p):
    blue, green, red = p
    return blue > green + 55 and blue > red + 20


class XpBar:
    """Finds the arc once, then reads it from each new frame."""

    def __init__(self):
        self.place = None            # (center x, center y, scale)
        self.match = 0.0
        self.window = None           # its size and position when the arc was found

    def _point(self, place, radius, degrees):
        x, y, scale = place
        a = math.radians(degrees)
        return x + radius * scale * math.cos(a), y + radius * scale * math.sin(a)

    def _score(self, frame, place):
        """Share of sample points that look right: a gold ring with a dark or purple arc outside it."""
        hits = total = 0
        for degrees in range(-52, 33, 4):
            for radius in RING:
                p = frame.at(*self._point(place, radius, degrees))
                total += 1
                hits += bool(p and _is_gold(p))
            for radius in (TRACK[0], TRACK[-1]):
                p = frame.at(*self._point(place, radius, degrees))
                total += 1
                hits += bool(p and (max(p) < 60 or _is_purple(p)))
        return hits / total

    def _fit(self, frame, place):
        """Fit both edges of the dark track to circles: solve for the shift and scale that
        best explain where gold gives way to dark, looking outward along many directions."""
        rows = []
        for degrees in range(-52, 33, 3):
            c, d = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            for edge, way in ((INNER, 1), (OUTER, -1)):      # walk from the gold into the track
                last = None
                for i in range(33):
                    radius = edge + way * (i * 0.25 - 4)
                    p = frame.at(*self._point(place, radius, degrees))
                    green = p[1] if p else 255               # green is low in both dark and purple
                    if last is not None and last[1] >= EDGE_GREEN > green:
                        share = (last[1] - EDGE_GREEN) / (last[1] - green)
                        rows.append((edge, c, d, last[0] + share * (radius - last[0])))
                        break
                    last = (radius, green)
        if len(rows) < 24:
            return place
        for _ in range(2):
            m = [[sum(r[a] * r[b] for r in rows) for b in range(3)] for a in range(3)]
            v = [sum(r[a] * r[3] for r in rows) for a in range(3)]
            for a in range(3):                               # plain elimination, 3 unknowns
                for b in range(3):
                    if a != b:
                        k = m[b][a] / m[a][a]
                        m[b] = [y - k * z for y, z in zip(m[b], m[a])]
                        v[b] -= k * v[a]
            grow, dx, dy = (v[a] / m[a][a] for a in range(3))
            near = [r for r in rows if abs(r[3] - r[0] * grow - r[1] * dx - r[2] * dy) < 0.8]
            if len(near) < 24:
                break
            rows = near                                      # drop stray points, solve once more
        x, y, scale = place
        return x + dx * scale, y + dy * scale, scale * grow

    def locate(self, frame):
        tries = []
        for bar in {0, frame.black_bar()}:
            bottom, full = frame.window_height - bar, (frame.window_height - 2 * bar) / 1440
            for k in range(90, 270):                                  # HUD from 45% to 135%
                scale = full * k / 200
                tries.append((frame.window_width / 2 - CENTER_LEFT * scale, bottom - CENTER_UP * scale, scale))
        best = max(tries, key=lambda p: self._score(frame, p))
        for _ in range(3):
            best = self._fit(frame, best)
        self.match = self._score(frame, best)
        self.place = best if self.match >= GOOD_MATCH else None
        self.window = frame.shape()
        return self.place is not None

    def read(self, frame):
        """How far around the arc the fill reaches, 0 to 1 (see xp_share), TOO_LOW if it's hidden, or None if the arc isn't there."""
        if self.window != frame.shape():         # a new resolution, or a different display
            self.place = None
        if self.place is None and not self.locate(frame):
            return None
        if self._score(frame, self.place) < GOOD_MATCH and not self.locate(frame):
            return None                          # covered, or a different screen
        step, levels = 0.5, []
        for i in range(int((SEEN_FROM - FULL_AT) / step)):
            total = 0.0
            for radius in TRACK:
                p = frame.at(*self._point(self.place, radius, SEEN_FROM - (i + 0.5) * step))
                if p is None:
                    return None
                total += max(0.0, p[0] - p[1])               # purple has far more blue than green
            levels.append(total / len(TRACK))
        if max(levels[:8]) < 40:
            return TOO_LOW
        filled, before = 0.0, 0.0
        for i, level in enumerate(levels):
            if i > 4 and level < 0.7 * before:               # the edge; a half-lit step counts as half
                filled += level / before * step
                break
            filled, before = filled + step, level
        return min(1.0, (EMPTY_AT - SEEN_FROM + filled) / (EMPTY_AT - FULL_AT))
