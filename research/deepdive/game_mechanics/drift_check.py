"""Market-wide price drift (fresh-server non-stationarity): per item, median sale price each in the test window
vs before it; and an NX-anchored index (mesos per NX) over time. Read-only.

    /Users/sallyliu/MapleMarket/.venv/bin/python research/deepdive/game_mechanics/drift_check.py
"""
import sqlite3
import numpy as np
import pandas as pd

DB = "file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro"
T_END = 2461324.2639930556
T0 = T_END - 0.5
db = sqlite3.connect(DB, uri=True)
s = pd.read_sql_query("""SELECT item_name, category, is_cash, nx_price, kind, unit_price * 1.0 / bundle_size AS each,
                                julianday(seen_at) AS t FROM sales WHERE price_verified = 1 AND name_verified = 1
                                AND item_id / 10000 NOT IN (207, 233)""", db)
for label, d in (("timed (sold+partial)", s[~s.kind.isin(("sold_on_first_sight", "partial_on_first_sight"))]), ("all kinds", s)):
    pre = d[d.t < T0].groupby("item_name").each.agg(["median", "size"])
    post = d[d.t >= T0].groupby("item_name").each.agg(["median", "size"])
    m = pre.join(post, lsuffix="_pre", rsuffix="_test", how="inner")
    m = m[(m.size_pre >= 3) & (m.size_test >= 3)]
    r = m.median_test / m.median_pre
    print(f"{label}: items with >=3 sales before and in test: {len(m)}; test/pre median ratio: "
          f"p25 {r.quantile(.25):.3f} p50 {r.median():.3f} p75 {r.quantile(.75):.3f}; share up {(r > 1).mean():.3f}, "
          f"down {(r < 1).mean():.3f}")
    cat = pd.read_sql_query("SELECT DISTINCT item_name, category FROM sales", db).drop_duplicates("item_name").set_index("item_name")
    print("   by category (median ratio):", r.groupby(cat.reindex(r.index).category).median().round(3).to_dict())
nx = s[(s.is_cash == 1) & (s.nx_price > 0)].copy()
nx["mpn"] = nx.each / nx.nx_price
nx["bin"] = pd.cut(nx.t, [T_END - 3.1, T_END - 1.5, T_END - 1, T_END - 0.5, T_END - 0.25, T_END + 0.01],
                   labels=["T-74..36h", "T-36..24h", "T-24..12h", "T-12..6h", "T-6..0h"])
print("mesos per NX (NX items with a Cash Shop price), median by period:\n",
      nx.groupby("bin", observed=False).mpn.agg(["size", "median"]).round(3).to_string())
