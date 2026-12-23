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
add its stamp to that set's "builds". The whole procedure, with client-server's part: PATCH_UPDATE.md.

An update can also move fields inside a message (2026-11-18: five flags added to every player's look). Each set says
where the fields MapleMarket reads by offset are ("layout"); packet_shop's item lists are read field by field in the
client's order and refuse a list that doesn't end exactly, or that has two slots of one item with one serial. Before
adding a set, run tools/check_shop_layout.py on a recording of the new build: it checks every shop list, sign and leave
in it with that set's layout and says what doesn't fit.

A running display takes new numbers without a restart (owner, 2026-12-17, after that day's update, when every PC's displays
were restarted by its own Claude session and the last one read by packets an hour after the numbers were on main: "it should
be coordinately and then rolled out in a simple well planned way"). While its game's build isn't known, its runner looks at
GitHub's packet_numbers.py once a minute (follow) and writes it to NEW; the proxy looks at the files every 20 s (refresh)
and reads the open connection by the new set, so packets are back from the next room on: no new sign-in, no store closed. A
build in SCRAPERS_ONLY isn't known to a buyer/seller yet. tools/patch_rollout.py tries numbers on one display first.
"""
import fcntl
import os
import struct
import subprocess
import json
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.join(ROOT, "logs", "packet_numbers_new.py")   # (newer than this checkout's own file: used in its place)
CODE = 1           # what this code can read: a set with "code" above it needs the new code too, so a restart (an update that
#                    moved fields inside a message, as 2026-11-18's did); until then the display reads from the screen
FOLLOW_S = 60      # between two looks at GitHub while the game's build isn't known
# Builds whose numbers only scrapers take so far (PATCH_UPDATE.md: the scrapers' messages are checked first, the traders' after)
SCRAPERS_ONLY = ()

# Where packet_shop reads a player's ids (checked on every recording 2026-11-15..18, tools/check_shop_layout.py): the
# player entering (0x229 / 0x22d) has the ACCOUNT number at 2 and the character id at 6; the player leaving (0x22a /
# 0x22e) only the character id, at 2.
LAYOUT_2026_11_15 = {"enter_account_at": 2, "enter_character_at": 6, "leave_character_at": 2}

SETS = [
    {"name": "2026-12-09",   # tests/test_opcodes_20261209.py: remap_packets on 12-09 06:14 (:5) -> 12-09 13:08 (:6): S 0x1a5..0x239
     "builds": (0x6B22F33C, 0x6B18B39C),   # -2, S 0x576..0x62b -10, C 0x161..0x194 -5, C 0xd3..0xde and S 0x0..0x8b +0
     # (HOME-2's remap on wider recordings, 12-08/09 :7 :8 :9 -> 12-09 :10 :9 :11, tools/packet_numbers_2026-12-09.md, gave
     #  every number here the same; with the traders' messages: S 0xa9..0x188 -1, 0x190..0x239 -2, 0x576..0x5f4 -10,
     #  C 0x161..0x1a5 -5)
     # (0x6B22F33C: the 2026-12-17 update renumbered nothing: remap_packets on 12-16/17 :12 :11 :8 -> 12-17 11:41 :7 :8 :9 :13,
     #  S 0x0..0x5e8 and C 0x70..0x419 all +0, tools/packet_numbers_2026-12-17.md; 81 shops, 403 slots as the screen read them)
     "from_ns": 1796843400 * 10**9,   # (2026-12-09 13:10 CST: the launcher updated :6's game at 13:09-13:10)
     "server": {"set_field": 0x1A3, "user_enter_field": 0x227,
                "user_leave_field": 0x228,   # (8 shop owners leaving found by the character id, :10 13:15-13:21)
                "change_channel_refused": 0x1B2,   # (not seen: its run 0x1a5..0x239 is -2)
                "shop_header": 0x56D, "shop_item_list": 0x56E, "opcode_table": 0x32,
                "inventory_operation": 0x72, "own_stat_changed": 0x7E,
                "shop_in_field": 0x237, "mini_room_member": 0x56C,
                # (the Storage Keeper's window, packet_shop.parse_storage: opened with everything stored, and after
                #  each item put in or taken out that tab's list again; Counterfeits :8 2026-12-09 20:31-21:06, 12 opens
                #  and 61 answers, client-server's full recording, tests/test_storage.py)
                "storage": 0x568,
                # (new-to-fm's island, new-to-fm/island_numbers.py: mini-8 :7, 2026-12-10 00:12-00:20, a new
                #  character on Snail Hunting Ground I with RECORD_ALL, against :6's new-to-fm of 12-05 (build 2026-11-24):
                #  every body the same length as before, 0x3c4..0x46f all -8; new-to-fm/place_numbers.py)
                "mob_enter": 0x3BC, "mob_control": 0x3C8, "mob_leave": 0x3C7, "mob_hp": 0x3E6,
                "drop_enter": 0x464, "drop_leave": 0x467,
                "mob_move": 0x3CF,   # (another player's mob: not seen, no one else there; by its run, -8)
                # (Shanks's dialog page, "Take this ship and you'll head off to a bigger continent. For 150 Mesos":
                #  :7's run on, 00:42:52, 269 bytes; 11-24's 0x55b -10, the shop's run)
                "npc_talk": 0x551,
                # (an NPC's shop, packet_shop.parse_npc_shop: as it opens, the shop's own items, then its Buy Back rows
                #  with each copy's own record; then a short answer to each buy or sale. Illusionists :9 in Henesys's
                #  Weapon Store, 2026-12-10 19:33-19:36, client-server's full recording: one opening, 5 buys back,
                #  tests/test_npc_buyback.py)
                "npc_shop": 0x553, "npc_shop_result": 0x554,
                # (another player's whisper to us, whispers.parse, and the answer to one of ours: 356 and 12 of them in
                #  client-server's full recordings of :8 :9 :11, 2026-12-15 to 12-22, tests/test_whispers.py; the website's
                #  Whispers tab. S 0x1b4 beside it: the friends', party's and guild's chat, not read)
                "whisper": 0x1B6},
                # (not placed yet: quest (11-24 0x2dc): no quest message in that recording; between runs of -2 and -8)
     "client": {"enter_portal": 0xD3, "mini_room_action": 0x17C,
                "storage_request": 0xF7,   # (ours to the Storage Keeper: 5 put a slot in, 4 take out, 8 close; the same 52)
                "npc_shop_request": 0xF6,   # (ours to an NPC's shop: u8 0 buy (u16 the list's index), 1 sell (u16 the
                                            #  inventory position), 3 leave; the same :9 recording, 12 sales at 18:17 and
                                            #  19:17, 5 buys back at 19:33-19:36)
                "shop_buy": 0x17D,   # (its run 0x161..0x1a5 is -5; seen as our store's puts, action 2: Brahma's 16
                                     #  listings at 13:21, each tab, place, bundles and price as listed,
                                     #  tests/test_opcodes_20261209.py; a buy, action 3, not seen yet)
                "move": 0xDB,
                # (new-to-fm/: the same recording; swings at snails: 130 and 232 bytes as before, +0; our mobs' moves
                #  and pick-ups -9; the AP to HP at level 2 (00:29:52, 18 bytes, mask 0x800, 5 points) -4. sp_up and
                #  use_item (11-24 0x13d, 0x110): not sent in it, not placed)
                "attack": 0xE1, "mob_control_move": 0x2F3, "pick_up": 0x320, "ap_up": 0x137},
     "client_table_base": 0xC7,
     "layout": LAYOUT_2026_11_15},
    {"name": "2026-11-24",  # tests/test_opcodes_20261124.py (removed 2026-12-10: a superseded build; git history):
     # remap_packets on 11-23 -> 11-24 (S 0x44e..0x62c all -1, the
     "builds": (0x6B04BC71,),   # rest +0), the shop messages checked on 16 visits (ch1, 11:29) against the screen's read
     "from_ns": 1795505580 * 10**9,   # (2026-11-24 01:33 CST: the old build ran until 01:32:47 here, past midnight)
     "server": {"set_field": 0x1A5, "user_enter_field": 0x229, "user_leave_field": 0x22A,
                "change_channel_refused": 0x1B4,   # (not seen yet: its run 0x1a4..0x1c6 is +0)
                "shop_header": 0x577, "shop_item_list": 0x578, "opcode_table": 0x32,
                "inventory_operation": 0x72,   # (after a buy in a shop: the item into our inventory, 2 test buys 11-24)
                "own_stat_changed": 0x7E,      # (our mesos after every change: 11 buys and a gift, 11-24)
                "shop_in_field": 0x239,        # (a sign set up, opened or gone in the room: 11-18's number, +0 below
                                               #  0x44e to 11-24 like its neighbours 0x229/0x22a; not recorded before)
                # (a new character to the FM, new-to-fm/: mobs, drops, quests, NPC talk; owner, 2026-11-27: "for another
                #  computer to pull it and run it"; none of them come in the FM)
                "mob_enter": 0x3C4, "mob_control": 0x3D0, "mob_leave": 0x3CF, "mob_move": 0x3D7, "mob_hp": 0x3EE,
                "drop_enter": 0x46C, "drop_leave": 0x46F, "quest": 0x2DC, "npc_talk": 0x55B,
                # (the shop's members: action 0 when someone comes in while we're inside, 3 when one leaves; the buy
                #  order's pace in a shop, owner 2026-11-28; client-server s-shops.md S 0x579, 11-24's 0x576)
                "mini_room_member": 0x576},
     "client": {"enter_portal": 0xD3, "mini_room_action": 0x181, "shop_buy": 0x182,
                "move": 0xDB,    # (our position: packet_shop.own_move, 2026-11-25)
                # (new-to-fm/: our swings, the mobs we move, AP and SP, items used, pick-ups)
                "attack": 0xE1, "mob_control_move": 0x2FC, "ap_up": 0x13B, "sp_up": 0x13D, "use_item": 0x110,
                "pick_up": 0x329},
     "client_table_base": 0xC7,
     "layout": LAYOUT_2026_11_15},
    {"name": "2026-11-18",   # tools/packet_numbers_2026-11-18.md; tests/test_opcodes_20261118.py (removed 2026-12-03: a superseded build; git history)
     "builds": (0x6AFD0604,),
     "from_ns": 1794981600 * 10**9,   # (2026-11-18 00:00 CST: recordings without a build record, from here)
     "server": {"set_field": 0x1A5, "user_enter_field": 0x229, "user_leave_field": 0x22A,
                "change_channel_refused": 0x1B4,   # (not seen yet: placed by its run, 0x1a8..0x1ca all -4)
                "shop_header": 0x578, "shop_item_list": 0x579, "opcode_table": 0x32,
                "inventory_operation": 0x72, "own_stat_changed": 0x7E,   # (not seen in this build: +0 to 11-24's)
                "shop_in_field": 0x239},   # (client-server docs/reference/fields/s-shops.md: 0x239 in the 11-18 build)
     "client": {"enter_portal": 0xD3, "mini_room_action": 0x181, "shop_buy": 0x182,
                "move": 0xDB},   # (our position: packet_shop.own_move, 2026-11-25)
     "client_table_base": 0xC7,
     "layout": LAYOUT_2026_11_15},
    {"name": "2026-11-15",   # the numbers the packet reading was built on (2026-11-15 .. 2026-11-17)
     "builds": (),
     "from_ns": 0,
     "server": {"set_field": 0x1A9, "user_enter_field": 0x22D, "user_leave_field": 0x22E,
                "change_channel_refused": 0x1B8, "shop_header": 0x57A, "shop_item_list": 0x57B, "opcode_table": 0x32,
                "shop_in_field": 0x23D},
     "client": {"enter_portal": 0xD3, "mini_room_action": 0x181},
     "client_table_base": 0xC7,
     "layout": LAYOUT_2026_11_15},
]


def trader():
    """This checkout's display buys and sells (home_line.py's rule: money_account set, not scrape_only)."""
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return False
    return bool(c.get("money_account")) and not c.get("scrape_only")


def for_build(build):
    """The set of a game build (its PE stamp), else None (a build not checked: its numbers aren't known; or not yet for a
    buyer/seller, SCRAPERS_ONLY; or a set that needs newer code)."""
    s = next((s for s in SETS if build in s["builds"]), None)
    if s is None or s.get("code", 1) > CODE or (build in SCRAPERS_ONLY and trader()):
        return None
    return s


def read(text):
    """(SETS, SCRAPERS_ONLY) of a packet_numbers.py's text; an exception when it isn't one."""
    ns = {"__name__": "packet_numbers_read", "__file__": os.path.abspath(__file__)}
    exec(compile(text, "packet_numbers.py", "exec"), ns)
    for s in ns["SETS"]:
        missing = [k for k in ("set_field", "shop_header", "shop_item_list", "opcode_table") if k not in s["server"]]
        if missing or not {"name", "builds", "from_ns", "client", "client_table_base", "layout"} <= set(s):
            raise ValueError(f"set {s.get('name')}: {missing or 'a field'} missing")
    if not ns["SETS"]:
        raise ValueError("no sets")
    return ns["SETS"], tuple(ns.get("SCRAPERS_ONLY", ()))


def _source():
    """(path, its time) of the numbers to use: NEW when it was written after this checkout's own file last changed."""
    own = os.path.abspath(__file__)
    try:
        at = os.stat(own).st_mtime_ns
    except OSError:
        at = 0
    try:
        new = os.stat(NEW).st_mtime_ns
    except OSError:
        return own, at
    return (NEW, new) if new > at else (own, at)


_used = (os.path.abspath(__file__), None)


def refresh():
    """The numbers read again when their file changed (a pull, or NEW). True when they are others than before. A file that
    doesn't read leaves them as they are."""
    global _used, SCRAPERS_ONLY
    src = _source()
    if src == _used:
        return False
    _used = src
    try:
        with open(src[0], encoding="utf-8") as f:
            sets, only = read(f.read())
    except Exception:   # (never ends the proxy or the runner: it goes on with what it has)
        return False
    if sets == SETS and only == SCRAPERS_ONLY:
        return False
    SETS[:], SCRAPERS_ONLY = sets, only
    return True


def put_new(text, path=None):
    """Numbers for a running display, written in one go (its NEW, or another checkout's)."""
    read(text)
    path = path or NEW
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def from_github():
    """The text of GitHub's packet_numbers.py, or None (not reached). linux/pull_main.sh's lock: one fetch at a time a PC."""
    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    try:
        common = git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
        with open(os.path.join(common, "mm-pull.lock"), "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return None   # (another checkout is at it: the next look)
            if git("fetch", "-q", "origin", "main").returncode:
                return None
            r = git("show", "FETCH_HEAD:packet_numbers.py")
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


TRIAL = "# a trial: tools/patch_rollout.py try\n"   # (NEW's first line then: GitHub's numbers don't take its place)
_following = None


def on_trial():
    try:
        with open(NEW, encoding="utf-8") as f:
            return f.readline() == TRIAL and _source()[0] == NEW
    except OSError:
        return False


def newer(text):
    """GitHub's text has numbers for the game's version on this PC, and they are others than ours."""
    sets, only = read(text)
    build = game_build()
    return any(build in s["builds"] for s in sets) and (sets, only) != (SETS, SCRAPERS_ONLY)


def follow(unknown, log=print):
    """While unknown() holds (the game's build isn't known, or its messages don't fit its numbers): GitHub's numbers looked at
    every FOLLOW_S in the background and, when they are others than ours, written to NEW for the proxy. One such watch a runner."""
    global _following
    if _following is not None and _following.is_alive():
        return _following

    def watch():
        while unknown():
            try:
                text = None if on_trial() else from_github()
                if text and newer(text):
                    put_new(text)
                    refresh()
                    log("  packet numbers: this version's taken from GitHub, without a restart: "
                        + ("packets are read again from the next room on" if for_build(game_build()) else
                           "not yet for this display (scrapers first, or newer code needed)"))
            except Exception as e:   # (a main that doesn't read: the next look)
                log(f"  packet numbers: GitHub's don't read ({e!r})")
            time.sleep(FOLLOW_S)
    _following = threading.Thread(target=watch, daemon=True, name="packet numbers")
    _following.start()
    return _following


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


if __name__ == "packet_numbers":   # (not when read() runs a file's text)
    refresh()
