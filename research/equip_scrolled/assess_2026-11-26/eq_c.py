"""The equipment fair's lean by age, and three fixes scored on the later half of the days: a discount per day of age (fitted
on the earlier half), the sales moved with the item's clean price, both."""
import pickle, sys, math, collections, bisect
import numpy as np
D = pickle.load(open(sys.argv[1], "rb")); S = D["S"]
DAY = 86400e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
def wmed(v, w):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][np.searchsorted(c, c[-1] / 2)]
# each item's clean normal price at a time: the median of its last 50 clean normal sales before it (3+)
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
        if len(e) < 3: continue
        w = 0.5 ** (np.arange(len(e))[::-1] / 5); age = (t[i] - t[e]) / DAY
        ok = np.isfinite(b[e]) & np.isfinite(b[i])
        rows.append((r[4], y[i], wmed(y[e], w), wmed((y[e] - b[e] + b[i])[ok], w[ok]) if ok.sum() >= 3 else np.nan,
                     len(e), wmed(age, w), t[i], r[10], r[7] if r[7] is not None else np.nan))
A = np.array(rows); P, Y, F, FD, n, age, T, seg, live = A.T
big = F >= math.log10(40000)
split = np.median(T[big]); late = T > split
print(f"{int(big.sum())} sales of 40k+ copies with 3+ identical earlier sales; drift known for {np.isfinite(FD[big]).mean()*100:.0f}%")
d = Y - F
# day by day: the 40k+ copies against the last-20-sales fair
print("mean lean (price-weighted) of sold price against the last-20-sales fair, 40k+:")
for lo, hi in ((3, 9), (10, 19), (20, 20)):
    m = big & (n >= lo) & (n <= hi)
    print(f"   {lo}-{hi} sales: mean {pc(np.average(d[m], weights=P[m]))}  plain mean {pc(d[m].mean())}  middle {pc(np.median(d[m]))}  age of the sales (middle) {np.median(age[m]):.1f} d")
# the discount per day: least squares of d on age over the earlier half (through 0)
m = big & ~late
k = float((d[m] * age[m]).sum() / (age[m] ** 2).sum())
k2 = float(np.median(d[m & (age > .5)] / age[m & (age > .5)]))
print(f"\nfitted on the earlier half: the sold price is {pc(k)} per day of the sales' age (middle of the ratios {pc(k2)})")
cand = {"now (last 20 sales)": F, "age discount": F + k * np.minimum(age, 7), "moved with clean price": np.where(np.isfinite(FD), FD, F),
        "live (with asks)": np.where(np.isfinite(live), live, F)}
print("\nscored on the later half, 40k+ (mean lean, miss; price-weighted):")
for lo, hi in ((3, 4), (5, 9), (10, 19), (20, 20), (3, 20)):
    m = big & late & (n >= lo) & (n <= hi)
    print(f"  {lo}-{hi} sales ({int(m.sum())} sales, {P[m].sum()/1e6:,.0f}M): " + " | ".join(
        f"{nm}: {pc(np.average((Y - f)[m], weights=P[m]))} / {pc(np.average(np.abs(Y - f)[m], weights=P[m]))[1:]}" for nm, f in cand.items()))
print("\nthe same, each sale equal:")
for lo, hi in ((3, 4), (5, 9), (10, 19), (20, 20), (3, 20)):
    m = big & late & (n >= lo) & (n <= hi)
    print(f"  {lo}-{hi} sales: " + " | ".join(f"{nm}: {pc((Y - f)[m].mean())} / {pc(np.abs(Y - f)[m].mean())[1:]}" for nm, f in cand.items()))
# is what is left after the age discount still a thin-group lean?
f2 = cand["age discount"]
print("\nafter the age discount, later half, by age of the sales (each sale equal, mean lean):")
for a, b in ((0, .5), (.5, 1), (1, 2), (2, 4), (4, 99)):
    out = f"  age {a}-{b} d: "
    for lo, hi in ((3, 9), (10, 20)):
        m = big & late & (n >= lo) & (n <= hi) & (age >= a) & (age < b)
        out += f"{lo}-{hi} sales {pc((Y - F)[m].mean())} -> {pc((Y - f2)[m].mean())} ({int(m.sum())})   "
    print(out)
# how far below fair must a thin copy be listed to be a normal sale: quantiles of sold/fair
print("\nsold price / fair, 40k+, 3-9 sales, later half: quantiles 10 25 50 75 90")
m = big & late & (n <= 9)
print("   now          ", " ".join(f"{10**q:.2f}" for q in np.percentile(d[m], [10, 25, 50, 75, 90])))
print("   age discount ", " ".join(f"{10**q:.2f}" for q in np.percentile((Y - f2)[m], [10, 25, 50, 75, 90])))
m = big & late & (n == 20)
print("   20 sales, now", " ".join(f"{10**q:.2f}" for q in np.percentile(d[m], [10, 25, 50, 75, 90])))
pickle.dump({"A": A, "k": k}, open(sys.argv[1].replace("eq.pkl", "eq_c.pkl"), "wb"))
