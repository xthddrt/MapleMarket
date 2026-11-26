import json, sys, collections
import numpy as np
S = sys.argv[1]
C = json.load(open(S + "/counts.json"))
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
known = [c for c in C if c[4] is not None]
print(f"looks {len(C)}; the current rule has a count for {len(known)} (rooms 1-11), none for rooms 12-20 ({len(C) - len(known)})")
cap = lambda v: min(v, 5)
for name, rooms in (("rooms 1-6", range(1, 7)), ("rooms 7-11", range(7, 12))):
    t = np.zeros((6, 6), int)
    for c in known:
        if c[1] in rooms: t[cap(c[4]), cap(c[5])] += 1
    print(f"{name}: rows = the current rule's count, columns = the new model's (0, 1, 2, 3, 4, 5+)")
    for k in range(6): print(f"   {k}{'+' if k == 5 else ' '} {t[k].tolist()}  ({t[k].sum()})")
    n = t.sum()
    print(f"   same count {100 * np.trace(t) / n:.0f}%; current says a spot, the new model none even to the pixel: "
          f"{sum(1 for c in known if c[1] in rooms and c[4] >= 1 and c[6] == 0)}; current 0, new 1+: {t[0, 1:].sum()} ({100 * t[0, 1:].sum() / n:.0f}%); current 2-4: {t[2:5].sum()}, new 2-4: {t[:, 2:5].sum()}, both: {t[2:5, 2:5].sum()}")
# where the new model's spots are that the current rule can't count
miss = collections.Counter()
for c in known:
    for x, y, w in c[7]:
        a = c[1] in A
        sx = x + (306 if a else 591)
        why = ("the top floor" if (not a and y == 975) or (a and y in (-416, -445)) else
               "left of the view's scored part" if sx < 130 else "right of the view's scored part" if sx > 1236 else "in view")
        miss[("A" if a else "B", why)] += 1
tot = collections.Counter()
for (lay, why), n in miss.items(): tot[lay] += n
print("the new model's spots in rooms 1-11, by where they are:")
for (lay, why), n in sorted(miss.items()): print(f"   layout {lay}: {why}: {n} ({100 * n / tot[lay]:.0f}%)")
# what happened next, by each rule's count: the next look at the same channel and room 10-60 min later
by = collections.defaultdict(list)
for c in C: by[(c[0], c[1])].append(c)
res = collections.defaultdict(list)
for v in by.values():
    v.sort(key=lambda c: c[2])
    for a, b in zip(v, v[1:]):
        if 10 * 60 <= b[2] - a[2] <= 60 * 60:
            res[("new", cap(a[5]))].append((b[5] >= 1, b[3] - a[3]))
            if a[4] is not None:
                res[("cur", cap(a[4]))].append((b[5] >= 1, b[3] - a[3]))
                res[("new 1-11", cap(a[5]))].append((b[5] >= 1, b[3] - a[3]))
print("the next look 10-60 min later: looks | share that still had a spot (new model) | stores added, mean")
for who in ("cur", "new 1-11", "new"):
    for k in range(6):
        r = res.get((who, k))
        if r: print(f"   {who:9} {k}{'+' if k == 5 else ' '}: {len(r):5d} | {100 * np.mean([x[0] for x in r]):5.1f}% | {np.mean([x[1] for x in r]):+.2f}")
