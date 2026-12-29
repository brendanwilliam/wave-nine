"""Every number that Riot could change in a patch lives here.

Values are for patch 26.24 (League of Legends Wiki: Minion, Gold, Experience).
"""

PATCH = "26.24"

GAME_MODES = ("PRACTICETOOL",)

START_GOLD = 500
PASSIVE_TICK = 1.02          # 20.4 gold per 10 seconds, paid every half second
PASSIVE_INTERVAL = 0.5
PASSIVE_START = 65.0         # 1:05

FIRST_WAVE = 30.0            # 0:30
WAVE_INTERVAL = 30.0
CANNON_EVERY = 3             # waves 3, 6, 9 ...

MELEE_GOLD = 20
CASTER_GOLD = 14
XP = {"melee": 62, "caster": 31, "cannon": 75}
CANNON_BASE_GOLD = 50        # +1 for each upgrade
UPGRADE_INTERVAL = 90.0

# Seconds from spawn until waves meet in the middle of an even lane. Mid is measured
# from real reps. Side lanes are longer, and from wave 2 their minions get a speed
# boost that shrinks a little every wave.
LANES = ("mid", "side")
FIRST_DEATH = 6.5            # waves fight about this long before a minion falls


def arrival(lane, wave):
    if lane == "mid":
        return 22.0
    return 31.0 if wave == 1 else 26.0 + 0.3 * (wave - 2)


# Farming outside your assigned role's lane pays less gold and XP at low levels.
# (share paid, level at which it ends): most roles since 26.1, support since 26.16.
LANE_PENALTIES = ((0.75, 3), (0.67, 5))


def rates_at(before, after):
    """Minion prices possible between two polls, as a share of the full price."""
    return [1.0] + [rate for rate, ends in LANE_PENALTIES if before < ends]


# Solo lane XP: 62 melee, 31 caster, 75 cannon. Level 6 needs 2400 XP and waves
# 1-8 give 2382, so the first minion of wave 9 is what levels you up.
LEVEL_SIX_WAVE = 9

TYPES = ("melee", "caster", "cannon")
PER_WAVE = {"melee": 3, "caster": 3}


def spawn_time(wave):
    return FIRST_WAVE + (wave - 1) * WAVE_INTERVAL


def is_cannon_wave(wave):
    return wave % CANNON_EVERY == 0


def cannon_gold(wave):
    return CANNON_BASE_GOLD + int((spawn_time(wave) - FIRST_WAVE) // UPGRADE_INTERVAL)


def wave_counts(wave):
    return {"melee": 3, "caster": 3, "cannon": 1 if is_cannon_wave(wave) else 0}


def wave_gold(wave):
    gold = 3 * MELEE_GOLD + 3 * CASTER_GOLD
    return gold + (cannon_gold(wave) if is_cannon_wave(wave) else 0)


# Consumables leave the inventory when used, which is not a shop transaction.
CONSUMABLES = {2003, 2010, 2031, 2033, 2055, 2138, 2139, 2140, 2150, 2151, 2152}
TRINKETS = {3340, 3363, 3364}
CULL = 1083                  # +1 gold for each minion killed

# Extra gold from these can blur the count, so a rep that has one gets a note.
GOLD_CHAMPIONS = {"Akshan", "Draven", "Gangplank", "Illaoi", "Jax", "Pyke",
                  "Senna", "Twisted Fate", "Viego"}
GOLD_RUNES = {8369: "First Strike"}
SUPPORT_ITEMS = {3865, 3866, 3867, 3869, 3870, 3871, 3876, 3877}
