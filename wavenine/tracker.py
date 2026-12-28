"""Follows one Practice Tool session and cuts it into level 6 reps."""

import time
from collections import Counter
from dataclasses import astuple, dataclass

from . import rules
from .gold import explain

FIRST_KILL_CLOCK = 45.0      # no minion can reach you before this
DEFAULT_TRAVEL = 25.0        # spawn to lane, until your first kill refines it
FINISH_AFTER_SIX = 28.0      # wave 10 starts dying about 30s after wave 9
HARD_STOP = 345.0            # 5:45, for reps that missed the XP for level 6
MANA_TYPES = ("MANA", "ENERGY")
MIN_CAST_COST = 8


@dataclass(frozen=True)
class Snapshot:
    t: float                 # the API's game clock, which Reset Game may not rewind
    mode: str
    champion: str
    gold: float
    level: int
    points: int              # skill points spent
    resource: float
    resource_max: float
    resource_type: str
    hp: float
    cs: int                  # rounded down to tens by the API
    takedowns: int
    items: tuple
    runes: tuple


class Rep:
    def __init__(self, snap, include_six_wave):
        self.started_at = time.time()
        self.champion = snap.champion
        self.anchor = snap.t          # API time at clock 0:00, best estimate
        self.old_anchor = snap.t      # earliest it could have been
        self.last_wave = rules.LEVEL_SIX_WAVE if include_six_wave else rules.LEVEL_SIX_WAVE - 1
        self.include_six_wave = include_six_wave
        self.kills = []               # (clock, type, gold paid, full price)
        self.low_rate = None          # 0.75 or 0.67 if League is paying less
        self.full_price_at = None     # clock when that penalty ended
        self.casts = 0
        self.points = 0
        self.max_level = snap.level
        self.two_at = None
        self.six_at = None
        self.counting = True
        self.other_gold = 0.0
        self.notes = set()
        self.cs_base_ok = snap.cs == 0
        self.checks = []              # (our count, the API's count) at each ten
        self.resource_type = snap.resource_type
        self.samples = []
        self.done = False

    # --- what exists and what was caught ---------------------------------
    def spawned(self, clock):
        waves = [w for w in range(1, self.last_wave + 1) if rules.spawn_time(w) <= clock]
        return waves

    def count(self, kind):
        return sum(1 for k in self.kills if k[1] == kind)

    def left(self, clock):
        waves = self.spawned(clock)
        cannons = Counter(rules.cannon_gold(w) for w in waves if rules.is_cannon_wave(w))
        cannons -= Counter(k[3] for k in self.kills if k[1] == "cannon")
        return (3 * len(waves) - self.count("melee"),
                3 * len(waves) - self.count("caster"),
                list(cannons.elements()))

    def travel(self):
        """Seconds from spawn until a wave starts fighting in your lane."""
        if self.two_at is not None:
            # XP comes even from minions you miss, so level 2 marks the start of wave 2
            # better than your first kill does. Less XP means it takes a minion or two more.
            late = {0.75: 3, 0.67: 6}.get(self.low_rate, 0)
            guess = self.two_at - rules.spawn_time(2) - late - 4
            if 18 <= guess <= 40:
                return min(38.0, max(20.0, guess))
        if not self.kills:
            return DEFAULT_TRAVEL
        return min(38.0, max(20.0, self.kills[0][0] - rules.FIRST_WAVE - 4))

    def positions(self, clock):
        """Where the waves are, assuming the lane is even. Waves meet in the middle
        a few seconds before minions start dying, which is what travel() measures."""
        travel = self.travel()
        spawned = self.spawned(clock)
        arrived = [w for w in spawned if rules.spawn_time(w) + travel <= clock]
        walking = [{"wave": w, "progress": round((clock - rules.spawn_time(w)) / travel, 3),
                    "arrives_in": round(rules.spawn_time(w) + travel - clock, 1)}
                   for w in spawned if w not in arrived]
        return {"spawned": spawned[-1] if spawned else None,
                "middle": arrived[-1] if arrived else None, "walking": walking}

    def waves(self, clock, final=False):
        """Per-wave result. The API never says which wave a minion came from, so
        a kill goes to the newest wave in lane that still has that type left."""
        travel = self.travel()
        rows = []
        for w in range(1, self.last_wave + 1):
            spawn = rules.spawn_time(w)
            rows.append({"wave": w, "of": rules.wave_counts(w), "got": dict.fromkeys(rules.TYPES, 0),
                         "gold": rules.wave_gold(w), "spawned": spawn <= clock,
                         "settled": final or clock >= spawn + rules.WAVE_INTERVAL + travel + 8})
        for at, kind, _, gold in self.kills:
            room = [r for r in rows if r["got"][kind] < r["of"][kind]]
            if kind == "cannon":
                room = [r for r in room if rules.cannon_gold(r["wave"]) == gold]
            here = [r for r in room if rules.spawn_time(r["wave"]) + travel <= at]
            if here or room:
                (here[-1] if here else room[0])["got"][kind] += 1
        return rows

    def totals(self, clock, final=False):
        rows = self.waves(clock, final)
        of = {k: sum(r["of"][k] if r["settled"] else r["got"][k] for r in rows) for k in rules.TYPES}
        got = {k: self.count(k) for k in rules.TYPES}
        lost = sum((r["of"][k] - r["got"][k]) * self.price(k, r["wave"])
                   for r in rows if r["settled"] for k in rules.TYPES)
        return {"got": got, "missed": {k: max(0, of[k] - got[k]) for k in rules.TYPES},
                "cs": sum(got.values()), "of": sum(of.values()),
                "gold": round(sum(k[2] for k in self.kills), 1), "gold_missed": round(lost, 1)}

    def price(self, kind, wave):
        """What a missed minion would have paid you."""
        full = {"melee": rules.MELEE_GOLD, "caster": rules.CASTER_GOLD, "cannon": rules.cannon_gold(wave)}[kind]
        if self.low_rate is None:
            return full
        about = rules.spawn_time(wave) + self.travel() + 12
        reduced = self.full_price_at is None or about < self.full_price_at
        return full * self.low_rate if reduced else full

    # --- autos or abilities ----------------------------------------------
    def style(self):
        """(style, how sure, why)"""
        if self.points == 0:
            return "autos", "certain", "No skill points spent"
        if self.casts:
            s = "" if self.casts == 1 else "s"
            return "abilities", "certain", f"{self.casts} ability cast{s} seen in your {self.resource_type.lower()}"
        if self.resource_type in MANA_TYPES:
            return "autos", "likely", f"Skill points spent, but your {self.resource_type.lower()} never dropped"
        return "abilities", "guess", "This champion's casts can't be seen, but skill points were spent"


class Tracker:
    def __init__(self, on_rep=None, include_six_wave=True):
        self.on_rep = on_rep or (lambda result, samples: None)
        self.include_six_wave = include_six_wave
        self.prev = None
        self.rep = None
        self.passive_started = False
        self.settle_until = None      # a reset lands over a few polls
        self.shop_until = None
        self.last_result = None
        self.wrong_mode = None

    # --- input -------------------------------------------------------------
    def feed(self, snap):
        if snap.mode not in rules.GAME_MODES:
            if self.prev:
                self.game_over()
            self.wrong_mode = snap.mode
            return
        self.wrong_mode = None
        prev, self.prev = self.prev, snap
        if prev is None:
            if snap.level == 1 and snap.cs == 0 and self._whole(snap.gold):
                self._start(snap)
                if snap.t < rules.PASSIVE_START:
                    self.rep.anchor = self.rep.old_anchor = 0.0
                else:                 # the clock kept running through a reset
                    self.rep.old_anchor = snap.t - rules.PASSIVE_START
            return
        if self.settle_until is not None:
            if 0 <= snap.t < self.settle_until:
                if snap.t < prev.t - 1 and self.rep:
                    self._start(snap, at_zero=True)
                return
            self.settle_until = None
        kind = self._reset_kind(prev, snap)
        if kind == "sure":
            self._finish(prev, complete=False)
            self._start(snap, at_zero=snap.t < prev.t - 1)
            self.settle_until = snap.t + 1.5
            return
        if kind == "maybe" and self.rep and not self.rep.done:
            # Could also be an undo in the shop. The first passive gold settles it.
            self.rep.anchor = snap.t
            return
        self._advance(prev, snap)

    def game_over(self):
        if self.prev:
            self._finish(self.prev, complete=False)
        self.prev = self.rep = None
        self.passive_started = False
        self.settle_until = self.shop_until = None

    # --- resets --------------------------------------------------------------
    @staticmethod
    def _whole(gold):
        return abs(gold - round(gold)) < 0.005

    def _reset_kind(self, a, b):
        if b.t < a.t - 1 or b.level < a.level or b.points < a.points or b.cs < a.cs:
            return "sure"
        bare = all(i in rules.TRINKETS for i in b.items)
        back = abs(b.gold - rules.START_GOLD) < 0.005 and abs(a.gold - b.gold) > 0.005
        if back and bare and b.level == 1 and b.points == 0:
            return "sure" if self.passive_started else "maybe"
        return None

    def _start(self, snap, at_zero=False):
        self.rep = Rep(snap, self.include_six_wave)
        if at_zero:
            self.rep.anchor = self.rep.old_anchor = 0.0
        self.passive_started = False
        self.shop_until = None

    # --- one poll of play -----------------------------------------------------
    def _advance(self, prev, snap):
        rep = self.rep
        dt = snap.t - prev.t
        if rep is None:
            return
        if not rep.done:
            rep.samples.append(astuple(snap))
        shopped = self._shopped(prev.items, snap.items)
        if shopped:
            self.shop_until = snap.t + 1.0
            rep.kills = [k for k in rep.kills if rep.anchor + k[0] < snap.t - 1.0] if not rep.done else rep.kills
        shopping = self.shop_until is not None and snap.t < self.shop_until

        delta = snap.gold - prev.gold
        if delta > 0.005:
            self._gold(rep, prev, snap, delta, dt, shopping)
        if rep.done:
            return

        clock = snap.t - rep.anchor
        gate = snap.t - rep.old_anchor
        rep.points = max(rep.points, snap.points)
        if gate >= FIRST_KILL_CLOCK and snap.points and snap.hp > 0 and prev.hp > 0 \
                and snap.resource_type in MANA_TYPES and snap.resource_max >= prev.resource_max - 0.5 \
                and prev.resource - snap.resource >= MIN_CAST_COST:
            rep.casts += 1
        if snap.level - prev.level > 1:
            rep.notes.add("Levels were added with the Practice Tool")
        if rep.low_rate and rep.full_price_at is None \
                and snap.level >= dict(rules.LANE_PENALTIES)[rep.low_rate]:
            rep.full_price_at = clock
        if snap.level >= 2 and rep.two_at is None:
            rep.two_at = clock
        if snap.level >= 6 and rep.six_at is None:
            rep.six_at = clock
        if snap.cs > prev.cs and rep.cs_base_ok and rep.counting and snap.cs % 10 == 0:
            rep.checks.append((len(rep.kills), snap.cs))
        self._end_if_over(rep, snap, clock)

    @staticmethod
    def _shopped(before, after):
        a, b = Counter(before), Counter(after)
        gone, new = a - b, b - a
        if new and any(i not in rules.TRINKETS and i not in rules.CONSUMABLES for i in new):
            return True
        return any(i not in rules.CONSUMABLES for i in gone)

    def _gold(self, rep, prev, snap, delta, dt, shopping):
        gate = snap.t - rep.old_anchor
        paying = dt if self.passive_started else min(dt, snap.t - rep.anchor - rules.PASSIVE_START)
        expected = max(0.0, paying) / rules.PASSIVE_INTERVAL
        fighting = gate >= FIRST_KILL_CLOCK and not rep.done and not shopping \
            and snap.takedowns == prev.takedowns
        left = rep.left(gate) if fighting else (0, 0, [])
        bonus = 1 if rules.CULL in prev.items else 0
        most = int(max(0.0, dt) / rules.PASSIVE_INTERVAL) + 3
        penalty_over = rep.low_rate and snap.level >= dict(rules.LANE_PENALTIES)[rep.low_rate]
        usual = 1.0 if penalty_over else rep.low_rate or (1.0 if rep.kills else None)
        found = explain(delta, expected, left, bonus, most, prev.level, snap.level, usual)
        if found is None:
            if not rep.done and not shopping:
                rep.other_gold += delta
                if delta >= 5000:
                    rep.notes.add("Gold was added with the Practice Tool")
            return
        kills, ticks, _ = found
        # One tick beside a kill could be a misread price, so it can't set the clock.
        if kills and ticks == 1 and not self.passive_started:
            ticks = 0
        if ticks and not self.passive_started:
            self.passive_started = True
            true_anchor = snap.t - rules.PASSIVE_START - (ticks - 1) * rules.PASSIVE_INTERVAL
            if abs(true_anchor - rep.anchor) > 2 and not rep.other_gold:
                shift = rep.anchor - true_anchor
                rep.kills = [(k[0] + shift,) + k[1:] for k in rep.kills]
                rep.anchor = true_anchor
                rep.two_at = rep.two_at and rep.two_at + shift
            rep.old_anchor = rep.anchor
        clock = snap.t - rep.anchor
        # Once the next wave reaches lane, kills no longer belong to this rep. That
        # matters when lost XP pushes level 6 past the last wave being counted.
        if clock > rules.spawn_time(rep.last_wave + 1) + rep.travel() - 1:
            rep.counting = rep.counting and not kills
            return
        for kind, paid, full in kills:
            rep.kills.append((clock, kind, paid, full))
            if paid < full:
                rep.low_rate = rep.low_rate or round(paid / full, 2)

    # --- finishing --------------------------------------------------------------
    def _end_if_over(self, rep, snap, clock):
        full = sum(sum(rules.wave_counts(w).values()) for w in range(1, rep.last_wave + 1))
        limit = HARD_STOP + (60 if rep.low_rate == 0.67 else 0)    # support XP is cut until level 5
        over = clock >= limit or (rep.include_six_wave and len(rep.kills) == full)
        if rep.six_at is not None:
            over = over or not rep.include_six_wave or clock >= min(
                rep.six_at + FINISH_AFTER_SIX, rules.spawn_time(rep.last_wave + 1) + rep.travel() + 6)
        if over:
            self._finish(snap, complete=True)

    def _finish(self, snap, complete):
        rep = self.rep
        if rep is None or rep.done:
            return
        rep.done = True
        clock = snap.t - rep.anchor
        if not complete and clock < rules.spawn_time(3):
            return                    # reset before the drill got going
        if complete and rep.six_at is not None and rep.six_at < rules.spawn_time(rep.last_wave):
            rep.notes.add("Level 6 came too early for a solo lane")
        if snap.champion in rules.GOLD_CHAMPIONS:
            rep.notes.add(f"{snap.champion} earns extra gold, so counts may be off")
        if rep.low_rate:
            ends = dict(rules.LANE_PENALTIES)[rep.low_rate]
            rep.notes.add(f"Minions paid {round(100 - 100 * rep.low_rate)}% less until level {ends}, "
                          "League's penalty for farming outside your assigned role's lane")
        for rune, name in rules.GOLD_RUNES.items():
            if rune in snap.runes:
                rep.notes.add(f"{name} adds gold, so counts may be off")
        if any(i in rules.SUPPORT_ITEMS for i in snap.items):
            rep.notes.add("Support items change minion gold, so counts may be off")
        # One spell can carry the count a little past a ten, which is not an error.
        gaps = [ours - theirs for ours, theirs in rep.checks]
        drift = max((g if g < 0 else max(0, g - 3) for g in gaps), key=abs, default=0)
        if abs(drift) > 1:
            rep.notes.add(f"Count differs from League's own by up to {abs(drift)}")
        style, sure, why = rep.style()
        self.last_result = {
            "started_at": rep.started_at, "champion": rep.champion, "complete": complete,
            "clock": round(clock, 1), "six_at": rep.six_at and round(rep.six_at, 1),
            "include_six_wave": rep.include_six_wave,
            "style": style, "style_sure": sure, "style_why": why, "casts": rep.casts,
            "totals": rep.totals(clock, final=complete),
            "waves": rep.waves(clock, final=complete),
            "low_rate": rep.low_rate, "checks": len(rep.checks), "drift": drift, "other_gold": round(rep.other_gold, 1),
            "notes": sorted(rep.notes), "patch": rules.PATCH,
        }
        self.on_rep(self.last_result, rep.samples)

    # --- output for the dashboard --------------------------------------------------
    def state(self):
        if self.wrong_mode:
            return {"phase": "wrong_mode", "mode": self.wrong_mode}
        if self.prev is None:
            return {"phase": "no_game"}
        if self.rep is None:
            return {"phase": "need_reset", "champion": self.prev.champion}
        if self.rep.done:
            return {"phase": "done", "champion": self.prev.champion, "result": self.last_result}
        rep, snap = self.rep, self.prev
        clock = snap.t - rep.anchor
        style, sure, why = rep.style()
        upcoming = [w for w in range(1, rep.last_wave + 1) if rules.spawn_time(w) > clock]
        nxt = upcoming[0] if upcoming else None
        return {
            "phase": "running", "champion": rep.champion, "clock": clock, "level": snap.level,
            "style": style, "style_sure": sure, "style_why": why,
            "totals": rep.totals(clock), "waves": rep.waves(clock),
            "lane": rep.positions(clock),
            "next_wave": nxt and {"wave": nxt, "in": rules.spawn_time(nxt) - clock,
                                  "cannon": rules.is_cannon_wave(nxt)},
        }
