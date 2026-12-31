# Wave Nine

A last-hitting trainer for League of Legends' Practice Tool. It runs beside the game, follows your drill to level 6, and shows which minions you missed and what they cost you.

It's named for the wave that matters: in a solo lane, the first minion of wave 9 is what levels you to 6.

![The live dashboard: nine waves, with missed minions struck out and the gold each one cost](docs/dashboard.png)

- **Every minion by type:** melee, caster and cannon, caught or missed, wave by wave.
- **Gold earned and gold missed,** live and for the whole rep.
- **Hands-free:** reps start, save and restart by themselves, even when you press Reset Game.
- **Autos or abilities:** it works out which way you're drilling and tracks the two separately.
- **Progress over time:** every finished rep goes on a chart.

The pictures here are from demo mode, with made-up data.

## Install

You need Python 3.9 or newer, on the same computer as League. There are no other packages to install.

1. Check your Python version: `python3 --version` on Mac, `py --version` on Windows. If it's missing or too old, get it from [python.org](https://www.python.org/downloads/).
2. Get the code:

   ```
   git clone https://github.com/brendanwilliam/wave-nine.git
   cd wave-nine
   ```

   Without git, choose **Code**, then **Download ZIP** on the GitHub page, and unzip it.
3. Start it from that folder:

   | | Command | Or double-click |
   |---|---|---|
   | Mac | `python3 -m wavenine` | `start.command` |
   | Windows | `py -m wavenine` | `start.bat` |

The dashboard opens at http://127.0.0.1:5190. Press Ctrl+C in the terminal to stop. If macOS blocks `start.command`, use the terminal command instead.

To look around without League, add `--demo`. It plays a pretend game and doesn't touch your saved reps.

**Update:** run `git pull` in the folder, then start it again.

**Uninstall:** delete the folder. Delete `~/.wavenine` too if you don't want your saved reps.

## Run a drill

1. Open the Practice Tool with any champion. The rep starts by itself.
2. For an autos-only rep, don't spend any skill points. For an abilities rep, level and cast as normal.
3. Farm to level 6. The rep saves once wave 9 has had time to die, up to 28 seconds after you hit 6.
4. Press Reset Game to go again.

If you open Wave Nine partway through a game, press Reset Game to start.

A perfect rep is **57 CS and 1,071 gold**. If you choose to end at level 6 instead, only waves 1 to 8 count, and it's 50 CS and 917 gold.

## Read the dashboard

Yellow is what you got, red is what you lost, and white and gray are timing.

- **Top right:** CS and gold so far, out of everything that has died, with what you missed underneath.
- **Each row is a wave.** The one with the white border is in the middle of the lane. Waves on their way show a bar and a countdown.
- **Each minion** is gray until it dies. It lights up if you last hit it, and gets a red strike and its price if you missed it. A dashed outline means *probably* missed; if you catch it after all, it's taken back.
- **Total** adds up each column for the rep.

![The progress chart, with one line for autos-only reps and one for reps with abilities](docs/progress.png)

- **Progress** charts finished reps by CS %, gold missed or cannons, for one champion or all of them.
- **Reps** lists everything saved. You can correct a rep's style, delete it, or download it all as a CSV. Reps you reset early are listed but not charted, and ones reset before 1:30 aren't saved.

### Settings

| Setting | Choices |
|---|---|
| **Lane** | Leave it on "detect it", or pick yours so wave 1 is timed right. Detection waits for your first last hits and level 2. |
| **Spot misses** | "By timing" works everywhere, 25 to 30 seconds after a wave arrives. "From my XP bar" takes about a second, on a Mac. See below. |
| **End the rep** | After wave 9, or the moment you hit level 6. Applies from the next rep. |

**Your own minion pictures:** the app comes with simple icons. To use other art, open "Use your own minion pictures" at the bottom of the dashboard. Pictures stay in `~/.wavenine/art` on your computer. They aren't part of this repo, so its license doesn't cover them.

## Watch on your phone

On a laptop, League covers the dashboard. Your phone can show it instead.

1. In the dashboard, press **Watch on your phone**.
2. With your phone on the same Wi-Fi, scan the code with its camera.

If your computer asks whether Python may accept incoming connections, allow it. Your phone stays linked until you press **Turn off**, which ends the link for good. To stop the phone from going dark mid-rep, raise its auto-lock time.

The phone can only look. Anyone on your Wi-Fi who has the link can see your reps, and the connection isn't encrypted, so use it at home and not on public Wi-Fi.

## Show it over the game (Mac)

Set **Overlay** at the top of the dashboard to "score", or to "score and waves" to add the wave you're on and how far away the next one is. It sits in a corner of the League window, follows it between screens, and lights up red for two seconds when you miss a minion.

- **Use Borderless or Windowed** in League's video settings. The overlay should stay on top of Full Screen too, but that's less certain.
- **It never gets in the way of the mouse.** Clicks go straight through to the game.
- **To try it without a game,** run `python3 -m wavenine --demo` and turn it on. It shows up on your main screen.
- The first time, it takes up to a minute to build, and needs Apple's command line tools.

The overlay is new and hasn't been tried on many Macs yet. It's a separate window that never touches League, and it's blank outside the Practice Tool. Riot doesn't approve or list safe apps, so using any overlay is your call.

## Spot misses from your XP bar (Mac)

A minion that dies near you gives XP, but only a last hit gives gold. So XP without gold is a miss, and the amount says which type. League's API doesn't share XP, so this option reads the purple arc around your portrait.

1. Set **Spot misses** to **from my XP bar**. The first time, it builds a small screen reader, which takes up to a minute and needs Apple's command line tools (`xcode-select --install`).
2. When macOS asks, allow Screen Recording for the app you started Wave Nine from, usually Terminal. Quit that app and start Wave Nine again.
3. Start a game. The dashboard should say "XP bar: reading".

It works on a monitor, a laptop screen or both, at any resolution and HUD size. If you move the game to another display, it finds the bar again within a few seconds.

Keep the League window visible. If the reader loses sight of it, the dashboard says so and goes back to timing until it returns.

- It looks only at the strip of the League window around your portrait, ten times a second. Nothing leaves your computer.
- Minions that die more than 1,500 units away give no XP, so those are still found by timing.
- It assumes you're alone in your lane.

**Is it allowed?** It doesn't read game memory, touch the game or send input. But it isn't Riot's official API, and I found no Riot rule that clearly covers reading your own screen. It's off by default, and using it is your call.

## How sure are the numbers?

Checked against real Practice Tool games on a Mac, on patch 26.24:

| | How well tested |
|---|---|
| Last hits and gold | Five reps, one of them full. Matched League's own CS counter all 8 times they could be compared, which is at every tenth CS. |
| Off-role prices (25% less) | One rep |
| Mid lane wave timing | Measured from a few reps |
| Side lane wave timing | Mostly worked out from published minion speeds. Expect it to be a little off. |
| Misses from the XP bar | One rep, 12 deaths out of 12 correct, at levels 1 and 2. That rep also set the calibration, and levels 3 to 5 are unproven. |
| XP bar on other screens | A 2560x1440 monitor in a real game. Laptop, 4K and 1080p screens only with resized screenshots, which read within about half a point. |
| Support's off-role prices, Cull, Windows | Not tested in a real game |

These can throw a count off:

- **Extra gold** from champions, runes or items, like Draven, Gangplank, Twisted Fate, First Strike and support items. Those reps get a note.
- **Practice Tool cheats** that add gold or levels.
- **Jungle camps and enemy champions** killed during the drill.
- **A new patch** that changes minion gold, XP or timing.

When you miss a minion, its type and gold are counted, but which *wave* it came from is an estimate. So is where each wave is, because League doesn't share minion positions.

## If something's wrong

| Problem | Try this |
|---|---|
| "Start a Practice Tool game" while you're in one | Make sure it's the Practice Tool on the same computer. It doesn't count in other modes. |
| "Port 5190 is busy" | It may already be running. Otherwise add `--port 5191`. |
| The count doesn't match the in-game CS | Finish or reset the rep, then keep its log from `~/.wavenine/logs` and [open an issue](https://github.com/brendanwilliam/wave-nine/issues). |
| The XP bar isn't being read | Run `python3 -m wavenine xptest` during a game. It prints what it reads and saves what it saw to `~/.wavenine/xp-view.png`. `xp-status.log` beside it lists the window and display it found. |
| The overlay doesn't show | Look for a message under the clock on the dashboard, and switch League to Borderless. `~/.wavenine/overlay-status.log` says which window it found. |
| Your phone can't open the link | Check that both are on the same Wi-Fi, not a guest network, and that a VPN isn't on. On a Mac, look for Python under System Settings, Network, Firewall. |
| Old reps look wrong after an update | Run `python3 -m wavenine recount`. It recounts every rep that still has a log. |

## Privacy

Everything stays on your computer, in `~/.wavenine`. The dashboard can only be opened from the same computer, unless you turn on the phone view, which shares a view-only copy over your own Wi-Fi. Wave Nine reads League's own local page and, only if you turn it on, your XP bar. It doesn't read game memory, watch your keyboard or send input.

## For developers

[How it works](docs/how-it-works.md) covers the counting, the XP reader, the saved data, and what to change after a patch.

If you plan to share a version with other players, Riot asks you to [register it](https://developer.riotgames.com/docs/lol) first.

## License

MIT. See [LICENSE](LICENSE). Minion and XP values come from the [League of Legends Wiki](https://wiki.leagueoflegends.com/en-us/Minion).

Wave Nine isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
