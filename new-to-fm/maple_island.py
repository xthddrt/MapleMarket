"""Play a new character through Maple Island the way the owner did (owner, 2026-11-27: "build and test this on
throaway to see if you can get it from that map to level 9 with all quests done and NO DEATHS and in lith harbor.
read packet and screen and iterate as you improve this part of the code"; new-to-fm/docs/LEVEL15_RECORDING.md
segment 2e and new-to-fm/docs/logic{1,2,3}-*.md).

The game's state from its messages, live: the display's sandbox records them, decoded, to this checkout's
captures/packets/proxy-<time>.jsonl as they come (packet_proxy.py); State follows the newest. Their numbers are the
build's, by name (island_numbers.py: packet_numbers.py's set of the build each connection's "build" line names; never
literals here, since a game update moves them: 12-10, "map None" on the 12-09 build); a build without them stops the
stage at once, saying which (NO_NUMBERS) and, when RECORD_ALL is on, playing the probe for place_numbers.py first.
Fighting and looting (logic 2), AP/SP and healing (logic 3), the quests (logic 1) on top.

    DISPLAY=:9 MM_NESTED=1 python new-to-fm/maple_island.py fight [--until-level N] [--minutes M]
    python new-to-fm/maple_island.py state            (the state as read now; presses nothing)
"""
import argparse
import glob
import json
import os
import random
import struct
import sys
import time

KIT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(KIT)
sys.path.insert(0, ROOT)
import island_numbers as isn
import mob_packets as mp
import packet_shop as ps
import stat_packets as sp
import terrain
import re

PROBE_S = 90       # (probe: a few snails killed, their drops picked up; 12-10's by hand: ~1 min, 6 kills)
NO_NUMBERS = 4   # (the exit when the game's build has no island numbers: new_to_fm.py stops, no client restart for it)
# (our own client messages kept for sent(): the ones the stage asks about; mob control and moves would flood it)
OWN_ACTIONS = ("attack", "ap_up", "sp_up", "use_item", "pick_up")

REACH_PX = 85          # attack a mob on our height this close (the owner's first hits: median 65, 90% within 85)
SAME_HEIGHT_PX = 20    # "on our height" (88 of 94 of the owner's first hits at dy 0)
LOOT_PX = 120          # our drops this close are picked up (the owner: within 105)
WALK_PX_S = 154        # walking speed
TICK_WALK_PX = 80       # a walk's last stretch to a precise spot (a jump's, a ladder's) watched closely within this: one
                        # fight tick (up to ~0.5 s) of walking at WALK_PX_S, and some
SLIDE_PX = 14          # walking at full speed, how far on we go after the arrow goes up (mini-5 :8, 2026-12-04 09:47:11:
                       # let go at ~2334, stopped at 2350; a step's length is ~WALK_PX_S x its hold + 3, the slide paying
                       # for the start): a stop on a take-off lets go this much early
HEAL_AT = 0.30         # the Egg on key 1 at 30% of the most HP seen (the owner: 23%, 23%)
REST_AT = 0.35         # no Egg: stop fighting and keep away from mobs until REST_UNTIL
REST_UNTIL = 0.70
REST_TOWN_UNTIL = 0.70  # the town's rest (Lith Harbor, after a revive) until this share of max HP, not full (owner,
                        # 2026-12-04: "lower threshold of what rest needs so not to full but to say 70% hp is good enough";
                        # mini-5 :8 rested 50 s there to full)
DEX_UP, AP_OK = (763, 474), (745, 465)   # (no SP at level-ups; owner, 2026-11-28: "you don't have to add the sp skill")
STR_UP = (760, 452)    # (measured on the Stat window, 2026-11-27 19:5x: STR's max button; (763, 456) hit its edge, nothing sent)
HP_UP = (760, 373)     # (the HP row's max button, 79 px above STR's on the Stat window screenshot, 2026-11-27 20:38)
# The Stat window opens where this client last left it (the Wine prefix's registry, uiWnd*: a copied prefix keeps another
# client's places), so it is found by its title bar (TEMPLATES/ui-stat.png, "CHARACTER STAT") and its buttons are clicked
# from there, at their centres. The fixed HP_UP sat 1 px under the button's top edge: with the click's 2 px wobble, half
# the clicks fell above it (linux-B :6, 2026-11-29 22:55, CobbleCinder level 2: "AP NOT SENT"; the window stood 4 px
# lower than the owner's). Measured there: the HP row's all-AP button's centre from the template's top-left.
HP_FROM_BAR = (163, 99)
STAT_FOUND = 0.8       # template score for "the Stat window is open" (1.00 on it, 0.36 on the game without it)
# An NPC's dialog box stands where its text puts it, not at the owner's place: Shanks's on linux-B :6 (2026-11-29 23:30)
# stood 13 px higher, and Yes at the owner's (867, 496) fell under the button ("Shanks: 1 pages ... stuck"); the
# controls guide's OK at first login missed the same way. Every NPC box has END CHAT at its bottom left
# (TEMPLATES/ui-npc-endchat.png: 1.00 on it, 0.59 at best anywhere else), and its other buttons at fixed places from it:
# the centres of YES and of the rightmost one (NO, or OK / NEXT alone) from the template's top-left.
NPC_BUTTONS = {"yes": (433, 6), "no": (486, 6), "ok": (486, 6), "next": (486, 6)}
NPC_FOUND = 0.8
AP_STAT = ("HP", HP_UP, 0x800)    # all AP to max HP (owner, 2026-11-27 20:3x: "instead of str, add the stat of level up to
                                  # hp ... you can tank more hits on the way there"; it was STR 0x40, before that DEX 0x80)
EGG = 2010002
SOUTHPERRY = 60       # (its map in the packets): never a rest there, after a revive either (to_fm)
HENESYS = 10001000    # no rest after a revive there either: no mobs from there to the FM (owner, 2026-12-11, :13's
                      # QuillComet resting 3 min in Henesys after a death on 10001030: "why is it not in fm yet it in
                      # henesey", then "Yes, change it")
SHIP_MESOS = 150      # Shanks's fare
SNAIL_MAPS = (40, 41, 42)   # where the fare is earned (to_fm), wherever the character comes back to them
# Back for the fare without it: a reconnect put the character in Southperry with ~0 mesos (the server's return map for
# the island's hunting grounds) and Shanks had nothing to take (mini-9 :5, 2026-12-04: "stuck on map 60 (shanks)" three
# times). Owner, 2026-12-04: "if it has too few mesos for shanks it should run back to the map in the portal to its left
# and keep going until it reaches snails map and gets the 150 mesos ... or you can just go 1 map back and attack those
# red and blue snails and shrooms". So: one map back first (map 50, by Southperry's west00), its mobs for up to
# FARE_MINUTES; short of the fare there, on west (map 50's west00 -> map 42) to the snails.
FARE_MAPS = (50,) + SNAIL_MAPS
FARE_MINUTES = {50: 15}   # (elsewhere 40, as on map 40)
BACK_TO_SNAILS = {60: "west00", 50: "west00"}
HEAL_TOWN = 10000000   # Lith Harbor: the one rest (to REST_TOWN_UNTIL) on the way (Southperry: straight to Shanks; owner, 2026-11-28:
                       # "it should go to shanks asap ... healing should be done in lith harbor not southperry")
ROPE_OFF_ABOVE = 50   # off a rope (a rope hop) from at least this far over the landing ledge
PORTAL_STOP_PX = 20   # arrows let go this near a portal; Up tapped all the way in
REST_SAY_S = 20      # while resting in town, the HP said this often
PORTAL_UP_PX = 60      # Up tapped from this far from a portal, still walking in (the owner pressed it ~20 px out)
TICK_S = 0.01          # the fight loop's pace (with the screen's ~40 ms: ~20 a second; at 0.05 and every message
                       # decoded it was ~6 a second, and a snail closed 30-40 px between two looks, 17:17)
CONTACT_PX = 28        # a mob on our height this close: step away first
SWING_PX = (32, 80)    # ... this far, in front: swing
ATTACK_PX = 90         # a mob on our height this close in front: hold attack (the owner's first hits: median 58-65)
LADDER_GRAB_PX = 20    # a ladder or rope is caught this far from its line: no lining-up taps (owner: "you don't need
                       # (15 -> 20, owner 2026-11-28: "you don't have to be exactly near the drop and ladder to use it")
                       # to be perfectly in front of ladder to get it. so you fidget too much there")
LOOT_SAFE_PX = 45      # a pick-up starts with no mob this near (packets), and stops if one comes
START_PX = 65          # start attacking a mob the screen shows this near in front: the first hit lands, its knockback
                       # (~27 px) and the next hit (~0.75 s, the snail walks ~34) kill it (2 hits: 111 of 115) before it
                       # touches us (~28 px); started at 80-85 the first swing fell short and it walked in (16:34)
STOP_PX = 100          # walking to a mob stops this far from it: walking and a snail coming close ~195 px/s, and
                       # started at 65 the attack began at 29-43 px (16:37)
REACH_AHEAD = 80       # ... and keep holding while one is this near (85: misses at 95-129 after a knockback, 18:33) (hits land 20-95 px ahead,
                       # median 66; at 83 one missed, 16:07)
ATTACK_LEAD_S = 0.12   # (the start: measured from the first swing on, Player.lead, 2026-12-10; mini-8 0.16-0.18)
                       # the swing starts this much of the gap's closing early: from the look that decides it to the
                       # swing's own message (~0.05 s) and the slide of a walk let go (SLIDE_PX at full speed)
HURT_PAUSE_S = 0.5     # no swing this long after we're hit (the knockback moves us mid-swing: a miss, 16:06)
SWING_END_S = 0.7      # the next attack press no sooner than this after a swing's own message: a queued press can't be
                       # called back once the hit knocks the mob out of reach (misses at 101-138 px, 17:33-17:42)
SWING_S = 0.72         # one swing: nothing else until it's done (the game swings every ~0.75 s with attack held)
OVERLAP_PX = 30        # a mob this close is on us (touching): walk off it ESCAPE_S to the side with room
ESCAPE_S = 0.45
BACK_OFF_PX = 45       # ... closer than this while we attack: step back to ~60 px and attack again (15:41: two snails
BACK_OFF_S = 0.32      #     pressed against us for 8 s of held attack took 4 touches)

# --- a person's hands (owner, 2026-12-03: "i want humanized inputs. so one thing that is unhuman is when you move towards
#     a snail or move in general with twitches of keyboard arrows"). mini-4 :8's snails that morning, by our own moves (C
#     0xdb): 336 walks in 9.3 min, half under 0.4 s, a quarter under 0.25 s; the way changed 19 times a minute, 111 times
#     within 0.5 s of the last walk (the owner: 0.4 a minute). Each look (~20 a second) walked or stood by whether the
#     screen showed the snail coming, a few px of jitter apart, and a stop at 100 px (140 walking) started and stopped
#     the walk at its edge. Every range below is drawn anew each time (human()): no two presses alike.
REACT_S = (0.14, 0.26)        # a new way to walk is pressed once the fight wanted it this long (a person's reaction)
STOP_REACT_S = (0.08, 0.15)   # ... letting go to stand, once wanted this long
MIN_WALK_S = (0.28, 0.45)     # an arrow, once down, stays down this long at least (bar an urgent stop)
ARROW_MIN_S = 0.1             # ... any arrow press, urgent or not, this long at least
REVERSE_GAP_S = (0.22, 0.4)   # from one arrow up to the other down
REPRESS_GAP_S = (0.15, 0.3)   # from an arrow up to the same one down again
TURN_S = (0.07, 0.12)         # a tap to turn around (the old one: 0.08 every time)
STEP_MIN_S = 0.09             # a short step's hold at least (pick-ups: was 0.04-0.05, "0.04 s moved ~2 px")
TAP_MIN_S = 0.05              # any key's tap at least
STOP_LEAD_S = 0.2             # a snail coming at us: the walk stops this long before STOP_PX (reaction and the last look)
RESUME_PX = 160               # standing: walk to our snail again only beyond this (or it doesn't come: PATIENCE_S)
# The swing's start, by the machine's own pace (owner, 2026-12-10, mini-8 :7: "the character still runs into the snail a
# little too much ... adjust the logic a touch to make it not run into the mob as often"). mini-8 :7's first fm run after the
# 12-09 patch took 79 hits for 48 kills, and the first hits landed (the attack message's own dx) at 48 px median, 21 of 48
# under 40, where ~65 was meant. The swing's message came 0.16 s (median) after the look that decided it, against
# ATTACK_LEAD_S's 0.12, the gap closing meanwhile: walking in (152 px/s) decided at 62 and swung at 37; standing with the
# snail coming (43 px/s, mostly unsaid by the packets) decided at 61 and swung at 44. And with looks ~0.15 s apart, a walk
# in closes ~23 px between two: past the 80 px cap at one look (83), too near at the next (48). So: the lead is measured
# (each decision to its swing's message), the gap's closing is the screen's as well as our walk's and the packets' (a snail
# coming the packets don't tell of), and the swing starts a look early when waiting for the next would start it too near.
LEAD_S_RANGE = (0.08, 0.35)   # the measured lead kept within this (s)
LOOK_DT0 = 0.1                # the looks' pace before it's measured (s)
LATE_PX = 50                  # where the swing would start at the next look, nearer than this: started now, if in reach
STILL_REACH_PX = 75           # standing, one not coming this near in front: swung at, not walked in to (a walk in from
                              # 66-80 swings at ~40; started at 80-85 the first swing fell short, 16:34)
CLOSING_MAX = WALK_PX_S + 80  # (the screen's closing at most: a jump in its reading is no speed)
PATIENCE_S = (0.5, 1.2)       # standing near a snail that doesn't come: walk in to it after this
C_REPEAT_S = (0.11, 0.2)      # attack: C pressed again after this (a press during a swing queues the next; was 0.1)
C_HOLD_S = (0.04, 0.09)
UP_GAP_S = (0.12, 0.22)       # Up at a portal: again after this (was every look: ~25 a second walking in)
LOOK_S = (0.12, 0.25)         # a pause to look before the next nudge (pick-ups)
LOOT_PASSES = 5               # pick-up: a timed walk onto the drop, or Z on it, at most this many times
STOP_VX = 10                  # a move message's last fragment this slow: standing (the stop's own frames: 6, then 0)
PICK_NEAR_PX = 22             # ... Z from this near (all 60 of the client's pick-ups on work-1 :5, 2026-12-03, from 25 px at most)
Z_HOLD_S = (0.12, 0.22)       # ... each Z held this long (a 0.07 s tap went unseen when the game lagged)
FFA_S = 15                    # anyone's drop: free to pick up this long after it fell
KEY = {1: "right", -1: "left"}


def human(span):
    """A time drawn from (low, high), most often low-ish, like a person's (a triangle peaking at 40%)."""
    lo, hi = span
    return random.triangular(lo, hi, lo + 0.4 * (hi - lo))


def approach_go(d, mob_vx, walking_toward, stood_s, patience):
    """Whether to walk to our target on our platform now: d px away (screen or packets), mob_vx its own last move's
    velocity (toward us: it comes), walking_toward: our arrow down its way. Walking: on until it's in reach (the attack
    takes over at START_PX), unless it comes at us: then stand STOP_PX off, STOP_LEAD_S early (our reaction and the
    last look), and let it in. Standing: on again only for one beyond RESUME_PX, or one that hasn't come for `patience`
    seconds of standing."""
    coming = mob_vx * (1 if d > 0 else -1) < 0
    if walking_toward:
        return not (coming and abs(d) - (WALK_PX_S + abs(mob_vx)) * STOP_LEAD_S <= STOP_PX)
    return abs(d) > RESUME_PX or (not coming and abs(d) > START_PX and stood_s > patience)


def swing_now(dist, closing, lead, look_dt, standing):
    """Whether to start the swing at the nearest mob in front, dist px off on the screen, the gap closing at `closing`
    px/s (our walk and its own), `lead` s from this look to the swing's own message (measured), the next look `look_dt`
    away. Where the swing will start, dist - closing * lead: within START_PX; or within reach (REACH_AHEAD) and where the
    next look's would start nearer than LATE_PX; or, standing, one not coming within STILL_REACH_PX."""
    at = dist - closing * lead
    if at <= START_PX:
        return True
    if at <= REACH_AHEAD and at - closing * look_dt < LATE_PX:
        return True
    return standing and closing < 10 and dist <= STILL_REACH_PX


def screen_closing(hist, span=0.45):
    """How fast (px/s) the gap to one mob closes by the screen's last looks, hist: [(time, its dx or None)] a look, the
    newest last. Over the newest run of looks within `span` s with no jump (another mob taken for it: over 60 px) and the
    same side; 0 for none, or under 0.2 s of them."""
    if not hist or hist[-1][1] is None:
        return 0.0
    t1, d1 = hist[-1]
    t0, d0 = t1, d1
    for t, d in reversed(hist[:-1]):
        if d is None or t1 - t > span or (d > 0) != (d1 > 0) or abs(abs(d) - abs(d0)) > 60:
            break
        t0, d0 = t, d
    if t1 - t0 < 0.2:
        return 0.0
    return min(float(CLOSING_MAX), max(0.0, (abs(d0) - abs(d1)) / (t1 - t0)))


def last_fragment(b, count_at, first_at):
    """(x, y, vx, vy, foothold, facing left) of a move path's last plain fragment (client-server
    docs/reference/fields/c-move.md: command 0, then x, y, vx, vy, foothold, x/y offsets, u16, move action, elapse, tail),
    or None."""
    out, off = None, first_at
    for _ in range(struct.unpack_from("<H", b, count_at)[0]):
        if off + 21 > len(b) or b[off] != 0:
            break
        x, y, vx, vy, fh = struct.unpack_from("<hhhhH", b, off + 1)
        out = (x, y, vx, vy, fh, bool(b[off + 17] & 1))
        off += 21
    return out


class State:
    """The game as its messages tell it."""

    def __init__(self):
        files = glob.glob(os.path.join(ROOT, "captures", "packets", "proxy-*.jsonl"))   # (this checkout's display's)
        if not files:
            sys.exit("STOPPED: no packet recording in captures/packets (start the display's sandbox: linux/own_display.sh)")
        self.path = max(files, key=os.path.getmtime)
        self.f, self.rest = open(self.path, "rb"), b""
        self.map, self.me, self.name, self.pos, self.login_at, self.map_at = None, None, None, None, 0, 0
        self.stats, self.top_hp, self.mobs, self.drops, self.quests = {}, 0, {}, {}, []
        self.levelups, self.mine, self.last_t = [], [], 0    # (our own client messages, newest last)
        self.vx, self.left = 0, False   # our velocity and facing at the last move message
        self.kills = []                 # (time, mob id) of the mobs killed (S 0x3cf 1)
        self.hurt = []                  # (time, HP lost)
        self.dead = []                  # (time, x) where mobs died
        self.hit_x = {}                 # {mob: x} where our last hit on it found it
        self.swing = None               # (time, facing left) of our last swing (C 0xe1)
        self.hit = None                 # (time, our x, y, the mob's x, y) of our last hit
        self.npc_text = []              # (time, op, body) of NPC dialog pages (S npc_talk)
        self.build, self.ops, self.wanted = None, {}, None
        self.use_build(isn.build_of_game())   # (until the recording's own "build" line says)

    def use_build(self, build):
        """The numbers of the build the game connected on (each connection's "build" line): {(side 's'/'c', number):
        name} for the names island_numbers knows, and the quick filter of the lines worth decoding (the rest aren't;
        others' mob moves alone are thousands a minute)."""
        self.build = build
        self.ops = {(side[0], op): name for (side, name), op in isn.for_build(build).items()}
        hexes = sorted({f"{op:x}" for _, op in self.ops}) or ["-"]
        self.wanted = re.compile(rb'"opcode": "0x(' + "|".join(hexes).encode() + rb')"')

    def missing(self):
        """The required numbers this build lacks (island_numbers.missing)."""
        return isn.missing(self.build)

    def poll(self):
        data = self.rest + self.f.read()
        lines = data.split(b"\n")
        self.rest = lines.pop()
        for line in lines:
            if line.startswith(b'{"kind": "build"'):
                try:
                    b = json.loads(line).get("build")
                    self.use_build(int(b, 16) if b else None)
                except (ValueError, TypeError):
                    pass
            elif line.startswith(b'{"kind": "message"') and self.wanted.search(line[:200]):
                try:
                    self.apply(json.loads(line))
                except (ValueError, struct.error, KeyError, IndexError):
                    pass
        return self

    def apply(self, r):
        op, c, t = int(r["opcode"], 16), r["direction"][0] == "c", r["time_ns"] / 1e9
        name = self.ops.get((r["direction"][0], op))   # (by the build's numbers: island_numbers)
        if name is None:
            return
        b = bytes.fromhex(r.get("body_hex", ""))
        self.last_t = t
        if c:
            if name in OWN_ACTIONS:
                self.mine.append((t, name, b))
                del self.mine[:-300]
            if name == "attack" and len(b) > 18:
                self.swing = (t, b[18] == 1)   # (the swing's own facing: 1 = left)
                ax, ay, _, hits = mp.attack(b)
                if hits:
                    self.hit = (t, ax, ay, hits[0][2], hits[0][3])   # (our and the mob's exact places at the hit)
                    self.hit_x[hits[0][0]] = hits[0][2]
            if name == "move":
                x, y, fh = ps.own_move(b)
                f = last_fragment(b, 24, 26)
                self.pos = (x, y, fh, t)
                self.vx, self.left = (f[2], f[5]) if f else (0, self.left)
            elif name == "mob_control_move":
                mob, x, y = mp.mob_move(b)
                f = last_fragment(b, 61, 63)
                if mob in self.mobs:
                    self.mobs[mob].update(x=x, y=y, t=t, vx=f[2] if f else 0, fh=f[4] if f else self.mobs[mob]["fh"])
            return
        if name == "set_field":
            if len(b) == 103:
                self.new_map(ps.map_id(b), t)
            elif len(b) > 1000:   # (the login's: the character's data; the map 72 bytes after the name)
                self.me = struct.unpack_from("<I", b, 162)[0]   # (the character id, just before the name)
                name = b[170:183].split(b"\0")[0].decode(errors="replace")
                self.name = name
                at = [struct.unpack_from("<I", b, o)[0] for o in (242, 247)]   # (242 on a new character's logins, 247
                self.new_map(next((m for m in at if m and terrain.has_map(m)), at[0]), t)   # on FastandFouri's, 21:3x)
                self.login_at = t
                n = 170   # (the stats follow the name as in the creation reply S 0x14: level +27, DEX +35, HP +41...)
                self.stats = {"level": b[n + 27], "dex": struct.unpack_from("<H", b, n + 35)[0],
                              "hp": struct.unpack_from("<I", b, n + 41)[0], "max_hp": struct.unpack_from("<I", b, n + 45)[0],
                              "mp": struct.unpack_from("<I", b, n + 49)[0], "max_mp": struct.unpack_from("<I", b, n + 53)[0],
                              "ap": struct.unpack_from("<H", b, n + 57)[0]}
                self.top_hp, self.levelups = max(self.stats["hp"], self.stats["max_hp"]), []
        elif name == "own_stat_changed":
            try:
                s = sp.stat_changed(b)
            except (ValueError, struct.error):
                return
            if "level" in s and s["level"] > self.stats.get("level", 0) and self.stats:
                self.levelups.append((t, s["level"]))
            elif "hp" in s and s["hp"] < self.stats.get("hp", 0):
                self.hurt.append((t, self.stats["hp"] - s["hp"]))
            self.stats.update({k: v for k, v in s.items() if k != "unlock"})
            self.top_hp = max(self.top_hp, self.stats.get("hp", 0), self.stats.get("max_hp", 0))
        elif name in ("mob_enter", "mob_control"):
            e = mp.mob_enter(b)
            if e and e[0]:   # (id 0: a misread, 15:58)
                mob, kind, x, y = e
                self.mobs[mob] = {"kind": kind, "x": x, "y": y, "t": t, "hp": 100, "vx": 0,
                                  "fh": struct.unpack_from("<H", b, 211)[0]}
        elif name == "mob_move":   # (a mob another player moves)
            mob, x, y, vx, fh = mp.mob_move_other(b)
            if mob in self.mobs:
                self.mobs[mob].update(x=x, y=y, t=t, vx=vx, fh=fh if fh else self.mobs[mob]["fh"])
        elif name == "mob_leave":
            mob, how = mp.mob_leave(b)
            gone = self.mobs.pop(mob, None)
            if how == 1:
                self.kills.append((t, mob))
                self.dead.append((t, self.hit_x.get(mob, self.mob_x(gone) if gone else None)))   # (its body stays a
                # moment; where our last hit found it is exact, its packet place up to ~60 px off: 4 swings at bodies, 18:29)
        elif name == "mob_hp":
            mob, hp = mp.mob_hp(b)
            if mob in self.mobs:
                self.mobs[mob]["hp"] = hp
        elif name == "drop_enter":
            d, mesos, what, owner, x, y, src = mp.drop_enter(b)
            self.drops[d] = {"mesos": mesos, "what": what, "owner": owner, "x": x, "y": y, "t": t}
        elif name == "drop_leave":
            self.drops.pop(mp.drop_leave(b)[0], None)
        elif name == "quest":
            self.quests.append((t, b))
        elif name == "npc_talk":   # (an NPC's dialog page: Shanks)
            self.npc_text.append((t, op, b))

    def new_map(self, m, t):
        self.map, self.map_at, self.mobs, self.drops, self.pos = m, t, {}, {}, None

    def x_now(self, walking=0, since=0.0):
        """Our x now: the last move message (its path ends as it's sent), walked on at WALK_PX_S in the direction held
        (-1, 0, 1) since max(that message, since)."""
        if self.pos is None:
            return None
        x, _, _, t = self.pos
        hit = self.hurt[-1][0] + 0.4 if self.hurt else 0.0   # (a hit's knockback: no walking for ~0.4 s; guessed on
        # through it, a jump went 67 px early into 10000020's 35 wall, 21:21:15)
        return x + walking * WALK_PX_S * max(0.0, min(0.7, time.time() - max(t, since, hit)))

    def mob_x(self, m):
        """A mob's x now: its last move, on at its velocity (its moves come every ~1.1 s)."""
        return m["x"] + m.get("vx", 0) * max(0.0, min(1.2, time.time() - m["t"]))

    def hp_share(self):
        return self.stats.get("hp", self.top_hp) / self.top_hp if self.top_hp else 1.0


TEMPLATES = os.path.join(KIT, "data", "templates")
SEE_PX = 450           # the screen is read this far to each side of us (the rest from the packets)
MOB_MATCH = 0.7
# Our name tag's picture, checked: mini-9 :5's (2026-12-04) was cut from a chat line, 191 x 12 px, and "found us" in the
# minimap's dark corner at 1.00; every look then said no mob was near, the screen's word overrode the packets' within
# SEE_PX, and the fight stood among snails taking their hits (owner: "why is the screen vision not working on this pc",
# "make sure the screenvision works on the pcs going forward"). A tag is 10-17 rows, a name of up to 12 letters wide,
# white text on dark; and it stands where the camera puts us.
TAG_W = (16, 130)      # a name tag's width (px): a cut outside it is something else (a chat line is wider)
TAG_STRIP_PX = 10      # learn_tag reads the column this far each side of us: narrower than the shortest name's tag (4
                       # letters, ~30 px), with room for the camera's few px off centre (6 on mini-9 :5)
TAG_OFF_PX = 120       # our tag found this far from the camera's place for us (the packets' x): not us, that look
TAG_RELEARN = 40       # looks in a row (~2 s) with the tag found away from us: it's a wrong picture, cut it again


def tag_ok(t):
    """Whether a picture can be our name tag: its size, some of it the text's pure white, most of it dark, and no row
    nearly all white (text never is; a window's frame is: mini-9 :5's bad cut was the minimap's dark map over its
    white bottom edge, 2026-12-04)."""
    if t is None or t.ndim != 2:
        return False
    h, w = t.shape
    white = t >= 245
    return (10 <= h <= 17 and TAG_W[0] <= w <= TAG_W[1] and 0.04 <= float(white.mean()) <= 0.6
            and float(white.mean(axis=1).max()) <= 0.6)


class Vision:
    """Where we and the mobs near us are on the screen, every tick (owner, 2026-11-27: "read packet and screen"): a
    mob's packet position is up to ~1 s old (its moves come every ~1.1 s and snails turn), and at 15:22 it put a snail
    on top of us that the video shows 60 px to our left. Us: our name tag (under our feet); mobs: their pictures
    (TEMPLATES/<kind>_<n>.png, facing right; mirrored too) in a band at our height. A screen px is a map px."""

    def __init__(self, gio, sr, name):
        import cv2
        import numpy as np
        self.cv2, self.np, self.gio, self.sr = cv2, np, gio, sr
        self.tag = cv2.imread(os.path.join(TEMPLATES, f"tag_{name}.png"), cv2.IMREAD_GRAYSCALE)
        if self.tag is not None and not tag_ok(self.tag):
            self.tag = None   # (a wrong picture kept from an earlier cut: cut again, learn_tag)
        self.off = 0      # looks in a row with the tag found away from where the camera puts us
        self.mobs = []
        for f in sorted(glob.glob(os.path.join(TEMPLATES, "*_*.png"))):
            if not os.path.basename(f).startswith("tag_"):
                t = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
                self.mobs += [t, cv2.flip(t, 1)]
        self.at = None   # our tag's last place (x, y)
        self.colour_only = set()   # (dx of the last look's mobs found only by the shell's colour)

    def learn_tag(self, st):
        """Our name tag's picture, cut from the screen where the camera puts us (a new character has none yet): the
        camera follows us and stops at the map's limits (VRLeft/VRRight), so our screen x is our map x minus
        clamp(x - 683, VRLeft, VRRight - 1366) (exact on the FM's map, 2026-11-27 19:3x); there the column under us
        holds the tag: 10-17 rows, nearly every pixel dark or white, some white (the text; dark hair has none)."""
        cv2, np = self.cv2, self.np
        st.poll()
        sx = self.camera_sx(st)
        if sx is None:
            return False
        hwnd = self.sr.GAME_HWND or self.sr.find_game_window()
        g = cv2.cvtColor(self.gio.capture(hwnd, self.sr.client_rect(hwnd)), cv2.COLOR_BGR2GRAY)
        # (TAG_STRIP_PX each side of us: was 25, and a short name's tag is narrower than 50 px: "Mini9A"'s 44 px never
        #  filled it, so no row under us passed and the minimap's edge was cut instead, mini-9 :5 2026-12-04; the
        #  owner's earlier names, 10-14 letters, were wide enough)
        strip = g[:700, max(0, sx - TAG_STRIP_PX):sx + TAG_STRIP_PX]
        # (the text is pure white, 255: a pale background, ~201 on the snail map, passed "> 200" and made the run too tall, 2026-11-28)
        ok = ((strip < 100) | (strip >= 245)).mean(axis=1) >= 0.9
        runs, cur = [], None
        for yy, v in enumerate(list(ok) + [False]):
            if v:
                cur = [yy, yy] if cur is None else [cur[0], yy]
            elif cur:
                if 10 <= cur[1] - cur[0] + 1 <= 17 and (strip[cur[0]:cur[1] + 1] >= 245).mean() > 0.06:
                    runs.append(cur)
                cur = None
        # (the lowest run that is a name tag (tag_ok): a chat line under us is a run too, and wider, mini-9 :5 2026-12-04)
        for a, b in reversed(runs):
            row = g[a:b + 1, max(0, sx - 100):sx + 100]
            good = (((row < 100) | (row >= 245)).mean(axis=0) >= 0.85)
            c = min(max(sx - max(0, sx - 100), 0), len(good) - 1)
            l, r = c, c
            while l > 0 and good[l - 1]:
                l -= 1
            while r < len(good) - 1 and good[r + 1]:
                r += 1
            x0 = max(0, sx - 100) + l
            cut = g[a:b + 1, x0:x0 + (r - l + 1)].copy()
            if tag_ok(cut):
                self.tag, self.off, self.at = cut, 0, None
                cv2.imwrite(os.path.join(TEMPLATES, f"tag_{st.name}.png"), self.tag)
                return True
        return False

    def camera_sx(self, st, x=None):
        """Our screen x where the camera puts us: it follows us and stops at the map's limits (VRLeft/VRRight), so
        it's our map x minus clamp(x - 683, VRLeft, VRRight - 1366). None without a place or the map's limits."""
        if x is None:
            x = st.pos[0] if st.pos is not None else None
        if x is None or st.map is None:
            return None
        info = terrain._image(st.map)["info"]
        if "VRLeft" not in info or "VRRight" not in info:
            return None
        return int(x - min(max(x - 683, info["VRLeft"]), info["VRRight"] - 1366))

    def look(self, expect_sx=None):
        """(our screen x, [dx of each mob on our height, nearest first]) or (None, None): None also when our tag is
        found more than TAG_OFF_PX from expect_sx (where the camera puts us, camera_sx): not us, so the screen has
        nothing to say this look and the packets decide (counted in self.off: the fight cuts the tag again)."""
        cv2, np = self.cv2, self.np
        hwnd = self.sr.GAME_HWND or self.sr.find_game_window()
        bgr = self.gio.capture(hwnd, self.sr.client_rect(hwnd))
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        self.gray = g
        if self.tag is None:
            return None, None
        h, w = g.shape
        if self.at:   # (near where it was: fast)
            x0, y0 = max(0, self.at[0] - 250), max(0, self.at[1] - 150)
            area = g[y0:min(700, self.at[1] + 150), x0:min(w, self.at[0] + 250 + self.tag.shape[1])]
        else:
            x0, y0, area = 0, 0, g[:700]
        r = cv2.matchTemplate(area, self.tag, cv2.TM_CCOEFF_NORMED)
        _, best, _, (bx, by) = cv2.minMaxLoc(r)
        if best < 0.8:
            self.at = None
            return None, None
        self.at = (x0 + bx, y0 + by)
        cx, feet = self.at[0] + self.tag.shape[1] // 2, self.at[1]
        if expect_sx is not None and abs(cx - expect_sx) > TAG_OFF_PX:
            self.at, self.off = None, self.off + 1
            return None, None
        self.off = 0
        bx0, bx1 = max(0, cx - SEE_PX), min(w, cx + SEE_PX)
        band = g[max(0, feet - 40):feet + 4, bx0:bx1]
        best_r = None
        for t in self.mobs:
            if band.shape[0] < t.shape[0] or band.shape[1] < t.shape[1]:
                continue
            m = cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED)
            best_r = m if best_r is None else np.maximum(best_r, m)
        found, colour_only = [], set()
        # (the snail's teal shell, by colour: found half hidden behind our legs, where the pictures scored 0.5-0.6,
        #  16:18; a dropped shell shows too: the caller leaves out what lies on a drop)
        hsv = cv2.cvtColor(bgr[max(0, feet - 40):feet + 2, bx0:bx1], cv2.COLOR_BGR2HSV)
        m = (hsv[..., 0] >= 80) & (hsv[..., 0] <= 100) & (hsv[..., 1] >= 110) & (hsv[..., 2] >= 30) & (hsv[..., 2] <= 190)
        col, run = m.sum(axis=0), None
        for i, c in enumerate(list(col) + [0]):
            if c >= 3:
                run = [i, i, c] if run is None else [run[0], i, run[2] + c]
            elif run is not None:
                if run[2] >= 60 and run[1] - run[0] >= 6:
                    found.append(bx0 + (run[0] + run[1]) // 2)
                    colour_only.add(found[-1])
                run = None
        if best_r is not None:
            ys, xs = np.where(best_r >= MOB_MATCH)
            tw = self.mobs[0].shape[1]
            for yy, xx in sorted(zip(ys, xs), key=lambda p: -best_r[p]):
                mx = bx0 + xx + tw // 2
                near = [a for a in found if abs(mx - a) <= 18]
                if not near:
                    found.append(mx)
                elif best_r[yy, xx] >= 0.75:
                    colour_only.difference_update(near)   # (the picture agrees: a mob, not a lone shell)
        self.colour_only = {m - cx for m in colour_only}
        return cx, sorted((m - cx for m in found), key=abs)

    def learn(self, dx):
        """A mob we just hit is dx px from us: if its picture there isn't known well yet, keep it (a mob's poses and
        frames differ; at most 40 pictures)."""
        cv2, np = self.cv2, self.np
        if self.at is None or len(self.mobs) >= 80 or not hasattr(self, "gray"):
            return False
        cx, feet = self.at[0] + self.tag.shape[1] // 2, self.at[1]
        th, tw = self.mobs[0].shape
        x0 = int(cx + dx - tw // 2 - 8)
        area = self.gray[max(0, feet - 34):feet + 2, max(0, x0):x0 + tw + 16]
        if area.shape[0] < th or area.shape[1] < tw:
            return False
        best, at = -1.0, (0, 0)
        for t in self.mobs:
            _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED))
            if v > best:
                best, at = v, loc
        if best >= 0.8 or best < 0.35:   # (known already, or nothing like a mob there)
            return False
        crop = area[at[1]:at[1] + th, at[0]:at[0] + tw].copy()
        n = len(glob.glob(os.path.join(TEMPLATES, "snail_*.png")))
        cv2.imwrite(os.path.join(TEMPLATES, f"snail_{n}.png"), cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR))
        self.mobs += [crop, cv2.flip(crop, 1)]
        return True


def join_owner_way(ter, way, mine, x, pid, px):
    """The owner's ledges to walk from here (platform mine, at x) to the portal (platform pid, at px).
    Standing on one of the owner's ledges (the first: a map just entered the owner's way): from it on, one platform at a time
    as the owner went (owner, 2026-11-29: "instead of going to top platform you should have just done one step at a
    time until portal"; 10000013, Victoria Road's thicket: joined at the owner's last ledge [3] by the planner's
    estimate, its own jumps toward platforms 2, 3 and 5 fell back onto 7 eight times in 43 s, hit by snails all the
    while; the owner walked 6 -> 5 -> 2 -> 3). Off the owner's ledges (a restart or a revive): joined where it's quickest
    from here, never back to its start (revived in Lith Harbor away from the ship, it walked left to the owner's
    first ledge), the rest by the owner's ledges after it."""
    ledges = [w["platform"] for w in way]
    if mine is not None and mine in ledges:   # (on one of the owner's ledges: on from it, every ledge after it)
        return way[ledges.index(mine):]
    cost = []
    for i, w in enumerate(way):
        path = ter.path((mine, x), (w["platform"], w["leave_x"])) if mine is not None else None
        # (time to it, then on along the owner's ledges after it to the portal: the way it will be walked)
        legs = [(w["platform"], w["leave_x"])] + [(v["platform"], v["leave_x"]) for v in way[i + 1:]] + [(pid, px)]
        rest = [ter.path(a, b) for a, b in zip(legs, legs[1:])]
        if path is not None and all(r is not None for r in rest):
            cost.append((ter.seconds(path) + sum(ter.seconds(r) for r in rest), i))
    return way[min(cost)[1]:] if cost else []


class Player:
    """Keys and clicks on the display, the owner's way (shop_reader's person-paced clicks, game_io's keys)."""

    def __init__(self, st):
        import game_io
        import shop_reader as sr
        self.gio, self.sr, self.st = game_io, sr, st
        sr.HUMAN = True
        self.facing, self.walking, self.keys, self.hold_since, self.stuck_now, self.watch = 1, 0, set(), {}, False, None
        self.attacking, self.tap_t = False, 0.0
        self.trace = os.environ.get("MM_TRACE") == "1"   # (each travel step's end in the log)
        self.log = lambda s: print(time.strftime("%H:%M:%S ") + s, flush=True)
        self.init_hands()
        for k in ("left", "right", "up", "down", "shift", "c"):   # (a run killed mid-hold left Right down in the X
            game_io.key_up(k)                                     #  server: Left then did nothing, 10000020 20:56)
        # Every key down and up, to see how a run pressed them (new-to-fm/input_review.py; owner, 2026-12-03: "check how
        # the inputs we gave were from all mouse and keyboard inputs")
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        self.keylog = open(os.path.join(ROOT, "logs", f"island-keys-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"), "a",
                           buffering=1)
        import signal   # (stopped: let go of the keys on the way out)
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))

    def init_hands(self, clock=time.time):
        """The steering's state (steer()): no game needed (tests/test_island_hands.py)."""
        self.clock, self.up_since, self.keylog = clock, {}, None
        self.wish, self.wish_t, self.wish_urgent, self.steering = 0, 0.0, False, False
        self.react, self.min_walk, self.gap, self.patience = human(REACT_S), human(MIN_WALK_S), human(REVERSE_GAP_S), \
            human(PATIENCE_S)
        self.c_gap, self.up_t, self.up_gap = human(C_REPEAT_S), 0.0, human(UP_GAP_S)

    def key_down(self, key):
        self.gio.key_down(key)
        if self.keylog:   # (with what we were doing: input_review.py keys tells the short presses apart by it)
            self.keylog.write(f'{{"t": {time.time():.3f}, "key": "{key}", "down": true, '
                              f'"doing": "{getattr(self, "doing", "")}"}}\n')

    def key_up(self, key):
        self.gio.key_up(key)
        if self.keylog:
            self.keylog.write(f'{{"t": {time.time():.3f}, "key": "{key}", "down": false, '
                              f'"doing": "{getattr(self, "doing", "")}"}}\n')

    def wait(self, s):
        end = time.time() + s
        while time.time() < end:
            self.st.poll()
            time.sleep(0.02)

    def tap(self, key, hold=0.08):
        """A press of about `hold`, a person's: never twice the same length, TAP_MIN_S at least."""
        self.key_down(key)
        self.wait(max(TAP_MIN_S, hold * random.uniform(0.85, 1.3)))
        self.key_up(key)
        self.up_since[key] = self.clock()

    def step(self, d, s, least=STEP_MIN_S, exact=False):
        """A short walk Left (-1) or Right (1) of about s seconds (a turn, a nudge to a drop), a person's: not sooner than
        REVERSE_GAP_S after the other arrow went up (REPRESS_GAP_S after this one), `least` at least."""
        key = KEY[d]
        self.only()
        ready = max(self.up_since.get(KEY[-d], -99.0) + self.gap, self.up_since.get(key, -99.0) + human(REPRESS_GAP_S))
        if ready > self.clock():
            self.wait(ready - self.clock())
        self.key_down(key)
        self.hold_since[key], self.facing = self.clock(), d
        self.wait(max(least, s if exact else s * random.uniform(0.9, 1.15)))   # (exact: where it stops matters)
        self.key_up(key)
        self.up_since[key], self.gap = self.clock(), human(REVERSE_GAP_S)

    def walk(self, d, s):
        """Hold Left (-1) or Right (1) for s seconds."""
        key = "right" if d > 0 else "left"
        self.key_down(key)
        self.walking, self.facing = d, d
        try:
            self.wait(s)
        finally:
            self.key_up(key)
            self.up_since[key] = self.clock()
            self.walking = 0

    def click(self, p):
        hwnd = self.sr.find_game_window()
        left, top, _, _ = self.sr.client_rect(hwnd)
        self.sr.click(hwnd, p[0] - left, p[1] - top)

    def sent(self, name, since):
        """Our own messages of this name (OWN_ACTIONS) since a time."""
        return [b for t, n, b in self.st.mine if n == name and t >= since]

    # ---- logic 3 ----
    def stat_window(self):
        """Where the Stat window's title bar (TEMPLATES/ui-stat.png) stands, display coordinates of its top-left, or None
        when it isn't open."""
        import cv2
        hwnd = self.sr.GAME_HWND or self.sr.find_game_window()
        rect = self.sr.client_rect(hwnd)
        g = cv2.cvtColor(self.gio.capture(hwnd, rect), cv2.COLOR_BGR2GRAY)
        bar = cv2.imread(os.path.join(TEMPLATES, "ui-stat.png"), cv2.IMREAD_GRAYSCALE)
        _, v, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(g, bar, cv2.TM_CCOEFF_NORMED))
        return (rect[0] + x, rect[1] + y) if v >= STAT_FOUND else None

    def ap_box(self):
        """Whether the "How many AP would you like to use for ...?" box is open (its question read mid-screen)."""
        hwnd = self.sr.GAME_HWND or self.sr.find_game_window()
        img = self.gio.capture(hwnd, self.sr.client_rect(hwnd))
        h, w = img.shape[:2]
        # (ocr_small, not ocr: no enlarging first; 0.4 s a look on mini-5 :11 against ocr's 1.3-1.7 s, the box's question
        #  sat 6.5-8.3 s before Enter; owner, 2026-12-06: "the wait ... to click yes is forever. shorten it")
        res, _ = self.sr.ocr_small(img[h // 4:3 * h // 4, w // 4:3 * w // 4])
        text = "".join(c for c in " ".join(t for _, t, _ in res or []).lower() if c.isalnum())
        return "howmany" in text or "wouldyouliketouse" in text

    def npc_button(self, which):
        """The display point of an NPC dialog's button (NPC_BUTTONS: "yes", "no", "ok", "next") found from its END CHAT
        button, or None when no NPC box is open."""
        import cv2
        hwnd = self.sr.GAME_HWND or self.sr.find_game_window()
        rect = self.sr.client_rect(hwnd)
        g = cv2.cvtColor(self.gio.capture(hwnd, rect), cv2.COLOR_BGR2GRAY)
        t = cv2.imread(os.path.join(TEMPLATES, "ui-npc-endchat.png"), cv2.IMREAD_GRAYSCALE)
        _, v, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(g, t, cv2.TM_CCOEFF_NORMED))
        if v < NPC_FOUND:
            return None
        dx, dy = NPC_BUTTONS[which]
        return rect[0] + x + dx, rect[1] + y + dy

    def level_up(self, level):
        """All AP to AP_STAT (HP), the owner's way: S (the Stat window), the HP row's all-AP button, then the "How many AP
        would you like to use for HP?" box, which holds all of them already: Enter (its OK). Steered by the packets
        (owner, 2026-11-29: "try to use packet as much as possible"): the AP to spend and whether it went in are the
        server's (S 0x7e, the stat change: AP 0), what we asked is our own C 0x13b (its stat mask: HP 0x800); up to 3
        tries while the server still says AP is left. The window is found by its title bar wherever this client keeps it
        (stat_window). True when the server says no AP is left."""
        st = self.st
        t0 = time.time() - 0.5
        opened = False
        for _ in range(3):
            st.poll()
            if not st.stats.get("ap"):
                break
            at = self.stat_window()
            if at is None:   # (S opens it; it may take a moment to draw)
                self.tap("s")
                opened = True
                for _ in range(10):
                    self.wait(0.2)
                    at = self.stat_window()
                    if at:
                        break
            if at is None:
                self.log(f"level {level}: the Stat window didn't show (S pressed)")
                continue
            t_click = time.time() - 0.1
            self.click((at[0] + HP_FROM_BAR[0], at[1] + HP_FROM_BAR[1]))
            # (Enter is the AP box's OK only once the box is up, or not at all when the click spent the AP itself: an
            #  Enter with no box opens the chat, and every key after it is typed there, work-1 :5 2026-12-03 15:46)
            box = False
            for _ in range(8):
                self.wait(0.25)
                if self.sent("ap_up", t_click):
                    break
                if self.ap_box():
                    box = True
                    break
            if box:
                self.tap("enter")   # (the box's OK: its number is all the AP already)
            elif not self.sent("ap_up", t_click):
                self.log(f"level {level}: the AP box didn't show after the HP button: no Enter")
                continue
            end = time.time() + 5   # (the server's answer through the tunnel)
            while time.time() < end and st.stats.get("ap"):
                self.wait(0.1)
        if opened and self.stat_window():
            self.tap("s")
        ap = self.sent("ap_up", t0)
        spent = [x for b in ap for x in sp.ap_spend(b)]
        left = st.stats.get("ap")
        self.log(f"level {level}: AP {spent if ap else 'NOT SENT'}; the server says AP {left} left" +
                 ("" if all(m == AP_STAT[2] for m, _ in spent) else f" (NOT {AP_STAT[0]}!)"))
        return not left

    def heal(self):
        t0, hp0 = time.time() - 0.2, self.st.stats.get("hp", 0)
        self.tap("1")
        self.wait(0.6)
        self.st.poll()
        # (our item message, or the server's HP up: the second stands for the first on a build whose use_item isn't
        #  placed, island_numbers.OPTIONAL)
        used = self.sent("use_item", t0) or self.st.stats.get("hp", 0) > hp0
        self.log(f"heal at {self.st.stats.get('hp')}/{self.st.top_hp}: {'Egg' if used else 'nothing used'}")
        return bool(used)

    def probe(self, seconds=PROBE_S):
        """A game build without island numbers (island_numbers.missing), with the proxy's RECORD_ALL on: a short spell of
        the messages place_numbers.py needs, made where the character stands (Snail Hunting Ground I after the route):
        swings with C (S mob_hp, mob_leave, drop_enter; C attack), steps both ways (C move, mob_control_move), Z (C
        pick_up, S drop_leave). No packets read: blind, as their numbers aren't known; swings at nothing are fine."""
        self.log(f"probe: {seconds:.0f} s of swings, steps and pick-ups for place_numbers.py")
        end, way = time.time() + seconds, "right"
        while time.time() < end:
            for _ in range(6):
                self.tap("c", human(0.12))
                self.wait(human(0.45))
            self.tap("z", human(0.1))
            self.hold(way, True)
            self.wait(human(0.8))
            self.hold(way, False)
            self.tap("z", human(0.1))
            way = "left" if way == "right" else "right"
        self.release_all()

    # ---- logic 2: a control loop, 20 times a second ----
    # (owner, 2026-11-27: "the attacking protocol should be somewhat more real time than one reaction every 0.5
    #  seconds. and it should be tuned well in terms of swinging that would hit and moving out of the way to not be
    #  damaged if possible"): every position is predicted between messages (ours every ~0.5 s, a mob's every ~1.1 s)
    #  from its last velocity; the owner was hurt with a snail 17 px away (median, 90% within 46), and hit them from
    #  36-85 px: attack in SWING, back off inside CONTACT.
    def hold(self, key, on):
        """Press (on) or let go of a key, kept down meanwhile. An arrow pressed here is the caller's (a travel step's, a
        pick-up's): the fight's own walking goes through steer()."""
        if key in ("left", "right"):
            self.steering = False
        self._hold(key, on)

    def _hold(self, key, on):
        now = self.clock()
        if on and key not in self.keys:
            self.key_down(key)
            self.keys.add(key)
            if key in ("left", "right"):
                self.hold_since[key] = now
                self.facing = 1 if key == "right" else -1
        elif not on and key in self.keys:
            if key in ("left", "right"):   # (never a flick: ARROW_MIN_S down at least, whoever lets go)
                left = self.hold_since.get(key, now) + ARROW_MIN_S - now
                if left > 0:
                    self.wait(left)
                self.patience = human(PATIENCE_S)
            self.key_up(key)
            self.keys.discard(key)
            self.up_since[key] = self.clock()

    def steer(self, d, urgent=False):
        """Walk the way the fight wants now (-1 left, 0 stand, 1 right), said at every look; the hands follow it a
        person's way: a new wish is acted on once it was wanted REACT_S (to stand: STOP_REACT_S; urgent: at once), an
        arrow once down stays down MIN_WALK_S (urgent: ARROW_MIN_S), and an arrow goes down REVERSE_GAP_S after the other
        went up (REPRESS_GAP_S after itself). Said again each tick (fight()) while it steers, so a let-go held back
        happens when its time comes; any other hold() or only() takes the arrows back."""
        now = self.clock()
        self.steering = True
        if d != self.wish:
            self.wish, self.wish_t = d, now
            self.react = human(STOP_REACT_S if d == 0 else REACT_S)
        self.wish_urgent = urgent
        cur = self.walk_dir()
        if cur == d:
            return
        if cur:   # (an arrow down: up first, to stand or to turn around)
            if now - self.hold_since.get(KEY[cur], now) < (ARROW_MIN_S if urgent else self.min_walk):
                return
            if not urgent and now - self.wish_t < self.react:
                return
            self._hold(KEY[cur], False)
            self.gap = human(REVERSE_GAP_S)
            return
        if now - self.wish_t < self.react:
            return
        if now < max(self.up_since.get(KEY[-d], -99.0) + self.gap, self.up_since.get(KEY[d], -99.0) + REPRESS_GAP_S[0]):
            return
        self._hold(KEY[d], True)
        self.min_walk = human(MIN_WALK_S)

    def stood_s(self):
        """How long no arrow has been down (since the last one went up)."""
        if self.walk_dir():
            return 0.0
        return self.clock() - max(self.up_since.get("left", -99.0), self.up_since.get("right", -99.0))

    def release_all(self):
        for k in list(self.keys):
            self.hold(k, False)

    def mob_near(self, px):
        """A mob on our height within px by the packets (the same rule to start a pick-up and to give it up)."""
        st = self.st
        return st.pos is not None and any(abs(st.mob_x(m) - st.pos[0]) < px and abs(m["y"] - st.pos[1]) <= 20
                                          for m in st.mobs.values())

    def watchdog(self, how):
        """Keys pressed and no position update for 3 s: Up, then Down, then a jump, each for a moment (once a stretch)."""
        st = self.st
        if st.pos is None or not self.keys and how == "walk":
            return False
        idle = time.time() - st.pos[3]
        tried = self.__dict__.setdefault("dog", [])
        if idle < 3.0:
            tried.clear()
            return False
        for k, hold in (("up", 0.8), ("down", 0.8), ("shift", 0.1)):
            if k not in tried:
                tried.append(k)
                self.log(f"no move for {idle:.0f} s ({how}): {k}")
                self.only()
                self.hold(k, True)
                self.wait(hold)
                self.only()
                return True
        return False

    def on_rope(self):
        """On a ladder or rope: its foothold says so (65520 and up), or there is none (a rope's moves carry none: stuck
        hanging on one, map 42, 20:00) and no ledge at our height while a rope or ladder of the map file passes here."""
        st = self.st
        if st.pos is None or st.map is None:
            return False
        x, y, fh = st.pos[0], st.pos[1], st.pos[2]
        if fh is not None:
            return fh >= 65520
        ter = terrain.terrain(st.map)
        if ter.platform_at(x, y, below=False, tol=3) is not None:
            return False
        return any(abs(lx - x) <= 8 and top - 10 <= y <= bottom + 10 for lx, top, bottom, _ in ter.ladders)

    def only(self, *keep):
        """Let go of every key but these (an action never carries another's keys: Up held from a climb grabbed the
        next rope, 2026-11-27 15:10)."""
        for k in list(self.keys):
            if k not in keep:
                self.hold(k, False)

    def facing_now(self):
        """Which way we face: the game's own word (the last move message's facing bit, or the last swing's) when it's
        newer than our last turn; else the way we last walked (owner, 2026-11-27 15:22: "i see you attacking literarily
        the wrong direction")."""
        st, last_key = self.st, max(self.hold_since.values(), default=0.0)
        cands = []
        if st.pos is not None:
            cands.append((st.pos[3], -1 if st.left else 1))
        if st.swing is not None:
            cands.append((st.swing[0], -1 if st.swing[1] else 1))
        if cands:
            t, f = max(cands)
            if t > last_key + 0.1:
                self.facing = f
        return self.facing

    def hide_minimap(self):
        """The minimap off (M, the owner's keys) if it's showing: pinned bottom right, it hid us and the mobs near us
        from the screen reading when the camera put us there (15:32). Found by its title bar (TEMPLATES/ui-minimap.png);
        True when it's off."""
        import cv2
        bar = cv2.imread(os.path.join(TEMPLATES, "ui-minimap.png"), cv2.IMREAD_GRAYSCALE)

        def showing():
            hwnd = self.sr.find_game_window()
            g = cv2.cvtColor(self.gio.capture(hwnd, self.sr.client_rect(hwnd)), cv2.COLOR_BGR2GRAY)
            return cv2.minMaxLoc(cv2.matchTemplate(g, bar, cv2.TM_CCOEFF_NORMED))[1] >= 0.8
        if not showing():
            return True
        self.tap("m", 0.08)
        self.wait(0.6)
        off = not showing()
        self.log(f"minimap {'hidden' if off else 'STILL SHOWING after M'}")
        return off

    def attack_tap(self, now):
        """Attack, held the owner's way: a held key repeats on a keyboard and the game swings again as each swing ends;
        our held key sends no repeats (one swing in 8.8 s held, 16:35), so a press each C_REPEAT_S from a swing's last
        part on (a swing each ~0.8 s), held C_HOLD_S (was every 0.1 s, held 0.04 s: ten alike a second)."""
        sw = self.st.swing   # (a press during a swing queues the next one: only from its last part, once the hit's
        if sw is not None and now < sw[0] + SWING_END_S:   # knockback shows: queued earlier it swung at a mob knocked out of
            return                                 # reach, 101-138 px, 17:33)
        if now - self.tap_t >= self.c_gap:
            self.tap_t, self.c_gap = now, human(C_REPEAT_S)
            self.key_down("c")
            time.sleep(human(C_HOLD_S))
            self.key_up("c")

    def busy(self, now):
        """In a swing: a turn pressed now is ignored by the game (and the next swings go the old way, 16:59), and a
        press only queues. A swing lasts ~0.75 s from its own message."""
        sw = self.st.swing
        return sw is not None and now < sw[0] + 0.62

    def turn(self, d):
        """Face d (-1 left, 1 right): a tap the game takes as a turn, a person's (step(): TURN_S, after the other arrow's
        REVERSE_GAP_S)."""
        self.step(d, human(TURN_S), least=TURN_S[0])
        self.hold_since[KEY[d]] = self.clock()
        self.facing = d

    def rope_y(self, now):
        """Our height on a rope now: the last move message, climbed on at CLIMB_PX_S while Up has been held."""
        st = self.st
        if "up" not in self.keys:
            return st.pos[1]
        return st.pos[1] - terrain.CLIMB_PX_S * max(0.0, min(0.7, now - max(st.pos[3], getattr(self, "rope_up_t", now))))

    def walk_dir(self):
        return 1 if "right" in self.keys else -1 if "left" in self.keys else 0

    def me_x(self):
        d = self.walk_dir()
        return self.st.x_now(d, self.hold_since.get("right" if d > 0 else "left", 0.0) if d else 0.0)

    def our_drops(self):
        """Every drop we may pick up: ours, nobody's, or anyone's once FFA_S has passed (owner, 2026-12-03: "lets have
        the logic to pick everything up"; was mesos only, 2026-11-28: shells, potions and the rest left)."""
        st, now = self.st, time.time()
        return [(d, v) for d, v in st.drops.items() if v["owner"] in (st.me, 0) or now - v["t"] > FFA_S]

    def fight(self, until_level=None, minutes=10.0, levelups=True, until_mesos=None):
        """Until the level (or the time). Committed actions, the owner's way (review of 15:14-15:16: re-deciding every
        50 ms held attack 0.05 s and reversed 68 times a minute; the owner holds attack ~1.6 s and reverses 0.4 a
        minute, and is hit 0.22 times a kill):
          attack: a mob on our height within ATTACK_PX in front: face it once, hold C while any is within reach in
                  front (each hit knocks it back), let go only when none is;
          approach: walk to the nearest mob on our platform, no turning back unless it's really on the other side;
          loot: our drop on our platform, no mob within 120 px;
          travel: otherwise the mob quickest to reach by the terrain, step by step (running jumps)."""
        st, end = self.st, time.time() + 60 * minutes
        self.keys, self.hold_since = set(), {}
        self.steering, self.wish = False, 0
        resting, no_egg, handled = False, False, len(st.levelups) - (1 if st.levelups and st.stats.get("ap") else 0)
        kills_seen, hurt_seen = len(st.kills), len(st.hurt)
        plan, plan_t, leg_t, leg_x0, jumped, settle = [], 0.0, 0.0, None, False, 0.0
        attack_t, none_since = None, None
        eyes = Vision(self.gio, self.sr, st.name)
        self.hide_minimap()   # (before our tag is cut: at map 40's start the column under us runs through the minimap,
        #                       whose bottom edge was cut as our tag on mini-9 :5, 2026-12-04)
        if eyes.tag is None:
            self.log(f"our name tag's picture: {'cut from the screen' if eyes.learn_tag(st) else 'NOT FOUND'}")
        seen_t, idle_t, learned_t, self.failed, backed_t, rope_t, tag_t = 0.0, 0.0, 0.0, {}, 0.0, None, 0.0
        swing_busy, swing_at, swing_seen, judged, self.swings, plan_target = 0.0, None, [], set(), [], None
        self.doing, seen_last, mine_last, last_judged, trail = "start", None, None, time.time(), []
        self.attacking, self.tap_t, creep_t, last_near = False, 0.0, 0.0, None
        self.miss_at, self.bad_spots, status_t = {}, {}, 0.0
        self.target, self.target_t, unseen_t = None, 0.0, None
        self.look_dt, self.look_at, self.lead, self.decided_at = LOOK_DT0, 0.0, ATTACK_LEAD_S, None
        ahead_hist, tgt_hist, tgt_of_hist = [], [], None   # (the screen's nearest in front, our target: (time, dx) a look)
        self.debug = open(os.path.join(ROOT, "logs", f"island-look-{time.strftime('%H%M%S')}.jsonl"), "w")
        try:
            while time.time() < end:
                time.sleep(TICK_S)
                st.poll()
                now = time.time()
                if self.steering:   # (the last wish again: a let-go held back for MIN_WALK_S happens when its time comes)
                    self.steer(self.wish, self.wish_urgent)
                while len(st.hurt) > hurt_seen:
                    hurt_seen += 1
                    self.log(f"hurt -{st.hurt[hurt_seen - 1][1]} HP ({st.stats.get('hp')}/{st.top_hp}), keys {sorted(self.keys)}, "
                             f"doing {self.doing}, screen {seen_last}")
                    self.log("   last 1.2 s (age, nearest 3 on screen, attack held, facing): " +
                             " ".join(f"{now - t:.1f}:{v}{'C' if c else ''}{'>' if f > 0 else '<'}" for t, v, c, f in trail[::2]))
                while len(st.kills) > kills_seen:
                    kills_seen += 1
                    self.log(f"killed (EXP {st.stats.get('exp')}, level {st.stats.get('level')}, HP {st.stats.get('hp')}/{st.top_hp})")
                if ((until_level and st.stats.get("level", 0) >= until_level) or
                        (until_mesos and st.stats.get("mesos", 0) >= until_mesos)) and len(st.levelups) <= handled \
                        and not self.our_drops() and not self.attacking:
                    return True
                if st.pos is None or st.map is None:
                    self.step(-1, human(TURN_S), least=TURN_S[0])   # (a move message tells us where we are)
                    self.wait(human((0.35, 0.6)))
                    continue
                ter = terrain.terrain(st.map)
                x, y, fh = self.me_x(), st.pos[1], st.pos[2]
                mine = ter.plat_of.get(fh)
                mine_last = mine if mine is not None else mine_last
                if mine is None and not fh:   # (the air when last told: landed since without a word, 15:27)
                    mine = ter.platform_at(x, y - 2)
                if not self.keys and mine is None and now - max(st.pos[3], idle_t) > 2.0:   # (where? a step: a fresh position)
                    idle_t = now
                    self.step(-1 if self.facing < 0 else 1, human(TURN_S), least=TURN_S[0])
                if self.on_rope() and not (plan and plan[0][0].startswith(("climb", "ropehop"))):
                    # (on a ladder or rope outside a climb: finish it upward; still on it after 4 s, jump off sideways.
                    #  15:43: the fight logic let go of Up near a ladder's top and left us hanging for 2.5 min)
                    if rope_t is None:
                        rope_t = now
                        self.only("up")
                        self.hold("up", True)
                    elif now - rope_t > 4.0:   # (Up didn't take us off it: down to its foot, never a jump off
                        self.only("down")       #  sideways, which flew past a ledge's end and fell, 19:54)
                        self.hold("down", True)
                        if now - rope_t > 9.0:
                            self.log(f"stuck on a ladder/rope at {st.pos[:2]}")
                            rope_t = None
                    continue
                rope_t = None
                if self.on_rope():
                    plan, leg_t, leg_x0, jumped, settle = self.travel_step(plan, mine, x, now, leg_t, leg_x0, jumped, settle)
                    continue   # (climbing: no fighting)
                level = []   # mobs on our height, any platform: (dx, id)
                for k, m in st.mobs.items():
                    mx = st.mob_x(m)
                    m["pid"] = ter.plat_of.get(m.get("fh"))
                    if m["pid"] is None:
                        m["pid"] = ter.platform_at(mx, m["y"] - 2)
                    if abs(m["y"] - y) <= SAME_HEIGHT_PX:
                        level.append((mx - x, k))
                level.sort(key=lambda v: abs(v[0]))
                if eyes.tag is None and now - tag_t > 1:   # (not learnt at the start, e.g. no position yet: again each second)
                    tag_t = now
                    if eyes.learn_tag(st):
                        self.log("our name tag's picture: cut from the screen")
                me_sx, seen = eyes.look(eyes.camera_sx(st, x))
                if self.decided_at is not None and st.swing is not None and st.swing[0] > self.decided_at:
                    lag = st.swing[0] - self.decided_at   # (the look that decided it to the swing's own message)
                    if lag < 0.6:
                        self.lead = min(max(0.75 * self.lead + 0.25 * lag, LEAD_S_RANGE[0]), LEAD_S_RANGE[1])
                    self.decided_at = None
                elif self.decided_at is not None and now - self.decided_at > 1.0:
                    self.decided_at = None   # (no swing came of it)
                t_look = time.time()
                if t_look - self.look_at < 2.0:   # (a gap between looks for something else, a loot or a turn: not their pace)
                    self.look_dt = 0.8 * self.look_dt + 0.2 * (t_look - self.look_at)
                self.look_at = t_look
                if eyes.off >= TAG_RELEARN:   # (the tag keeps turning up away from us: a wrong picture, cut again)
                    self.log(f"our name tag's picture: found {eyes.off} looks in a row away from us: cutting it again")
                    eyes.tag, eyes.off, tag_t = None, 0, 0.0
                seen_last = seen
                trail.append((now, tuple(int(d) for d in seen[:3]) if seen else None, self.attacking, self.facing))
                if seen is not None and self.debug:   # (the packets' prediction next to the screen, for comparison)
                    self.debug.write(json.dumps({"t": now, "screen": [int(d) for d in seen],
                                                 "packets": [round(d) for d, _ in level if abs(d) < SEE_PX],
                                                 "attacking": self.attacking}) + "\n")
                if now - status_t > 10:
                    status_t = now
                    self.log(f"status: {self.doing}, at {st.pos[:3]}, platform {mine}, screen {seen and [int(d) for d in seen[:4]]}, "
                             f"plan {[(h, round(bb[1])) for h, aa, bb, dd in plan[:3]]}, looks every {self.look_dt:.2f} s, "
                             f"swing lead {self.lead:.2f} s")
                del trail[:-25]
                pk_level = level
                if seen is not None:   # (a dropped shell looks like a snail: not within 18 px of a drop; and only where
                    drop_dx = [v["x"] - x for v in st.drops.values() if abs(v["y"] - y) <= 30]   # the packets know one)
                    dead_dx = [dx_ - x for t_, dx_ in st.dead[-6:] if dx_ is not None and now - t_ < 0.8]
                    seen = [d for d in seen if (d not in eyes.colour_only or all(abs(d - dd) > 18 for dd in drop_dx))
                            and all(abs(d - dd) > 30 for dd in dead_dx)   # (a dying snail: swung at, missed, 16:41)
                            and self.bad_spots.get(round((x + d) / 15), 0) < now
                            and self.bad_spots.get(round((x + d) / 15) - 1, 0) < now
                            and self.bad_spots.get(round((x + d) / 15) + 1, 0) < now
                            and any(abs(d - pd) < 150 for pd, _ in pk_level)]
                if seen is not None:   # (the screen's word near us: exact, now; the packets' beyond SEE_PX)
                    level = [(d, None) for d in seen] + [(d, k) for d, k in level if abs(d) > SEE_PX]
                    seen_t = now
                if st.hit and st.hit[0] > learned_t and now - st.hit[0] < 0.3:
                    learned_t = st.hit[0]
                    if eyes.learn(st.hit[3] - st.hit[1]):
                        self.log(f"learnt a mob picture ({len(eyes.mobs) // 2} now)")
                share = st.hp_share()
                if share <= HEAL_AT and not no_egg:
                    self.only()
                    attack_t = None
                    no_egg = not self.heal()
                    continue
                if share <= REST_AT and not resting:
                    resting = True
                    self.log(f"HP {st.stats.get('hp')}/{st.top_hp}: resting away from mobs")
                if resting and share >= REST_UNTIL:
                    resting = False
                    self.log("rested")
                if levelups and len(st.levelups) > handled and not (level and abs(level[0][0]) < 150):
                    self.only()
                    attack_t = None
                    _, lv = st.levelups[handled]
                    handled += 1
                    self.level_up(lv)
                    continue
                facing = self.facing_now()
                # --- one swing at a time, only at a mob the screen shows in reach (owner, 2026-11-27: "95% of attacks
                #     you make hit, you almost never take damage from a snail"; hits land 20-95 px ahead, median 66)
                # --- the owner's way: hold attack while the screen shows a mob in reach in front (each hit knocks it
                #     back: "hold down an attack and that will do knockback on the mob and will hit them before they
                #     hit you"); let go the moment none is (a kill's message comes at once)
                if st.swing and st.swing[0] > last_judged:   # (each swing the game sent: hit or not)
                    last_judged = st.swing[0]
                    hit = bool(st.hit and st.hit[0] >= st.swing[0] - 0.01)
                    self.swings.append((st.swing[0], hit, seen_last))
                    if not hit:
                        self.log(f"missed: the screen showed {seen_last}, facing {facing}")
                        tgt = [d for d in (seen_last or []) if 0 <= d * facing <= REACH_AHEAD]
                        if tgt:   # (twice missed at the same spot: not a mob we can hit there; 25 s of swings at +90, 17:08)
                            spot = round((x + min(tgt, key=abs)) / 15)
                            self.miss_at[spot] = self.miss_at.get(spot, 0) + 1
                            if self.miss_at[spot] >= 2:
                                self.bad_spots[spot] = now + 20
                                self.log(f"ignoring the spot at x {spot * 15} for 20 s")
                # (the screen can't see us: the packets' mobs, not none; blind, it never swung and took 35 HP, 2026-11-28)
                vis = seen if seen is not None else [d for d, _ in pk_level]
                front = min((d for d in (vis or []) if d * facing >= 0), key=abs, default=None)
                ahead_hist.append((now, front))
                del ahead_hist[:-8]
                if self.attacking:   # (start close, keep on further)
                    ahead = [d for d in (vis or []) if 0 <= d * facing <= REACH_AHEAD]
                elif front is None:
                    ahead = []
                else:
                    # The start by where the swing will be: the gap's closing (our walk its way, the target's own when it
                    # comes, or the screen's, whichever is more) over the measured lead, and a look early when the next
                    # would be too late (swing_now; the constants' note above STILL_REACH_PX)
                    tm_ = st.mobs.get(self.target)
                    come = abs(tm_.get("vx", 0)) if tm_ and tm_.get("vx", 0) * (st.mob_x(tm_) - x) < 0 else 0
                    closing = (WALK_PX_S if self.walk_dir() == facing else 0) + come
                    closing = max(closing, screen_closing(ahead_hist))
                    ahead = [front] if swing_now(abs(front), closing, self.lead, self.look_dt,
                                                 self.walk_dir() == 0) else []
                behind = [d for d in (vis or []) if 0 < -d * facing <= START_PX]
                if self.attacking:
                    if ahead:
                        self.attack_tap(now)
                        continue
                    if self.busy(now):   # (let the swing end before turning or walking)
                        continue
                    self.attacking = False
                    if behind:
                        self.turn(1 if behind[0] > 0 else -1)
                        self.doing = "turn"
                    continue
                if ahead:
                    plan = []
                    self.only("left", "right")   # (the arrow goes up as a person's does, walking into the swing: the
                    self.steer(0, urgent=True)    #  swing stops us at once; the owner walked in to 84 of 94 first hits)
                    self.attacking = True
                    self.decided_at = now
                    self.attack_tap(now)
                    self.doing = "attack"
                    continue
                if behind:
                    plan = []
                    if not self.busy(now):
                        self.turn(1 if behind[0] > 0 else -1)
                        self.wait(human((0.1, 0.2)))
                    self.doing = "turn"
                    continue
                if resting:   # (no seeking: keep away from them, swinging only at one that comes in reach)
                    close = [d for d, _ in level if abs(d) < 250]
                    away, edge = ((-1 if sum(close) > 0 else 1) if close else 0), False
                    if away and mine is not None:
                        p0 = ter.plats[mine]
                        if (away < 0 and x - p0["x0"] < 40) or (away > 0 and p0["x1"] - x < 40):
                            away, edge = 0, True   # (the platform's end: stand and defend)
                    self.only("left", "right")
                    self.steer(away, urgent=edge)
                    continue
                # --- a drop, nothing close: picked up before anything else, on any platform (owner, 2026-12-03: "go
                #     exactly where it is ... pick it up and then do something else. only time you don't pick it up is
                #     if there is a snail close to you you kill it first then go pick it up"; was: our platform only,
                #     300 px at most) ---
                if mine is not None and not (level and abs(level[0][0]) < 120) and not self.mob_near(LOOT_SAFE_PX + 10):
                    drops = sorted((abs(v["x"] - x) + abs(v["y"] - st.pos[1]), d, v) for d, v in self.our_drops())
                    if drops:
                        _, d, v = drops[0]
                        there = ter.platform_at(v["x"], v["y"] - 2)
                        self.only()
                        if there == mine or there is None or self.walk_to(there, v["x"], near=PICK_NEAR_PX, limit_s=20):
                            self.doing = 'loot'   # (before it: the key log's word for its keys; set after, they had the
                            self.loot(d, eyes)    #  last thing's, and the walk to the portals after the fight had "loot")
                        else:
                            st.drops.pop(d, None)   # (out of reach by the terrain: not tried again)
                            self.log(f"drop {d} at ({v['x']}, {v['y']}): couldn't get to its platform {there}")
                        self.doing = 'loot'
                        plan = []
                        continue
                if [d for d, _ in level if abs(d) <= START_PX]:   # (one in reach the screen didn't confirm: wait)
                    self.doing = 'wait-unconfirmed'
                    self.only("left", "right")
                    self.steer(0, urgent=True)
                    continue
                # --- one target, kept until it's gone, or another takes under 60% of the time to reach (owner: "you
                #     should be heading directly to another snail after each kill"; re-chosen each look it switched
                #     several times a second and walked back and forth, 18:13)
                if mine is not None and now >= settle and (self.target not in st.mobs or now - self.target_t > 1.0):
                    cur = self.route(ter, mine, x, self.target) if self.target in st.mobs else None
                    best = self.best_target(ter, mine, x, y)
                    if best and (cur is None or best[0] < 0.6 * cur[0]):
                        if best[2] != self.target:
                            self.log(f"target {best[2]}: {best[0]:.1f} s away" + (f" (was {cur[0]:.1f} s)" if cur else ""))
                        self.target, plan = best[2], best[1]
                        plan_t, leg_t, leg_x0, jumped = now, now, x, False
                    elif cur is not None and (not plan or plan[0][0] == "walk"):
                        if cur[1] and (not plan or (cur[1][0][0], cur[1][0][2]) != (plan[0][0], plan[0][2])):
                            # (a new first step: it starts here. Kept from the old one, a walk the other way read as
                            #  "passed" at once and the jump went from 63 px off its spot, mini-5 :8 09:44:15)
                            leg_t, leg_x0, jumped = now, x, False
                        plan = cur[1]
                    self.target_t = now
                tm = st.mobs.get(self.target)
                if tm is None or mine is None:
                    if not plan:
                        self.doing = "idle"
                        self.only("left", "right")
                        self.steer(0)
                        continue
                elif tm.get("pid") == mine:   # (on our platform: one walk to it, stop near only if it comes at us)
                    plan = []
                    d = st.mob_x(tm) - x
                    near_seen = [v for v in (seen or []) if abs(v - d) < 60]
                    if seen is not None and abs(d) < SEE_PX - 50 and not near_seen:
                        unseen_t = unseen_t or now
                        if now - unseen_t > 1.5 and now - tm["t"] > 2.5:   # (not on the screen where it should be AND
                            # no word of it for 2.5 s: a ghost; fresh packets mean the screen missed it: kept. Skipped
                            # 15 s and taken again as it ran out, it switched back and forth, 19:47)
                            self.skip = getattr(self, "skip", {})
                            self.skip[self.target] = now + 60
                            self.log(f"target {self.target}: not on the screen and no word for {now - tm['t']:.0f} s: "
                                     "a ghost, skipped 60 s")
                            self.target, unseen_t = None, None
                            continue
                    else:
                        unseen_t = None
                    if near_seen:
                        d = min(near_seen, key=lambda v: abs(v - d))   # (the screen's exact place for it)
                    # (one walk to it, the owner's way, decided by what it does, not by each look: whether it comes at
                    #  us is its own last move's (vx toward us), and a stop or a start holds by steer()'s pace. Was: each
                    #  look walked or stood by the screen's "it came 4 px nearer", a few px of jitter apart, and the stop
                    #  at 100 px (140 walking) flipped at its edge: 19 ways a minute, mini-4 :8 2026-12-03)
                    toward = 1 if d > 0 else -1
                    self.only("left", "right")
                    walking = self.walk_dir() == toward
                    if tgt_of_hist != self.target:
                        tgt_hist, tgt_of_hist = [], self.target
                    tgt_hist.append((now, d if near_seen else None))
                    del tgt_hist[:-8]
                    vx = tm.get("vx", 0)
                    seen_come = screen_closing(tgt_hist)
                    if not walking and vx * toward >= 0 and seen_come >= 15:
                        vx = -seen_come * toward   # (standing, the screen sees it come though its packets don't: let it)
                    go = approach_go(d, vx, walking, self.stood_s(), self.patience)
                    self.doing = "approach" if go else "await"
                    self.steer(toward if go else 0)
                    continue
                if not plan:
                    self.doing = "idle"
                    self.only("left", "right")
                    self.steer(0)
                    continue
                self.doing = "travel " + plan[0][0]
                plan, leg_t, leg_x0, jumped, settle = self.travel_step(plan, mine, x, now, leg_t, leg_x0, jumped, settle)
            return False
        finally:
            self.release_all()

    def travel_step(self, plan, mine, x, now, leg_t, leg_x0, jumped, settle):
        out = self._travel_step(plan, mine, x, now, leg_t, leg_x0, jumped, settle)
        if self.trace and plan and (not out[0] or out[0][0] != plan[0]):   # (each step's end, where we were)
            st = self.st
            self.log(f"  step {plan[0][0]} {plan[0][1][0]}:{plan[0][1][1]:.0f} -> {plan[0][2][0]}:{plan[0][2][1]:.0f} ended "
                     f"at {st.pos[:3] if st.pos else None} (platform {mine}), keys {sorted(self.keys)}")
        return out

    def _travel_step(self, plan, mine, x, now, leg_t, leg_x0, jumped, settle):
        m_wait = self.__dict__.setdefault("landing_wait", {})
        """One tick of the plan's first step. Walks stop at their spot or once past it (no turning back); a walk to a
        jump's take-off jumps on the run when 30 px short of it."""
        st = self.st
        how, a, b, detail = plan[0]
        if self.on_rope() and not how.startswith(("climb", "ropehop")):   # (still on the rope: the climb isn't over,
            self.only("up")   # whatever the last foothold said; a step from a rope leapt off it sideways and fell, 19:54)
            self.hold("up", True)
            return plan, now, x, jumped, settle
        if how == "walk":
            if mine is not None and mine != b[0]:
                return [], now, x, False, settle
            dx = b[1] - x
            nxt = plan[1][0] if len(plan) > 1 else None
            d = 1 if dx > 0 else -1
            jd = plan[1][3] if nxt == "jump" else plan[1][3][0] if nxt == "ropehop" else 0
            if jd:
                sgn = 1 if jd > 0 else -1
                kj = KEY[sgn]
                ahead = (b[1] - x) * sgn   # (the run there is left to the take-off: below 0 if we passed it)
                if kj in self.keys and ahead < 0 and mine == plan[1][1][0]:
                    # Running its way past the take-off, still on its ledge (landed running from the step below, map 40's
                    # stairs: 90 px ledges 60 px apart): jump now, on the run. Was: back to the take-off, turned, and
                    # jumped with the turn's momentum (mini-5 :8 2026-12-04 09:39:08: at -102 px/s, fell back on 5).
                    self.only(kj)
                    self.tap("shift", 0.1)
                    self.jump_t = time.time()
                    if nxt == "ropehop":
                        self.hold("up", True)
                        self.rope_off_t = 0.0
                        return plan[1:], time.time(), x, True, settle
                    return plan[2:] if len(plan) > 2 and plan[1][2][0] == mine else plan[1:], time.time(), x, True, settle
                if kj not in self.keys and ahead < terrain.RUN_UP_PX + 30:
                    # Standing (or walking the other way) with the take-off behind us or too near for a run-up: first one
                    # walk back to where a run at it starts, then the run and the jump; only where the ledge has room for
                    # a whole run-up, SLIDE_PX and more short of its back end. Was: on to the take-off, backed up, ran again
                    # (two turns in a second). On map 40's 90 px stairs there's no such room: walked back to 10 px from
                    # the back end, it slid off it and fell a step (mini-5 :9, 2026-12-04 10:48:29).
                    p0 = terrain.terrain(st.map).plats[plan[1][1][0]]
                    tx = max(p0["x0"] + 30, min(p0["x1"] - 30, b[1] - sgn * (terrain.RUN_UP_PX + 40)))
                    if (b[1] - tx) * sgn >= terrain.RUN_UP_PX + 10 and (b[1] - tx) * sgn > ahead + 15:
                        self.only()
                        return [("walk", a, (b[0], tx), None)] + plan, now, x, False, settle
            if jd and abs(dx) <= 30 and jd * d >= 0:   # (sideways jumps and rope hops only: a straight-up one taken
                # "on the run" leapt off a small ledge, map 41, 19:58)
                if self.failed.get((plan[1][1][0], plan[1][2][0], nxt), 0) >= 10:   # (failed twice: a run-up first)
                    self.only()
                    self.hold("right" if jd < 0 else "left", True)
                    self.wait(0.35)
                    self.log(f"jump to platform {plan[1][2][0]} with a run-up")
                kj = "right" if jd > 0 else "left"   # (running toward it this long: the distance since the leg began
                ran = (now - self.hold_since.get(kj, now)) * WALK_PX_S if kj in self.keys else 0   # restarted at every
                # re-plan and ledge, and it backed up before jumps it was already running at, 21:0x)
                if jd and ran < terrain.RUN_UP_PX:   # (a sideways jump needs ~45 px of running: back up, then run)
                    p0 = terrain.terrain(st.map).plats[plan[1][1][0]]
                    room = (x - p0["x0"]) if jd > 0 else (p0["x1"] - x)   # (never off the back end: a back-up left
                    back_s = min((terrain.RUN_UP_PX + 10 - abs(dx)) / WALK_PX_S, (room - 10) / WALK_PX_S)   # 10000013's
                    self.only()   # 90 px step 2 at its left end and fell to 5, 2026-11-28 19:38)
                    if back_s > 0.05:
                        self.hold("right" if jd < 0 else "left", True)
                        self.wait(back_s)
                        self.only()
                    # (where the back-up really ended: the move message sent as we stop; guessed on from the one before
                    #  it, the run-up "reached" the take-off 33 px early and the jump fell short, 10000013, 19:02:53)
                    t_stop = time.time()
                    while time.time() - t_stop < 0.8 and st.pos[3] < t_stop:
                        self.wait(0.03)
                # (to the take-off itself, 12 px from the ledge's end, on the run too: jumping as soon as it was within
                #  30 px left from 40 px inside platform 13 on map 40 and fell short; owner, 2026-11-28: "jump when near
                #  top ledge end not in the middle of it")
                self.only("right" if jd > 0 else "left")
                self.hold("right" if jd > 0 else "left", True)
                t_run = time.time()
                while time.time() - t_run < 1.5 and (b[1] - self.me_x()) * jd > 4:
                    self.wait(0.01)
                self.hold("right" if jd > 0 else "left", True)
                self.tap("shift", 0.1)
                self.jump_t = time.time()
                # (the jump's own clock from now: from the tick's start, the run to the take-off (up to 1.5 s) ate its
                #  1.8 s, and it was given up in the air, "didn't land", keys let go: up and down again, mini-5 :9 10:48:35)
                if nxt == "ropehop":   # (Up held in the air: caught as we pass its line, the owner's way)
                    self.hold("up", True)
                    self.rope_off_t = 0.0
                    return plan[1:], time.time(), x, True, settle
                return plan[2:] if len(plan) > 2 and plan[1][2][0] == mine else plan[1:], time.time(), x, True, settle
            fk = self.fall_kind(terrain.terrain(st.map), plan[1:]) if nxt == "fall" else None
            if fk == "jump" and plan[1][3] * d > 0 and KEY[d] in self.keys and \
                    now - self.hold_since.get(KEY[d], now) > 0.2 and dx * d <= terrain.TAKE_OFF_PX + 6:
                self.tap("shift", 0.1)   # (off the end with a running jump: the arrow stays down through it)
                self.jump_t = time.time()
                return plan[1:], time.time(), x, True, settle
            precise = LADDER_GRAB_PX - 4 if nxt in ("climb", "climb_down") else 8 if nxt == "jump" else 12
            stop_at = precise
            if nxt == "jump" and KEY[d] in self.keys and now - self.hold_since.get(KEY[d], now) > 0.2:
                stop_at = SLIDE_PX   # (a take-off, at full speed: let go the slide early; at 8 px it slid on to 19 px
                #                      past a straight-up jump's spot and the jump missed, mini-5 :8 09:47:12)
            if nxt in ("jump", "climb", "climb_down") and stop_at < abs(dx) <= stop_at + TICK_WALK_PX:
                # The spot within one tick's walk: the rest watched closely, let go on the spot. The tick (0.2-0.5 s,
                # 30-75 px at walking speed) let it pass a straight-up jump's spot by a tick and slide off the ledge's end
                # (mini-10 :9, 2026-12-17 18:46, map 40: 12 -> 13 at x 2331, 12's end 48 px on at 2379; right held
                # 0.73 s from the rope at 2270, it fell to 15, three times in 30 s; owner: "on the platform above the
                # middle right you don't jump to the second platform to get to the snails. fix it")
                self.only(KEY[d])   # (from a stand too: one tick's walk from the spot, the walk starts here)
                self.hold(KEY[d], True)
                t_end = time.time() + (abs(dx) - stop_at) / WALK_PX_S + 0.1   # (a cap: the walk's own time)
                while time.time() < t_end and (b[1] - self.me_x()) * d > stop_at:
                    self.wait(0.01)
                x = self.me_x()
                dx = b[1] - x
            passed = leg_x0 is not None and (b[1] - leg_x0) * dx < 0
            if abs(dx) <= stop_at or passed:
                # The next step on the same way (a walk further on, a fall off the end): the arrow stays down. Let go and
                # pressed again a moment later was a stutter at each step's end (20 in the travel of mini-5 :8's run).
                on = precise >= 10 and len(plan) > 1 and (
                    (nxt == "walk" and (plan[1][2][1] - x) * d > 12) or
                    (nxt == "fall" and fk != "slow" and (plan[1][3] or 0) * d > 0))   # ("slow": let go 12 px short)
                self.only(KEY[d]) if on else self.only()
                return plan[1:], now, x, False, now + (0.35 if precise < 10 and not on else 0.0)
            self.only("right" if d > 0 else "left")
            self.hold("right" if d > 0 else "left", True)
            return plan, leg_t, leg_x0 if leg_x0 is not None else x, jumped, settle
        if now < settle:
            return plan, leg_t, leg_x0, jumped, settle
        if mine is not None and mine not in (a[0], b[0]) and not jumped:   # (a step from the wrong platform: plan again)
            self.only()
            return [], now, x, False, settle
        if how == "jump" and not jumped and b[0] is not None:   # (a mob where we'd land: let it go first, 18:24)
            ter = terrain.terrain(st.map)
            there = [m for m in st.mobs.values() if m.get("pid") == b[0] and abs(st.mob_x(m) - b[1]) < 70]
            if there and m_wait.setdefault(b, now) > now - 3.0:
                self.only()
                self.doing = "wait landing"
                return plan, leg_t, leg_x0, jumped, settle
            if there:
                self.skip = getattr(self, "skip", {})
                self.skip[self.target] = now + 10
                m_wait.pop(b, None)
                self.only()
                return [], now, x, False, settle
            m_wait.pop(b, None)
        grab = 8 if how == "climb" and detail[2] > terrain.GRAB_PX else LADDER_GRAB_PX   # (a foot above the floor: a jump
        if how in ("climb", "climb_down") and mine is not None and mine == a[0] and abs(st.pos[0] - a[1]) > grab:  # to it)
            tries = self.__dict__.setdefault("align", {})
            key = (a, st.pos[3])   # (taps since the last position update)
            tries[key] = tries.get(key, 0) + 1
            if tries[key] <= 1:   # (one step of its distance, not up to 3 taps of 0.04-0.05 s: the owner's "fidget")
                self.only()
                self.stand_at(a[1], grab - 2)
                return plan, leg_t, leg_x0, jumped, time.time() + human((0.1, 0.2))
            # (no word of a move since: already hanging on it, motionless, so the game sends nothing; steps do nothing
            #  there; climb: Up or Down, map 42, 20:01)
        if self.watchdog(how):
            return plan, now, x, False, settle
        if mine == b[0] and now - leg_t > 0.2 and (how != "ropehop" or (
                st.pos[2] not in (0, None) and st.pos[2] < 65500 and terrain.terrain(st.map).plat_of.get(st.pos[2]) == b[0])):
            # Landed from a sideways jump with more of the same way next (a walk on that way, or one to the next jump
            # that way: stairs): the arrow stays down, the run goes on into the next jump. Let go on landing, the next
            # step stood, turned back for a run-up, or pressed again (map 40's stairs, mini-5 :8 and :9 2026-12-04).
            sgn = (1 if detail > 0 else -1) if (how == "jump" and detail) or (
                how == "fall" and self.fall_kind(terrain.terrain(st.map), plan) != "slow") else 0
            n1 = plan[1] if len(plan) > 1 else None
            n2 = plan[2] if len(plan) > 2 else None
            on = sgn and n1 is not None and n1[0] == "walk" and (
                (n1[2][1] - x) * sgn > 0 or (n2 is not None and n2[0] == "jump" and n2[3] and n2[3] * sgn > 0))
            self.only(KEY[sgn]) if on else self.only()
            return plan[1:], now, x, False, settle
        if how in ("jump", "ropehop") and jumped and (how == "ropehop" or detail) and st.pos[3] > getattr(self, "jump_t", 0) + 0.1 \
                and st.pos[2] not in (0, None) and st.pos[2] < 65500 and terrain.terrain(st.map).plat_of.get(st.pos[2]) == a[0] \
                and now - getattr(self, "jump_t", 0) > 0.4:
            self.tap("shift", 0.1)   # (still on the take-off ledge after the jump: the game ignored it, a hit's stun at
            self.jump_t = time.time()   # the moment, 10000012 21:20:40; walked on, it went off the end. Again.)
            leg_t = self.jump_t   # (and its own time to land: the first's, run out in the air, gave it up as it landed,
            #                       mini-5 :9 10000013 11:05:45)
        limit = (abs(detail[1] - detail[0]) / terrain.CLIMB_PX_S + 3.0) if how.startswith("climb") else \
            4.0 if how == "ropehop" else 1.8
        if now - leg_t > limit and how in ("jump", "fall", "drop") and now - leg_t < limit + 1.5 and (
                mine is None or st.pos is None or now - st.pos[3] > 0.35):
            return plan, leg_t, leg_x0, jumped, settle   # (in the air, or no word since: the landing's message may be on
            #  its way. Judged on one from before it, a jump that landed was given up, keys let go: 10000013, 11:05:45)
        if now - leg_t > limit:
            k = (a[0], b[0], how)
            self.failed[k] = self.failed.get(k, 0) + 5   # (tried less: +5 s each failure)
            self.log(f"{how} to platform {b[0]} didn't land (on {mine}, at {st.pos[:3]}): planning again")
            self.only()
            return [], now, x, False, settle
        if how == "jump" and not jumped and not detail:   # (straight up: standing still, no arrow held)
            self.only()
            if not self.stand_at(a[1], 8):   # (from where we really stopped: 19 px past the spot it missed, 09:47:12)
                self.log(f"jump to platform {b[0]}: not on its spot ({st.pos[0]} for {a[1]:.0f}): jumping anyway")
            self.wait(human((0.08, 0.16)))
            self.tap("shift", 0.1)
            return plan, time.time(), leg_x0, True, settle
        if how == "jump" and not jumped:
            if detail and self.failed.get((a[0], b[0], how), 0) >= 10:   # (failed twice: a run-up, then jump on the run)
                self.only()
                self.hold("right" if detail < 0 else "left", True)
                self.wait(0.35)
                self.only()
                self.hold("right" if detail > 0 else "left", True)
                self.wait(0.3)
                self.tap("shift", 0.1)
                self.log(f"jump to platform {b[0]} with a run-up")
                return plan, time.time(), x, True, settle
            if detail:
                self.only("right" if detail > 0 else "left")
                self.hold("right" if detail > 0 else "left", True)
            self.tap("shift", 0.1)
            jumped = True
        elif how == "fall":
            sgn = 1 if detail > 0 else -1
            if not jumped and self.fall_kind(terrain.terrain(st.map), plan) == "slow":
                # (off at a crawl: the slide of the arrow let go 12 px short takes us off; stopped short of it, a tap)
                if mine == a[0] and self.stood_s() > 0.3 and now - getattr(self, "fall_tap_t", 0.0) > 0.6:
                    self.only()
                    self.tap(KEY[sgn], 0.06)
                    self.fall_tap_t = time.time()
            else:   # (walked off, or a jump off the end, in the air: the arrow its way)
                self.only(KEY[sgn])
                self.hold(KEY[sgn], True)
        elif how == "ropehop" and not jumped:   # (at the take-off standing: a run at it from a step back)
            self.only()
            self.hold("right" if detail[0] < 0 else "left", True)
            self.wait(0.35)
            self.only()
            self.hold("right" if detail[0] > 0 else "left", True)
            self.wait(0.3)
            self.tap("shift", 0.1)
            self.jump_t = time.time()
            self.hold("up", True)
            self.rope_off_t = 0.0
            jumped = True
        elif how == "ropehop" and self.on_rope() and self.rope_y(now) > max(
                (terrain.terrain(st.map).y_at(*b) or 99999) - ROPE_OFF_ABOVE, detail[2] + 25):
            if "up" not in self.keys or self.keys - {"up"}:
                self.only()
                self.hold("up", True)
                self.rope_up_t = now   # (caught low: up the rope first; off it from 31 px under 34's top it fell short
            #  onto 27, the owner went up to 66 px over it, 21:21:27: "go a little higher then jump")
        elif how == "ropehop" and self.on_rope() and now - getattr(self, "rope_off_t", 0.0) > 1.0:
            self.only()   # (caught, high enough: let go of Up, the arrow toward the far ledge, and jump)
            self.hold("right" if detail[0] > 0 else "left", True)
            self.wait(0.05)
            self.tap("shift", 0.1)
            self.rope_off_t = now
        elif how == "drop" and not jumped:
            self.only()
            self.hold("down", True)
            self.tap("shift", 0.1)
            self.hold("down", False)
            jumped = True
        elif how == "climb":
            self.only("up")
            self.hold("up", True)
            if detail[2] > terrain.GRAB_PX and not jumped:   # (its foot above the floor: jump onto it)
                self.wait(0.05)
                self.tap("shift", 0.1)
                jumped = True
        elif how == "climb_down":
            self.only("down")
            self.hold("down", True)
        return plan, leg_t, leg_x0, jumped, settle

    def route(self, ter, mine, x, mob):
        """(seconds, steps) to a mob by the terrain, or None."""
        m = self.st.mobs.get(mob)
        if m is None or m.get("pid") is None:
            return None
        path = ter.path((mine, x), (m["pid"], self.st.mob_x(m)), getattr(self, "failed", None))
        return None if path is None else (ter.seconds(path), path)

    def best_target(self, ter, mine, x, y):
        """(seconds, steps, mob) of the mob quickest to reach, of the 10 nearest as the crow flies."""
        st = self.st
        skip = getattr(self, "skip", {})
        cands = sorted((k for k, m in st.mobs.items() if skip.get(k, 0) < time.time()),
                       key=lambda k: abs(st.mob_x(st.mobs[k]) - x) + 2 * abs(st.mobs[k]["y"] - y))[:10]
        best = None
        for k in cands:
            r = self.route(ter, mine, x, k)
            if r and (best is None or r[0] < best[0]):
                best = (r[0], r[1], k)
        return best

    def plan_to_mob(self, ter, mine, x, y):
        """The path to the mob quickest to reach (of the 8 nearest as the crow flies): its steps, its id."""
        st = self.st
        skip = getattr(self, "skip", {})
        cands = sorted(((k, m) for k, m in st.mobs.items() if skip.get(k, 0) < time.time()),
                       key=lambda km: abs(st.mob_x(km[1]) - x) + 2 * abs(km[1]["y"] - y))[:8]
        best = None
        for k, m in cands:
            if m.get("pid") is None:
                continue
            path = ter.path((mine, x), (m["pid"], st.mob_x(m)), getattr(self, "failed", None))
            if path is not None:
                secs = ter.seconds(path)
                if best is None or secs < best[0]:
                    best = (secs, path, k)
        return (best[1], best[2]) if best else ([], None)

    def stood(self, since=0.0, wait_s=1.5):
        """Wait up to wait_s for our move message that ends standing (its last fragment STOP_VX or slower), received after
        `since` (time.time()): the client's own word on where we stopped. At once when the last one already does. True
        when it came."""
        st, end = self.st, time.time() + wait_s
        while True:
            if st.pos and st.pos[3] > since and abs(st.vx) <= STOP_VX:
                return True
            if time.time() >= end:
                return False
            self.wait(0.03)

    def fall_kind(self, ter, plan):
        """How to go off a ledge's end for plan[0], a fall ("fall", (a, end x), (b, x), side):
          "jump": a running jump off the end (owner, 2026-12-04, on the way to a portal by a higher ledge: "make sure you
                  jump to get more distance. you aren't jumping"): where the ledge below has room for the jump's carry
                  (TAKE_OFF_PX before the end, JUMP_V up against GRAVITY, down onto it, at WALK_PX_S), 40 px to spare,
                  the next step walks on that way past where it lands, and no other ledge is in the arc;
          "slow": off at a crawl, the arrow let go before the end: the ledge below too short for even a walk's carry (a
                  walk off 10000013's 4 at full speed flew past its 90 px ledge 2 to the floor, mini-5 :9 11:05:59);
          "walk": walked off, as before."""
        _, (pa, xe), (pb, xl), side = plan[0]
        side = 1 if side > 0 else -1
        ya, yb = ter.y_at(pa, xe), ter.y_at(pb, xl)
        if ya is None or yb is None or yb <= ya:
            return "walk"
        dy, P = yb - ya, ter.plats[pb]
        room = ((P["x1"] if side > 0 else P["x0"]) - xe) * side   # (the ledge below, past the end, our way)
        if WALK_PX_S * (2 * dy / terrain.GRAVITY) ** 0.5 + 20 > room:
            return "slow"
        nxt = plan[1] if len(plan) > 1 else None
        land = ter.arc_landing(pa, xe - side * terrain.TAKE_OFF_PX, side)   # (where the jump's own arc comes down)
        if land is None or land[0] != pb or not P["x0"] + 15 <= land[1] <= P["x1"] - 15 or nxt is None or \
                nxt[0] != "walk" or (nxt[2][1] - land[1]) * side < 30:
            return "walk"   # (onto another ledge, past this one's end, or the walk after it not on beyond it)
        return "jump"

    def stand_at(self, tx, tol):
        """Stand within tol px of x tx, a person's way: where we stopped by the client's own stop message, then one step of
        the distance (a hold of it at WALK_PX_S, STEP_MIN_S at least), looked at again, a second only if still off. Never
        a string of taps (owner, 2026-11-28: "you fidget too much there"; 3 taps of 0.04-0.05 s at each ladder). True
        when within tol."""
        st = self.st
        for _ in range(2):
            self.stood(wait_s=1.0)
            dx = tx - st.pos[0]
            if abs(dx) <= tol:
                return True
            self.step(1 if dx > 0 else -1, abs(dx) / WALK_PX_S, exact=True)
            self.stood(since=time.time())
        return abs(tx - st.pos[0]) <= tol

    def loot(self, drop, eyes=None):
        """Stop on the drop and Z, the owner's way: each walk to it a timed hold for its distance (WALK_PX_S), so it
        stops on it whatever our position reads; where we stopped from the move message the game sends as we stop;
        within PICK_NEAR_PX, Z held Z_HOLD_S (3 at most), else a timed nudge again, LOOT_PASSES at most. Was (5b78be4) a
        walk over it with Z held: the game picks up only standing (4 crossings, "pick-ups sent 0"), and stopping by our
        position, read ~0.5 s late, overshot it 50 px each way (owner, 2026-12-03: "i see you walking way past the item
        then walking back way past the item"; AcornHazel on work-1 :5 left 14 of 17). Given up when a mob comes within
        30 px or hits us before we're on it: kept, tried again when it's safe."""
        st = self.st
        v = st.drops[drop]
        hurt0, path, why = len(st.hurt), [], "tries"
        for _ in range(LOOT_PASSES):
            if drop not in st.drops:
                break
            # (the last move message still walking: its stop is on the way; until it comes, where we stand isn't known.
            #  mini-5 :8 09:51:04: a message from the walk's middle said 2225, the drop's own x, while we stood at 2294;
            #  Z 15 times at nothing, the drop left)
            self.stood(wait_s=1.0)
            x = st.pos[0]
            path.append(x)
            dx = v["x"] - x
            if abs(dx) > PICK_NEAR_PX and (len(st.hurt) > hurt0 or self.mob_near(30)):
                why = "a mob came"
                break
            if abs(dx) <= PICK_NEAR_PX:
                for _ in range(3):
                    self.tap("z", human(Z_HOLD_S))
                    self.wait(human(LOOK_S))
                    if drop not in st.drops:
                        break
                if drop not in st.drops or abs(dx) <= 4:
                    continue
            self.step(1 if dx > 0 else -1, abs(dx) / WALK_PX_S, exact=True)   # (timed: stops on it, not by a late position)
            # Where we stopped: the first move message after the key went up that ends standing (its last fragment's
            # speed STOP_VX at most). Not any message after the step began: the client sends one each ~0.5 s while we
            # walk, and one of those, still at full speed, was read as the stop (mini-5 :8, 2026-12-04 09:39:01: stopped
            # at 624 on the drop at 624, read 560 from the walk's middle; stepped again, overshot to 692, misread again
            # the same way, 5 passes and the drop left).
            self.stood(since=time.time())
            self.wait(human(LOOK_S))
        if drop in st.drops:
            if why == "tries":
                st.drops.pop(drop)   # (not tried again)
            self.log(f"left drop {drop} at ({v['x']}, {v['y']}) ({why}): we went {path} -> {st.pos[:2]}, "
                     f"pick-ups sent {len(self.sent("pick_up", time.time() - 8))}")
        else:
            self.log(f"picked up {'mesos' if v['mesos'] else 'item'} {v['what']}")

    # ---- the way to the Free Market (owner, 2026-11-27: "the target is just get to fm"; recorded 19:21-19:27,
    #      new-to-fm/docs/LEVEL15_RECORDING.md "The pivot") ----
    def walk_to(self, pid, tx, near=12, limit_s=120, via=(), up_px=0):
        """By the terrain to (platform, x): the fight loop's own steps (running jumps, ladders, falls). True there.
        via: (platform, x) points on the way (the owner's ledges), planned through as ONE way, no stop at each (a stop
        at every ledge, then a back-up for the next jump's run-up, was the owner's "weird jump back" near portals,
        2026-11-27 21:0x). up_px: Up tapped from this near the goal on its platform; a new map ends it (True)."""
        st, end = self.st, time.time() + limit_s
        old_map, via, via_i = st.map, list(via), 0
        self.keys, self.hold_since = getattr(self, "keys", set()), getattr(self, "hold_since", {})
        self.failed = getattr(self, "failed", {})
        plan, leg_t, leg_x0, jumped, settle, plan_t = [], 0.0, None, False, 0.0, 0.0
        try:
            while time.time() < end:
                time.sleep(TICK_S)
                st.poll()
                now = time.time()
                if st.stats.get("hp", 1) <= 0:   # (dead: the caller revives; it kept planning jumps for 30 s, 10000020 19:03)
                    self.release_all()
                    return False
                if st.pos is None:
                    self.step(1, human(TURN_S), least=TURN_S[0])
                    self.wait(human((0.35, 0.6)))
                    continue
                if up_px and st.map != old_map:
                    return True
                ter = terrain.terrain(st.map)
                x, fh = self.me_x(), st.pos[2]
                mine = ter.plat_of.get(fh)
                if mine is None and not fh:
                    mine = ter.platform_at(x, st.pos[1] - 2)
                if mine == pid and abs(st.pos[0] - tx) <= near:
                    return True
                hit = [j for j in range(via_i, len(via)) if via[j][0] == mine]
                if hit:   # (on a via point's platform: on to the next one)
                    via_i = hit[0] + 1
                if up_px and mine == pid and abs(x - tx) <= up_px and now - self.up_t >= self.up_gap:
                    self.up_t, self.up_gap = now, human(UP_GAP_S)   # (taps: a held key is one press here; a person's
                    self.tap("up", 0.05)                            #  ~5-8 a second, not one each look: ~25)
                self.hop_over(st)   # (a mob in the way: jump over it, the owner's way; never stop to fight on the way)
                if self.on_rope() and not (plan and plan[0][0].startswith(("climb", "ropehop"))):
                    self.only("up")   # (on a ladder outside a climb: finish it upward)
                    self.hold("up", True)
                    continue
                if mine is not None and (not plan or (plan[0][0] == "walk" and now - plan_t > 3.0)) and now >= settle:
                    plan = self.plan_via(ter, (mine, x), via[via_i:], (pid, tx))
                    plan_t, leg_t, leg_x0, jumped = now, now, x, False
                if not plan:
                    self.only()
                    continue
                self.doing = "travel " + plan[0][0]   # (the key log's word for it: was the fight's last, "loot")
                plan, leg_t, leg_x0, jumped, settle = self.travel_step(plan, mine, x, now, leg_t, leg_x0, jumped, settle)
            return False
        finally:
            self.release_all()

    def plan_via(self, ter, start, via, goal):
        """The steps from start through each via point to goal, walks on one platform merged into one (no stop or turn
        at a via point); a via point that can't be reached is left out."""
        steps, at = [], start
        for pt in list(via) + [goal]:
            seg = ter.path(at, pt, self.failed)
            if seg is None and at[0] == pt[0]:
                seg = [("walk", at, pt, None)]
            if seg is None:
                if pt is goal:
                    return []
                continue
            steps += seg
            at = pt
        out = []
        for step in steps:
            if out and step[0] == "walk" and out[-1][0] == "walk" and out[-1][2][0] == step[1][0]:
                out[-1] = ("walk", out[-1][1], step[2], None)
            elif not (step[0] == "walk" and step[1] == step[2]):
                out.append(step)
        return out

    def hop_over(self, st):
        """No hops for mobs on the way (owner, 2026-11-27 20:2x: "you kept jumping when there was a mob nearby and that
        make you hit the mob. all you needed to do was touch mob once take damage and continue"; 15 of 16 hits came
        within 1 s of a hop, fm-auto4): walk straight on through, the moment after a hit nothing can hurt us. Jumps
        only where the terrain needs them."""
        return False

    def _hop_over_unused(self, st):
        """Travelling, a mob on our height 30-90 px ahead: jump (still walking) and clear it in the air, at most every
        0.6 s (owner, 2026-11-27 20:07: "i jump over the monsters. and no you shouldn't try to fight them. its a waste of
        time and hp"; recorded 20:08-20:10, segowner-travel: holding the way, a jump every 1-2 s past them)."""
        d = self.walk_dir()
        if not d or st.pos is None or self.on_rope() or time.time() - getattr(self, "hop_t", 0) < 0.6:
            return False
        x, y = self.me_x(), st.pos[1]
        ahead = [(st.mob_x(m) - x) * d for m in st.mobs.values() if abs(m["y"] - y) <= 25]
        if any(30 <= a <= 90 for a in ahead) or (any(0 < a <= 250 for a in ahead) and
                                                 time.time() - getattr(self, "hop_t", 0) > 1.2):
            self.hop_t = time.time()   # (the owner hops every ~1-3 s running past them, segowner-travel2)
            self.tap("shift", 0.1)
            return True
        return False

    def wait_map(self, old, s=8.0):
        end = time.time() + s
        while time.time() < end:
            self.st.poll()
            if self.st.map != old and self.st.map is not None:
                return self.st.map
            time.sleep(0.05)
        return None

    def owner_path(self, map_id):
        """The owner's way across a map, ledge by ledge, from their own trip to the FM (owner_paths.json: each ledge's
        platform and where they came onto it and left it; owner, 2026-11-27 20:3x: "look at a recording of me actually
        getting to the map ... use that path and that portal"; the planner's shortest way up through 10000020's upper
        ledges died, the owner kept low)."""
        if not hasattr(self, "_paths"):
            path = os.path.join(KIT, "data", "owner_paths.json")
            self._paths = json.load(open(path)) if os.path.exists(path) else {}
        return self._paths.get(str(map_id))

    def go_portal(self, name):
        """To the portal (its exact place: the map file's), by the owner's ledges when known, in one walk with Up
        tapped from PORTAL_UP_PX away while still walking in (owner: "press up near the portal immediately asap even if
        not exactly on it"). Through mobs and their hits, no stops. The new map, or None."""
        st = self.st
        st.poll()
        old = st.map
        ter = terrain.terrain(old)
        p = ter.portals[name]
        pid = ter.platform_at(p["x"], p["y"] - 5)
        way = self.owner_path(old) or []
        if way and (way[-1]["platform"] != pid or abs(way[-1]["leave_x"] - p["x"]) > 150):
            way = []   # (the owner's ledges lead to THEIR portal only: west00 on 10000013 walked their eastward ledges, 20:47)
        if st.pos is None and way:   # (just through a portal there's no place yet: without one the owner's ledges were
            # skipped and the planner went up 10000020's upper ledges, 20:54. A walk toward the portal until the game says
            # where we are, a person's; was up to 40 taps of 0.05 s, 0.1 s apart)
            self.hold("right" if p["x"] >= way[0]["enter_x"] else "left", True)
            t0 = time.time()
            while st.pos is None and time.time() - t0 < 4.0:
                self.wait(0.03)
            self.only()
        if way and st.pos is not None:
            x = st.pos[0]
            mine = ter.plat_of.get(st.pos[2]) or ter.platform_at(x, st.pos[1] - 2)
            way = join_owner_way(ter, way, mine, x, pid, p["x"])
            self.log(f"map {old}: the owner's ledges from {[w['platform'] for w in way]}")
        via = [(w["platform"], w["leave_x"]) for w in way if w["platform"] != pid]
        for attempt in range(4):
            # (one walk through the owner's ledges to the portal, Up tapped from PORTAL_UP_PX on: no stop anywhere)
            if not self.walk_to(pid, p["x"], near=PORTAL_STOP_PX, limit_s=180, via=via if attempt == 0 else (),
                                up_px=PORTAL_UP_PX):
                self.log(f"couldn't reach portal {name}'s ledge on map {old}")
                if st.stats.get("hp", 1) <= 0:
                    return None   # (dead: to_fm revives)
                continue
            if st.map != old:
                self.log(f"portal {name}: map {old} -> {st.map}")
                return st.map
            # (there but not through: Up TAPPED every ~0.1 s, the arrow let go within PORTAL_STOP_PX.
            #  XTest holds send no autorepeat, so a held Up is one press: made 60 px out it never reached the portal and
            #  we walked over it, 10000012 20:39:17, owner: "you were at the portal. why did you not click up and go in")
            end, flips, last = time.time() + 8, 0, None
            try:
                self.only()
                while time.time() < end:
                    st.poll()
                    if st.map != old:
                        break
                    if self.me_x() is None:   # (no place yet: just Up)
                        self.tap("up", 0.05)
                        self.wait(human(UP_GAP_S))
                        continue
                    dx = p["x"] - self.me_x()
                    want = None if abs(dx) <= PORTAL_STOP_PX or flips >= 3 else ("right" if dx > 0 else "left")
                    if want != last:
                        flips += want is not None   # (an arrow pressed at most 3 times: never walk off past it)
                        self.only()
                        if want:
                            self.hold(want, True)
                        last = want
                    self.tap("up", 0.05)
                    if self.wait_map(old, human(UP_GAP_S)) is not None:
                        break
            finally:
                self.release_all()
            if st.map != old:
                self.log(f"portal {name}: map {old} -> {st.map}")
                return st.map
        return None

    def talk_shanks(self):
        """Southperry's Shanks, the owner's way: stand where the owner stood (2668), double-click him there on the
        screen (1280, 301), Yes (867, 496), then Space twice; the packets confirm each page (S 0x55b his text) and the
        ship (set_field Lith Harbor). 150 mesos."""
        st = self.st
        ter = terrain.terrain(st.map)
        pid = ter.platform_at(2668, 167 - 5)
        if not self.walk_to(pid, 2668, near=10):
            return None
        old = st.map
        self.wait(0.4)
        texts = lambda: [b for t, o, b in st.npc_text if t > t0]   # noqa: E731
        t0 = time.time()
        hwnd = self.sr.find_game_window()
        left, top, _, _ = self.sr.client_rect(hwnd)
        self.sr.click(hwnd, 1280 - left, 301 - top, double=True)
        # (a build whose npc_talk isn't placed, island_numbers.OPTIONAL: his pages can't be read, so his box on the screen
        #  (npc_button) and the map change stand for them; the proxy's RECORD_ALL catches the pages for place_numbers.py)
        blind = "npc_talk" not in st.ops.values()
        for _ in range(40):
            self.wait(0.05)
            if texts():
                break
        if blind:
            self.log("Shanks: npc_talk isn't placed for this build: his box on the screen and the map change instead")
            self.wait(1.0)
            p = self.npc_button("yes")
            self.click(p or (867, 496))
            self.wait(1.0)
        elif not texts():
            self.log("Shanks: no dialog after the double-click")
            return None
        else:
            self.wait(0.5)
        # Yes, where the box stands (npc_button); the packets tell whether it took: Shanks's next page (S npc_talk) or the
        # ship (set_field). Up to 3 tries; the owner's (867, 496) only when no box is found.
        pages = len(texts())
        for _ in range(0 if blind else 3):
            p = self.npc_button("yes")
            self.click(p or (867, 496))
            for _ in range(40):
                self.wait(0.05)
                if len(texts()) > pages or st.map != old:
                    break
            if len(texts()) > pages or st.map != old:
                break
            self.log(f"Shanks: Yes at {p or (867, 496)} {'(the box found there)' if p else '(no box found: the owner spot)'}"
                     " brought no page: again")
        for _ in range(3):
            self.wait(0.6)
            new = self.wait_map(old, 0.2)
            if new is not None:
                break
            self.tap("space", 0.08)
        new = self.wait_map(old, 6.0)
        self.log(f"Shanks: {len(texts())} pages, map {old} -> {new}, mesos {st.stats.get('mesos')}")
        return new

    def mob_to_die_on(self, ter, mine, x, y):
        """(its platform, its x now) of the mob quickest to reach by the terrain (plan_to_mob), else the nearest as the
        crow flies; None when no mob is seen."""
        st = self.st
        if not st.mobs:
            return None
        for m in st.mobs.values():   # (a mob's platform: set by the fight loop only)
            if m.get("pid") is None:
                m["pid"] = ter.plat_of.get(m.get("fh"))
                if m["pid"] is None:
                    m["pid"] = ter.platform_at(st.mob_x(m), m["y"] - 2)
        if mine is not None:
            _, k = self.plan_to_mob(ter, mine, x, y)
            if k is not None:
                return st.mobs[k]["pid"], st.mob_x(st.mobs[k])
        m = min(st.mobs.values(), key=lambda m: abs(st.mob_x(m) - x) + 3 * abs(m["y"] - y))
        return m["pid"], st.mob_x(m)

    def die_and_revive(self, limit_s=180):
        """The owner's shortcut to the town (19:26): walk into the mobs here until HP is 0, then REVIVE IN TOWN
        (the box's button, 639,451 on the display); the town's set_field confirms it. A mob up or down a ledge: onto its
        ledge first by the terrain (walk_to: running jumps, ladders, falls), then into it (owner, 2026-12-03, mini-4 :8
        under 10001020's first ledge for 2 min while the pigs walked above: "there are ledges why isn't it jumping. fix
        that"; it only ever held Left or Right toward the nearest mob, into the ledge's wall)."""
        st, end = self.st, time.time() + limit_s
        old, going = st.map, None
        self.keys, self.hold_since = getattr(self, "keys", set()), getattr(self, "hold_since", {})
        try:
            while time.time() < end and st.stats.get("hp", 1) > 0:
                st.poll()
                if st.pos is None:
                    self.step(1, human(TURN_S), least=TURN_S[0])
                    self.wait(human((0.25, 0.45)))
                    continue
                ter = terrain.terrain(st.map)
                x, y, fh = self.me_x(), st.pos[1], st.pos[2]
                mine = ter.plat_of.get(fh)
                if mine is None and not fh:
                    mine = ter.platform_at(x, y - 2)
                target = self.mob_to_die_on(ter, mine, x, y)
                if target is not None and None not in (target[0], mine) and target[0] != mine:
                    if going != target[0]:
                        self.log(f"die_and_revive: the mob is on platform {target[0]}, we're on {mine}: there first")
                        going = target[0]
                    self.release_all()
                    self.walk_to(target[0], int(target[1]), near=30, limit_s=max(1.0, min(20.0, end - time.time())))
                    continue
                d = target[1] - x if target is not None else 1
                self.only("left", "right")
                self.steer(1 if d > 0 else -1)   # (a person's walk at it: the mob re-chosen every 0.3 s flipped the way
                self.wait(0.1)                    #  when two were near on both sides)
        finally:
            self.release_all()
        if st.stats.get("hp", 1) > 0:
            self.log("die_and_revive: still alive")
            return None
        self.log("died (the shortcut): revive in town")
        self.wait(1.5)
        for _ in range(3):
            self.click((639, 451))
            new = self.wait_map(old, 4.0)
            if new is not None:
                self.log(f"revived: map {old} -> {new}")
                return new
        return None

    def heal_full(self, limit_s=300, share=REST_TOWN_UNTIL):
        """Rest until HP is at `share` of max HP (by the packets) before setting off (owner, 2026-11-27 20:2x: "don't go
        until you healed up to full hp ... either that or you just idle and you'll heal slowly"; it left Lith Harbor at
        50/130 and died. 2026-12-04: "not to full but to say 70% hp is good enough")."""
        st, end = self.st, time.time() + limit_s
        st.poll()
        top = st.stats.get("max_hp") or st.top_hp
        if st.stats.get("hp", top) >= share * top:
            return True
        self.release_all()
        self.log(f"resting to {share:.0%} HP ({st.stats.get('hp')}/{top}; up to {limit_s} s)")
        said = time.time()
        while time.time() < end:
            st.poll()
            top = st.stats.get("max_hp") or st.top_hp
            if st.stats.get("hp", 0) >= share * top:
                self.log(f"rested: HP {st.stats.get('hp')}/{top}")
                return True
            if time.time() - said >= REST_SAY_S:   # (resting said nothing for minutes, which looked stuck; owner,
                said = time.time()                 # 2026-12-03, after the revive in Southperry: "new to fm isn't doing
                self.log(f"  resting: HP {st.stats.get('hp')}/{top}")   # anything anymore past that step")
            time.sleep(0.5)
        self.log(f"not at {share:.0%} HP after {limit_s} s ({st.stats.get('hp')}/{top}): going on")
        return False

    def close_npc_box(self, why=""):
        """An NPC box left open stops every key: the Maple Administrator's controls guide came up again after a
        reconnect in Southperry and the walk to Shanks went nowhere (mini-9 :5, 2026-12-04, owner: "theres a popup? ...
        add that to new to fm logic for those popups"). OK, found from its END CHAT wherever the box stands (as
        setup_character's controls guide); Esc when two clicks didn't close it. True when one was open and is closed."""
        p = self.npc_button("ok")
        if p is None:
            return False
        for attempt in range(3):
            if attempt < 2:
                self.click(p)
            else:
                self.tap("esc", 0.08)
            self.wait(0.8)
            q = self.npc_button("ok")
            if q is None:
                self.log(f"an NPC box was open{why}: closed ({'OK at %s' % (p,) if attempt < 2 else 'Esc'})")
                return True
            p = q
        self.log(f"an NPC box is open{why}: neither OK nor Esc closed it")
        return False

    def to_fm(self):
        """From Snail Hunting Ground I (map 40) to the Free Market, the owner's route: 150 mesos from snails first.
        An NPC box left open (a popup) is closed first, on every map. In Southperry without the fare (mesos known under
        it, or Shanks's talk led nowhere with them unknown: a reconnect's login doesn't say them), back west for the
        fare (FARE_MAPS): map 50's mobs first, then on west to the snails; the mesos then are the server's own (each
        pick-up's stat change carries the total)."""
        st = self.st
        st.poll()
        self.close_npc_box(" at the start")
        if st.map in SNAIL_MAPS and st.stats.get("mesos", 0) < SHIP_MESOS:   # (any of them: the owner may bring it to one)
            self.log(f"snails on map {st.map} until 150 mesos (have {st.stats.get('mesos', 'unknown')})")
            if not self.fight(minutes=40, until_mesos=SHIP_MESOS):
                return "not enough mesos"
        need_fare, fare_tried = False, set()
        route = {40: "east00", 41: "east00", 42: "east00", 50: "east01", 60: "shanks", 1010: "west00", 1000: "west00",
                 10000000: "east00",
                 10000010: "east00", 10000011: "east00", 10000012: "east00", 10000013: "east00", 10000020: "east00",
                 10001030: "east00", 10001020: "die", 10001000: "in00", 10001040: "market00"}
        for i in range(30):
            st.poll()
            if st.stats.get("hp", 1) <= 0:   # (died on the way: REVIVE IN TOWN, then on from the town: map 50 -> 60, 20:05)
                old = st.map
                self.release_all()
                self.wait(0.3)   # (REVIVE IN TOWN at once; owner, 2026-11-28: "when you die immediately press revive and
                for _ in range(3):   # wait for hp to heal up before going again")
                    self.click((639, 451))
                    if self.wait_map(old, 5.0) is not None:
                        break
                if st.map == SOUTHPERRY:   # (never rest there: Shanks at once, the rest in Lith Harbor; owner, 2026-12-03,
                    # after :8 rested 2 min 21 s in Southperry: "it should never heal while in southperry. it should always
                    # go straight to shanks if it is in southperry")
                    self.log(f"died on map {old}: revived in Southperry (map {st.map}): straight to Shanks, the rest in "
                             f"Lith Harbor")
                elif st.map == HENESYS:   # (the FM two portals on, no mobs: no rest)
                    self.log(f"died on map {old}: revived in Henesys (map {st.map}): no mobs from there to the FM, no rest")
                else:
                    self.log(f"died on map {old}: revived on map {st.map}")
                    self.heal_full()
                continue
            self.close_npc_box(f" on map {st.map}")   # (a popup: the controls guide after a reconnect, 2026-12-04)
            if st.map == SOUTHPERRY and st.stats.get("mesos", SHIP_MESOS) < SHIP_MESOS and not need_fare:
                need_fare = True
                self.log(f"Southperry with {st.stats['mesos']} mesos, the fare is {SHIP_MESOS}: back to the snails")
            if need_fare and st.map in FARE_MAPS and st.map not in fare_tried:
                fare_tried.add(st.map)
                mins = FARE_MINUTES.get(st.map, 40)
                self.log(f"the fare from map {st.map}'s mobs: until {SHIP_MESOS} mesos (have "
                         f"{st.stats.get('mesos', 'unknown')}), up to {mins} min")
                got = self.fight(minutes=mins, until_mesos=SHIP_MESOS)
                st.poll()
                if got or st.stats.get("mesos", 0) >= SHIP_MESOS:
                    need_fare = False
                    self.log(f"the fare: {st.stats.get('mesos')} mesos, on to Shanks")
                elif st.stats.get("hp", 1) <= 0:
                    continue   # (died: revived at the loop's top, then back for the fare from where it revives)
                elif st.map not in BACK_TO_SNAILS:
                    return "not enough mesos"
                else:
                    self.log(f"short of the fare on map {st.map} after {mins} min ({st.stats.get('mesos', 0)}): on west")
            step = (BACK_TO_SNAILS.get(st.map) if need_fare else None) or route.get(st.map)
            if st.stats.get("ap") and step is not None and step != "die":   # (AP left over, on arriving in any map:
                self.log(f"{st.stats['ap']} AP not spent: to HP")   # a level-up on the last kills before Shanks; owner,
                self.level_up(st.stats.get("level"))       # 2026-11-28: "if you do add the points to hp")
                st.poll()
            if st.map == HEAL_TOWN and step not in (None, "die"):   # (no mobs from there to the FM)   # (towns only: on the route just keep going, owner 20:44)
                self.heal_full()
            if st.map == 80002000:
                self.log("IN THE FREE MARKET")
                return "fm"
            if step is None:
                return f"map {st.map} isn't on the route"
            new = self.talk_shanks() if step == "shanks" else self.die_and_revive() if step == "die" else self.go_portal(step)
            if new is None:
                if st.stats.get("hp", 1) <= 0:
                    continue   # (died on the way: revived at the loop's top)
                if step == "shanks" and st.map == SOUTHPERRY and st.stats.get("mesos", 0) < SHIP_MESOS:
                    # (no ship with the mesos unknown or short: once, back to earn the fare; with it known, stuck)
                    self.close_npc_box(" after Shanks")
                    self.log(f"Shanks: no ship with {st.stats.get('mesos', 'unknown')} mesos: back to the snails for "
                             f"the fare")
                    need_fare = True
                    continue
                return f"stuck on map {st.map} ({step})"
        return "too many steps"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["state", "fight", "to-fm"])
    ap.add_argument("--until-level", type=int)
    ap.add_argument("--minutes", type=float, default=10)
    a = ap.parse_args()
    st = State().poll()
    print(f"map {st.map}, me {st.me} {st.name}, at {st.pos and st.pos[:3]}, stats {st.stats}, top HP {st.top_hp}, "
          f"{len(st.mobs)} mobs, {len(st.drops)} drops", flush=True)
    lack = st.missing()
    if lack and a.what != "state":
        build = f"{st.build:#x}" if st.build is not None else "unknown"
        print(f"STOPPED: the game's build {build} has no island numbers for {', '.join(lack)} in packet_numbers.py "
              "(a game update): new-to-fm/README.md, \"After a game update\"", flush=True)
        if os.path.exists(os.path.join(ROOT, "captures", "packets", "RECORD_ALL")):
            Player(st).probe()
            print(f"probe recorded in {st.path}: python new-to-fm/place_numbers.py {st.path}", flush=True)
        sys.exit(NO_NUMBERS)
    if a.what == "to-fm":
        result = Player(st).to_fm()
        print("RESULT:", result, flush=True)
        sys.exit(0 if result == "fm" else 1)
    if a.what == "fight":
        ok = Player(st).fight(a.until_level, a.minutes)
        print(f"{'DONE' if ok else 'TIME UP'}: level {st.stats.get('level')}, HP {st.stats.get('hp')}/{st.top_hp}", flush=True)


if __name__ == "__main__":
    main()
