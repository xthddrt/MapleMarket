"""Every equipment sale with a fair (3+ identical sales before it, fair 40k+): sale price / the fair just before it, by
how many identical sales the group had in the 3 days before (its demand). The lean state's e_sale."""
import bisect, collections, sqlite3, sys
import numpy as np
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
print([c[1] for c in st.execute("PRAGMA table_info(e_sale)")])
D = 86400e3
by = collections.defaultdict(list)
for item, cell, t, price, f, ns in st.execute("SELECT item, cell, t, price, fair, ns FROM e_sale ORDER BY t"):
    by[(item, cell)].append((t, price, f, ns))
rows = []
for g, S in by.items():
    ts = [s[0] for s in S]
    for i, (t, price, f, ns) in enumerate(S):
        if f is None or ns is None or ns < 3 or 10 ** f < 40_000:
            continue
        n3 = i - bisect.bisect_left(ts, t - 3 * D)
        age = (t - ts[i - 1]) / D if i else None
        rows.append((n3, age, price / 10 ** f, 10 ** f, t))
print(f"{len(rows):,} sales with a fair")
R = np.array([(a, b if b is not None else np.nan, c, d, e) for a, b, c, d, e in rows])
t_mid = np.median(R[:, 4])
def line(name, m):
    r = R[m, 2]
    if len(r) < 30: return
    q = np.quantile(r, [.1, .25, .5, .75])
    late = R[m & (R[:, 4] > t_mid), 2]
    print(f"   {name:26s} {len(r):7,d} sales | sold at / fair: 10% {q[0]:.2f}  25% {q[1]:.2f}  median {q[2]:.2f}  75% {q[3]:.2f} | "
          f"under 0.8 of fair {100 * (r < .8).mean():4.1f}% | later half median {np.median(late) if len(late) else float('nan'):.2f}")
print("\nBY IDENTICAL SALES IN THE 3 DAYS BEFORE")
for name, a, b in (("none", 0, 1), ("1", 1, 2), ("2", 2, 3), ("3-5", 3, 6), ("6-11", 6, 12), ("12-29", 12, 30), ("30+", 30, 1e9)):
    line(name, (R[:, 0] >= a) & (R[:, 0] < b))
print("\nBY THE NEWEST IDENTICAL SALE'S AGE")
for name, a, b in (("under 6 h", 0, .25), ("6-24 h", .25, 1), ("1-2 d", 1, 2), ("2-3 d", 2, 3), ("3-7 d", 3, 7), ("7 d+", 7, 1e9)):
    line(name, (R[:, 1] >= a) & (R[:, 1] < b))
print("\nBY FAIR (all)")
for name, a, b in (("40-100k", 4e4, 1e5), ("100-300k", 1e5, 3e5), ("300k-1m", 3e5, 1e6), ("1m+", 1e6, 1e12)):
    line(name, (R[:, 3] >= a) & (R[:, 3] < b))
print("\nNO OR ONE SALE IN 3 DAYS, BY FAIR")
for name, a, b in (("40-100k", 4e4, 1e5), ("100-300k", 1e5, 3e5), ("300k-1m", 3e5, 1e6), ("1m+", 1e6, 1e12)):
    line(name, (R[:, 0] < 2) & (R[:, 3] >= a) & (R[:, 3] < b))
