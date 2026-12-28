"""The message numbers new-to-fm reads, by name, for the game build a recording was made on (owner, 2026-12-10: "make it
robust so future patches it can still functional or be easily made functional"). The 12-09 update moved the numbers and
kept these bodies' layouts: with literal numbers in maple_island.py the fm stage stopped ("map None", 2026-12-10).

The numbers are packet_numbers.py's (the set of the build each connection's {"kind": "build"} line names); a game update
needs a set there with the names below, nothing in new-to-fm. Which ones a build lacks: missing(build). Finding them after
an update: new-to-fm/README.md "After a game update" (new_to_fm.py turns the proxy's RECORD_ALL on for a build that lacks
them, and the fm stage plays a short probe (maple_island.probe) for place_numbers.py to read)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_numbers  # noqa: E402

# What the fm stage can't play without (logic 2, the fight; the map it's on; its stats), side by side
REQUIRED = {"server": ("set_field", "own_stat_changed", "mob_enter", "mob_control", "mob_leave", "mob_hp", "drop_enter",
                       "drop_leave"),
            "client": ("move", "attack", "mob_control_move", "pick_up")}
# What it reads when there and does without when not: another player's mob moves (no other player near: none), the
# AP/SP/item it sent (the server's stat change says whether they took), the quests (logged only), and Shanks's dialog
# (talk_shanks then goes by his box on the screen and the map change)
OPTIONAL = {"server": ("mob_move", "quest", "npc_talk"),
            "client": ("ap_up", "sp_up", "use_item")}
SIDES = ("server", "client")
SHAPES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "island_shapes.json")   # (place_numbers.py's)


def names(side):
    return REQUIRED[side] + OPTIONAL[side]


def for_build(build):
    """{(side, name): number} of a build's set (packet_numbers.for_build), the names above only; {} for a build with no
    set (unknown: nothing of it is recorded either, unless RECORD_ALL is on)."""
    s = packet_numbers.for_build(build)
    if not s:
        return {}
    return {(side, n): s[side][n] for side in SIDES for n in names(side) if n in s[side]}


def missing(build, which=REQUIRED):
    """The names of `which` a build's set lacks ([] when it has them all): 'server set_field', 'client attack', ..."""
    have = for_build(build)
    return [f"{side} {n}" for side in SIDES for n in which[side] if (side, n) not in have]


def shaped():
    """The names place_numbers.py has a shape for ('server mob_enter', ...): the ones a recording can place. (quest,
    sp_up, use_item have none yet: no run since 11-24 met them; new-to-fm/README.md, "After a game update".)"""
    try:
        with open(SHAPES) as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def build_of_game():
    """The build of the game in this checkout's Wine prefix (packet_numbers.game_build), None when it can't be read."""
    try:
        return packet_numbers.game_build()
    except Exception:   # (no prefix yet, no file: nothing known)
        return None
