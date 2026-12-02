"""A check of lean_offers.py's lots against the database itself: the same offers built with the seller's identity (owner,
2026-12-01: "re-assess the calculation you did or approach and data used to make sure it is correct before doing so").

    <repo>/.venv-research/bin/python exact_lots.py <repo> <cache dir with all_offers.pkl>

lean_offers.py has no seller (the fair export's rows don't carry one): it calls two rows the same lot when price, bundle,
channel and room agree within 24 h. Here a lot is one seller's unsold row of an item at one price (central.db: listings
by scans.seller_id), first seen, a new lot after 24 h unseen; single units of bundle 1, not stars or bullets, at or
under 0.80 x the fair line of the cache, from the item's first sale in the cache on. Compared lot for lot.
"""
import os, pickle, sqlite3, sys
import numpy as np, pandas as pd

repo, cache = os.path.abspath(sys.argv[1]), sys.argv[2]
D = pickle.load(open(cache + "/all_offers.pkl", "rb")); d = D["d"]; LN = D["lines"]
keys = sorted(int(k) for k in LN if int(k) // 10000 not in (207, 233))
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
db.execute("CREATE TEMP TABLE want (id INTEGER PRIMARY KEY)"); db.executemany("INSERT INTO want VALUES (?)", [(k,) for k in keys])
x = pd.read_sql("SELECT l.item_id item, l.price, l.quantity qty, julianday(s.scanned_at) t, s.seller_id sid, s.channel ch, s.room rm "
                "FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.item_id IN (SELECT id FROM want) AND l.sold = 0 AND l.bundle_size = 1 "
                "AND l.expires_at IS NULL AND s.excluded IS NULL AND s.complete IS NOT 0 AND s.seller_id IS NOT NULL", db)
print(f"{len(x):,} unsold single rows of {x.item.nunique()} items read from the database, {x.sid.nunique():,} sellers")
x = x.sort_values(["item", "sid", "price", "t"], kind="stable")
new = (x.item.values[1:] != x.item.values[:-1]) | (x.sid.values[1:] != x.sid.values[:-1]) | (x.price.values[1:] != x.price.values[:-1]) | (np.diff(x.t.values) > 1.0)
lots = x[np.r_[True, new]].copy()
first_sale = d[d.src == "sale"].groupby("key").t.min()
def gate(df, key, t, price):
    out = np.zeros(len(df), bool); fair = np.full(len(df), np.nan)
    for k, idx in df.groupby(key).indices.items():
        T, V = LN[str(k)]; tt = df[t].values[idx]; i = np.searchsorted(T, tt, "right") - 1
        f = np.where(i >= 0, V[np.maximum(i, 0)], np.nan); fair[idx] = f
        out[idx] = (tt >= first_sale.get(str(k), np.inf)) & (df[price].values[idx] <= 0.80 * f) & (tt <= D["t_end"])
    return out, fair
ok, fair = gate(lots, "item", "t", "price"); ex = lots[ok].assign(fair=fair[ok])
le = d[(d.src == "offer") & (d.units >= 1)].assign(item=lambda z: z.key.astype(int), price=lambda z: np.round(10 ** z.lp))
le = le[~(le.item // 10000).isin((207, 233))]
ok2, _ = gate(le, "item", "t", "price"); le = le[ok2]
print(f"lots at or under 0.80 x fair: by seller (exact) {len(ex):,} of {ex.item.nunique()} items; lean_offers.py {len(le):,} of {le.item.nunique()} items")
def matched(a, b, tol):
    """Share of a's lots with a lot of b of the same item and price within tol days."""
    hit = 0; B = {k: g.sort_values("t") for k, g in b.groupby(["item", "price"])}
    for (k, g) in a.groupby(["item", "price"]):
        if k not in B: continue
        T = B[k].t.values; i = np.searchsorted(T, g.t.values)
        near = np.minimum(np.abs(T[np.clip(i, 0, len(T) - 1)] - g.t.values), np.abs(T[np.clip(i - 1, 0, len(T) - 1)] - g.t.values))
        hit += int((near <= tol).sum())
    return hit / max(len(a), 1)
for tol, lab in ((15 / 1440, "15 min"), (1.0, "a day")):
    print(f"  within {lab}: of the exact lots {matched(ex, le, tol):.1%} are in lean_offers.py's; of lean_offers.py's {matched(le, ex, tol):.1%} are exact lots")
stk = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
for lab, f in (("stackable", lambda i: (stk.get(i) or 1) > 1), ("not stackable", lambda i: (stk.get(i) or 1) <= 1)):
    a, b = ex[ex.item.map(f)], le[le.item.map(f)]
    print(f"  {lab}: exact {len(a):,} lots, {a.qty.sum():,.0f} units, {(a.qty * a.price).sum() / 1e6:,.1f}M | lean {len(b):,} lots, {b.units.sum():,.0f} units, {(b.units * b.price).sum() / 1e6:,.1f}M")
ex[["item", "price", "qty", "t", "sid", "fair"]].to_pickle(cache + "/exact_lots.pkl")
