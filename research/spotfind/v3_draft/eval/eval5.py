import json, sys, collections
sys.path.insert(0, sys.argv[2])
import numpy as np
import room_space as R
S = sys.argv[1]
C = json.load(open(S + "/counts.json"))
L = [json.loads(l) for l in open(S + "/looks.jsonl")]
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
TOP = {975, -416, -445}
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "cave ledge", 34: "ground"}
cap = lambda v: min(v, 5)
# 1. inside what the current rule can see (the entrance view's scored part, off the top floor): do the two agree?
for name, rooms in (("rooms 1-6", range(1, 7)), ("rooms 7-11", range(7, 12))):
    t = np.zeros((6, 6), int)
    for c in C:
        if c[1] in rooms and c[4] is not None:
            off = 306 if c[1] in A else 591
            t[cap(c[4]), cap(sum(1 for x, y, w in c[7] if y not in TOP and 130 <= x + off <= 1236))] += 1
    print(f"{name}, only the new model's spots inside the current rule's view: same count {100 * np.trace(t) / t.sum():.0f}%, current higher {100 * np.tril(t, -1).sum() / t.sum():.1f}%, new higher {100 * np.triu(t, 1).sum() / t.sum():.1f}%")
# 2. each stretch of floor: how often a store stands in it, how often it has a spot, and how often a spot there is taken by the next look
by = collections.defaultdict(list)
for l in L:
    l["S"] = {s[0]: (s[1], s[2]) for s in l["shops"] if s[5] <= 3}
    by[(l["ch"], l["room"])].append(l)
st = collections.defaultdict(lambda: [0, 0, 0, 0, 0])   # (layout, y, a, b) -> looks, with a store, with a spot, spot looks with a next look, taken
for v in by.values():
    v.sort(key=lambda l: l["t"])
    for i, l in enumerate(v):
        room = l["room"]; lay = "A" if room in A else "B"
        stores = list(l["S"].values())
        sp = R.spots(room, stores)
        nxt = v[i + 1] if i + 1 < len(v) and 10 * 60 <= v[i + 1]["t"] - l["t"] <= 150 * 60 else None
        new = [xy for acct, xy in nxt["S"].items() if acct not in l["S"]] if nxt else []
        for y, runs in R.standable(room).items():
            for a, b in runs:
                # (rooms 1-6's portals sit a few px apart from room to room: the stretch named by its floor and order)
                k = (lay, y, sorted(runs).index((a, b)))
                e = st[k]
                e[0] += 1
                e[1] += any(sy == y and a <= sx <= b for sx, sy in stores)
                has = any(py == y and a <= px <= b for px, py, w in sp)
                e[2] += has
                if has and nxt:
                    e[3] += 1
                    e[4] += any(sy == y and a <= sx <= b for sx, sy in new)
print("each stretch of floor (layout, floor, from the left; the x of room 1 / room 7): looks with a store in it | with a free spot | a free spot taken by the next look (10-150 min)")
for (lay, y, i), e in sorted(st.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
    a, b = sorted(R.standable(1 if lay == "A" else 7)[y])[i]
    print(f"   {lay} {NAME[y]:10} x {a:5d}..{b:5d} ({b - a + 1:4d} px, holds {1 + (b - a) // 120}): store {100 * e[1] / e[0]:3.0f}% | spot {100 * e[2] / e[0]:3.0f}% | taken {100 * e[4] / max(e[3], 1):3.0f}% of {e[3]}")
