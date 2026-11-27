"""How far the equipment fair is from what copies sold at: by number of identical sales, by the age of those sales."""
import pickle, sys, math, collections
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S = D["S"]
DAY = 86400e3
def wmed(v, w):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][np.searchsorted(c, c[-1] / 2)]
g = collections.defaultdict(list)
for r in S: g[(r[1], r[2])].append(r)
rows = []   # (price, y, stored fair, ns stored, S_cur, S_drift, S_time, n, median age d, newest age d, seg, total prior)
for rs in g.values():
    if len(rs) < 4: continue
    t = np.array([r[3] for r in rs], float); y = np.log10([r[4] for r in rs]); b = np.array([np.nan if r[9] is None else r[9] for r in rs])
    for i in range(3, len(rs)):
        r = rs[i]
        e = [j for j in range(i) if t[j] < t[i] and rs[j][5] != r[5] and not (r[6] and rs[j][6] == r[6])]
        tot = len(e); e = np.array(e[-20:], int)
        if len(e) < 3: continue
        w = 0.5 ** (np.arange(len(e))[::-1] / 5)
        age = (t[i] - t[e]) / DAY
        s_cur = wmed(y[e], w)
        ok = np.isfinite(b[e]) & np.isfinite(b[i])
        s_dr = wmed((y[e] - b[e] + b[i])[ok], w[ok]) if ok.sum() >= 3 else s_cur
        s_tm = wmed(y[e], 0.5 ** (age / 3))
        rows.append((r[4], y[i], r[7] if r[7] is not None else np.nan, r[8], s_cur, s_dr, s_tm, len(e), wmed(age, w), age.min(), r[10], tot, age.max()))
A = np.array(rows, float); print(len(A), "sales with 3+ identical earlier sales by others")
P, Y = A[:, 0], A[:, 1]
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
def line(name, m):
    if m.sum() < 30: return
    out = f"{name:26s} {int(m.sum()):6d} sales {P[m].sum() / 1e6:8.0f}M"
    for k, lab in ((2, "live"), (4, "sales"), (5, "drift"), (6, "time")):
        d = Y[m] - A[m, k]; ok = np.isfinite(d)
        out += f" | {lab} bias {pc(np.median(d[ok]))} miss {pc(np.average(np.abs(d[ok]), weights=P[m][ok]))[1:]}"
    print(out)
print("bias = the middle sale against the fair (minus: sold under it). miss = average distance, weighted by price.")
print("live = what the runner had (sales + asks); sales = last 20 sales alone; drift = those moved with the item's clean price; time = weighted by age (half in 3 days)")
line("all", np.ones(len(A), bool))
for lo, hi in ((3, 4), (5, 9), (10, 19), (20, 20)):
    line(f"identical sales {lo}-{hi}", (A[:, 7] >= lo) & (A[:, 7] <= hi))
print("-- fair 40,000+ (what the buyer can buy)")
big = A[:, 4] >= math.log10(40000)
line("all 40k+", big)
for lo, hi in ((3, 4), (5, 9), (10, 19), (20, 20)):
    line(f" identical sales {lo}-{hi}", big & (A[:, 7] >= lo) & (A[:, 7] <= hi))
print("-- by the age of the sales used (their weighted middle), 40k+")
for lo, hi in ((0, 1), (1, 2), (2, 4), (4, 7), (7, 99)):
    line(f" age {lo}-{hi} d", big & (A[:, 8] >= lo) & (A[:, 8] < hi))
print("-- 3-9 identical sales, 40k+, by age")
for lo, hi in ((0, 1), (1, 2), (2, 4), (4, 7), (7, 99)):
    line(f" 3-9, age {lo}-{hi} d", big & (A[:, 7] < 10) & (A[:, 8] >= lo) & (A[:, 8] < hi))
print("-- by kind of copy, 40k+")
for k, nm in enumerate(("clean normal", "clean odd stats", "scrolled finished", "scrolled slots left", "scrolled no points")):
    line(" " + nm, big & (A[:, 10] == k))
print("-- spread of the sales used, 40k+: how far apart are a group's own sales")
pickle.dump(A, open(sys.argv[1].replace("eq.pkl", "eq_a.pkl"), "wb"))
