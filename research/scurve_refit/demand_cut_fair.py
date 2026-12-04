"""Should the equipment demand cut depend on the fair as well as on the recent sales? (owner, 2026-12-04: "instead of
discount cut on just N, should you do it with some sort of formula with N and fair?")

    <repo>/.venv-research/bin/python demand_cut_fair.py <lean state.db>

Every equipment sale with a fair of 60k+ (the lean state's e_sale: the fair just before it, no cut); n = the group's
identical sales in the 3 days before (at most 20). The grid: the middle sale / fair in each cell of n and fair, each sale
once (within a cell the fairs are alike, so by mesos says the same). Candidates, each fitted on the first 60% of the
days to the cells' middles (the cells weighed by their mesos) and checked on the last 40%:
  A  1 - K / sqrt(1 + n)                          (the live shape; K 0.14 live, 0.10 the refit)
  B  1 - K x (fair / 100k)^-a / sqrt(1 + n)       (the cut shrinks for dear pieces when a > 0)
  C  1 - K / sqrt(1 + n) under a fair of T, none at T and over
Score on the last 40%: the cells' miss (meso-weighted mean |log middle sale / cut fair|), and the single sales' typical
miss (median |sale / cut fair - 1|), each sale once and by mesos.
"""
import bisect, collections, sqlite3, sys
import numpy as np
from scipy.optimize import minimize

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
DAY = 86_400_000
by = collections.defaultdict(list)
for item, cell, t, price, f, ns in st.execute("SELECT item, cell, t, price, fair, ns FROM e_sale ORDER BY t, sid"):
    by[(item, cell)].append((t, price, f, ns))
rows = []
for g, S in by.items():
    ts = [s[0] for s in S]
    for i, (t, price, f, ns) in enumerate(S):
        if f is None or ns is None or ns < 3 or not price or 10 ** f < 60e3:
            continue
        rows.append((t, price, 10 ** f, min(20, i - bisect.bisect_left(ts, t - 3 * DAY))))
R = np.array(rows, float)
t, p, F, n = R.T
NB = [(0, 0), (1, 2), (3, 5), (6, 11), (12, 19), (20, 20)]
FB = [(60e3, 150e3), (150e3, 500e3), (500e3, 2e6), (2e6, 1e12)]
ni = np.select([(n >= a) & (n <= b) for a, b in NB], range(len(NB)))
fi = np.select([(F >= a) & (F < b) for a, b in FB], range(len(FB)))
cut_t = t.min() + 0.6 * (t.max() - t.min())
FIT, TEST = t <= cut_t, t > cut_t
flab = lambda a, b: f"{a / 1e3:,.0f}k-" + (f"{b / 1e6:g}M" if b < 1e12 else "up")
nlab = lambda a, b: f"{a}-{b}" if b != a else str(a)

print(f"{len(R):,} equipment sales with a fair of 60k+; fitted on {FIT.sum():,} (first 60% of the days), checked on {TEST.sum():,}\n")
print("the grid, all the days: middle sale / fair (no cut), each sale once; sales in ( )")
print(f"   {'n in 3 days':>11} | " + " | ".join(f"{flab(a, b):>14}" for a, b in FB))
for j, (a, b) in enumerate(NB):
    cells = []
    for k in range(len(FB)):
        m = (ni == j) & (fi == k)
        cells.append(f"{np.median(p[m] / F[m]):.3f} ({m.sum():>5,})" if m.sum() >= 30 else f"{'-':>14}")
    print(f"   {nlab(a, b):>11} | " + " | ".join(cells))


def cells(m):
    """(middle sale / fair, mesos, n, fair) of each cell of the rows m with 30+ sales."""
    out = []
    for j in range(len(NB)):
        for k in range(len(FB)):
            c = m & (ni == j) & (fi == k)
            if c.sum() >= 30:
                out.append((np.median(p[c] / F[c]), p[c].sum(), np.median(n[c]), np.median(F[c])))
    return np.array(out)


def cut_A(nn, FF, th): return 1 - th[0] / np.sqrt(1 + nn)
def cut_B(nn, FF, th): return 1 - th[0] * (FF / 1e5) ** -th[1] / np.sqrt(1 + nn)
def cut_C(nn, FF, th): return np.where(FF < th[1], 1 - th[0] / np.sqrt(1 + nn), 1.0)


def cell_miss(C, fn, th):
    return float((C[:, 1] * np.abs(np.log(C[:, 0] / fn(C[:, 2], C[:, 3], th)))).sum() / C[:, 1].sum())


Cf, Ct = cells(FIT), cells(TEST)
fits = {"none": (cut_A, [0.0]), "live A (K 0.14)": (cut_A, [0.14]), "refit A (K 0.10)": (cut_A, [0.10])}
k = min(np.arange(0, 0.4, 0.005), key=lambda kk: cell_miss(Cf, cut_A, [kk]))
fits[f"A fitted (K {k:.3f})"] = (cut_A, [k])
b = min((minimize(lambda th: cell_miss(Cf, cut_B, th), s, method="Nelder-Mead") for s in ([0.1, 0.0], [0.1, 0.3], [0.2, 0.5])), key=lambda m: m.fun).x
fits[f"B (K {b[0]:.3f}, a {b[1]:.2f})"] = (cut_B, list(b))
c = min(((kk, T) for kk in np.arange(0, 0.4, 0.01) for T in (150e3, 300e3, 500e3, 1e6, 2e6, 5e6)), key=lambda th: cell_miss(Cf, cut_C, th))
fits[f"C (K {c[0]:.2f} under {c[1] / 1e3:,.0f}k)"] = (cut_C, list(c))


def wmed(v, w):
    o = np.argsort(v); cw = np.cumsum(w[o]); return float(v[o][np.searchsorted(cw, cw[-1] / 2)])


print("\non the last 40% of the days: the cells' miss (by mesos) | single sales' typical miss, each sale once | by mesos;"
      " the cut at n 0 for a fair of 100k / 500k / 3M")
for name, (fn, th) in fits.items():
    e = np.abs(np.log(p[TEST] / (F[TEST] * fn(n[TEST], F[TEST], th))))
    at = " / ".join(f"{float(fn(np.array([0.0]), np.array([v]), th)[0]):.3f}" for v in (1e5, 5e5, 3e6))
    print(f"   {name:28} | {100 * cell_miss(Ct, fn, th):5.2f}% | {100 * (np.exp(np.median(e)) - 1):5.2f}% | {100 * (np.exp(wmed(e, p[TEST])) - 1):5.2f}% | {at}")
