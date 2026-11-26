import json, sys, time, collections
sys.path.insert(0, sys.argv[2])
import room_space as R
S = sys.argv[1]
TOP = {975, -416, -445}
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "cave ledge", 34: "ground"}
usual = collections.defaultdict(list)
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line); usual[l["ch"]].append(len(l["shops"]))
usual = {c: sum(v) / len(v) for c, v in usual.items()}
now, latest = time.time(), {}
for line in open(S + "/looks_now.jsonl"):
    l = json.loads(line); k = (l["ch"], l["room"])
    if k not in latest or l["t"] > latest[k]["t"]: latest[k] = l
rows = []
for (ch, room), l in latest.items():
    age = (now - l["t"]) / 60
    if age > 240: continue
    st = [(s[1], s[2]) for s in l["shops"] if s[5] <= 3]
    sp = [s for s in R.spots(room, st) if s[1] not in TOP]
    if not 2 <= len(sp) <= 4: continue
    vals = sorted(((R.value(y, len(st), usual[ch]), x, y) for x, y, w in sp), reverse=True)
    rows.append((vals[1][0], ch, room, age, len(st), len(sp), vals))
rows.sort(reverse=True)
print(f"rooms with 2-4 free spots (top floor left out), looked at in the last 4 h: {len(rows)}; by the worth of their 2nd best free spot")
v2 = [r[0] for r in rows]
print(f"2nd best spot's worth: best {max(v2):.3f}, median {sorted(v2)[len(v2) // 2]:.3f}, worst {min(v2):.3f}")
def show(r):
    v, ch, room, age, n, k, vals = r
    return f"   ch {ch:2d} room {room:2d}: {n:2d} stores, {k} free, {age:3.0f} min ago | " + ", ".join(f"{val:.3f} {NAME[y]} x {x}" for val, x, y in vals[:3])
print("top 12:"); [print(show(r)) for r in rows[:12]]
print("bottom 5:"); [print(show(r)) for r in rows[-5:]]
full = [r for r in rows if r[4] >= 18]
print(f"the fuller ones (18+ stores): {len(full)}; top 8:"); [print(show(r)) for r in full[:8]]
json.dump([[round(r[0], 4), r[1], r[2], round(r[3]), r[4], r[5], [[round(a, 4), NAME[y], x] for a, x, y in r[6]]] for r in rows], open(S + "/rank_now.json", "w"))
