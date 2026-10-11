"""Location (room/channel) fill rates and NPC sell-back arbitrage in the test window (read-only).

    /Users/sallyliu/MapleMarket/.venv/bin/python research/deepdive/game_mechanics/mechanics_checks3.py
"""
import sqlite3
import numpy as np
import pandas as pd

DB = "file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro"
T_END = 2461324.2639930556
T0 = T_END - 0.5
db = sqlite3.connect(DB, uri=True)
q = lambda sql, *a: pd.read_sql_query(sql, db, params=a)

print("== timed sales (sold+partial) per usable scan, by room and channel, test window ==")
s = q("""SELECT room, channel, COUNT(*) n, SUM(mesos) mesos FROM sales WHERE kind IN ('sold','partial')
         AND julianday(seen_at) >= ? GROUP BY room, channel""", T0)
v = q("""SELECT s.room, s.channel, COUNT(*) scans, SUM((SELECT COUNT(*) FROM listings l WHERE l.scan_id = s.id AND l.sold = 0)) rows_
         FROM scans s WHERE s.excluded IS NULL AND s.complete IS NOT 0 AND julianday(s.scanned_at) >= ? GROUP BY 1, 2""", T0)
m = v.merge(s, on=["room", "channel"], how="left").fillna(0)
r = m.groupby("room")[["scans", "rows_", "n", "mesos"]].sum()
r["sales_per_100_rows"] = (100 * r.n / r.rows_).round(2)
print(r.to_string())
c = m.groupby("channel")[["scans", "rows_", "n"]].sum()
c["sales_per_100_rows"] = (100 * c.n / c.rows_).round(2)
print(c.T.to_string())

print("\n== quotes below NPC sell-back price (unique listing per session+position+price), test window ==")
a = q("""SELECT s.session_id, l.position, l.item_name, l.price * 1.0 / l.bundle_size AS each, l.quantity, g.npc_price,
                l.price_checked, l.name_checked, g.category, MIN(julianday(s.scanned_at)) AS first_t
         FROM listings l JOIN scans s ON s.id = l.scan_id JOIN game_items g ON g.item_id = +l.item_id
         WHERE s.excluded IS NULL AND s.complete IS NOT 0 AND l.sold = 0 AND g.npc_price > 0
           AND l.price * 1.0 / l.bundle_size < g.npc_price AND julianday(s.scanned_at) >= ?
         GROUP BY s.session_id, l.position, l.price""", T0)
a["profit"] = (a.npc_price - a.each) * a.quantity
print("unique quotes:", len(a), " verified name+price:", int(((a.price_checked == 1) & (a.name_checked == 1)).sum()),
      " total sell-back profit (mesos):", int(a.profit.sum()), " median per quote:", float(a.profit.median()))
print(a.groupby("category").profit.agg(["count", "sum"]).to_string())
print(a.sort_values("profit", ascending=False).head(8)[["item_name", "each", "npc_price", "quantity", "profit"]].to_string())
