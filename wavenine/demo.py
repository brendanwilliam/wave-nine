"""A pretend Practice Tool game, for the demo and the tests. No League needed."""

import random

from . import rules
from .tracker import Snapshot
from .xpbar import TOO_LOW, reading_for

XP = rules.XP
LEVELS = rules.LEVEL_XP[:7]


class FakeGame:
    """`skill` is the chance to catch each minion. `api_start` is the API clock when
    this rep begins, so a value above 0 plays a reset that didn't rewind it."""

    def __init__(self, seed=1, skill=0.85, style="autos", api_start=0.0, resource="MANA",
                 champion="Ahri", spend_points=None, buy=True, lane="mid", early=0.0, rate=1.0, see_xp=False):
        rng = random.Random(seed)
        self.api_start, self.style, self.resource, self.champion = api_start, style, resource, champion
        self.spend = style == "abilities" if spend_points is None else spend_points
        self.buy, self.rate = buy, rate
        self.penalty_ends = dict(rules.LANE_PENALTIES).get(rate, 0)
        self.see_xp = see_xp         # act as if the screen reader is on
        self.deaths = []             # (clock, kind, gold, caught)
        for w in range(1, 14):
            at = rules.spawn_time(w) + rules.arrival(lane, w) + early
            kinds = ["melee"] * 3 + ["cannon"] * rules.is_cannon_wave(w) + ["caster"] * 3
            for i, kind in enumerate(kinds):
                gold = {"melee": 20, "caster": 14, "cannon": rules.cannon_gold(w)}[kind]
                self.deaths.append((at + 6 + i * 2.6 + rng.random(), kind, gold, rng.random() < skill))
        if style == "abilities":     # some waves get cleared with one spell
            for w in (4, 7):
                rows = [i for i, d in enumerate(self.deaths) if d[1] == "caster"][(w - 1) * 3:w * 3]
                at = self.deaths[rows[0]][0]
                for i in rows:
                    self.deaths[i] = (at, "caster", 14, True)
        self.answer = self.deaths[:sum(7 if rules.is_cannon_wave(w) else 6 for w in range(1, 10))]
        self.deaths = sorted(self.deaths)
        self.share, xp = {}, 0       # what each minion pays, given the lane penalty
        for death in self.deaths:
            low = xp < LEVELS[self.penalty_ends - 1] if self.penalty_ends else False
            gain = XP[death[1]] * (rate if low else 1)
            if low and xp + gain >= LEVELS[self.penalty_ends - 1]:
                low = False          # the minion that levels you pays full price
            self.share[death[:3]] = rate if low else 1.0
            xp += gain

    def truth(self):
        """What really happened in waves 1-9, to compare the tracker with."""
        got = {k: sum(1 for d in self.answer if d[1] == k and d[3]) for k in rules.TYPES}
        return got, round(sum(d[2] * self.share[d[:3]] for d in self.answer if d[3]), 1)

    def at(self, clock):
        gold, xp, cs = 500.0, 0, 0
        if self.buy and clock > 8:
            gold -= 500
        if clock >= rules.PASSIVE_START:
            gold += rules.PASSIVE_TICK * (int((clock - rules.PASSIVE_START) / 0.5) + 1)
        for at, kind, value, caught in self.deaths:
            if at <= clock:
                share = self.share[(at, kind, value)]
                xp += XP[kind] * (share if share < 1 else 1)
                if caught:
                    gold += value * share
                    cs += 1
        level = max(i + 1 for i, need in enumerate(LEVELS) if xp >= need)
        mana = 400.0 + 25 * level
        if self.style == "abilities" and clock > 60:
            mana -= 55 * max(0, 1 - (clock % 9) / 7)
        return Snapshot(
            t=round(self.api_start + clock, 3), mode="PRACTICETOOL", champion=self.champion,
            gold=round(gold, 4), level=level, points=level if self.spend and clock > 12 else 0,
            resource=mana, resource_max=400.0 + 25 * level, resource_type=self.resource, hp=600.0,
            cs=cs // 10 * 10, takedowns=0,
            items=(1056, 2003, 2003, 3340) if self.buy and clock > 8 else (3340,), runes=(),
            xp=self._fill(xp, level, clock) if self.see_xp else None)

    @staticmethod
    def _fill(xp, level, clock):
        """The XP bar as the screen reader sees it: slightly off, and hidden at the very start."""
        if level >= 7:
            return None
        low, high = rules.LEVEL_XP[level - 1:level + 1]
        fill = (xp - low) / (high - low)
        if fill < 0.06:
            return TOO_LOW
        return min(1.0, reading_for(fill) + 0.003 * (hash(round(clock, 1)) % 3 - 1))

    def play(self, start=0.0, end=350.0, step=0.2):
        clock = start
        while clock < end:
            yield self.at(clock)
            clock += step


class DemoClient:
    """Plays fake reps back to back, faster than real time."""

    def __init__(self, speed=6, poll=0.2):
        self.step, self.n, self.api = speed * poll / 6, 0, 0.0
        self.per_read, self.xp_on = 6, False
        self._next()

    def _next(self):
        self.n += 1
        self.game = FakeGame(seed=self.n + 40, skill=0.82, style="autos" if self.n % 2 else "abilities",
                             api_start=self.api, see_xp=self.xp_on, champion="Ahri" if self.n % 2 else "Viktor")
        self.clock = 0.0

    def read_many(self):
        out = []
        for _ in range(self.per_read):
            out.append(self.game.at(self.clock))
            self.clock += self.step
            if self.clock > 355:
                self.api += self.clock
                self._next()
        return out


def sample_history(count=26):
    """Made-up finished reps so the demo has a progress chart to show."""
    import time
    from .tracker import Tracker
    found, now = [], time.time()
    for i in range(count):
        style = "autos" if i % 2 else "abilities"
        skill = (0.62 if style == "autos" else 0.70) + 0.009 * i
        tracker = Tracker(on_rep=lambda r, s: found.append(r))
        for snap in FakeGame(seed=100 + i, skill=skill, style=style,
                             champion="Ahri" if i % 3 else "Viktor").play():
            tracker.feed(snap)
        found[-1]["started_at"] = now - (count - i) * 86400 * 0.8
    return found
