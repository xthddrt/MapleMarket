"""Sell-price study, step 1: the analysis table (one line per shop row at the store's first reading).

    .venv-research/bin/python research/sell_price/build.py      reads data/mm_*.csv.gz, writes data/rows.npz

r = the row's price each / the item's fair at that hour (the website's fair; equipment: the median price of sold rows of
identical copies, 5+ sales). gap = seconds between this room's previous completed crawl and the crawl that read the store:
the store opened inside that gap (stores are read once, at the first crawl that finds them), so its age at the reading is
between 0 and gap.
"""
import os
import numpy as np
import pandas as pd

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
rows = pd.read_csv(os.path.join(D, "mm_rows.csv.gz"), dtype={"scan": "int32", "t": "int64", "ch": "float32", "room": "float32",
                   "seller": "float64", "shop": "float64", "pos": "int16", "item": "int32", "price": "int64", "bundle": "int32",
                   "qty": "int32", "listed": "float32", "sold": "int8", "copy": "float64", "upg": "int16", "exp": "int8"})
print(len(rows), "rows,", rows.scan.nunique(), "scans")
rows = rows[rows.listed.notna() & (rows.listed > 0) & rows.seller.notna() & rows.ch.notna()].copy()
rows["store"] = rows.groupby(["seller", "shop", "ch", "room"], sort=False).ngroup().astype("int32")
first = rows.groupby("store").scan.transform("min")
print("store instances:", rows.store.nunique(), "; rows not from a store's first reading:", int((rows.scan != first).sum()))
rows = rows[rows.scan == first]

# the crawl that read it, and the room's previous completed crawl
cr = pd.read_csv(os.path.join(D, "mm_crawls.csv.gz")).dropna(subset=["start", "end"]).sort_values("start")
cr["done"] = (cr.logged + cr.known) >= 0.9 * cr.found   # (a crawl that read or knew 90%+ of the room's stores)
gap = np.full(len(rows), np.nan, dtype="float32")
key = rows.ch.astype("int32") * 100 + rows.room.astype("int32")
t = rows.t.to_numpy()
for (ch, room), c in cr.groupby(["ch", "room"]):
    m = (key == int(ch) * 100 + int(room)).to_numpy()
    if not m.any():
        continue
    starts, ends, done = c.start.to_numpy(), c.end.to_numpy(), c.done.to_numpy()
    k = np.searchsorted(starts, t[m], side="right") - 1          # the crawl whose start is the last before the reading
    ok = (k >= 1) & (t[m] <= ends[np.clip(k, 0, len(ends) - 1)] + 120)
    prev = np.clip(k - 1, 0, len(ends) - 1)
    g = np.where(ok & done[prev], t[m] - ends[prev], np.nan)
    gap[np.flatnonzero(m)] = g
rows["gap"] = gap
print("rows with a known gap:", int(rows.gap.notna().sum()), "; gap hours quartiles:", (rows.gap.dropna() / 3600).quantile([.1, .25, .5, .75, .9]).round(2).tolist())

# fair known BEFORE the row was seen: the website's fair of the hour before (a row's own sale is never in it)
fair = pd.read_csv(os.path.join(D, "mm_fair.csv.gz"), dtype={"item": "int32", "hour": "int64"}).sort_values(["hour", "item"])
rows["hour"] = (rows.t // 3600 - 1).astype("int64")
rows = rows.sort_values(["hour", "item"])
rows = pd.merge_asof(rows, fair, on="hour", by="item", direction="backward", tolerance=48)
rows["each"] = rows.price / rows.bundle
# equipment: the median price of identical copies (item, stats, upgrades) sold in stores read at least an hour earlier, 5+ of them
import bisect
eq = rows[rows["copy"].notna()].sort_values("t")
copy_fair = np.full(len(rows), np.nan)
pos_of = pd.Series(np.arange(len(rows)), index=rows.index)
for _, g in eq.groupby(["item", "copy", "upg"], sort=False):
    if int(g.sold.sum()) < 6:
        continue
    ts, ps, sd, ix = g.t.to_numpy(), g.each.to_numpy(), g.sold.to_numpy(), pos_of[g.index].to_numpy()
    seen, j = [], 0                       # (sold prices of rows read an hour or more before row k, kept sorted)
    for k in range(len(g)):
        while j < len(g) and ts[j] <= ts[k] - 3600:
            if sd[j]:
                bisect.insort(seen, ps[j])
            j += 1
        if len(seen) >= 5:
            n = len(seen)
            copy_fair[ix[k]] = seen[n // 2] if n % 2 else (seen[n // 2 - 1] + seen[n // 2]) / 2
rows["copy_fair"] = copy_fair
rows["ref"] = np.where(rows["copy"].notna(), rows.copy_fair, rows.fair)
rows["r"] = (rows.each / rows.ref).astype("float32")
print("rows with a reference price:", int(rows.r.notna().sum()), "of", len(rows), "; equipment rows with one:", int((rows["copy"].notna() & rows.r.notna()).sum()))
rows["units_sold"] = (rows.listed - rows.qty).clip(lower=0)
out = {c: rows[c].to_numpy() for c in ("store", "scan", "t", "ch", "room", "item", "each", "listed", "qty", "sold", "units_sold", "gap", "ref", "r", "exp",
                                       "seller", "shop")}
out["equip"] = rows["copy"].notna().to_numpy()
np.savez_compressed(os.path.join(D, "rows.npz"), **out)
print("saved", len(rows), "rows")
for name, m in (("not equipment", rows["copy"].isna()), ("equipment", rows["copy"].notna())):
    print("sold-out share by r,", name)
    print(rows[m].assign(b=pd.cut(rows.r[m], [0, .5, .7, .8, .9, .95, 1.0, 1.05, 1.1, 1.2, 1.5, 2, 3, 1e9])).groupby("b", observed=True).sold.agg(["mean", "count"]).round(3).to_string())
