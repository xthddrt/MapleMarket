"""Calibrate candidate fill rules on REAL listings whose outcome we observed.

Every real quote line L (another seller's listing) over one revisit interval [t1, t2] is a stand-in for
"our quote at L's price and location": we know whether it actually sold (event) and how many items.
A fill rule predicts that outcome from the sale tape of OTHER sellers only:

  A_any   any sale of the item anywhere at price-per-item >= L.pe, timed inside [t1, t2]
  B_chan  ... in L's channel
  B_room  ... in L's room (channel + room)
  C_*     B_* but only when L was the cheapest ask in that scope in the as-of book at t1 (price priority)
  qty     predicted items = min(L.quantity, sum of those sales' items)

A sale is 'timed inside' when the midpoint of its window [sold_after, seen_at] lies in [t1, t2] (for same-room
sales the windows are the same crawls, so this is exact there).

Output: cache/calib.pkl (one row per interval with predictions) and printed confusion summaries.
"""
import numpy as np
import pandas as pd

import book
import load

FUNG = ["Etc", "Use", "Setup", "Cash", "Pet"]


def rechargeable(item_id):
    i = item_id.fillna(0).astype("int64")
    return ((i // 10000) == 207) | ((i // 10000) == 233)


def tape(include_first_sight=False, max_fs_window_h=3.0):
    ev = book.sale_events()
    m = ev.kind.isin(["sold", "partial"])
    if include_first_sight:
        m |= ev.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')) & ev.sa.notna() & (ev.win_h <= max_fs_window_h)
    t = ev[m & ev.sa.notna()].copy()
    t["mid"] = (t.sa + t.se) / 2
    return t


def run(include_first_sight=False):
    iv = pd.read_pickle(load.CACHE + "/intervals.pkl")
    iv = iv[(iv.t >= load.T_TEST) & iv.category.isin(FUNG) & ~rechargeable(iv.item_id)].copy()
    tp = tape(include_first_sight)
    tb = {k: x for k, x in tp.groupby("key")}
    preds = {k: np.zeros(len(iv), bool) for k in ("A_any", "B_chan", "B_room")}
    pq = {k: np.zeros(len(iv)) for k in ("A_any", "B_chan", "B_room")}
    K, T1, T2, PE, WHO, CH, RM = (iv[c].values for c in ("key", "t", "t2", "pe", "who", "channel", "room"))
    for i in range(len(iv)):
        x = tb.get(K[i])
        if x is None:
            continue
        m = (x.mid.values >= T1[i]) & (x.mid.values <= T2[i]) & (x.who.values != WHO[i]) & (x.pe.values >= PE[i] - 1e-9)
        if not m.any():
            continue
        q = x.quantity.values
        ch = x.channel.values == CH[i]
        rm = ch & (x.room.values == RM[i])
        for k, s in (("A_any", m), ("B_chan", m & ch), ("B_room", m & rm)):
            preds[k][i] = s.any()
            pq[k][i] = q[s].sum()
    for k in preds:
        iv[k] = preds[k]
        iv["q_" + k] = np.minimum(pq[k], iv.quantity.values)
    iv["C_room"] = iv.B_room & (iv.rank_room == 1)
    iv["C_chan"] = iv.B_chan & (iv.rank_chan == 1)
    iv["C_any"] = iv.A_any & (iv.rank_any == 1)
    for s, b in (("room", "B_room"), ("chan", "B_chan"), ("any", "A_any")):
        iv["q_C_" + s] = np.where(iv["C_" + s], iv["q_" + b], 0)
    return iv


def summary(iv):
    rows = []
    for k in ("A_any", "B_chan", "B_room", "C_any", "C_chan", "C_room"):
        p = iv[k]
        a = iv.event
        rows.append({
            "rule": k, "pred_fill_rate": p.mean(), "actual_fill_rate": a.mean(),
            "precision P(sold|pred)": a[p].mean() if p.any() else np.nan,
            "recall P(pred|sold)": p[a].mean() if a.any() else np.nan,
            "pred_items": iv["q_" + k].sum(), "actual_items": iv.qty_sold.sum(),
            "items_ratio": iv["q_" + k].sum() / iv.qty_sold.sum(),
        })
    return pd.DataFrame(rows)


def queue_variant(iv, include_first_sight=False):
    """C2 (price-time queue): in each scope, other sellers' sales at >= L.pe inside [t1, t2] fill L only after the
    quantity offered by other sellers at <= L.pe in the as-of book at t1 (ties ahead of us: they were there first).
    Predicted items = clip(sum sales items - qty ahead, 0, L.quantity)."""
    import hazard
    u = hazard.asof_index()
    ub = {k: x for k, x in u.groupby("key")}
    tp = tape(include_first_sight)
    tb = {k: x for k, x in tp.groupby("key")}
    out = {s: np.zeros(len(iv)) for s in ("room", "chan", "any")}
    K, T1, T2, PE, WHO, CH, RM, Q = (iv[c].values for c in ("key", "t", "t2", "pe", "who", "channel", "room", "quantity"))
    for i in range(len(iv)):
        x = tb.get(K[i])
        if x is None:
            continue
        m = (x.mid.values >= T1[i]) & (x.mid.values <= T2[i]) & (x.who.values != WHO[i]) & (x.pe.values >= PE[i] - 1e-9)
        if not m.any():
            continue
        b = ub[K[i]]
        mb = (b.t.values <= T1[i] + 1e-9) & (b.t_end.values > T1[i]) & (b.who.values != WHO[i]) & (b.pe.values <= PE[i] + 1e-9)
        bq = b.quantity.values.astype(float)
        bch = b.channel.values == CH[i]
        brm = bch & (b.room.values == RM[i])
        xq = x.quantity.values
        xch = x.channel.values == CH[i]
        xrm = xch & (x.room.values == RM[i])
        for s, ms, mbs in (("room", m & xrm, mb & brm), ("chan", m & xch, mb & bch), ("any", m, mb)):
            demand = xq[ms].sum()
            ahead = np.nansum(bq[mbs])
            out[s][i] = min(max(demand - ahead, 0), Q[i])
    for s in out:
        iv["q_C2_" + s] = out[s]
        iv["C2_" + s] = out[s] > 0
    return iv


def summary2(iv, rules=("A_any", "B_chan", "B_room", "C_any", "C_chan", "C_room", "C2_any", "C2_chan", "C2_room")):
    rows = []
    for k in rules:
        p = iv[k]
        a = iv.event
        rows.append({"rule": k, "pred_fill_rate": p.mean(), "actual_fill_rate": a.mean(),
                     "precision": a[p].mean() if p.any() else np.nan, "recall": p[a].mean() if a.any() else np.nan,
                     "items_ratio": iv["q_" + k].sum() / iv.qty_sold.sum()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    for fs in (False, True):
        iv = queue_variant(run(fs), include_first_sight=fs)
        iv.to_pickle(load.CACHE + f"/calib{'_fs' if fs else ''}.pkl")
        print("tape includes first-sight (window<=3h):", fs, " intervals:", len(iv))
        print(summary2(iv).round(3).to_string(index=False))
