"""How a person-like a run's keys were (owner, 2026-12-03: "read through the logs of when you were attacking snails for
the 150. check how the inputs we gave were from all mouse and keyboard inputs. because i want humanized inputs"):

  keys:  from maple_island's key log (logs/island-keys-<time>.jsonl, every key down and up): presses a minute and hold
         lengths per key; the arrows' walks, how many under 0.15 / 0.25 s, the other arrow pressed within 0.5 s of one
         going up (a turn-around), the same one again within 0.2 s (a stutter);
  moves: from the display's packet recording (captures/packets/proxy-<time>.jsonl): our moves as the server saw them
         (C 0xdb paths): walks, their lengths, stops, and changes of way a minute. The owner on Maple Island: changes of
         way 0.4 a minute, C held a median 1.6 s (new-to-fm/docs/logic2-fight.md). mini-4 :8's snails before this
         (2026-12-03 07:42:54-07:52:14): 336 walks in 9.3 min, a quarter under 0.25 s, 19.3 changes of way a minute.

    python new-to-fm/input_review.py keys logs/island-keys-20261203-074253.jsonl [HH:MM:SS HH:MM:SS]
    python new-to-fm/input_review.py moves captures/packets/proxy-20261203-072642.jsonl HH:MM:SS HH:MM:SS
"""
import datetime
import json
import os
import re
import statistics as stt
import struct
import sys

ARROWS = ("left", "right")


def _at(day, hms):
    h, m, s = (int(v) for v in hms.split(":"))
    return datetime.datetime(day.year, day.month, day.day, h, m, s).timestamp()


def _day(path):
    m = re.search(r"(\d{8})-\d{6}", os.path.basename(path))
    return datetime.datetime.strptime(m.group(1), "%Y%m%d").date() if m else datetime.date.today()


def _spread(v):
    if not v:
        return {}
    v = sorted(v)
    q = lambda p: v[min(len(v) - 1, int(p * len(v)))]   # noqa: E731
    return {"n": len(v), "median": round(stt.median(v), 3), "p10": round(q(0.1), 3), "p90": round(q(0.9), 3)}


def presses(events):
    """[(key, down time, up time)] from [(t, key, down)] in time order (a key still down at the end: left out)."""
    out, down = [], {}
    for t, key, is_down in events:
        if is_down:
            down.setdefault(key, t)
        elif key in down:
            out.append((key, down.pop(key), t))
    return sorted(out, key=lambda p: p[1])


def key_review(events):
    """The numbers above from [(t, key, down)]."""
    ps = presses(events)
    if not ps:
        return {"minutes": 0.0}
    span = max(p[2] for p in ps) - min(p[1] for p in ps)
    mins = max(span / 60, 1e-9)
    per_key = {}
    for k, a, b in ps:
        per_key.setdefault(k, []).append(b - a)
    arrows = [p for p in ps if p[0] in ARROWS]
    holds = [b - a for _, a, b in arrows]
    turn_arounds = sum(1 for p, q in zip(arrows, arrows[1:]) if p[0] != q[0] and q[1] - p[2] < 0.5)
    stutters = sum(1 for p, q in zip(arrows, arrows[1:]) if p[0] == q[0] and q[1] - p[2] < 0.2)
    return {"minutes": round(mins, 2),
            "keys": {k: {"a minute": round(len(v) / mins, 1), **_spread(v)} for k, v in sorted(per_key.items())},
            "arrow presses": len(arrows), "arrow presses a minute": round(len(arrows) / mins, 1),
            "arrows under 0.15 s": sum(1 for h in holds if h < 0.15),
            "arrows under 0.25 s": sum(1 for h in holds if h < 0.25),
            "turn-arounds within 0.5 s": turn_arounds, "turn-arounds a minute": round(turn_arounds / mins, 1),
            "stutters (same arrow within 0.2 s)": stutters}


def read_keys(path, t0=None, t1=None):
    out = []
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if (t0 is None or r["t"] >= t0) and (t1 is None or r["t"] <= t1):
            out.append((r["t"], r["key"], r["down"]))
    return out


def move_review(path, t0, t1):
    """Our moves as the server saw them, between t0 and t1: each C 0xdb path's plain fragments (21 bytes: command 0,
    x, y, vx, vy, foothold, x/y offsets, u16, move action, elapse ms, tail), timed back from the message's own time;
    a walk is a run of fragments moving one way (a stop or a turn ends it; a jump's fragments too)."""
    frags = []
    for line in open(path, "rb"):
        if not line.startswith(b'{"kind": "message"') or b'"opcode": "0xdb"' not in line[:200]:
            continue
        r = json.loads(line)
        t = r["time_ns"] / 1e9
        if r["direction"][0] != "c" or not t0 <= t <= t1:
            continue
        b = bytes.fromhex(r["body_hex"])
        mine, off = [], 26
        for _ in range(struct.unpack_from("<H", b, 24)[0]):
            if off + 21 > len(b) or b[off] != 0:
                mine.append(None)   # (a jump or another command: the walk ends there)
                break
            vx = struct.unpack_from("<h", b, off + 5)[0]
            mine.append((struct.unpack_from("<H", b, off + 18)[0] / 1000, vx))
            off += 21
        end = t
        for f in reversed(mine):
            frags.append((end, f))
            end -= f[0] if f else 0
    frags.sort(key=lambda f: f[0])
    walks, cur, stops, knock = [], None, 0, 0
    for end, f in frags:
        s = 0 if f is None else (f[1] > 0) - (f[1] < 0)
        # A hit's knockback: its first fragment faster than walking, then the same way slowing down (269, 134, 79, 7):
        # none of it our keys. Counted as a walk the other way, each hit was two changes of way (mini-5 :8, 2026-12-04:
        # 91 hits in the snails' 13.7 min). It ends at a stop, the other way, or a walk at full speed (150).
        if f is not None and abs(f[1]) > 160:
            knock = s
        elif knock and s == knock and abs(f[1]) < 150:
            continue
        else:
            knock = 0
        if cur and s != cur["way"]:
            walks.append(cur)
            stops += s == 0 and f is not None
            cur = None
        if s and abs(f[1]) <= 160:   # (faster than walking: a hit's knockback, not our keys)
            if cur is None:
                cur = {"way": s, "t": end - f[0], "s": 0.0}
            cur["s"] += f[0]
    if cur:
        walks.append(cur)
    mins = max((t1 - t0) / 60, 1e-9)
    changes = sum(1 for p, q in zip(walks, walks[1:]) if p["way"] != q["way"])
    quick = sum(1 for p, q in zip(walks, walks[1:]) if p["way"] != q["way"] and q["t"] - (p["t"] + p["s"]) < 0.5)
    lengths = [w["s"] for w in walks]
    return {"minutes": round(mins, 2), "walks": len(walks), "walks a minute": round(len(walks) / mins, 1),
            "walk s": _spread(lengths), "walks under 0.25 s": sum(1 for v in lengths if v < 0.25),
            "stops": stops, "changes of way a minute": round(changes / mins, 1),
            "changes of way within 0.5 s": quick}


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("keys", "moves"):
        sys.exit(__doc__)
    day = _day(a[1])
    t0 = _at(day, a[2]) if len(a) > 2 else None
    t1 = _at(day, a[3]) if len(a) > 3 else None
    if a[0] == "keys":
        out = key_review(read_keys(a[1], t0, t1))
    else:
        if t0 is None or t1 is None:
            sys.exit("moves: give the stretch, HH:MM:SS HH:MM:SS")
        out = move_review(a[1], t0, t1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
