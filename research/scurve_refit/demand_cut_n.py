"""The equipment demand cut on N, not on the count of sales in the last 3 days (owner, 2026-12-06: "should demand cuts
be made on the N value instead of number of sales in last 3 Days which can jump alot"). N: equip_feed.value's, each of
the group's last 20 identical sales weighing 0.5 ^ (its age / HALF_D days). Same data, weights and split as
demand_cut.py: K fitted on the first 60% of the days, scored on the last 40%.

    <repo>/.venv-research/bin/python demand_cut_n.py <lean state.db>
"""
import bisect, collections, sqlite3, sys
import numpy as np

st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
DAY, CAP, MIN_FAIR = 86_400_000, 20, 60_000
by = collections.defaultdict(list)
for item, cell, t, price, f, ns in st.execute("SELECT item, cell, t, price, fair, ns FROM e_sale ORDER BY t, sid"):
    by[(item, cell)].append((t, price, f, ns))
HALF = (2, 4, 7)
rows = []
for g, S in by.items():
    ts = np.array([s[0] for s in S], float)
    for i, (t, price, f, ns) in enumerate(S):
        if f is None or ns is None or ns < 3 or not price or 10 ** f < MIN_FAIR:
            continue
        age = (t - ts[max(0, i - CAP):i]) / DAY
        # (jump: how far the measure falls over the next day with no new sale, as a share of the cut it gives at K = 1)
        n3, n3_next = int((age < 3).sum()), int((age < 2).sum())
        rows.append([t, price, 10 ** f, n3, n3_next] + [float((0.5 ** (age / h)).sum()) for h in HALF])
R = np.array(rows, float)
t, price, fair = R[:, 0], R[:, 1], R[:, 2]
w = price
M = {"3-day count (live)": R[:, 3], **{f"N, half-life {h} d": R[:, 5 + j] for j, h in enumerate(HALF)}}
fit = t <= t.min() + 0.6 * (t.max() - t.min())
test = ~fit


def wmed(v, ww):
    o = np.argsort(v); c = np.cumsum(ww[o]); return float(v[o][np.searchsorted(c, c[-1] / 2)])


def score(m, n, k, p):
    e = np.log(price[m] / (fair[m] * (1 - k / (1 + n[m]) ** p)))
    return wmed(np.abs(e), w[m]), wmed(e, w[m])


KS = np.arange(0, 0.4001, 0.005)
print(f"{len(R):,} equipment sales with a fair, 60k+; K fitted on {fit.sum():,}, scored on {test.sum():,} (by mesos)")
print(f"{'measure':>20} {'shape':>12} {'K':>6} | last 40%: miss  middle sale / cut fair | cut at none, light, steady")
best = {}
for name, n in M.items():
    for p in (0.5, 1.0):
        k = float(min(KS, key=lambda kk: score(fit, n, kk, p)[0]))
        a = score(test, n, k, p)
        q = np.percentile(n, [10, 50, 90])
        best[(name, p)] = (a[0], k)
        print(f"{name:>20} {('1/sqrt(1+n)' if p == 0.5 else '1/(1+n)'):>12} {k:6.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%  {np.exp(a[1]):.3f}"
              f" | {100 * k:.1f}%, {100 * k / (1 + q[0]) ** p:.1f}%, {100 * k / (1 + q[2]) ** p:.1f}% (n {q[0]:.1f} / {q[1]:.1f} / {q[2]:.1f})")
a = score(test, M["3-day count (live)"], 0.08, 0.5)
print(f"{'live, K 0.08':>20} {'1/sqrt(1+n)':>12} {0.08:6.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%  {np.exp(a[1]):.3f}")
# how much the cut moves over a day in which the group has no sale (the count drops whole sales; N fades)
k3 = best[("3-day count (live)", 0.5)][1]
d3 = k3 / np.sqrt(1 + R[:, 4]) - k3 / np.sqrt(1 + R[:, 3])
print(f"\nthe cut's move over the next day with no new sale (median, 90th pct, largest), in points of fair:")
print(f"{'3-day count':>20}: {100 * np.median(d3):.2f}, {100 * np.percentile(d3, 90):.2f}, {100 * d3.max():.2f}")
for j, h in enumerate(HALF):
    k = best[(f"N, half-life {h} d", 0.5)][1]; n = R[:, 5 + j]
    d = k / np.sqrt(1 + n * 0.5 ** (1 / h)) - k / np.sqrt(1 + n)
    print(f"{f'N, half-life {h} d':>20}: {100 * np.median(d):.2f}, {100 * np.percentile(d, 90):.2f}, {100 * d.max():.2f}")
