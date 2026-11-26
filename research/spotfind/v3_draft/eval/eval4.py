import json, sys, collections
import numpy as np
S = sys.argv[1]
C = json.load(open(S + "/counts.json"))
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
TOP = {975, -416, -445}
for c in C:
    c.append(sum(1 for x, y, w in c[7] if y not in TOP))     # [8]: the new model's spots off the top floor
cap = lambda v: min(v, 5)
known = [c for c in C if c[4] is not None]
for name, rooms in (("rooms 1-6", range(1, 7)), ("rooms 7-11", range(7, 12))):
    t = np.zeros((6, 6), int)
    for c in known:
        if c[1] in rooms: t[cap(c[4]), cap(c[8])] += 1
    print(f"{name}, the top floor left out of the new model too: rows = current, columns = new (0, 1, 2, 3, 4, 5+)")
    for k in range(6): print(f"   {k}{'+' if k == 5 else ' '} {t[k].tolist()}  ({t[k].sum()})")
    n = t.sum()
    print(f"   same count {100 * np.trace(t) / n:.0f}%; current 0 and new 1+: {t[0, 1:].sum()} ({100 * t[0, 1:].sum() / n:.0f}%), new 2+: {t[0, 2:].sum()}; "
          f"current 2-4: {t[2:5].sum()}, of those new 5+: {t[2:5, 5].sum()}; new 2-4: {t[:, 2:5].sum()}, of those current 0-1: {t[:2, 2:5].sum()}")
by = collections.defaultdict(list)
for c in C: by[(c[0], c[1])].append(c)
gaps = []
res = collections.defaultdict(list)
for v in by.values():
    v.sort(key=lambda c: c[2])
    for a, b in zip(v, v[1:]):
        g = (b[2] - a[2]) / 60
        gaps.append(g)
        if 10 <= g <= 150:
            if a[1] <= 11:
                res[("current", cap(a[4]))].append(b[8] >= 1)
                res[("new, rooms 1-11", cap(a[8]))].append(b[8] >= 1)
            res[("new, rooms 1-20", cap(a[8]))].append(b[8] >= 1)
gaps = np.array(gaps)
print(f"time to the same room's next look: median {np.median(gaps):.0f} min, 25% {np.percentile(gaps, 25):.0f}, 75% {np.percentile(gaps, 75):.0f}")
print("a room's count now (top floor left out) -> its next look 10-150 min later still had a spot (new model, off the top floor)")
for who in ("current", "new, rooms 1-11", "new, rooms 1-20"):
    print("   " + who + ": " + "; ".join(f"{k}{'+' if k == 5 else ''}: {100 * np.mean(res[(who, k)]):.0f}% of {len(res[(who, k)])}" for k in range(6) if res.get((who, k))))
for who, pick in (("current 2-4", lambda a: a[1] <= 11 and a[4] is not None and 2 <= a[4] <= 4), ("new 2-4", lambda a: 2 <= a[8] <= 4), ("new 2-3", lambda a: 2 <= a[8] <= 3),
                  ("new 2-4, rooms 7-11", lambda a: 7 <= a[1] <= 11 and 2 <= a[8] <= 4)):
    r = []
    for v in by.values():
        for a, b in zip(v, v[1:]):
            if 10 <= (b[2] - a[2]) / 60 <= 150 and pick(a): r.append(b[8] >= 1)
    print(f"   rooms picked by '{who}': {len(r)} looks, {100 * np.mean(r):.0f}% still had a spot at the next look")
