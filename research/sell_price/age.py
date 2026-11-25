"""Sell-price study, step 3: each store's age when read, from the channel's id clock.

Shop ids count up within a channel and start over at a maintenance. A scraper's visit to a channel reads stores up to the
newest id; a store with id x opened between the last visit whose newest id was under x and the first whose newest id reached
x, placed between the two by its id (ids taken as arriving evenly between two visits). Adds `age` (hours) to data/df.pkl.
"""
import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl")).drop(columns=["age"], errors="ignore")
st = df.groupby("store").agg(t=("t", "first"), ch=("ch", "first"), shop=("shop", "first")).reset_index().sort_values(["ch", "t"])
opened = np.full(len(st), np.nan)
pos = 0
for ch, g in st.groupby("ch", sort=False):
    t, x = g.t.to_numpy(), g.shop.to_numpy()
    # segments between maintenances: the newest ids fall back to small numbers
    visit = np.r_[0, np.cumsum(np.diff(t) > 1200)]                       # (a visit: readings under 20 min apart)
    vt = pd.Series(t).groupby(visit).max().to_numpy()
    vx = pd.Series(x).groupby(visit).quantile(0.99).to_numpy()            # (the visit's newest id; 99th pct: one odd id can't move it)
    seg = np.r_[0, np.cumsum(vx[1:] < vx[:-1] - 3000)] if len(vx) > 1 else np.zeros(1, int)   # (a maintenance: the newest id falls by thousands)
    out = np.full(len(g), np.nan)
    for s in np.unique(seg):
        m = seg == s
        st_t, st_x = vt[m], np.maximum.accumulate(vx[m])
        rows = np.flatnonzero(np.isin(visit, np.flatnonzero(m)))
        if len(st_t) < 3:
            continue
        rate = (st_x[-1] - st_x[0]) / max(st_t[-1] - st_t[0], 1)         # ids per second over the segment
        if rate <= 0:
            continue
        # a point before the first visit: where the count was 0 (the maintenance's end), by the segment's own rate
        ct = np.r_[st_t[0] - st_x[0] / rate, st_t]
        cx = np.r_[0.0, st_x]
        keep = np.r_[True, np.diff(cx) > 0]                               # (strictly rising ids for the interpolation)
        out[rows] = np.interp(x[rows], cx[keep], ct[keep], right=np.nan)
        too_new = x[rows] > cx[-1]
        out[rows[too_new]] = t[rows[too_new]]
    opened[pos:pos + len(g)] = out
    pos += len(g)
st["opened"] = opened
st["age"] = ((st.t - st.opened) / 3600).clip(lower=0)
print("stores with an age:", int(st.age.notna().sum()), "of", len(st))
print("age hours, quantiles:", st.age.quantile([.05, .1, .25, .5, .75, .9, .95, .99]).round(2).to_dict())
df = df.merge(st[["store", "age"]], on="store", how="left")
print("age vs gap: share of stores older than the gap:", round(float((df.age > df.gh).mean()), 3))
df.to_pickle(os.path.join(D, "df.pkl"))
one = df[(df.listed == 1) & df.age.notna()]
AB = [0, .25, .5, 1, 2, 3, 4, 6, 9, 14, 24, 48, 1e9]
RB = [0, .5, .7, .8, .9, .95, 1.0, 1.05, 1.1, 1.2, 1.5, 2, 1e9]
print("\nsingle-unit rows: share sold by price/fair (down) and the store's age in hours (across)")
print(one.assign(rb=pd.cut(one.r, RB), ab=pd.cut(one.age, AB)).pivot_table(index="rb", columns="ab", values="sold", aggfunc="mean", observed=True).round(3).to_string())
print(one.assign(ab=pd.cut(one.age, AB)).groupby("ab", observed=True).size().to_string())
