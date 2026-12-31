# How Wave Nine works

For anyone changing the code. To install and use the app, see the [README](../README.md).

- [The short version](#the-short-version)
- [Counting last hits from gold](#counting-last-hits-from-gold)
- [Following the game](#following-the-game)
- [Finding misses](#finding-misses)
- [Reading the XP bar](#reading-the-xp-bar)
- [Autos or abilities](#autos-or-abilities)
- [Saved data](#saved-data)
- [After a patch](#after-a-patch)
- [Commands and tests](#commands-and-tests)

## The short version

Five times a second, the app reads League's Live Client Data API at `https://127.0.0.1:2999/liveclientdata/allgamedata` and turns the reply into a `Snapshot`. The `Tracker` compares each snapshot with the one before it. The dashboard is one page that polls a small local web server.

It's plain Python with no packages, plus one Swift file for the Mac screen reader.

| File | What it does |
|---|---|
| `wavenine/__main__.py` | Commands, and the loop that ties everything together |
| `wavenine/live.py` | Reads League's local API |
| `wavenine/tracker.py` | Starts, follows and ends reps: resets, waves, lanes, totals |
| `wavenine/gold.py` | Turns a change in gold into minions |
| `wavenine/xp.py` | Compares XP with last hits to find misses |
| `wavenine/xpbar.py` | Finds the XP arc in a picture and measures it |
| `wavenine/xpreader.py` | Builds and runs the screen reader |
| `wavenine/mac/xpgrab.swift` | Captures the strip of the League window with your portrait |
| `wavenine/rules.py` | Every gold, XP and timing value |
| `wavenine/store.py` | Saved reps, logs and settings |
| `wavenine/server.py`, `web/index.html`, `web/minions.js` | The dashboard, and the minion drawings it shares with the overlay |
| `wavenine/overlay.py`, `mac/waveoverlay.swift`, `web/overlay.html` | The in-game overlay: its settings, its window and what it draws |
| `wavenine/mactool.py` | Compiles the Swift helpers |
| `wavenine/phone.py`, `qr.py` | The phone view and the code you scan |
| `wavenine/art.py` | Your own minion pictures |
| `wavenine/demo.py` | The pretend game behind `--demo` and most tests |

## Counting last hits from gold

The API rounds `creepScore` down to a multiple of 10 ([a known issue](https://github.com/RiotGames/developer-relations/issues/416)), so it can't say which minion you just hit. `currentGold` is exact:

| Source | Gold |
|---|---|
| Melee | 20 |
| Caster | 14 |
| Cannon | 50, plus 1 for every 90 seconds: 50, 51 and 52 in waves 3, 6 and 9 |
| Passive income | 1.02 every half second, from 1:05 |

`gold.explain` tries every mix of minions that could be alive and picks the one that fits best. The decimals settle close calls: a cannon is 50.00, while a melee, two casters and two ticks of passive gold are 50.04.

**Off-role prices.** Since patch 26.1, minions pay 75% of their gold and XP until level 3 if you farm outside your assigned role's lane. For supports it's 67% until level 5. Nothing in the API says this is happening, so the decoder tries the reduced prices too and remembers which one it saw.

**Shopping.** If your items change, other than using a consumable, last hits from the past second are dropped and the next second is ignored. That stops a sale or an undo from looking like a minion.

**Self-check.** Each time League's own CS passes a ten, it's compared with the count. If they disagree, the rep gets a note.

## Following the game

**Resets.** The API's `gameTime` can keep running after Reset Game, and nothing announces the reset. So the tracker watches for things that only go backward on a reset: the clock, your level, skill points or CS. Gold returning to exactly 500 with no items at level 1 also counts.

Before 1:05, that last one could be a shop undo. The first tick of passive gold always comes at 1:05, so it's used to correct the clock either way.

**Waves.** One spawns every 30 seconds from 0:30, with a cannon every third wave.

| | From spawn to the middle |
|---|---|
| Mid | 22s, measured |
| Side, wave 1 | 31s |
| Side, wave 2 on | 26s, plus 0.3s each wave, because their speed boost shrinks |

Reaching level 2 marks the first deaths in wave 2, which shows the lane and corrects these by up to 2 seconds.

**Why wave 9.** Waves 1 to 8 give 2,382 XP and level 6 needs 2,400.

**When a rep ends.** Whichever comes first: every minion is caught, 28 seconds after level 6, or shortly after wave 10 reaches the lane once you're level 6. If you never get there, it ends at 5:45, or 6:45 with the support penalty. Kills after wave 10 arrives aren't counted.

## Finding misses

The API doesn't report minion deaths, so there are two methods.

**By timing.** Once a wave has been in lane for 25 seconds (melee), 28 (cannon) or 30 (casters), whatever you haven't caught is "probably missed". Melee are also marked 4 seconds after your second caster from that wave, since they fall first. Five seconds after the next wave arrives, it's final.

**From XP.** `xp.XpLedger` adds up the XP your last hits explain and compares it with the bar. When there's extra for half a second, it looks for the fewest minions that match:

| | XP |
|---|---|
| Melee | 62 |
| Caster | 31 |
| Cannon | 75 |

- The half second is there because gold can show up to 0.2s before its XP.
- After each match, small reading errors are absorbed so they don't pile up.
- XP that fits nothing for 3 seconds came from something else. It's ignored, and if that keeps happening, the rep goes back to timing.
- After 4 seconds without seeing the bar, it starts fresh. Whatever died unseen is left to timing.

A last hit or miss is given to the newest wave in lane that still has that type left. When two waves overlap, that's a guess.

## Reading the XP bar

`xpgrab.swift` uses ScreenCaptureKit to capture only the League game window, and only a strip at the bottom around the portrait. It writes raw frames to standard output, ten a second. Every 2 seconds it checks where the window is, and starts over if it moved, resized or changed display. Retina screens are captured at up to about 1,600 pixels of window height, which is more than enough. It's compiled on first use into `~/.wavenine/bin`, and again whenever its source changes.

`xpbar.py` then:

1. **Finds the arc.** It tries HUD sizes from 45% to 135%, looking for a dark or purple track between two gold rings, then fits circles to the track's edges. The HUD is always centered on the bottom of the game picture, so the shape of the screen doesn't matter. If a 16:9 game has black bars on a taller laptop screen, it measures from the top of the bar. It searches again whenever the window or display changes.
2. **Measures the fill** along the track, from the level badge upward. The first 6% or so is hidden behind the badge and reads as "too low to see".
3. **Converts it to XP** with `CURVE`. The arc doesn't fill evenly, so the curve was measured from 12 minion deaths with known XP in a real game, plus one screenshot.

Logs store the raw reading from step 2. If you improve `CURVE`, `recount` applies it to old reps.

A caster moves the arc by about 11% at level 1 and under 5% at level 5, so the later levels leave the least room for error.

## Autos or abilities

| What happened | Style | Certainty |
|---|---|---|
| No skill points spent | Autos | Certain |
| Mana or energy dropped by 8 or more | Abilities | Certain |
| Points spent, but mana or energy never dropped | Autos | Likely |
| Points spent on a champion without either | Abilities | A guess, marked in the table |

A style you set by hand is never overwritten.

## The overlay

`waveoverlay.swift` opens a borderless, see-through window above other windows, and shows `/overlay` from the dashboard's server in it. It ignores the mouse and never takes focus. Nothing is added to the game.

- Four times a second it asks macOS for the League window's position, which needs no permission. It moves with the window and scales with its height.
- A full-screen game climbs above other windows when you click into it, so the overlay sits one level higher than the game and checks that it's really in front. `tests/mac/fakegame.swift` stands in for League to test this.
- It hides when League isn't on screen, or when another app covers that part of the game.
- The page draws nothing unless a Practice Tool rep is running, waiting to start or just saved.
- It isn't in the XP reader's picture, because that captures only League's own window.
- It closes when Wave Nine does.

## The phone view

Off by default. Turning it on starts a second server on the dashboard's port plus 10 (5200), so the full dashboard never leaves `127.0.0.1`.

- The link holds a random 72-bit key. Opening it sets a cookie, and every other request needs that cookie.
- Requests that change anything are refused, and so are devices with a public address.
- The key is saved, so a phone stays linked between sessions. Turning the view off deletes it.
- It's plain HTTP, so someone already on the same network could read the traffic.

## Saved data

Everything is in `~/.wavenine`:

| | |
|---|---|
| `reps.db` | Reps and settings, in SQLite. Each rep's details are JSON in the `data` column. |
| `logs/rep-N.jsonl.gz` | Every snapshot from a rep, for the last 60 |
| `art/` | Your minion pictures |
| `bin/` | The compiled screen reader |
| `xp-status.log` | Which window and display the reader found, and when it gained or lost sight of the bar |
| `xp-view.png` | What it saw the last time it couldn't find the bar, or in `xptest` |
| `xp-build.log`, `overlay-build.log` | Compiler messages |
| `overlay-status.log` | Where the overlay showed, and when it hid |

Each log line is a `Snapshot` as a list, in the order of the fields in `tracker.py`. New fields go at the end with a default, so old logs still load.

## After a patch

1. Check minion gold, XP, spawn times and the off-role penalties on the [wiki](https://wiki.leagueoflegends.com/en-us/Minion).
2. Change `rules.py`, including `PATCH`.
3. Play a rep and compare it with the in-game CS. If gold can't be explained, `other_gold` in the `replay` output is above 0.
4. If the HUD changed, run `xptest` and check `xp-view.png` against the measurements at the top of `xpbar.py`.

## Commands and tests

| Command | What it does |
|---|---|
| `python3 -m wavenine` | Run the app |
| `python3 -m wavenine --demo` | Run with a pretend game |
| `python3 -m wavenine --port 5191` | Use another port |
| `python3 -m wavenine --no-browser` | Don't open the dashboard |
| `python3 -m wavenine recount` | Recount saved reps from their logs |
| `python3 -m wavenine replay LOG` | Print the full result for one log |
| `python3 -m wavenine xptest` | Check the XP reader during a game |
| `python3 -m unittest discover tests` | Run the tests, about a minute |

The tests play hundreds of simulated games: both styles, both lanes, reduced prices, resets, lag spikes and shop undos. They also include gold changes and XP readings from real games. The Swift files can only be tested on a Mac.
