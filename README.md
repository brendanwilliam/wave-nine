# Wave Nine

Tracks your last hitting to level 6 in League's Practice Tool. In a solo lane, the first minion of wave 9 is what levels you to 6.

![The Wave Nine dashboard in demo mode, with made-up data](docs/dashboard.png)

Status: checked against simulated games and three real partial Practice Tool reps. Compare your first few reps with the in-game CS.

## Install

You need Python 3.9 or newer, on the same computer as League. There are no other packages to install.

1. Check your Python version: `python3 --version` on Mac, `py --version` on Windows. If it's missing or older than 3.9, get it from https://www.python.org/downloads/.
2. Get the code:

   ```
   git clone https://github.com/brendanwilliam/wave-nine.git
   cd wave-nine
   ```

   Without git, choose Code, then Download ZIP on the GitHub page, and unzip it.
3. Start it from that folder:

   | | Command | Or double-click |
   |---|---|---|
   | Mac | `python3 -m wavenine` | `start.command` |
   | Windows | `py -m wavenine` | `start.bat` |

The dashboard opens at http://127.0.0.1:5190. Press Ctrl+C in the terminal to stop.

If macOS blocks `start.command`, use the terminal command instead.

| Option | What it does |
|---|---|
| `--demo` | Plays a pretend game, so you can look around without League |
| `--port 5191` | Uses another port if 5190 is busy |
| `--no-browser` | Doesn't open the dashboard for you |

To update, run `git pull`. To uninstall, delete the folder, and delete `~/.wavenine` too if you don't want your saved reps.

## Run a drill

1. Open the Practice Tool. The rep starts by itself.
2. For an autos-only rep, don't spend any skill points. For an abilities rep, level and cast as normal.
3. The rep saves about 28 seconds after you reach level 6, so wave 9 has time to die. You can end it at level 6 exactly instead (menu at the top right).
4. Press Reset Game to start the next one.

A perfect rep through wave 9 is 57 CS and 1,071 gold. Ending at level 6 makes it 50 CS and 917 gold (waves 1-8).

## How it counts

- **CS by type:** Riot's local API rounds CS down to tens, so Wave Nine reads your gold five times a second. Melee minions pay 20, casters 14, cannons 50 to 52, and passive gold comes in 1.02 steps.
- **Off-role lanes:** League pays 25% less for minions until level 3 when you farm outside your assigned role's lane (33% less until level 5 for support). Wave Nine spots the lower prices and adds a note to the rep. XP is cut too, so level 6 comes later.
- **Missed:** minions that spawned in your lane, minus the ones you caught. The API doesn't report minion deaths, so which wave a miss belongs to is an estimate. A minion turns to "probably missed" 25 to 30 seconds after its wave arrives, and moves back if you catch it after all.
- **Wave positions:** each wave has its own row. An upcoming wave fills a bar as it walks from the enemy base to the middle. The wave in the middle, and each finished one, shows the gold you've missed right under each missed minion, like -20g, with the wave's total on the same line. Prices are the reduced ones if you're off-role. Spawn times are fixed; arrival is about 22 seconds in mid. In side lanes it is about 31 for the first wave, then 26 to 28. The app works out your lane from when you reach level 2, or you can pick it at the top right. It assumes an even lane.
- **Resets:** the API's clock may keep running after Reset Game. Wave Nine watches for your level, skill points, CS or gold going back to the start, then checks its clock against the first passive gold at 1:05.
- **Autos or abilities:** no skill points spent means autos. A mana or energy drop means abilities. Champions without either are marked as a guess, and you can change any rep's style in the table.
- **Self-check:** each time League's own CS passes a ten, the count is compared, and the rep gets a note if they disagree.

## Things that can throw it off

- Gold from champions, runes or items: Draven, Gangplank, Twisted Fate, First Strike, support items and similar. These reps get a note. Cull is handled.
- Practice Tool cheats that add gold or levels.
- Killing jungle camps or enemy champions during the drill.
- A new patch. Every gold value and timing is in `wavenine/rules.py`, currently for patch 26.24.

## Minion pictures

The app comes with its own simple icons. To use other art, open "Use your own minion pictures" under the wave list and pick a picture for each minion. They are saved in `~/.wavenine/art` on your computer and aren't part of this repo, so its MIT license doesn't cover them.

## Your data

Reps are in `~/.wavenine/reps.db`. Raw logs of the last 60 are in `~/.wavenine/logs`. After an update that changes the counting, `python3 -m wavenine recount` fixes the saved reps that still have a log.

The app only sends read requests to League's own local page. It doesn't read game memory, watch your keyboard or send input, and it only counts in the Practice Tool. If you plan to share it with other players, Riot asks you to register it first: https://developer.riotgames.com/docs/lol

Tests: `python3 -m unittest discover tests`

## License

MIT. See [LICENSE](LICENSE).

Wave Nine isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
