import json, sys, collections
sys.path.insert(0, sys.argv[2])
import room_space as R
import numpy as np
S = sys.argv[1]
L = [json.loads(l) for l in open(S + "/looks.jsonl")]
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
# 1. how full rooms get against what the model says an empty room holds
for name, rooms in (("A", A), ("B", tuple(r for r in range(1, 21) if r not in A))):
    n = np.array([sum(1 for s in l["shops"] if s[5] <= 3) for l in L if l["room"] in rooms])
    cap0, cap16 = R.count(rooms[0], [], width=0), R.count(rooms[0], [], width=16)
    print(f"layout {name}: an empty room holds {cap0} to the pixel ({cap16} with 16 px each); stores seen per look: median {np.median(n):.0f}, 99% {np.percentile(n, 99):.0f}, most {n.max()}")
# 2. the count against what happened next: same channel and room, the next look 10-120 min later
by = collections.defaultdict(list)
for l in L:
    l["S"] = {s[0]: (s[1], s[2]) for s in l["shops"] if s[5] <= 3}
    by[(l["ch"], l["room"])].append(l)
rows = []
for key, v in by.items():
    v.sort(key=lambda l: l["t"])
    for a, b in zip(v, v[1:]):
        gap = (b["t"] - a["t"]) / 60
        if not 10 <= gap <= 120:
            continue
        st = list(a["S"].values())
        new = [xy for acct, xy in b["S"].items() if acct not in a["S"]]
        stay = [xy for acct, xy in a["S"].items() if acct in b["S"]]
        # of the new stores, those that fit beside every store of the first look (none had to leave for them)
        fit = [xy for xy in new if all(abs(xy[0] - x) >= R.GAP or abs(xy[1] - y) >= R.REACH for x, y in st)]
        rows.append((key[1], R.count(key[1], st, width=0), R.count(key[1], st), len(fit), len(new), len(a["S"]) - len(stay), gap, key[0]))
rows = np.array(rows, float)
print("pairs of looks 10-120 min apart:", len(rows))
print("free spots at the first look (16 px each) -> at the next look: share with a new store in a place that was free | new stores there, mean | most")
for k in (0, 1, 2, 3, 4, 5):
    m = rows[:, 2] == k if k < 5 else rows[:, 2] >= 5
    if m.sum(): print(f"   {k}{'+' if k == 5 else ' '}: {int(m.sum()):6d} looks | {100 * (rows[m, 3] > 0).mean():5.1f}% | {rows[m, 3].mean():.2f} | {int(rows[m, 3].max())}")
over = rows[:, 3] > rows[:, 1]
print(f"more new stores fitted beside the old ones than the model's count to the pixel: {int(over.sum())} of {len(rows)} ({100 * over.mean():.2f}%)")
over16 = rows[:, 3] > rows[:, 2]
print(f"... than its count with 16 px each: {int(over16.sum())} ({100 * over16.mean():.2f}%)")
json.dump(rows.tolist(), open(S + "/eval_rows.json", "w"))
