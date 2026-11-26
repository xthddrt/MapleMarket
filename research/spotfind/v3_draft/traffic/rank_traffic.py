import json, sys, time, collections
sys.path.insert(0, sys.argv[2])
import room_space as R
S = sys.argv[1]
F = json.load(open(S + "/traffic_factors.json"))
TOP = {975, -416, -445}
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "cave ledge", 34: "ground"}
UP = lambda y: "top floor" if y in TOP else "one floor up" if y in (1185, -206) else "door's floor or beside it"
def traffic(ch, room, y): return F["ch"][str(ch)] * F["room"][str(room)] * F["up"][UP(y)]
usual = collections.defaultdict(list)
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line); usual[l["ch"]].append(len(l["shops"]))
usual = {c: sum(v) / len(v) for c, v in usual.items()}
now, latest = time.time(), {}
for line in open(S + "/looks_now.jsonl"):
    l = json.loads(line); k = (l["ch"], l["room"])
    if k not in latest or l["t"] > latest[k]["t"]: latest[k] = l
rows, seen = [], 0
for (ch, room), l in latest.items():
    age = (now - l["t"]) / 60
    if age > 240: continue
    seen += 1
    st = [(s[1], s[2]) for s in l["shops"] if s[5] <= 3]
    sp = [s for s in R.spots(room, st) if s[1] not in TOP]
    if not 2 <= len(sp) <= 4: continue
    vals = sorted(((traffic(ch, room, y), x, y) for x, y, w in sp), reverse=True)
    sale = sorted((R.value(y, len(st), usual[ch]) for x, y, w in sp), reverse=True)[1]
    rows.append((vals[1][0], ch, room, age, len(st), len(sp), vals, sale))
rows.sort(reverse=True)
v2 = [r[0] for r in rows]
print(time.strftime("%H:%M"), f"rooms looked at in the last 4 h: {seen}; with 2-4 free spots (top floor left out): {len(rows)}")
print(f"2nd best free spot's traffic value: best {max(v2):.2f}, median {sorted(v2)[len(v2) // 2]:.2f}, worst {min(v2):.2f}")
def show(r):
    v, ch, room, age, n, k, vals, sale = r
    return (f"   ch {ch:2d} room {room:2d}: {n:2d} stores, {k} free, {age:3.0f} min ago | traffic of the best 3: " + ", ".join(f"{val:.2f} ({NAME[y]})" for val, x, y in vals[:3])
            + f" | sale speed {sale:.2f}")
print("top 15:"); [print(show(r)) for r in rows[:15]]
print("bottom 3:"); [print(show(r)) for r in rows[-3:]]
r1 = [r for r in rows if r[2] <= 3]
print(f"in rooms 1-3: {len(r1)}"); 
by = collections.Counter("rooms 1-3" if r[2] <= 3 else "rooms 4-6" if r[2] <= 6 else "rooms 7-11" if r[2] <= 11 else "rooms 12-20" for r in rows)
print(dict(by))
json.dump([[round(r[0], 3), r[1], r[2], round(r[3]), r[4], r[5], [[round(a, 3), NAME[y], x] for a, x, y in r[6]], round(r[7], 3)] for r in rows], open(S + "/rank_traffic.json", "w"))
