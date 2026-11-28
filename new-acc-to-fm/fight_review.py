"""How a stretch of fighting went, by the numbers, so the owner's play and the automation's can be compared (owner,
2026-11-27: "the input logic is still not good. i see alot of twitching left right move ... just review what you did
and see the results"). From a recording's input log and the display's packet recording (client-server's, decoded live):

  kills, HP lost and hits taken per kill (S 0x7e HP drops), and at each hit the nearest mob (any platform) and whether
  attack was held; swings sent and how many hit (C 0xe1); left/right reversals a minute and taps under 0.15 s;
  the distance to the mob at each first hit; our drops picked up (C 0x329 / S 0x46f) of those dropped.

    python new-acc-to-fm/fight_review.py <recording dir> [HH:MM:SS HH:MM:SS]   (the day of the recording)
"""
import bisect
import datetime
import glob
import json
import os
import statistics as stt
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import mob_packets as mp
import packet_shop as ps
import stat_packets as sp


def review(rec, t0=None, t1=None):
    marks = [json.loads(l) for l in open(os.path.join(rec, "markers.jsonl"))]
    day = datetime.datetime.fromtimestamp(marks[0]["t"] / 1e9)
    at = lambda hms: day.replace(hour=int(hms[:2]), minute=int(hms[3:5]), second=int(hms[6:8])).timestamp()   # noqa
    t0 = at(t0) if t0 else marks[0]["t"] / 1e9
    t1 = at(t1) if t1 else marks[-1]["t"] / 1e9
    src = marks[0]["packets"]["file"]
    me, mobs, hurts, kills, swings, first_hit, drops, picked = None, {}, [], 0, [], {}, set(), set()
    hp, pos, our_kills, first_at = None, [], [], []
    for line in open(src, "rb"):
        if not line.startswith(b'{"kind":"message"'):
            continue
        r = json.loads(line)
        t = r["time_ns"] / 1e9
        if t > t1:
            break
        op, c, b = int(r["opcode"], 16), r["direction"][0] == "c", bytes.fromhex(r["body_hex"])
        try:
            if not c and op == 0x1A5 and len(b) > 1000:
                me = struct.unpack_from("<I", b, 162)[0]
            if c and op == 0xDB:
                x, y, fh = ps.own_move(b)
                pos.append((t, x, y))
            elif c and op == 0x2FC:
                m, x, y = mp.mob_move(b)
                mobs.setdefault(m, []).append((t, x, y))
            elif not c and op in (0x3C4, 0x3D0):
                e = mp.mob_enter(b)
                if e:
                    mobs.setdefault(e[0], []).append((t, e[2], e[3]))
            elif not c and op == 0x7E:
                s = sp.stat_changed(b)
                if "hp" in s and "level" not in s:
                    if hp is not None and s["hp"] < hp and t >= t0:
                        hurts.append((t, hp - s["hp"]))
                    hp = s["hp"]
            if t < t0:
                continue
            if not c and op == 0x3CF and mp.mob_leave(b)[1] == 1:
                kills += 1
                if mp.mob_leave(b)[0] in first_hit:   # (ours)
                    our_kills.append(t)
            elif c and op == 0xE1:
                ax, ay, left, hits = mp.attack(b)
                swings.append((t, bool(b[3])))
                for mob, dmg, mx, my in hits:
                    if mob not in first_hit:
                        first_at.append(t)
                    first_hit.setdefault(mob, abs(mx - ax))
            elif not c and op == 0x46C:
                d = mp.drop_enter(b)
                if d[3] == me or d[1]:
                    drops.add(d[0])
            elif not c and op == 0x46F:
                d, how, by = mp.drop_leave(b)
                if how == 2 and by == me:
                    picked.add(d)
        except (ValueError, struct.error, IndexError):
            pass

    def at_time(seq, t):
        i = bisect.bisect_right([v[0] for v in seq], t) - 1
        return seq[i] if i >= 0 else None
    near = []
    for t, dmg in hurts:
        p = at_time(pos, t)
        if not p:
            continue
        ds = [(abs(q[1] - p[1]), q[2] - p[2]) for q in (at_time(v, t) for v in mobs.values()) if q and t - q[0] < 2]
        ds = [d for d in ds if abs(d[1]) <= 60]
        near.append(min(ds) if ds else None)
    keys, held_c, taps, reversals, last_dir, last_t = [], [], 0, 0, None, 0
    down = {}
    for line in open(os.path.join(rec, "input.jsonl")):
        e = json.loads(line)
        t = e["t"] / 1e9
        if not t0 <= t <= t1 or e["kind"] not in ("key_down", "key_up"):
            continue
        k = e["key"]
        if e["kind"] == "key_down" and k not in down:
            down[k] = t
            if k in ("Left", "Right"):
                if last_dir and last_dir != k and t - last_t < 0.6:
                    reversals += 1
                last_dir, last_t = k, t
        elif e["kind"] == "key_up" and k in down:
            held = t - down.pop(k)
            if k in ("Left", "Right") and held < 0.15:
                taps += 1
            if k in ("c", "C"):
                held_c.append(held)
    minutes = (t1 - t0) / 60
    print(f"{datetime.datetime.fromtimestamp(t0):%H:%M:%S}-{datetime.datetime.fromtimestamp(t1):%H:%M:%S} "
          f"({minutes:.1f} min)")
    print(f"  kills {kills}; hits taken {len(hurts)} ({len(hurts) / max(kills, 1):.2f} a kill), HP lost "
          f"{sum(d for _, d in hurts)} ({sum(d for _, d in hurts) / max(kills, 1):.1f} a kill)")
    print(f"  nearest mob (|dx|, dy) at each hit taken: {sorted(n for n in near if n)}; none near: "
          f"{sum(1 for n in near if not n)}")
    print(f"  swings {len(swings)}, hitting {sum(h for _, h in swings)}; first hit at |dx| "
          f"{stt.median(first_hit.values()) if first_hit else '-'} median ({len(first_hit)} mobs)")
    print(f"  left/right reversals within 0.6 s: {reversals / max(minutes, 0.01):.1f} a minute; taps < 0.15 s: "
          f"{taps / max(minutes, 0.01):.1f} a minute; attack held median "
          f"{stt.median(held_c) if held_c else 0:.2f} s")
    print(f"  our drops picked up: {len(picked & drops)} of {len(drops)}")
    gaps = [min((f - k for f in first_at if f > k), default=None) for k in our_kills]   # (kill -> next first hit)
    gaps = sorted(g for g in gaps if g is not None and g < 60)
    if gaps:
        print(f"  kill to the next mob's first hit: median {stt.median(gaps):.1f} s, p75 {gaps[len(gaps) * 3 // 4]:.1f} s, "
              f"max {gaps[-1]:.1f} s ({len(gaps)} gaps; includes picking up)")


if __name__ == "__main__":
    a = sys.argv[1:]
    review(a[0], *(a[1:3] if len(a) >= 3 else (None, None)))
