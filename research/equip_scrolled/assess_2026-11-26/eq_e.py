"""Is the fall steady (day by day), and a discount at the market's own measured fall, scored on the later half."""
import pickle, sys, math, collections
from datetime import datetime
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S = D["S"]
X = pickle.load(open(sys.argv[1].replace("eq.pkl", "eq_c.pkl"), "rb")); A = X["A"]
DAY = 86400e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
g = collections.defaultdict(list)
for r in S: g[(r[1], r[2])].append(r)
day = collections.defaultdict(list)
for rs in g.values():
    y = np.log10([r[4] for r in rs])
    if len(rs) >= 20 and np.median(y) >= math.log10(40000):
        for r, v in zip(rs, y - np.median(y)):
            day[datetime.fromtimestamp(r[3] / 1000).strftime("%m-%d")].append(v)
print("40k+ groups with 20+ sales: each day's middle sale against the group's own middle over the whole time")
print("  " + "  ".join(f"{d} {pc(np.median(v)).strip()}" for d, v in sorted(day.items()) if len(v) >= 50))
P, Y, F, FD, n, age, T, seg, live = A.T
big = F >= math.log10(40000); late = T > np.median(T[big])
# the market's fall, from the earlier half only: the middle slope of the groups with 6+ sales over 3+ days there
t_split = np.median(T[big]); sl = []
for rs in g.values():
    rs = [r for r in rs if r[3] <= t_split]
    if len(rs) >= 6:
        t = np.array([r[3] for r in rs]) / DAY; y = np.log10([r[4] for r in rs])
        if t.max() - t.min() >= 3 and np.median(y) >= math.log10(40000): sl.append(np.polyfit(t - t.mean(), y, 1)[0])
k = float(np.median(sl)); print(f"\nthe earlier half's fall: {pc(k)} a day ({len(sl)} groups)")
cand = {"now": F, "fall x age": F + k * np.minimum(age, 7), "with clean price": np.where(np.isfinite(FD), FD, F)}
print("later half, 40k+: middle sold/fair, mean lean and miss (price-weighted)")
for lo, hi in ((3, 4), (5, 9), (10, 19), (20, 20), (3, 20)):
    m = big & late & (n >= lo) & (n <= hi)
    print(f"  {lo}-{hi} sales ({int(m.sum())}): " + " | ".join(
        f"{nm}: middle {10**np.median((Y - f)[m]):.2f}, lean {pc(np.average((Y - f)[m], weights=P[m]))}, miss {pc(np.average(np.abs(Y - f)[m], weights=P[m]))[1:]}"
        for nm, f in cand.items()))
