"""python3 -m unittest discover tests"""
import dataclasses
import unittest

from wavenine.demo import FakeGame
from wavenine.gold import decode, explain
from wavenine.tracker import Tracker
from wavenine.xp import XpLedger


def run(*games, tracker=None, **kw):
    out = []
    tracker = tracker or Tracker(lambda r, s: out.append(r), **kw)
    for snaps in games:
        for s in snaps:
            tracker.feed(s)
    return out, tracker


class Counting(unittest.TestCase):
    def check(self, game, result):
        got, gold = game.truth()
        self.assertEqual(result["totals"]["got"], got)
        self.assertEqual(result["totals"]["gold"], gold)
        self.assertEqual(result["totals"]["cs"] + sum(result["totals"]["missed"].values()), 57)
        if game.rate == 1:
            self.assertEqual(result["totals"]["gold"] + result["totals"]["gold_missed"], 1071)
        self.assertLessEqual(abs(result["drift"]), 1)

    def test_many_games(self):
        for seed in range(150):
            for style in ("autos", "abilities"):
                g = FakeGame(seed=seed, skill=0.4 + seed % 6 / 10, style=style, lane=("mid", "side")[seed % 2],
                             early=seed % 5 / 2 - 1)
                out, _ = run(g.play(end=345.5))
                with self.subTest(seed=seed, style=style):
                    self.assertEqual(len(out), 1)
                    self.assertEqual(out[0]["style"], style)
                    self.check(g, out[0])

    def test_lane_penalty(self):
        for rate in (0.75, 0.67):
            for seed in range(80):
                for style in ("autos", "abilities"):
                    g = FakeGame(seed=seed, skill=0.4 + seed % 6 / 10, style=style, rate=rate, lane=("mid", "side")[seed % 2])
                    out, _ = run(g.play(end=410))
                    with self.subTest(seed=seed, style=style, rate=rate):
                        self.check(g, out[0])
                        self.assertEqual(out[0]["low_rate"], rate)

    def test_prices_from_a_real_rep(self):
        """Gold changes seen in a real Practice Tool game, farming off-role until level 3."""
        def read(delta, ticks, before, after, cannons=()):
            kills, _, _ = explain(delta, ticks, (6, 6, list(cannons)), 0, 3, before, after, 0.75)
            return [k[0] for k in kills]
        self.assertEqual(read(15.0, 0, 1, 1), ["melee"])
        self.assertEqual(read(16.02, 0.4, 2, 2), ["melee"])
        self.assertEqual(read(10.5, 0.4, 1, 1), ["caster"])
        self.assertEqual(read(11.52, 0.4, 1, 1), ["caster"])
        self.assertEqual(read(38.52, 0.4, 2, 2, [50]), ["cannon"])
        self.assertEqual(read(15.02, 0.4, 2, 3), ["caster"])
        self.assertEqual(read(14.0, 0.4, 3, 3), ["caster"])

    def test_slow_polling(self):
        for seed in range(40):
            g = FakeGame(seed=seed, skill=0.9)
            out, _ = run(g.play(step=1.0))
            self.check(g, out[0])

    def test_lag_spike_when_passive_gold_starts(self):
        for seed in range(20):
            for gap in (3, 6, 12):
                a, b = FakeGame(seed=1), FakeGame(seed=seed, api_start=200.0)
                late = [s for s in b.play() if not 264 < s.t < 264 + gap]
                out, _ = run(a.play(end=200), late)
                with self.subTest(seed=seed, gap=gap):
                    self.check(b, out[1])
                    self.assertLess(abs(out[1]["six_at"] - 298), 7)

    def test_cannon_and_three_minions_differ(self):
        self.assertEqual(decode(50.0, 0.4, 9, 9, [50])[:3], (0, 0, [50]))
        self.assertEqual(decode(50.04, 1.6, 9, 9, [50])[:3], (1, 2, []))

    def test_stop_at_six(self):
        g = FakeGame(seed=3, skill=1.0)
        out, _ = run(g.play(), include_six_wave=False)
        self.assertEqual((out[0]["totals"]["cs"], out[0]["totals"]["of"]), (50, 50))


class XpMisses(unittest.TestCase):
    def test_every_miss_is_found_quickly(self):
        for rate in (1.0, 0.75, 0.67):
            for seed in range(24):
                g = FakeGame(seed=seed, skill=0.5 + seed % 5 / 10, style=("autos", "abilities")[seed % 2],
                             lane=("mid", "side")[seed // 2 % 2], rate=rate, see_xp=True)
                out, waits, seen = [], [], 0
                real = sorted(d[0] for d in g.answer if not d[3])
                tracker = Tracker(lambda r, s: out.append(r))
                for s in g.play(end=410):
                    tracker.feed(s)
                    if tracker.rep and not tracker.rep.done:
                        rep = tracker.rep
                        for at, _ in tracker.rep.misses[seen:len(real)]:
                            waits.append(at - real[seen])
                            seen += 1
                with self.subTest(rate=rate, seed=seed):
                    self.assertEqual(out[0]["totals"]["got"], g.truth()[0])
                    self.assertGreaterEqual(seen, len(real) - 1)
                    self.assertLessEqual(len(rep.misses), len(real) + 2)
                    if waits:
                        self.assertLess(sorted(waits)[len(waits) // 2], 2.5)

    def test_falls_back_to_timing_when_the_bar_disappears(self):
        g = FakeGame(seed=2, skill=0, see_xp=True)
        tracker = Tracker()
        for s in g.play(end=115):
            tracker.feed(dataclasses.replace(s, xp=None) if s.t > 75 else s)
        self.assertFalse(tracker.state()["by_xp"])
        self.assertEqual(sum(tracker.state()["totals"]["missed"].values()), 12)

    def test_a_real_rep(self):
        """Arc readings and last hits from a real Practice Tool game, minions hit and missed."""
        moments = [(60.6, .2465, "melee"), (62.2, .425, None), (64.0, .5941, "melee"), (72.8, .6941, "caster"),
                   (76.8, .8243, "caster"), (77.9, 1.0, None), (85.0, .1871, "melee"), (90.3, .3313, "melee"),
                   (91.7, .4561, None), (96.8, .5188, None), (100.1, .5843, None), (101.7, .6502, None)]
        ledger, found, clock, reading, level = XpLedger(), [], 40.0, -1.0, 1
        while clock < 105:
            changed = False
            if moments and clock >= moments[0][0]:
                _, now, hit = moments.pop(0)
                changed, level = now < reading, level + (now < reading)
                reading = now
                if hit:
                    ledger.add_kill(hit, 1.0)
            kinds, _ = ledger.feed(clock, level, changed, reading, {"melee": 6, "caster": 6, "cannon": 0}, [1.0])
            found += [(k, clock) for k in kinds]
            clock += 0.2
        self.assertEqual([k for k, _ in found], ["melee", "caster", "melee", "caster", "caster", "caster"])
        for (_, at), died in zip(found, (62.2, 77.9, 91.7, 96.8, 100.1, 101.7)):
            self.assertLess(at - died, 1.2)

    def test_a_blind_spell_adds_no_misses(self):
        g = FakeGame(seed=2, skill=0, see_xp=True)
        tracker = Tracker()
        for s in g.play(end=170):
            tracker.feed(dataclasses.replace(s, xp=None) if 100 < s.t < 150 else s)
        during = [m for m in tracker.rep.misses if 100 < m[0] < 152]
        self.assertEqual(during, [])
        self.assertTrue(tracker.rep.misses[-1][0] > 152)

    def test_xp_from_elsewhere_is_not_a_miss(self):
        self.assertIsNone(XpLedger.explain(200, {"melee": 2, "caster": 0, "cannon": 0}, [1.0]))


class Resets(unittest.TestCase):
    def test_reset_midway_with_and_without_clock_rewind(self):
        for api in (0.0, 200.0):
            a, b = FakeGame(seed=1), FakeGame(seed=2, api_start=api, style="abilities")
            out, _ = run(a.play(end=200), b.play())
            self.assertEqual([r["complete"] for r in out], [False, True])
            Counting.check(self, b, out[1])

    def test_reset_after_finishing(self):
        a, b = FakeGame(seed=1), FakeGame(seed=2, api_start=360.0)
        out, _ = run(a.play(end=360), b.play())
        self.assertEqual([r["complete"] for r in out], [True, True])
        Counting.check(self, b, out[1])

    def test_early_resets(self):
        # before buying (invisible), after buying, and just after passive gold starts
        for cut in (5, 20, 40, 70):
            a, b = FakeGame(seed=1), FakeGame(seed=2, api_start=float(cut))
            out, _ = run(a.play(end=cut), b.play())
            with self.subTest(cut=cut):
                self.assertEqual(len(out), 1)
                Counting.check(self, b, out[0])
                self.assertLess(abs(out[0]["six_at"] - 298), 7)

    def test_app_opened_midgame_waits_for_reset(self):
        a, b = FakeGame(seed=1), FakeGame(seed=2, api_start=220.0)
        out, t = run(a.play(start=100, end=220))
        self.assertEqual(t.state()["phase"], "need_reset")
        for s in b.play():
            t.feed(s)
        self.assertEqual(t.last_result["totals"]["got"], b.truth()[0])

    def test_undo_in_shop_is_harmless(self):
        g = FakeGame(seed=4)
        def play():
            for s in g.play():
                if 15 < s.t < 20:
                    s = dataclasses.replace(s, gold=500.0, items=(3340,))
                yield s
        out, _ = run(play())
        Counting.check(self, g, out[0])


class Lane(unittest.TestCase):
    def test_wave_positions(self):
        tracker = Tracker()
        seen = {}
        for s in FakeGame(seed=1).play(end=175):
            tracker.feed(s)
            seen[round(s.t)] = tracker.state()["lane"]
        self.assertEqual(seen[20], {"spawned": None, "name": "mid", "middle": None, "walking": []})
        self.assertEqual((seen[40]["spawned"], seen[40]["middle"]), (1, None))
        self.assertEqual((seen[62]["spawned"], seen[62]["middle"]), (2, 1))
        self.assertEqual([w["wave"] for w in seen[130]["walking"]], [4])
        self.assertEqual((seen[130]["spawned"], seen[130]["middle"]), (4, 3))
        self.assertTrue(all(0 <= w["progress"] < 1 for p in seen.values() for w in p["walking"]))


    def test_gold_missed_by_type(self):
        for rate, first in ((1.0, {"melee": 60, "caster": 42, "cannon": 0}),
                            (0.75, {"melee": 45, "caster": 31.5, "cannon": 0})):
            g = FakeGame(seed=1, skill=1, rate=rate)
            g.deaths = [d if d[0] > 82 else d[:3] + (False,) for d in g.deaths]      # miss all of wave 1
            out, _ = run(g.play(end=410))
            self.assertEqual(out[0]["waves"][0]["gold_missed"], first)
            self.assertEqual(out[0]["totals"]["gold_missed_by"], first)
            self.assertEqual(out[0]["totals"]["gold_missed"], sum(first.values()))

    def test_lane_is_detected(self):
        for lane in ("mid", "side"):
            for rate in (1.0, 0.75):
                for seed in range(20):
                    guess = "side" if lane == "mid" else "mid"
                    out, _ = run(FakeGame(seed=seed, lane=lane, rate=rate, skill=0.7).play(end=410), lane_guess=guess)
                    with self.subTest(lane=lane, rate=rate, seed=seed):
                        self.assertEqual(out[0]["lane"], lane)

    def test_misses_show_before_the_next_wave_arrives(self):
        tracker = Tracker()
        for s in FakeGame(seed=1, skill=0).play(end=83):
            tracker.feed(s)
            if s.t < 76:
                self.assertEqual(sum(tracker.state()["totals"]["missed"].values()), 0)
        self.assertEqual(sum(tracker.state()["totals"]["missed"].values()), 6)


class Styles(unittest.TestCase):
    def style(self, **kw):
        out, _ = run(FakeGame(seed=5, **kw).play())
        return out[0]["style"], out[0]["style_sure"]

    def test_styles(self):
        self.assertEqual(self.style(style="autos"), ("autos", "certain"))
        self.assertEqual(self.style(style="abilities"), ("abilities", "certain"))
        self.assertEqual(self.style(style="autos", spend_points=True), ("autos", "likely"))
        self.assertEqual(self.style(style="autos", spend_points=True, resource="NONE"), ("abilities", "guess"))


class Odd(unittest.TestCase):
    def test_other_modes_are_ignored(self):
        snaps = [dataclasses.replace(s, mode="CLASSIC") for s in FakeGame().play()]
        out, t = run(snaps)
        self.assertEqual((out, t.state()["phase"]), ([], "wrong_mode"))

    def test_potion_does_not_cancel_a_kill(self):
        g = FakeGame(seed=6)
        first = next(d[0] for d in g.deaths if d[3])
        snaps = [dataclasses.replace(s, items=(1056, 2003, 3340)) if s.t > first + 0.3 else s for s in g.play()]
        out, _ = run(snaps)
        Counting.check(self, g, out[0])

    def test_recall_and_buy(self):
        g = FakeGame(seed=7)
        snaps = [dataclasses.replace(s, gold=s.gold - 350, items=(1001,) + s.items) if s.t > 220.5 else s
                 for s in g.play()]
        out, _ = run(snaps)
        self.assertGreaterEqual(out[0]["totals"]["cs"], sum(g.truth()[0].values()) - 1)

    def test_added_gold_is_noted(self):
        g = FakeGame(seed=8)
        snaps = [dataclasses.replace(s, gold=s.gold + 10000) if s.t > 100 else s for s in g.play()]
        out, _ = run(snaps)
        self.assertIn("Gold was added with the Practice Tool", out[0]["notes"])


if __name__ == "__main__":
    unittest.main()
