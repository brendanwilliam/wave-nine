"""Finds missed minions by comparing XP with gold.

A minion that dies near you gives XP whether or not you hit it, but only a last hit
gives gold. So XP that no last hit explains is a miss, and the amount says which type.
"""

from . import rules
from .xpbar import TOO_LOW, xp_share

HOLD = 0.5                   # gold shows up to 0.2s before its XP, so wait this long
BLIND = 4.0                  # after this long without seeing the bar, start fresh
GIVE_UP = 3.0                # XP that fits no minions for this long came from something else
CLOSE = 6.0                  # how far off a reading may be, in XP. Later levels need more XP,
CLOSE_SHARE = 0.012          # so the same few pixels are worth more


class XpLedger:
    def __init__(self):
        self.caught = 0.0        # XP from your last hits
        self.missed = 0.0        # XP from the misses found here
        self.shift = 0.0         # small reading errors, taken out as we go
        self.since = None        # clock when XP tracking began
        self.last_seen = None
        self.pending = None      # (unexplained XP, clock it appeared)
        self.before = None
        self.good = self.bad = 0
        self.old_share = 1.0
        self.maybe = ()          # XP the level-up that ended the off-role penalty may have added

    def total(self, level, fill):
        if level >= len(rules.LEVEL_XP):
            return None
        low, high = rules.LEVEL_XP[level - 1:level + 1]
        return low + xp_share(fill) * (high - low)

    def working(self, clock):
        return self.last_seen is not None and clock - self.last_seen < 4 and self.bad <= 1 + self.good // 5

    def penalty_ended(self, share):
        """The minion that ends the penalty may pay full XP or reduced. Allow for either once."""
        self.maybe = tuple(x * (1 - share) for x in rules.XP.values())
        self.old_share = share

    def add_kill(self, kind, share):
        self.caught += rules.XP[kind] * share

    def feed(self, clock, level, level_changed, fill, left, rates):
        """Returns the minions just found to be missed, as (types, share of full XP)."""
        if fill is None:
            return [], 1.0
        if self.last_seen is not None and clock - self.last_seen > BLIND:
            # Minions died unseen. Which ones is anyone's guess, so leave them to timing.
            self.since = self.before = self.pending = None
        self.last_seen = clock
        if fill == TOO_LOW or level_changed:
            self.before = None
            if self.since is None and level == 1 and clock < 50:
                self.since = 0.0
            return [], 1.0
        total = self.total(level, fill)
        if total is None:
            return [], 1.0
        need = rules.LEVEL_XP[level] - rules.LEVEL_XP[level - 1]
        close = max(CLOSE, CLOSE_SHARE * need)
        still = self.before is not None and abs(total - self.before) < 0.6 * close
        self.before = total
        if not still:                                # the bar is moving, or the level just changed
            return [], 1.0
        extra = total - self.caught - self.missed - self.shift
        if self.since is None:                       # turned on partway through: start from here
            self.since, self.shift, extra = clock, self.shift + extra, 0.0
        if self.maybe and self.pending is None and any(abs(extra - x) < 3 for x in self.maybe):
            self.shift += extra
            extra = 0.0
        if abs(extra) <= close:
            self.maybe = ()
            self.shift += extra
            self.pending = None
            return [], 1.0
        if self.pending is None or abs(self.pending[0] - extra) > close:
            self.pending = (extra, clock)
            return [], 1.0
        waited = clock - self.pending[1]
        if waited < HOLD:
            return [], 1.0
        found = self.explain(extra, left, rates, close)
        for bonus in self.maybe:                     # a miss right as the penalty ended
            other = self.explain(extra - bonus, left, rates + [self.old_share], close)
            if other and (found is None or other[3] + 1 < found[3]):
                kinds, share, off, cost = other
                found = kinds, share, off + bonus, cost + 1
        if found:
            self.maybe = ()
            kinds, share, off, _ = found
            self.missed += sum(rules.XP[k] for k in kinds) * share
            self.shift += off
            self.good += 1
            self.pending = None
            return kinds, share
        if waited > GIVE_UP:
            self.bad += 1
            self.shift += extra
            self.pending = None
        return [], 1.0

    @staticmethod
    def explain(extra, left, rates, close=CLOSE):
        """The fewest minions whose XP adds up to `extra`, from those that could be dead."""
        best = None
        for share in rates:
            for m in range(min(left["melee"], 6) + 1):
                for c in range(min(left["caster"], 6) + 1):
                    for k in range(min(left["cannon"], 2) + 1):
                        if not 0 < m + c + k <= 7:
                            continue
                        off = extra - share * (m * rules.XP["melee"] + c * rules.XP["caster"] + k * rules.XP["cannon"])
                        if abs(off) > close:
                            continue
                        # Two casters give the same XP as one melee, so lean toward fewer minions.
                        cost = abs(off) + 1.5 * (m + c + k)
                        if best is None or cost < best[0]:
                            best = cost, ["melee"] * m + ["cannon"] * k + ["caster"] * c, share, off
        return best and best[1:] + best[:1]
