"""How good an approximation is the equipment demand cut at K = 0.10 (owner, 2026-12-04: "ok with K = 0.1, how good of an
approximation is the demand cut"): fair x (1 - K / sqrt(1 + n)), n = the group's identical sales in the 3 days before
(at most 20), against every equipment sale with a fair of 60k+ (the lean state's e_sale, the fair just before the sale).

    <repo>/.venv-research/bin/python demand_cut_check.py <lean state.db>

1. by n: the middle sale against the cut fair at K 0, 0.10 and 0.14 (live), each sale once and by mesos; the spread of
   single sales (25th-75th percentile of sale / cut fair at 0.10)
2. the thin groups (n 0-2) by fair: is the cut right for cheap and dear pieces alike?
3. over time: before 11-28 (the live fit's data), 11-28 to 12-01 (prices rising), 12-02 to 12-03 (falling)
4. the typical miss (median |log sale / cut fair|), each sale once and by mesos
"""
import bisect, collections, sqlite3, sys
import numpy as np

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
lt = t.astype("datetime64[ms]") - np.timedelta64(6, "h")
cut = lambda k: 1 - k / np.sqrt(1 + n)


def med(v, w=None):
    if w is None:
        return float(np.median(v))
    o = np.argsort(v); c = np.cumsum(w[o]); return float(v[o][np.searchsorted(c, c[-1] / 2)])


B = [(0, 0), (1, 1), (2, 2), (3, 5), (6, 11), (12, 19), (20, 20)]
lab = lambda lo, hi: f"{lo}-{hi}" if hi != lo else str(lo)
print(f"{len(R):,} equipment sales with a fair of 60k+, {str(lt.min())[:10]} to {str(lt.max())[:10]}\n")
print("1. middle sale / cut fair (1.00 = right on average); each sale once | by mesos; the spread of single sales at K 0.10")
print(f"   {'n':>6} | {'K 0':>6} {'K 0.10':>7} {'K 0.14':>7} | {'K 0':>6} {'K 0.10':>7} {'K 0.14':>7} | 25th-75th pct at 0.10 | sales")
for lo, hi in B:
    m = (n >= lo) & (n <= hi)
    a = [med(p[m] / (F[m] * cut(k)[m])) for k in (0, 0.10, 0.14)]
    b = [med(p[m] / (F[m] * cut(k)[m]), p[m]) for k in (0, 0.10, 0.14)]
    q = np.percentile(p[m] / (F[m] * cut(0.10)[m]), [25, 75])
    print(f"   {lab(lo, hi):>6} | {a[0]:6.3f} {a[1]:7.3f} {a[2]:7.3f} | {b[0]:6.3f} {b[1]:7.3f} {b[2]:7.3f} | {q[0]:.2f} - {q[1]:.2f}             | {m.sum():,}")
print("\n2. thin groups (0-2 identical sales in 3 days) by fair: middle sale / cut fair at K 0.10, each sale once (the cut there: 0.90-0.94)")
for lo_f, hi_f in ((60e3, 150e3), (150e3, 500e3), (500e3, 2e6), (2e6, 1e12)):
    m = (n <= 2) & (F >= lo_f) & (F < hi_f)
    if m.sum() >= 30:
        print(f"   fair {lo_f / 1e3:,.0f}k-{(f'{hi_f / 1e6:g}M' if hi_f < 1e12 else 'up'):>5} | {med(p[m] / (F[m] * cut(0.10)[m])):.3f} (no cut {med(p[m] / F[m]):.3f}) | {m.sum():,} sales")
print("\n3. over time, thin groups (n 0-2) and all: middle sale / cut fair at K 0.10, each sale once | by mesos")
for name, a_, b_ in (("to 11-28 (the live fit's days)", "2000-01-01", "2026-11-28T09:44"), ("11-28 to 12-01 (rising)", "2026-11-28T09:44", "2026-12-02"),
                     ("12-02 to 12-03 (falling)", "2026-12-02", "2100-01-01")):
    w = (lt >= np.datetime64(a_)) & (lt < np.datetime64(b_))
    th = w & (n <= 2)
    r = p / (F * cut(0.10))
    print(f"   {name:31} thin {med(r[th]):.3f} | {med(r[th], p[th]):.3f} ({th.sum():,})   all {med(r[w]):.3f} | {med(r[w], p[w]):.3f} ({w.sum():,})")
print("\n4. the typical miss, median |sale / cut fair - 1|: each sale once | by mesos")
for k in (0, 0.10, 0.14):
    e = np.abs(np.log(p / (F * cut(k))))
    print(f"   K {k:.2f}: {100 * (np.exp(med(e)) - 1):5.2f}% | {100 * (np.exp(med(e, p)) - 1):5.2f}%")
