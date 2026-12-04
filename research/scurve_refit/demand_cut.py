"""The equipment demand cut refitted on all the data (owner, 2026-12-04: "can you check the demand cut what is the best fit
and refit it with all data"). Live (equip_feed, e89fd75, 2026-11-28): fair x (1 - K / (1 + n)^P), K 0.14, P 0.5, n the
group's identical sales in the last D = 3 days (at most 20: the live table keeps a group's last 20 sales).

    <repo>/.venv-research/bin/python demand_cut.py <lean state.db> [<out.json>] [--count]
        --count: each sale weighs the same (the 11-28 fit's way), not by its mesos

Every equipment sale with a fair (the lean state's e_sale: 3+ identical sales before it; its fair, the raw fair just
before it, no cut), our list floor 60k+ (equip_feed.MIN_FAIR); its miss = log(price / cut fair). Candidates: D in 1, 2, 3,
5, 7 days, P in 0.5 (live) and 1 (a cut that fades faster with sales), K fitted (0.00-0.40 in 0.005 steps) to the
meso-weighted median |miss| on the first 60% of the days, scored on the last 40%; the best then refitted on all the days.
Per bucket of n: the middle sale against the cut fair (1.00 = unbiased), meso-weighted.
"""
import bisect, collections, json, sqlite3, sys
import numpy as np

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
COUNT = "--count" in sys.argv
OUT = next((a for a in sys.argv[2:] if not a.startswith("--")), None)
DAY, CAP, MIN_FAIR = 86_400_000, 20, 60_000
by = collections.defaultdict(list)
for item, cell, t, price, f, ns in st.execute("SELECT item, cell, t, price, fair, ns FROM e_sale ORDER BY t, sid"):
    by[(item, cell)].append((t, price, f, ns))
WINDOWS = (1, 2, 3, 5, 7)
rows = []
for g, S in by.items():
    ts = [s[0] for s in S]
    for i, (t, price, f, ns) in enumerate(S):
        if f is None or ns is None or ns < 3 or not price or 10 ** f < MIN_FAIR:
            continue
        rows.append([t, price, 10 ** f] + [min(CAP, i - bisect.bisect_left(ts, t - d * DAY)) for d in WINDOWS])
R = np.array(rows, float)
t, price, fair = R[:, 0], R[:, 1], R[:, 2]
w = np.ones(len(R)) if COUNT else price
print("weights: " + ("each sale the same" if COUNT else "each sale by its mesos"))
N = {d: R[:, 3 + j] for j, d in enumerate(WINDOWS)}
cut_t = t.min() + 0.6 * (t.max() - t.min())
fit, test = t <= cut_t, t > cut_t
day = lambda ms: np.datetime64(int(ms), "ms") - np.timedelta64(6, "h")
print(f"{len(R):,} equipment sales with a fair, 60k+ fair, {str(day(t.min()))[:16]} to {str(day(t.max()))[:16]} CST; "
      f"fitted on {fit.sum():,}, scored on {test.sum():,}")


def wmed(v, ww):
    o = np.argsort(v); c = np.cumsum(ww[o]); return float(v[o][np.searchsorted(c, c[-1] / 2)])


def cut(d, k, p):
    return 1 - k / (1 + N[d]) ** p


def score(m, d, k, p):
    e = np.log(price[m] / (fair[m] * cut(d, k, p)[m]))
    return wmed(np.abs(e), w[m]), wmed(e, w[m])


KS = np.arange(0, 0.4001, 0.005)
res = {"live": {"D": 3, "P": 0.5, "K": 0.14}}
s0 = score(test, 3, 0.0, 0.5)
print(f"\nno cut at all: miss {100 * (np.exp(s0[0]) - 1):.2f}%, middle sale {np.exp(s0[1]):.3f} of fair (last 40%)")
print(f"{'window':>7} {'shape':>12} {'K (first 60%)':>14} | last 40%: miss   middle sale / cut fair")
for d in WINDOWS:
    for p in (0.5, 1.0):
        k = min(KS, key=lambda kk: score(fit, d, kk, p)[0])
        a = score(test, d, k, p)
        res[f"D{d} P{p}"] = {"D": d, "P": p, "K": float(k), "miss_test": float(np.exp(a[0]) - 1), "mid_test": float(np.exp(a[1]))}
        live = " (live)" if (d, p) == (3, 0.5) else ""
        print(f"{d:>5} d {('1/sqrt(1+n)' if p == 0.5 else '1/(1+n)'):>12} {k:14.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%   {np.exp(a[1]):.3f}{live}")
a = score(test, 3, 0.14, 0.5)
print(f"{'live':>7} {'1/sqrt(1+n)':>12} {0.14:14.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%   {np.exp(a[1]):.3f}")
res["live"].update({"miss_test": float(np.exp(a[0]) - 1), "mid_test": float(np.exp(a[1]))})
best = min((v for k_, v in res.items() if k_ != "live"), key=lambda v: v["miss_test"])
allm = np.ones(len(R), bool)
kall = float(min(KS, key=lambda kk: score(allm, best["D"], kk, best["P"])[0]))
k3 = float(min(KS, key=lambda kk: score(allm, 3, kk, 0.5)[0]))
res["best"] = dict(best, K_all=kall)
res["live shape, all data"] = {"D": 3, "P": 0.5, "K_all": k3}
print(f"\nbest out of sample: {best['D']} days, {'1/sqrt(1+n)' if best['P'] == 0.5 else '1/(1+n)'}; refitted on all the data: K = {kall:.3f}")
print(f"the live shape (3 days, 1/sqrt(1+n)) refitted on all the data: K = {k3:.3f} (live 0.14)")
B = [(0, 0), (1, 1), (2, 2), (3, 5), (6, 11), (12, 19), (20, 20)]
print(f"\nby identical sales in the window (all the data): middle sale / fair, and / each cut fair (1.00 = unbiased); sales")
print(f"{'n':>7} | {'no cut':>7} {'live':>7} {'live K refit':>12} {'best refit':>10} | {'sales':>7}")
for lo, hi in B:
    m3 = (N[3] >= lo) & (N[3] <= hi); mb = (N[best["D"]] >= lo) & (N[best["D"]] <= hi)
    r0 = wmed(price[m3] / fair[m3], w[m3])
    r1 = wmed(price[m3] / (fair[m3] * cut(3, 0.14, 0.5)[m3]), w[m3])
    r2 = wmed(price[m3] / (fair[m3] * cut(3, k3, 0.5)[m3]), w[m3])
    r3 = wmed(price[mb] / (fair[mb] * cut(best["D"], kall, best["P"])[mb]), w[mb]) if mb.any() else float("nan")
    print(f"{f'{lo}-{hi}' if hi != lo else str(lo):>7} | {r0:7.3f} {r1:7.3f} {r2:12.3f} {r3:10.3f} | {m3.sum():7,}")
print("\nthe cut at n = 0, 1, 3, 8, 15, 20: live " + ", ".join(f"{1 - 0.14 / (1 + n) ** 0.5:.3f}" for n in (0, 1, 3, 8, 15, 20))
      + "; live shape refit " + ", ".join(f"{1 - k3 / (1 + n) ** 0.5:.3f}" for n in (0, 1, 3, 8, 15, 20))
      + "; best refit " + ", ".join(f"{1 - kall / (1 + n) ** best['P']:.3f}" for n in (0, 1, 3, 8, 15, 20)))
if OUT:
    json.dump(res, open(OUT, "w"), indent=1)
