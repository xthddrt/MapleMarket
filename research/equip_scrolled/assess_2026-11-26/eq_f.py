"""Does a copy's price move with its item's clean price? By how many times the clean price the copy is worth (a +4 attack
Work Gloves: ~1000x) and by kind. pass = the share of the clean price's move that the copies' prices followed (1: all of it)."""
import pickle, sys, math, collections, bisect
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S = D["S"]
DAY = 86400e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
def wmed(v, w):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][np.searchsorted(c, c[-1] / 2)]
cl = collections.defaultdict(lambda: ([], []))
for r in S:
    if r[10] == 0: cl[r[1]][0].append(r[3]); cl[r[1]][1].append(math.log10(r[4]))
def base(item, t):
    T, Yc = cl[item]; k = bisect.bisect_left(T, t)
    return float(np.median(Yc[max(0, k - 50):k])) if k >= 3 else np.nan
g = collections.defaultdict(list)
for r in S: g[(r[1], r[2])].append(r)
rows = []
for (item, c), rs in g.items():
    if len(rs) < 4: continue
    t = np.array([r[3] for r in rs], float); y = np.log10([r[4] for r in rs]); b = np.array([base(item, x) for x in t])
    for i in range(3, len(rs)):
        r = rs[i]
        e = np.array([j for j in range(i) if t[j] < t[i] and rs[j][5] != r[5] and not (r[6] and rs[j][6] == r[6])][-20:], int)
        if len(e) < 3 or not np.isfinite(b[i]) or np.isfinite(b[e]).sum() < 3: continue
        w = 0.5 ** (np.arange(len(e))[::-1] / 5); ok = np.isfinite(b[e])
        f = wmed(y[e], w)
        rows.append((r[4], y[i], f, wmed((y[e] - b[e] + b[i])[ok], w[ok]), len(e), t[i], r[10], b[i] - wmed(b[e][ok], w[ok]), f - b[i], b[i]))
A = np.array(rows); P, Y, F, FD, n, T, seg, move, ratio, B = A.T
big = F >= math.log10(40000); late = T > np.median(T[big]); thin = n < 10
d = Y - F
def passed(m):
    m = m & (np.abs(move) > 0.02)          # (the clean price moved 5%+ between the sales used and now)
    if m.sum() < 80: return "      "
    return f"{float((d[m] * move[m]).sum() / (move[m] ** 2).sum()):5.2f}"
def score(m):
    if m.sum() < 80: return ""
    return (f"{int(m.sum()):5d} sales | now: middle {10**np.median(d[m]):.2f} miss {pc(np.average(np.abs(d[m]), weights=P[m]))[1:]}"
            f" | moved: middle {10**np.median((Y - FD)[m]):.2f} miss {pc(np.average(np.abs(Y - FD)[m], weights=P[m]))[1:]}")
print("40k+ copies, under 10 identical sales, later half of the days. ratio = copy's fair / the item's clean price")
RB = ((-9, math.log10(1.5), "under 1.5x"), (math.log10(1.5), math.log10(5), "1.5-5x"), (math.log10(5), 1.5, "5-30x"), (1.5, 9, "30x+"))
for lo, hi, nm in RB:
    m = big & thin & (ratio >= lo) & (ratio < hi)
    print(f"  ratio {nm:10s} pass {passed(m)} | {score(m & late)}")
print("by kind:")
for k, nm in enumerate(("clean normal", "clean odd stats", "scrolled finished", "scrolled slots left", "scrolled no points")):
    m = big & thin & (seg == k)
    print(f"  {nm:20s} pass {passed(m)} | {score(m & late)}")
print("scrolled (finished or slots left) by ratio:")
for lo, hi, nm in RB:
    m = big & thin & ((seg == 2) | (seg == 3)) & (ratio >= lo) & (ratio < hi)
    print(f"  ratio {nm:10s} pass {passed(m)} | {score(m & late)}")
print("by the clean price itself (a cheap item's clean price is noisy):")
for lo, hi in ((0, 4), (4, 4.6), (4.6, 5.3), (5.3, 9)):
    m = big & thin & (B >= lo) & (B < hi)
    print(f"  clean price {10**lo:>9,.0f}-{10**hi:<13,.0f} pass {passed(m)} | {score(m & late)}")
print("how big the moves applied are (under 10 sales, later half): share of copies moved by more than 10% / 25%")
for lo, hi, nm in RB:
    m = big & thin & late & (ratio >= lo) & (ratio < hi)
    if m.sum(): print(f"  ratio {nm:10s} {np.mean(np.abs(move[m]) > math.log10(1.1))*100:3.0f}% / {np.mean(np.abs(move[m]) > math.log10(1.25))*100:3.0f}%   middle move {pc(np.median(move[m]))}")
# the owner's case: Work Gloves
wg = [i for i, nm in D["names"].items() if nm == "Work Gloves"]
m = np.zeros(len(A), bool)
ids = [r_ for r_ in rows]
print("\nWork Gloves, every copy with 3+ identical sales (all days):")
items = []
for (item, c), rs in g.items():
    if len(rs) < 4: continue
    t = np.array([r[3] for r in rs], float); y = np.log10([r[4] for r in rs]); b = np.array([base(item, x) for x in t])
    for i in range(3, len(rs)):
        r = rs[i]
        e = np.array([j for j in range(i) if t[j] < t[i] and rs[j][5] != r[5] and not (r[6] and rs[j][6] == r[6])][-20:], int)
        if len(e) < 3 or not np.isfinite(b[i]) or np.isfinite(b[e]).sum() < 3: continue
        items.append(item)
items = np.array(items)
for lo, hi, nm in RB:
    m = np.isin(items, wg) & (ratio >= lo) & (ratio < hi)
    if m.sum() >= 20:
        print(f"  ratio {nm:10s} {int(m.sum()):5d} sales | clean price moved (middle of the size) {pc(np.median(np.abs(move[m])))[1:]} | now: middle {10**np.median(d[m]):.2f} miss {pc(np.average(np.abs(d[m]), weights=P[m]))[1:]}"
              f" | moved: middle {10**np.median((Y - FD)[m]):.2f} miss {pc(np.average(np.abs(Y - FD)[m], weights=P[m]))[1:]}")
