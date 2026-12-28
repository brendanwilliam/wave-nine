"""Turn a change in gold into the minions that paid for it.

The Live Client Data API rounds creepScore down to a multiple of 10, so it can't
say which minion you just hit. Gold can: a melee pays 20, a caster 14, a cannon
50 or more, and passive income arrives in 1.02 steps whose decimals give it away.

Farming outside your assigned role's lane pays less at low levels (see
rules.LANE_PENALTIES), so a melee can also pay 15 and a caster 10.5.
"""

from itertools import combinations

from . import rules

MAX_KILLS = 8          # more than this in one poll is not last hitting
TOLERANCE = 0.08


def decode(delta, expected_ticks, melee_left, caster_left, cannon_values, bonus=0,
           max_ticks=None, rate=1.0):
    """Return (melee, caster, [cannon base values], ticks, cost), or None if no
    combination of available minions explains `delta`."""
    best, best_cost = None, None
    if max_ticks is None:
        max_ticks = int(expected_ticks) + 3
    melee, caster = rules.MELEE_GOLD * rate + bonus, rules.CASTER_GOLD * rate + bonus
    cannon_sets = [()]
    for size in (1, 2):
        cannon_sets += sorted(set(combinations(sorted(cannon_values), size)))
    for cannons in cannon_sets:
        base = sum(cannons) * rate + bonus * len(cannons)
        if base > delta + TOLERANCE:
            continue
        for m in range(min(melee_left, MAX_KILLS) + 1):
            for c in range(min(caster_left, MAX_KILLS) + 1):
                kills = m + c + len(cannons)
                if kills > MAX_KILLS:
                    break
                rest = delta - base - m * melee - c * caster
                if rest < -TOLERANCE:
                    break
                ticks = max(0, round(rest / rules.PASSIVE_TICK))
                off = abs(rest - ticks * rules.PASSIVE_TICK)
                if off > TOLERANCE or ticks > max_ticks:
                    continue
                cost = 40 * off + 0.5 * abs(ticks - expected_ticks) + 0.2 * kills
                if best_cost is None or cost < best_cost:
                    best, best_cost = (m, c, list(cannons), ticks, cost), cost
    return best


def explain(delta, expected_ticks, left, bonus, max_ticks, level_before, level_after, usual_rate):
    """Decode `delta` at whichever price fits.

    Returns (kills, ticks, rate) with kills as [(type, gold paid, full price)].
    """
    melee, caster, cannons = left
    options = []

    def consider(found, rate, extra=(), cost=0.0):
        if found:
            m, c, big, ticks, base_cost = found
            kills = list(extra) + priced(m, c, big, rate)
            if kills and usual_rate is not None and rate != usual_rate:
                cost += 0.6            # the price doesn't change from one minion to the next
            options.append((base_cost + cost, kills, ticks, rate))

    for rate in rules.rates_at(level_before, level_after):
        consider(decode(delta, expected_ticks, melee, caster, cannons, bonus, max_ticks, rate), rate)

    # One spell can level you up partway through its kills: some pay less, the rest pay full.
    if level_after > level_before:
        for rate in rules.rates_at(level_before, level_before):
            if rate == 1.0 or rate in rules.rates_at(level_after, level_after):
                continue
            for m in range(min(melee, 3) + 1):
                for c in range(min(caster, 3) + 1):
                    if not m + c:
                        continue
                    paid = (m * rules.MELEE_GOLD + c * rules.CASTER_GOLD) * rate + bonus * (m + c)
                    if paid < delta:
                        rest = decode(delta - paid, expected_ticks, melee - m, caster - c, cannons,
                                      bonus, max_ticks, 1.0)
                        if rest and rest[0] + rest[1] + len(rest[2]):
                            consider(rest, 1.0, priced(m, c, [], rate), 0.2 * (m + c) + 0.4)
    if not options:
        return None
    _, kills, ticks, rate = min(options, key=lambda o: o[0])
    return kills, ticks, rate


def priced(melee, caster, cannons, rate):
    kills = [("melee", rules.MELEE_GOLD * rate, rules.MELEE_GOLD)] * melee
    kills += [("caster", rules.CASTER_GOLD * rate, rules.CASTER_GOLD)] * caster
    return kills + [("cannon", g * rate, g) for g in cannons]
