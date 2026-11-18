"""The game's message numbers, by game build: a game update can renumber them (2026-11-18: most server messages moved
by 1-5; the proxy recorded none and the runner took that for a cut connection every 11 s). Owner, 2026-11-18:
"properly account for that a patch can change mappings this time and in future".

Each set is the numbers of the messages MapleMarket reads, for the builds it was checked on (the PE TimeDateStamp of
the game's MapleStory.exe, which every update replaces). packet_proxy.py reads the build at each connection and keeps
the messages of its set; a build that isn't here keeps none, says so in its recording ("kind": "build", "known":
false), and packet_shop.py then reads shops off the screen and raises the alert "packet_numbers". Recordings from
before build records (2026-11-18 13:xx) take the set of their time.

A new build: tools/remap_packets.py on a client-server recording from before the update and one from after (it writes
the full table and client-server's renumbering file), check the messages below on their bodies
(tests/test_opcodes_<date>.py), then add a set here, newest first. A build with the same numbers as the one before:
add its stamp to that set's "builds".
"""
import os
import struct
import json

ROOT = os.path.dirname(os.path.abspath(__file__))

SETS = [
    {"name": "2026-11-18",   # tools/packet_numbers_2026-11-18.md; tests/test_opcodes_20261118.py
     "builds": (0x6AFD0604,),
     "from_ns": 1794981600 * 10**9,   # (2026-11-18 00:00 CST: recordings without a build record, from here)
     "server": {"set_field": 0x1A5, "user_enter_field": 0x229, "user_leave_field": 0x22A,
                "change_channel_refused": 0x1B4,   # (not seen yet: placed by its run, 0x1a8..0x1ca all -4)
                "shop_header": 0x578, "shop_item_list": 0x579, "opcode_table": 0x32},
     "client": {"enter_portal": 0xD3},
     "client_table_base": 0xC7},
    {"name": "2026-11-15",   # the numbers the packet reading was built on (2026-11-15 .. 2026-11-17)
     "builds": (),
     "from_ns": 0,
     "server": {"set_field": 0x1A9, "user_enter_field": 0x22D, "user_leave_field": 0x22E,
                "change_channel_refused": 0x1B8, "shop_header": 0x57A, "shop_item_list": 0x57B, "opcode_table": 0x32},
     "client": {"enter_portal": 0xD3},
     "client_table_base": 0xC7},
]


def for_build(build):
    """The set of a game build (its PE stamp), else None (a build not checked: its numbers aren't known)."""
    return next((s for s in SETS if build in s["builds"]), None)


def for_time(time_ns):
    """The set in use at a time (for recordings without a build record)."""
    return next(s for s in SETS if time_ns >= s["from_ns"])


def numbers(name, side="server"):
    """Every number `name` had in any set (the parsers' check of a body's own number, whatever its age)."""
    return {s[side][name] for s in SETS if name in s[side]}


def game_exe():
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            prefix = json.load(f).get("wine_prefix") or "~/.wine"
    except (OSError, ValueError):
        prefix = "~/.wine"
    return os.path.join(os.path.expanduser(prefix), "drive_c", "Nexon", "Library", "maplestorycw", "appdata",
                        "MapleStory.exe")


def game_build(path=None):
    """The game's build: MapleStory.exe's PE TimeDateStamp, or None (not there, or being written by the launcher)."""
    try:
        with open(path or game_exe(), "rb") as f:
            head = f.read(4096)
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        if head[pe:pe + 4] != b"PE\0\0":
            return None
        return struct.unpack_from("<I", head, pe + 8)[0]
    except (OSError, struct.error):
        return None
