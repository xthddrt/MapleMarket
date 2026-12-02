"""Equipment: how much of what is listed at each price / fair sells, and how fast, by the copy's identical sales (N) and
fair (owner, 2026-12-01: "and what about table for etc and equips").

    <repo>/.venv-research/bin/python speed_equip.py <lean state.db folder>

A listing = one seller's copy (item, serial, seller), 3+ identical sales, priced against its group's fair when first
read (e_copy) or, when it was already sold the first time its shop was read, when seen sold (e_sale with no reading of it
before). Sold at that price = seen sold at 0.97+ of the first price. Listings first read (or seen sold) from two days
into the table to four days before its end, so each has four days to sell. Unlike scrolls and NX most equipment listings
never sell, so the table gives the share sold by each time, and the middle hours only where half do sell (the first
reading taken as 1.7 h after the listing, the scrolls' and NX's mean).
"""
import sqlite3, sys
import numpy as np, pandas as pd

st = sqlite3.connect(f"file:{sys.argv[1]}/state.db?mode=ro", uri=True)
H, AGE = 3600e3, 1.7
E = [0.80, 0.90, 0.95, 0.98, 1.00, 1.02, 1.04, 1.08, 1.15, 1.30]
lo, hi = st.execute("SELECT min(t), max(t) FROM e_copy").fetchone()
A, B = lo + 2 * 24 * H, hi - 4 * 24 * H
c = pd.read_sql("SELECT item, serial, seller, min(t) t0, price p0, fair f0, ns n0 FROM e_copy WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3 GROUP BY item, serial, seller", st)
s = pd.read_sql("SELECT item, serial, seller, t, price, fair, ns FROM e_sale WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3", st).sort_values("t").drop_duplicates(["item", "serial", "seller"])
allc = pd.read_sql("SELECT item, serial, seller, min(t) t0 FROM e_copy WHERE serial IS NOT NULL GROUP BY item, serial, seller", st)
m = s.merge(allc, on=["item", "serial", "seller"], how="left")
first = m[m.t0.isna() | (m.t0 >= m.t)]                        # sold before any reading of it
first = first[(first.t >= A) & (first.t <= B)].assign(r=lambda x: x.price / 10 ** x.fair, F=lambda x: 10 ** x.fair, n=lambda x: x.ns, h=0.0, sold=True)
c = c[(c.t0 >= A) & (c.t0 <= B)].merge(s[["item", "serial", "seller", "t", "price"]], on=["item", "serial", "seller"], how="left")
c["sold"] = c.t.notna() & (c.t > c.t0) & (c.price >= 0.97 * c.p0)
c = c.assign(r=c.p0 / 10 ** c.f0, F=10 ** c.f0, n=c.n0, h=np.where(c.sold, (c.t - c.t0) / H, np.inf))
d = pd.concat([first[["r", "F", "n", "h", "sold"]].assign(seen=False), c[["r", "F", "n", "h", "sold"]].assign(seen=True)], ignore_index=True)
print(f"equipment listings with 3+ identical sales, {pd.to_datetime(A, unit='ms'):%m-%d} to {pd.to_datetime(B, unit='ms'):%m-%d}: {len(d):,} ({int((~d.seen).sum()):,} already sold when first read)")

def table(lab, g):
    print(f"\n{lab}: {len(g):,} listings")
    print("  price / fair | listings | sold by the first reading | within 6 h | 24 h | 3 days | middle hours to sell")
    for a, b in zip(E, E[1:]):
        x = g[(g.r >= a) & (g.r < b)]
        if len(x) < 150: print(f"  {a:.2f}-{b:.2f} | {len(x):>7,} | too few"); continue
        cum = [(AGE, float((~x.seen).mean()))] + [(AGE + t, float(((~x.seen) | (x.h <= t)).mean())) for t in (6, 24, 72)]
        mid = "under half sell in 3 days"
        if cum[0][1] >= 0.5: mid = f"{np.log(2) * (1 - cum[0][1]) * AGE / cum[0][1]:.1f}"
        else:
            for (t1, s1), (t2, s2) in zip(cum, cum[1:]):
                if s2 >= 0.5: mid = f"{t1 + (0.5 - s1) / (s2 - s1) * (t2 - t1):.0f}"; break
        print(f"  {a:.2f}-{b:.2f} | {len(x):>7,} | {cum[0][1]:5.1%} | {cum[1][1]:5.1%} | {cum[2][1]:5.1%} | {cum[3][1]:5.1%} | {mid}")

table("all (N 3+)", d)
for lab, f in (("N 16+", d.n >= 16), ("N 6-15", (d.n >= 6) & (d.n < 16)), ("N 3-5", d.n < 6)):
    table(lab, d[f])
for lab, f in (("fair under 100k", d.F < 100e3), ("fair 100k-300k", (d.F >= 100e3) & (d.F < 300e3)), ("fair 300k-1M", (d.F >= 300e3) & (d.F < 1e6)), ("fair 1M+", d.F >= 1e6)):
    table(lab, d[f])
