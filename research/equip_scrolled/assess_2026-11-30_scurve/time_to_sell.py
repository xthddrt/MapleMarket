"""How long an equipment copy listed at about its fair takes to sell, by fair (owner, 2026-12-01: "see how long it takes
for an item to sell at fair ... check how long at each fair price does a fair price equip take to sell").

  python time_to_sell.py <scratch with the lean state.db>

A copy's listing: e_copy (its first reading: time, price, the group's fair then). Its sale: e_sale by (item, serial,
seller): seen sold at t, last seen unsold at `after`. Listed at fair: its price within 10% of the fair at its first
reading, 3+ identical sales, sold at no less than 0.9 x that price. Hours = sale seen - first seen listed (an upper
bound: the sale fell between `after` and t). A sale with no listing read before it sold inside one gap between two looks
at its shop (t - after): counted apart. shortcut: copies never seen sold have no last-seen time in state.db (e_ask
keeps 4 days), so the unsold are a share, not a waiting time; use events.pkl for a survival curve if this is built on.
"""
import sqlite3, sys
import numpy as np, pandas as pd
S = sys.argv[1]
st = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True)
H = 3600e3
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
BANDS = [(20e3, 60e3), (60e3, 100e3), (100e3, 200e3), (200e3, 400e3), (400e3, 800e3), (800e3, 2e6), (2e6, 1e12)]
end = st.execute("SELECT max(t) FROM e_sale").fetchone()[0]
c = pd.read_sql("SELECT item, serial, seller, min(t) t0, price lp, fair lf, ns lns FROM e_copy WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3 "
                "GROUP BY item, serial, seller", st)
c["lf"] = 10 ** c.lf
c = c[(c.lp >= 0.9 * c.lf) & (c.lp <= 1.1 * c.lf)]
s = pd.read_sql("SELECT item, serial, seller, t, after, price, fair, ns FROM e_sale WHERE serial IS NOT NULL", st)
s = s.sort_values("t").drop_duplicates(["item", "serial", "seller"])
m = c.merge(s, on=["item", "serial", "seller"], how="left")
m = m[m.t.isna() | (m.t >= m.t0)]
m["sold"] = m.t.notna() & (m.price >= 0.9 * m.lp)
m["h"] = (m.t - m.t0) / H
m["h_lo"] = (m.after.clip(lower=m.t0) - m.t0) / H
m["left"] = (end - m.t0) / 86400e3
print(f"copies first read listed within 10% of fair (3+ identical sales): {len(m):,}; seen sold at 0.9+ x that price: {int(m.sold.sum()):,}; data to {pd.to_datetime(end, unit='ms')}")


def q(v, p): return float(np.quantile(v, p)) if len(v) else float("nan")


def table(d, by, bands, lab):
    print(f"\n{lab}: listed 5+ days before the data's end | seen sold in 1 day / 3 days / ever | of the sold: hours to the sale, middle / three quarters / 90% (the earliest it can have been: middle)")
    for lo, hi in bands:
        g = d[(d[by] >= lo) & (d[by] < hi)]
        old = g[g.left >= 5]; so = g[g.sold]
        if len(old) < 20: continue
        print(f"   {lo:>9,.0f}-{min(hi, 99e6):>10,.0f}: {len(old):6,} listed | {float((old.sold & (old.h <= 24)).mean()):4.0%} / {float((old.sold & (old.h <= 72)).mean()):4.0%} / {float(old.sold.mean()):4.0%} "
              f"| {len(so):6,} sold: {q(so.h, .5):5.1f} / {q(so.h, .75):5.1f} / {q(so.h, .9):6.1f} h ({q(so.h_lo, .5):4.1f})")


table(m, "lf", BANDS, "BY FAIR, every seller")
table(m[m.lf >= 60e3], "lns", [(3, 5), (5, 10), (10, 20), (20, 1e9)], "BY THE GROUP'S IDENTICAL SALES SO FAR (fair 60k+)")
for lo, hi in [(3, 10), (10, 1e9)]:
    table(m[(m.lns >= lo) & (m.lns < hi)], "lf", BANDS, f"BY FAIR, groups with {lo}-{min(hi, 999):.0f} identical sales")
o = m[m.seller.isin(OURS)]
table(o, "lf", [(20e3, 100e3), (100e3, 400e3), (400e3, 1e12)], "BY FAIR, our own stores")
so = o[o.sold]
print(f"   ours, all: {len(o)} listed at fair, {len(so)} seen sold; hours middle {q(so.h, .5):.1f}, three quarters {q(so.h, .75):.1f}, 90% {q(so.h, .9):.1f}")
# sales never read as listed: sold inside one gap between two looks at the shop
u = pd.read_sql("SELECT s.t, s.after, s.price, s.fair, s.ns FROM e_sale s WHERE s.serial IS NOT NULL AND s.fair IS NOT NULL AND s.ns >= 3 AND s.after IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM e_copy c INDEXED BY e_copy_key WHERE c.serial = s.serial AND c.item = s.item AND c.seller IS s.seller)", st)
u["f"] = 10 ** u.fair; u = u[(u.price >= 0.9 * u.f) & (u.price <= 1.1 * u.f)]; u["gap"] = (u.t - u.after) / H
print("\nSALES AT FAIR NEVER READ AS LISTED (listed and sold between two looks at their shop): the gap in hours, middle / 90%")
for lo, hi in BANDS:
    g = u[(u.f >= lo) & (u.f < hi)]
    if len(g) >= 20: print(f"   {lo:>9,.0f}-{min(hi, 99e6):>10,.0f}: {len(g):6,} sales, gap {q(g.gap, .5):5.1f} / {q(g.gap, .9):6.1f} h")
