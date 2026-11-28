"""Fight and loot the way the owner did on Maple Island (owner, 2026-11-27: "the attacking mobs when they are close to
you. and picking up the items when done"; segment 2e of new-acc-to-fm/LEVEL15_RECORDING.md, measured in the
side-session note logic2-fight.md). A sketch: --show runs the rules over a recording and says what it would have done
next to what the owner did; it presses nothing. The rules, from the owner's 94 mobs and 89 pick-ups:

  1. a mob on our height (|dy| <= SAME_HEIGHT_PX) within REACH_PX: face it and hold attack (C); hits come every
     ~0.75 s while it's held (the game's pace); 3 hits killed most (72 of 94), ~2 s;
  2. else our own drops (mesos and items: 89 of 90 picked) within LOOT_PX: walk to its x and press pick-up (Z), again
     until it's gone (S 0x46f); the owner pressed Z ~2.7 times a pick-up, 1.5-2 s after the kill;
  3. else the nearest mob on our height: walk toward it (84 of 94 first hits came walking toward the mob).

Mobs, drops and our place come from the messages (new-acc-to-fm/mob_packets.py; packet_shop.own_move).

    python new-acc-to-fm/fight_loop.py --show [recording]
"""
import argparse
import bisect
import collections
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import mob_packets as mp
import packet_shop as ps

REACH_PX = 85         # the owner's first hit: |dx| median 65, 90% within 85, at most 111
SAME_HEIGHT_PX = 20   # 88 of 94 first hits at dy 0, the rest 7-19
LOOT_PX = 120         # the owner's drops lay within 105 of where the kill was
SEE_PX = 400          # a mob farther than this isn't what the owner was walking to


def decide(us, mobs, drops):
    """('attack' | 'loot' | 'walk' | 'idle', target) from our (x, y), {mob id: (x, y)}, {drop id: (x, y)}."""
    x, y = us
    level = [(abs(mx - x), mid, mx) for mid, (mx, my) in mobs.items() if abs(my - y) <= SAME_HEIGHT_PX]
    near = min(level, default=None)
    if near and near[0] <= REACH_PX:
        return "attack", ("left" if near[2] < x else "right", near[1])
    loot = min(((abs(dx - x), did) for did, (dx, dy) in drops.items() if abs(dx - x) <= LOOT_PX and abs(dy - y) <= 60),
               default=None)
    if loot:
        return "loot", loot[1]
    if near and near[0] <= SEE_PX:
        return "walk", "left" if near[2] < x else "right"
    return "idle", None


def show(rec):
    pk = [json.loads(l) for l in open(os.path.join(rec, "packets-decoded.jsonl"))]
    held, down = collections.defaultdict(list), {}
    for e in map(json.loads, open(os.path.join(rec, "input.jsonl"))):
        if e["kind"] == "key_down" and e["key"] not in down:
            down[e["key"]] = e["t"] / 1e9
        elif e["kind"] == "key_up" and e["key"] in down:
            held[e["key"]].append((down.pop(e["key"]), e["t"] / 1e9))
    z_at = sorted(a for a, _ in held["z"])

    def owner(t):   # what the owner was doing at t
        if any(a <= t <= b + 0.1 for a, b in held["c"]):
            return "attack"
        i = bisect.bisect_left(z_at, t - 0.4)
        if i < len(z_at) and z_at[i] <= t + 0.4:
            return "loot"
        for k in ("Left", "Right"):
            if any(a <= t <= b for a, b in held[k]):
                return "walk"
        return "idle"

    me = None
    mobs, drops, us, agree, n, travel, lines = {}, {}, None, collections.Counter(), 0, 0, []
    for r in pk:
        b, op, t = bytes.fromhex(r["body_hex"]), r["opcode"], r["time_ns"] / 1e9
        if op == "0x1a5":
            mobs, drops = {}, {}
            continue
        if op in ("0x3c4", "0x3d0"):
            m = mp.mob_enter(b)
            if m:
                mobs[m[0]] = m[2:]
        elif op == "0x2fc":
            mid, x, y = mp.mob_move(b)
            mobs[mid] = (x, y)
        elif op == "0x3cf":
            mobs.pop(mp.mob_leave(b)[0], None)
        elif op == "0x46c":
            d = mp.drop_enter(b)
            me = me or (ps.FEED.me[0] if ps.FEED and ps.FEED.me else d[3])   # (shortcut: the first drop's owner is us)
            if d[3] == me:
                drops[d[0]] = (d[4], d[5])
        elif op == "0x46f":
            drops.pop(mp.drop_leave(b)[0], None)
        elif op in ("0xdb", "0xe1"):
            us = ps.own_move(b)[:2] if op == "0xdb" else mp.attack(b)[:2]
            if not mobs and not drops:
                continue   # (no fight in sight: quests, walking between maps)
            act, target = decide(us, mobs, drops)
            o = owner(t)
            if act == "idle" and o in ("walk", "idle"):
                travel += 1
                continue   # (walking somewhere else, no mob on our height in sight: the quest route's, not a fight)
            n += 1
            agree[(act, o)] += 1
            if act != o and len(lines) < 12:
                lines.append(f"  {t % 1000:7.2f} at {us}: would {act} {target}, the owner: {o}")
    same = sum(v for (a, o), v in agree.items() if a == o)
    print(f"{n} fight moments (a mob on our height or our drop in sight; {travel} travel moments left out): the rules "
          f"agree with the owner on {same} ({same / max(n, 1):.0%})")
    for (a, o), v in sorted(agree.items(), key=lambda kv: -kv[1]):
        print(f"  would {a:6} | owner {o:6} {v}")
    print("first disagreements:")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", nargs="?",
                    default=sorted(glob.glob(os.path.join(ROOT, "captures", "level15", "seg2e-*")))[-1])
    ap.add_argument("--show", action="store_true", required=True)
    show(ap.parse_args().recording)


if __name__ == "__main__":
    main()
