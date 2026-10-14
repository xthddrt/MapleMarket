import numpy as np, pandas as pd, sqlite3
from common import OUTD, ro
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
rd["day"] = pd.to_datetime((rd.t - 2440587.5 - 6 / 24) * 86400, unit="s").dt.strftime("%m-%d")
# rate by day x band
rd["band"] = pd.cut(rd.rl, [0, 0.8, 0.9, 0.96, 1.04, 1.15, 1.4, 99])
d = rd[(rd.qty_items == 1) & rd.day.isin(["10-10", "10-11", "10-12", "10-13"])]
g = d.groupby(["kind", "band", "day"], observed=True).agg(n=("purchase","size"), p=("purchase","sum"), h=("hours","sum"))
g["rate"] = g.p / g.h
print(g.rate.unstack("day").round(3).to_string())
print(g.n.unstack("day").to_string())
# market activity: listings of traded items seen per day (distinct lineages), sales detected per day
db = ro()
s = pd.read_sql("select s.kind, s.quantity, s.item_id, s.is_cash, s.seen_at, s.sold_after, s.channel, s.room, s.mesos, s.machine_sold from (select *, (select machine from scans where id=sales.scan_id) as machine_sold from sales) s where (s.item_id between 2040000 and 2049999) or s.is_cash=1", db)
s["day"] = s.seen_at.str[5:10]
s["kindg"] = np.where(s.item_id.between(2040000, 2049999), "scroll", "NX")
print(s.groupby(["kindg", "day"]).agg(sales=("quantity","size"), units=("quantity","sum")).unstack("kindg").tail(8))
sc = pd.read_sql("select substr(scanned_at,6,5) day, machine, count(*) scans, count(distinct channel||'-'||room) rooms from scans group by 1,2", db)
print(sc[sc.day >= "10-08"].pivot(index="day", columns="machine", values="scans"))
# distinct live listings of traded items per day and per item
d = rd[rd.day.isin(["10-10", "10-11", "10-12", "10-13"])]
print(d.groupby(["kind","day"]).agg(listings=("lineage_id","nunique"), items=("key","nunique"), sellers=("seller","nunique")))
