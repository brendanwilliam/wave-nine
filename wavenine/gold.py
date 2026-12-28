"""Turn a change in gold into the minions that paid for it.

The Live Client Data API rounds creepScore down to a multiple of 10, so it can't
say which minion you just hit. Gold can: a melee pays 20, a caster 14, a cannon
50 or more, and passive income arrives in 1.02 steps whose decimals give it away.
"""

from itertools import combinations

from . import rules

MAX_KILLS = 8          # more than this in one poll is not last hitting
TOLERANCE = 0.15


def decode(delta, expected_ticks, melee_left, caster_left, cannon_values, bonus=0, max_ticks=None):
    """Return (melee, caster, [cannon gold values], ticks), or None if no
    combination of available minions explains `delta`."""
    best, best_cost = None, None
    if max_ticks is None:
        max_ticks = int(expected_ticks) + 3
    cannon_sets = [()]
    for size in (1, 2):
        cannon_sets += sorted(set(combinations(sorted(cannon_values), size)))
    for cannons in cannon_sets:
        base = sum(cannons) + bonus * len(cannons)
        if base > delta + TOLERANCE:
            continue
        for m in range(min(melee_left, MAX_KILLS) + 1):
            for c in range(min(caster_left, MAX_KILLS) + 1):
                kills = m + c + len(cannons)
                if kills > MAX_KILLS:
                    break
                rest = delta - base - m * (rules.MELEE_GOLD + bonus) - c * (rules.CASTER_GOLD + bonus)
                if rest < -TOLERANCE:
                    break
                ticks = max(0, round(rest / rules.PASSIVE_TICK))
                off = abs(rest - ticks * rules.PASSIVE_TICK)
                if off > TOLERANCE or ticks > max_ticks:
                    continue
                cost = 40 * off + 0.5 * abs(ticks - expected_ticks) + 0.2 * kills
                if best_cost is None or cost < best_cost:
                    best, best_cost = (m, c, list(cannons), ticks), cost
    return best
