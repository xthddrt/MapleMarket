"""Good against bad equipment: how they price, how fast they sell, how they keep their value.
clean copy (every slot left): its stats against the item's normal copy: above / normal / below / mixed
scrolled copy: scrolls that took against scrolls that failed: more took / even / more failed"""
import pickle, sys, math, collections
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S, C = D["S"], D["C"]
DAY = 86400e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
def cls(L, N, r, k):
    if L == N: return {1: "clean above normal", 0: "clean normal", -1: "clean below normal", 2: "clean mixed"}[r]
    if k is None: return "scrolled ?"
    f = N - L - k
    return "scrolled more took" if k > f else "scrolled more failed" if f > k else "scrolled even"
ORDER = ["clean above normal", "clean normal", "clean mixed", "clean below normal", "scrolled more took", "scrolled even", "scrolled more failed"]
MIN = math.log10(40000)
# 1. pricing: sold against the fair then (the runner's, with asks)
print("1. SOLD AGAINST FAIR (copies with a fair of 40k+): sales, mesos, sold/fair at the 25th 50th 75th, miss (price-weighted)")
by = collections.defaultdict(list)
for r in S:
    if r[7] is not None and r[7] >= MIN: by[cls(r[11], r[12], r[13], r[14])].append((math.log10(r[4]) - r[7], r[4], r[8]))
for c in ORDER:
    v = np.array(by[c]);
    if len(v) < 30: continue
    q = np.percentile(v[:, 0], [25, 50, 75])
    thin = v[v[:, 2] < 10]
    print(f"  {c:22s} {len(v):6d} {v[:,1].sum()/1e6:7.0f}M   {10**q[0]:.2f} {10**q[1]:.2f} {10**q[2]:.2f}   miss {pc(np.average(np.abs(v[:,0]), weights=v[:,1]))[1:]}"
          f"   | under 10 sales: {len(thin):5d}, middle {10**np.median(thin[:,0]) if len(thin) > 20 else float('nan'):.2f}")
# coverage: how much of each class has no fair at all (under 3 identical sales)
print("\n2. NO FAIR AT ALL (under 3 identical sales): share of each class's sales of 40,000+, and of their mesos")
cv = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
for r in S:
    if r[4] >= 40000:
        c = cv[cls(r[11], r[12], r[13], r[14])]; c[0] += 1; c[2] += r[4]
        if r[7] is None: c[1] += 1; c[3] += r[4]
for c in ORDER:
    a = cv[c]
    if a[0]: print(f"  {c:22s} {a[0]:6d} sales {a[2]/1e6:8.0f}M   no fair: {a[1]/a[0]*100:3.0f}% of sales, {a[3]/a[2]*100:3.0f}% of mesos")
tot = [sum(cv[c][i] for c in cv) for i in range(4)]
print(f"  {'all':22s} {tot[0]:6d} sales {tot[2]/1e6:8.0f}M   no fair: {tot[1]/tot[0]*100:3.0f}% of sales, {tot[3]/tot[2]*100:3.0f}% of mesos")
# 3. speed: listed copies (first reading) seen sold within 3 days, by ask / fair
sold = collections.defaultdict(list)
for r in S:
    if r[6]: sold[(r[1], r[6], r[2])].append(r[3])
t_end = max(r[3] for r in C)
print("\n3. LISTED COPIES SEEN SOLD WITHIN 3 DAYS (fair 40k+, first listed 3+ days before the data ends), by ask / fair")
bands = ((0, .8), (.8, 1.1), (1.1, 1.5), (1.5, 3), (3, 1e9))
print(" " * 24 + "".join(f"{f'{a}-{b}x' if b < 1e9 else f'{a}x+':>17s}" for a, b in bands) + "      all")
sp = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
for r in C:
    if r[7] is None or r[7] < MIN or r[3] > t_end - 3 * DAY or not r[6]: continue
    x = r[4] / 10 ** r[7]
    b = next(i for i, (a, z) in enumerate(bands) if a <= x < z)
    hit = any(r[3] < t <= r[3] + 3 * DAY for t in sold.get((r[1], r[6], r[2]), ()))
    for kk in (b, "all"):
        sp[cls(r[11], r[12], r[13], r[14])][kk][0] += 1; sp[cls(r[11], r[12], r[13], r[14])][kk][1] += hit
for c in ORDER:
    if sp[c]["all"][0] < 50: continue
    print(f"  {c:22s}" + "".join(f"{(f'{v[1]/v[0]*100:3.0f}% ({v[0]:5d})' if v[0] >= 30 else ''):>17s}" for v in (sp[c][i] for i in range(5)))
          + f"   {sp[c]['all'][1]/sp[c]['all'][0]*100:3.0f}%")
# what they ask: the middle ask / fair of each class (do sellers of bad copies overprice?)
print("\n   middle first ask / fair:  " + "  ".join(f"{c.split(' ',1)[1]}: {np.median([r[4] / 10 ** r[7] for r in C if r[7] is not None and r[7] >= MIN and cls(r[11], r[12], r[13], r[14]) == c]):.2f}" for c in ORDER))
# 4. value kept: each group's own trend, by class (groups of 40k+ with 6+ sales over 3+ days)
print("\n4. VALUE KEPT: each group's price trend a day (40k+ groups with 6+ sales over 3+ days): groups, middle, mesos-weighted mean, share falling")
g = collections.defaultdict(list)
for r in S: g[(r[1], r[2])].append(r)
tr = collections.defaultdict(list)
for rs in g.values():
    t = np.array([r[3] for r in rs]) / DAY; y = np.log10([r[4] for r in rs])
    if len(rs) >= 6 and t.max() - t.min() >= 3 and np.median(y) >= MIN:
        tr[cls(rs[0][11], rs[0][12], rs[0][13], rs[0][14])].append((np.polyfit(t - t.mean(), y, 1)[0], (10 ** y).sum()))
for c in ORDER:
    v = np.array(tr[c])
    if len(v) >= 8: print(f"  {c:22s} {len(v):5d}   {pc(np.median(v[:,0]))}   {pc(np.average(v[:,0], weights=v[:,1]))}   {np.mean(v[:,0] < 0)*100:3.0f}%")
