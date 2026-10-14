"""(c) market depth per item: units/day sold market-wide (observed) at or below fair, vs the deal flow we could buy
and what one slot of ours sells. Also: does a second copy of the same NX item in one shop sell as fast as the first?"""
import numpy as np
import pandas as pd

from common import OUTD, MF, ro

rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
db = ro()
JD0 = 2440587.5
T_END = 2461327.6142476853
# dense window: 10-10 00:00 local (-06:00) to the snapshot end
T0 = pd.Timestamp("2026-10-10 06:00", tz="UTC").value / 1e9 / 86400 + JD0
T_LAST2 = T_END - 2.0
days_all, days_last2 = T_END - T0, 2.0

# fair series per item from the readings (fair = ask / r at each reading time; causal fair_simple)
ev = pd.read_pickle("/Users/sallyliu/MapleMarket/research/deepdive/quotes/quote_events.pkl")
fser = {}
for key, g in rd.groupby("key"):
    g = g.sort_values("t")
    fser[key] = (g.t.values, g.fair.values)

s = pd.read_sql("""select kind, quantity, unit_price, bundle_size, item_id, seen_at, sold_after, channel, room
                   from sales where item_id is not null and seen_at >= '2026-10-09'""", db)
s["key"] = s.item_id.astype(int).astype(str)
s = s[s.key.isin(fser)]
ts = pd.to_datetime(s.seen_at, utc=True)
ta = pd.to_datetime(s.sold_after, utc=True, errors="coerce")
tm = ts.where(ta.isna(), ta + (ts - ta) / 2)
s["t"] = tm.astype("int64") / 1e9 / 86400 + JD0
s["each"] = s.unit_price / s.bundle_size.clip(lower=1)
fair = np.full(len(s), np.nan)
for key, idx in s.groupby("key").groups.items():
    tt, ff = fser[key]
    tq = s.loc[idx, "t"].values
    j = np.searchsorted(tt, tq, side="right") - 1
    ok = (j >= 0) & ((tq - tt[np.clip(j, 0, None)]) * 24 <= 6)
    fair[s.index.get_indexer(idx)] = np.where(ok, ff[np.clip(j, 0, None)], np.nan)
s["fair"] = fair
s["r"] = s.each / s.fair
s = s[s.t >= T0]
print(f"sales of traded items with a fair at the sale (fair from a reading <= 6 h before): {s.fair.notna().sum():,} "
      f"of {len(s):,}")
s = s[s.fair.notna()]
s["grp"] = np.where(s.key.astype(int).between(2040000, 2049999), "scroll", "NX")
s.to_pickle(OUTD + "/sales_fair.pkl")

deals = pd.read_pickle(MF + "/deals.pkl")
deals = deals[deals.t >= T0]
deals["grp2"] = np.where(deals.grp == "stat scroll", "scroll", "NX")

per = []
for key, g in s.groupby("key"):
    gl = g[g.t >= T_LAST2]
    d = deals[deals.key == key]
    dl = d[d.t >= T_LAST2]
    per.append(dict(key=key, grp=g.grp.iloc[0],
                    units_day_all=g.quantity.sum() / days_all,
                    units_day_le_fair=g[g.r <= 1.0].quantity.sum() / days_all,
                    units_day_le_0p93=g[g.r <= 0.93].quantity.sum() / days_all,
                    units_day_le_fair_last2=gl[gl.r <= 1.0].quantity.sum() / days_last2,
                    sales_n=len(g), median_fair=float(np.median(g.fair)),
                    deal_units_day_075=d[d.r <= 0.75].qty_items.sum() / days_all,
                    deal_units_day_070=d[d.r <= 0.70].qty_items.sum() / days_all,
                    deal_units_day_060=d[d.r <= 0.60].qty_items.sum() / days_all,
                    deal_units_day_075_last2=dl[dl.r <= 0.75].qty_items.sum() / days_last2))
P = pd.DataFrame(per)
names = dict(db.execute("select item_id, name from game_items").fetchall())
P["name"] = P.key.astype(int).map(names)
# listings live per item at any time (supply): mean live listings of the item at <= fair x 1.0 per reading-hour
P = P.sort_values("units_day_le_fair", ascending=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30); pd.set_option("display.max_colwidth", 38)
for grp in ["scroll", "NX"]:
    q = P[P.grp == grp]
    print(f"\n== {grp}: {len(q)} items with sales; top 25 by units/day sold at <= fair (observed, 10-10 00:00 to 10-13 20:44)")
    print(q.head(25)[["name", "sales_n", "median_fair", "units_day_all", "units_day_le_fair", "units_day_le_0p93",
                      "units_day_le_fair_last2", "deal_units_day_075", "deal_units_day_070", "deal_units_day_060",
                      "deal_units_day_075_last2"]].round(2).to_string(index=False))
    tot = q[["units_day_all", "units_day_le_fair", "units_day_le_0p93", "units_day_le_fair_last2", "deal_units_day_075",
             "deal_units_day_070", "deal_units_day_060", "deal_units_day_075_last2"]].sum()
    print("totals per day:", tot.round(1).to_dict())
    # concentration
    w = q.deal_units_day_075.values
    order = np.argsort(-w)
    cs = np.cumsum(w[order]) / max(w.sum(), 1e-9)
    print(f"deal units/day at <= 0.75 fair: top 5 items {cs[min(4, len(cs)-1)]:.0%}, top 10 {cs[min(9, len(cs)-1)]:.0%}, top 20 {cs[min(19, len(cs)-1)]:.0%}")
    # mesos/day of deal flow at <= 0.75 (cost)
P.to_csv(OUTD + "/c_depth_items.csv", index=False)

dd = deals.copy()
print("\n== deal flow per day (observed by all scrapers, first reading of a listing at <= k x fair), dense window")
for grp in ["scroll", "NX"]:
    for k in [0.60, 0.70, 0.75, 0.80]:
        q = dd[(dd.grp2 == grp) & (dd.r <= k)]
        ql = q[q.t >= T_LAST2]
        print(f"{grp} <= {k:.2f}: {len(q)/days_all:6.1f} listings/day, {q.qty_items.sum()/days_all:6.1f} units/day, "
              f"cost {np.sum(q.price_each*q.qty_items)/days_all:10,.0f} mesos/day, fair value {np.sum(q.fair*q.qty_items)/days_all:10,.0f}/day"
              f"  | last 2 days: {ql.qty_items.sum()/2:6.1f} units/day, cost {np.sum(ql.price_each*ql.qty_items)/2:10,.0f}/day")

# within-shop depth: NX shops holding k copies of the same item (same session): purchases per copy-hour near fair
print("\n== NX: copies of the same item in one shop (same reading time), ask/(fair x L) 0.85-1.15")
x = rd[(rd.kind == "NX") & rd.rl.between(0.85, 1.15)].copy()
x["copies"] = x.groupby(["session_id", "key", "t"]).lineage_id.transform("size")
x["cb"] = pd.cut(x.copies, [0, 1, 2, 4, 100], labels=["1", "2", "3-4", "5+"])
g = x.groupby("cb", observed=True).agg(readings=("purchase", "size"), shops=("session_id", "nunique"),
                                      purchases=("purchase", "sum"), hours=("hours", "sum"))
g["per_copy_h"] = g.purchases / g.hours
print(g.round(3).to_string())

import sys
sys.path.insert(0, "/Users/sallyliu/MapleMarket")
import trade_items
B = trade_items.buy_ids(db)
dd = dd[dd.key.astype(int).isin(B)]
print("\n== deal flow per day, BUY-LIST items only (the 136 scrolls we buy + NX), dense window")
for grp in ["scroll", "NX"]:
    for k in [0.60, 0.70, 0.75, 0.80]:
        q = dd[(dd.grp2 == grp) & (dd.r <= k)]
        ql = q[q.t >= T_LAST2]
        print(f"{grp} <= {k:.2f}: {len(q)/days_all:6.1f} listings/day, {q.qty_items.sum()/days_all:6.1f} units/day, "
              f"cost {np.sum(q.price_each*q.qty_items)/days_all:10,.0f} mesos/day, items {q.key.nunique()}"
              f"  | last 2 days: {ql.qty_items.sum()/2:6.1f} units/day, cost {np.sum(ql.price_each*ql.qty_items)/2:10,.0f}/day")
P["buy"] = P.key.astype(int).isin(B)
for grp in ["scroll", "NX"]:
    q = P[(P.grp == grp) & P.buy]
    print(grp, "buy-list items:", len(q), " market units/day <= fair:", round(q.units_day_le_fair.sum(), 1),
          " last2:", round(q.units_day_le_fair_last2.sum(), 1), " deal units/day <=0.75:", round(q.deal_units_day_075.sum(), 1))
    # ratio of deal flow at <=0.75 to market depth at <= fair, per item
    q = q[q.units_day_le_fair > 0]
    rr = q.deal_units_day_075 / q.units_day_le_fair
    print("   deal(<=0.75)/market(<=fair) per item: median %.2f, p75 %.2f, p90 %.2f, max %.2f" % (rr.median(), rr.quantile(.75), rr.quantile(.9), rr.max()))
P.to_csv(OUTD + "/c_depth_items.csv", index=False)
