"""Three ways to move a thin group's old sales to now, by how many times the clean price the copy is worth:
item = with its item's clean price; market = with all equipment (one line: the middle move of the busy items' clean prices);
mix = item under 5x the clean price, market from 5x."""
import pickle, sys, math, collections, bisect
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S = D["S"]
H6 = 6 * 3600e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
def wmed(v, w):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][np.searchsorted(c, c[-1] / 2)]
cl = collections.defaultdict(lambda: ([], []))
for r in S:
    if r[10] == 0: cl[r[1]][0].append(r[3]); cl[r[1]][1].append(math.log10(r[4]))
def base(item, t):
    T, Yc = cl[item]; k = bisect.bisect_left(T, t)
    return float(np.median(Yc[max(0, k - 50):k])) if k >= 3 else np.nan
# the market line, every 6 h: the middle move of the clean prices of the busy items (200+ clean sales, 10k+) since the first point
t0, t1 = min(r[3] for r in S) + 8 * H6, max(r[3] for r in S)
grid = np.arange(t0, t1 + H6, H6)
busy = [i for i, (T, Yc) in cl.items() if len(T) >= 200 and np.median(Yc) >= 4 and np.isfinite(base(i, t0))]
M = np.array([[base(i, t) for t in grid] for i in busy]); idx = np.median(M - M[:, :1], axis=0)
mk = lambda t: np.interp(t, grid, idx)
print(f"market line from {len(busy)} busy items: " + "  ".join(f"{pc(v).strip()}" for v in idx[::4]) + "   (one a day)")
g = collections.defaultdict(list)
for r in S: g[(r[1], r[2])].append(r)
rows = []
for (item, c), rs in g.items():
    if len(rs) < 4: continue
    t = np.array([r[3] for r in rs], float); y = np.log10([r[4] for r in rs]); b = np.array([base(item, x) for x in t]); m_ = mk(t)
    for i in range(3, len(rs)):
        r = rs[i]
        e = np.array([j for j in range(i) if t[j] < t[i] and rs[j][5] != r[5] and not (r[6] and rs[j][6] == r[6])][-20:], int)
        if len(e) < 3: continue
        w = 0.5 ** (np.arange(len(e))[::-1] / 5); ok = np.isfinite(b[e]) & np.isfinite(b[i])
        f = wmed(y[e], w)
        rows.append((r[4], y[i], f, wmed((y[e] - b[e] + b[i])[ok], w[ok]) if ok.sum() >= 3 else f, wmed(y[e] - m_[e] + m_[i], w),
                     len(e), t[i], f - b[i] if np.isfinite(b[i]) else 9, r[10], item))
A = np.array(rows); P, Y, F, FI, FM, n, T, ratio, seg, item = A.T
big = F >= math.log10(40000); late = T > np.median(T[big]); thin = n < 10
FX = np.where(ratio < math.log10(5), FI, FM)
cand = (("now", F), ("item", FI), ("market", FM), ("mix", FX))
def score(m):
    return f"{int(m.sum()):5d} | " + " | ".join(f"{nm}: {10**np.median((Y - f)[m]):.2f} / {pc(np.average(np.abs(Y - f)[m], weights=P[m]))[1:]}" for nm, f in cand)
print("\nunder 10 identical sales, 40k+, later half: sales | middle sold/fair / miss")
for lo, hi, nm in ((-9, math.log10(1.5), "under 1.5x"), (math.log10(1.5), math.log10(5), "1.5-5x"), (math.log10(5), 1.5, "5-30x"), (1.5, 8, "30x+"), (-9, 10, "all")):
    m = big & thin & late & (ratio >= lo) & (ratio < hi)
    print(f"  ratio {nm:10s} {score(m)}")
print("by kind:")
for k, nm in enumerate(("clean normal", "clean odd stats", "scrolled finished", "scrolled slots left", "scrolled no points")):
    m = big & thin & late & (seg == k)
    if m.sum() >= 60: print(f"  {nm:20s} {score(m)}")
print("10+ identical sales (left as now in the proposal), for comparison:")
print(f"  10-19 sales       {score(big & late & (n >= 10) & (n < 20))}")
print(f"  20 sales          {score(big & late & (n == 20))}")
wg = [i for i, nm in D["names"].items() if nm == "Work Gloves"]
m = np.isin(item, wg) & (ratio >= 1.5) & (ratio < 8)
print(f"\nWork Gloves worth 30x+ their clean price (the attack ones), all days, any number of sales:\n  {score(m)}")
print(f"  of them under 10 sales: {score(m & thin)}")
