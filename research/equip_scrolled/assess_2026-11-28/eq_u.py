"""Candidate fixes of the equipment fair against every sale with a fair (40k+, 3+ identical sales), fitted on the first
half of the days and scored on the second:
  F0  the fair as it is
  F1  demand discount: fair x (1 - k / sqrt(1 + identical sales in the 3 days before))
  F2  rival cap: min(fair, the cheapest identical copy another seller has had up unsold for a day)
  F3  both
  F4  stale-only discount: fair x (1 - k) when no identical sale in the last 24 h (one step, as the stale rule's reach)
Score: the middle sale against it (1.00 = unbiased), the miss (median |log10 error| as %), and the share of sales under
0.8 of it (a piece listed at it that only sells with a deep cut)."""
import bisect, collections, pickle, sqlite3, sys
import numpy as np
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
ep = pickle.load(open(sys.argv[2], "rb"))["rows"]
D = 86400.0
up = collections.defaultdict(list)   # group -> (first seen, last up, seller, path)
for r in ep:
    up[r["g"]].append((r["t0"], r["ts"] if r["ts"] is not None else r["tl"], r["seller"], r["path"]))
by = collections.defaultdict(list)
for item, cell, t, price, f, ns, seller in st.execute("SELECT item, cell, t, price, fair, ns, seller FROM e_sale ORDER BY t"):
    by[(item, cell)].append((t / 1e3, price, f, ns, seller))
rows = []
for g, S in by.items():
    ts = [s[0] for s in S]
    for i, (t, price, f, ns, seller) in enumerate(S):
        if f is None or ns is None or ns < 3 or 10 ** f < 40_000:
            continue
        n3 = i - bisect.bisect_left(ts, t - 3 * D)
        age = (t - ts[i - 1]) / D if i else 99.0
        c = None
        for a, b, sel, path in up.get(g, ()):
            if sel != seller and a <= t - D and b >= t:
                p = [pp for tt, pp in path if tt <= t]
                if p and (c is None or p[-1] < c):
                    c = p[-1]
        rows.append((t, price, 10 ** f, n3, age, c if c is not None else np.nan))
R = np.array(rows); t_mid = np.median(R[:, 0])
fit, test = R[R[:, 0] <= t_mid], R[R[:, 0] > t_mid]
print(f"{len(R):,} sales; fitted on {len(fit):,}, scored on {len(test):,}; a rival copy up a day: {100 * np.isfinite(R[:, 5]).mean():.0f}% of them")
F1 = lambda X, k: X[:, 2] * (1 - k / np.sqrt(1 + X[:, 3]))
F2 = lambda X: np.fmin(X[:, 2], np.where(np.isfinite(X[:, 5]), X[:, 5], np.inf))
F4 = lambda X, k: X[:, 2] * np.where(X[:, 4] > 1, 1 - k, 1.0)
miss = lambda X, F: float(np.median(np.abs(np.log10(X[:, 1] / F))))
k1 = min(np.arange(0, .41, .01), key=lambda k: miss(fit, F1(fit, k)))
k4 = min(np.arange(0, .41, .01), key=lambda k: miss(fit[fit[:, 4] > 1], F4(fit[fit[:, 4] > 1], k)))
k3 = min(np.arange(0, .41, .01), key=lambda k: miss(fit, np.fmin(F1(fit, k), F2(fit))))
print(f"fitted on the first half: F1 k = {k1:.2f}; F4 k = {k4:.2f}; F3 k = {k3:.2f}")
cands = [("F0 fair as it is", lambda X: X[:, 2]), (f"F1 demand discount (k {k1:.2f})", lambda X: F1(X, k1)), ("F2 rival cap", F2),
         (f"F3 both (k {k3:.2f})", lambda X: np.fmin(F1(X, k3), F2(X))), (f"F4 stale step (k {k4:.2f})", lambda X: F4(X, k4))]
segs = [("all sales", lambda X: X[:, 3] >= 0), ("0-2 sales in 3 days", lambda X: X[:, 3] < 3), ("3-11", lambda X: (X[:, 3] >= 3) & (X[:, 3] < 12)),
        ("12+", lambda X: X[:, 3] >= 12), ("a rival up at under 0.8 of fair", lambda X: X[:, 5] < 0.8 * X[:, 2])]
for sname, sf in segs:
    X = test[sf(test)]
    print(f"\n{sname} ({len(X):,} sales, second half)")
    for name, F in cands:
        r = X[:, 1] / F(X)
        print(f"   {name:32s} middle sale {np.median(r):.2f} of it | miss {100 * (10 ** miss(X, F(X)) - 1):4.1f}% | sold under 0.8 of it {100 * (r < .8).mean():4.1f}% | "
              f"it is {np.median(F(X) / X[:, 2]):.2f} of fair")
