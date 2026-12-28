"""Each store reading with its place on the map and its age, each row with what it was expected to sell: fit.pkl."""
import json, sys, collections
import numpy as np, pandas as pd
S = sys.argv[1]
st, rows = pd.read_pickle(S + "/stores.pkl"), pd.read_pickle(S + "/rows.pkl")
# 1. where each store stood, and each channel's id clock, from the looks
pos, clock = {}, collections.defaultdict(list)
for line in open(S + "/looks2.jsonl"):
    l = json.loads(line)
    ids = [s[4] for s in l["shops"]]
    if ids:
        clock[l["ch"]].append((l["t"], max(ids)))
    for s in l["shops"]:
        pos[(l["ch"], l["room"], s[0], s[4])] = (s[1], s[2])
xy = [pos.get(k) for k in zip(st.ch, st.room, st.acct, st["shop"])]
st["x"] = [p[0] if p else np.nan for p in xy]; st["y"] = [p[1] if p else np.nan for p in xy]
print(f"store readings {len(st)}, with a place from the looks {int(st.x.notna().sum())}")
# 2. age: shop ids count up within a channel and start over at a maintenance (research/sell_price/age.py)
opened = np.full(len(st), np.nan)
for ch, g in st.groupby("ch"):
    c = sorted(clock.get(ch, []))
    if len(c) < 10: continue
    t, x = np.array([a for a, _ in c]), np.array([b for _, b in c], float)
    seg = np.r_[0, np.cumsum(x[1:] < np.maximum.accumulate(x)[:-1] - 3000)]   # (the newest id falls by thousands: a maintenance)
    # (the running max never starts over: after a fall each look is a segment of its own, too short to give its stores
    # an age, until the ids are back within 3000 of the old highest)
    for s in np.unique(seg):
        m = seg == s
        ts, xs = t[m], np.maximum.accumulate(x[m])
        if len(ts) < 5 or xs[-1] <= xs[0]: continue
        keep = np.r_[True, np.diff(xs) > 0]
        rate = (xs[-1] - xs[0]) / max(ts[-1] - ts[0], 1)
        ct, cx = np.r_[ts[0] - xs[0] / rate, ts[keep]], np.r_[0.0, xs[keep]]
        ok = np.r_[True, np.diff(cx) > 0]
        gi = g.index[(g.t >= ts[0] - 60) & (g.t <= ts[-1] + 60)]
        o = np.interp(st.loc[gi, "shop"].to_numpy(float), cx[ok], ct[ok])
        opened[st.index.get_indexer(gi)] = np.minimum(o, st.loc[gi, "t"].to_numpy())
st["age"] = (st.t - opened) / 3600
print("age hours, quantiles:", st.age.quantile([.05, .25, .5, .75, .9, .99]).round(2).to_dict(), "known", int(st.age.notna().sum()))
# 3. each row: sold or not, its price against the item's usual, the item's class
rows["each"] = rows.price / rows.bundle.clip(lower=1)
rows["y"] = ((rows.sold == 1) | (rows.listed.fillna(rows.qty) > rows.qty)).astype("int8")
g = rows.groupby("item")
rows["n_item"] = g.y.transform("size"); rows["med"] = g.each.transform("median"); rows["through"] = g.y.transform("mean")
rows["rb"] = pd.cut((rows.each / rows.med).clip(1e-6, 1e6).fillna(1), [0, .7, .9, .97, 1.03, 1.15, 1.4, 2, 1e12], labels=False).astype("int8")
rows["cls"] = np.where(rows.n_item < 30, 5, pd.cut(rows.through, [-1, .05, .12, .2, .3, 1], labels=False)).astype("int8")
rows = rows.merge(st[["scan", "age"]], on="scan")
rows["ab"] = pd.cut(rows.age, [-1, .25, .5, 1, 2, 4, 8, 1e9], labels=False)
ok = rows.ab.notna()
base = rows[ok].groupby(["cls", "rb", "ab"]).y.agg(["mean", "size"])
print("share sold by the store's age (h):", rows[ok].groupby("ab").y.mean().round(3).tolist())
print("share sold by price / the item's usual:", rows[ok].groupby("rb").y.mean().round(3).tolist())
print("share sold by item class:", rows[ok].groupby("cls").y.mean().round(3).tolist())
rows = rows[ok].join(base["mean"].rename("p"), on=["cls", "rb", "ab"])
agg = rows.groupby("scan").agg(O=("y", "sum"), E=("p", "sum"), n=("y", "size"))
mk = rows[(rows.rb >= 1) & (rows.rb <= 5) & (rows.cls != 5)]     # (market rows: 0.7-1.4 of the item's usual price, items with 30+ rows)
agg = agg.join(mk.groupby("scan").agg(Om=("y", "sum"), Em=("p", "sum"))).fillna({"Om": 0, "Em": 0})
st = st.merge(agg, left_on="scan", right_index=True)
st = st[st.x.notna() & st.age.notna()].copy()
print(f"stores to fit on: {len(st)}; rows {int(st.n.sum())}; sold {int(st.O.sum())}; expected {st.E.sum():.0f}")
st.to_pickle(S + "/fit.pkl")
