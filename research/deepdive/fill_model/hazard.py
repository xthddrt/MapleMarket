"""Time-to-sell of quote lines vs. how cheap they were: interval hazards.

Exposure intervals: consecutive usable scans of the same shop session, the line unsold at the first one.
Event: the line is greyed (sold) at the second scan, or its quantity went down (partial). Intervals after a
session's last scan (relisted, closed, or end of data) are censored (dropped).

As-of book at time t (what a trader could have known at t): for each shop (seller, channel, room), its latest
usable scan at or before t, if at most LOOKBACK old; its unsold rows. Each line is located against it by scope:
  rank (1 = cheapest, other sellers only, ties count as cheaper-or-equal ahead of us) and ratio pe / min(other asks).
Fair reference with no look-ahead: median price-per-item of the item's sold/partial sales seen before t (all history),
with at least 3 such sales.

Writes cache/intervals.pkl.
"""
import numpy as np
import pandas as pd

import book
import load

LOOKBACK = 3.0 / 24


def asof_index():
    """Unsold observation rows with their validity interval [t, t_valid_end)."""
    o = load.obs()
    sc = load.scans()
    sc = sc[sc.usable == 1].sort_values(["t", "scan_id"]).copy()
    sc["t_next_shop"] = sc.groupby(["who", "channel", "room"]).t.shift(-1)
    u = o[o.sold == 0].merge(sc[["scan_id", "t_next_shop"]], on="scan_id")
    u["t_end"] = np.minimum(u.t_next_shop.fillna(np.inf), u.t + LOOKBACK)
    u["key"] = book.item_key(u)
    return u


def run():
    o = load.obs().sort_values(["session_id", "position", "t"])
    o["key"] = book.item_key(o)
    g = o.groupby(["session_id", "position"], sort=False)
    nxt = g.shift(-1)[["t", "sold", "quantity", "scan_id"]]
    iv = o[["session_id", "position", "key", "item_id", "item_name", "category", "stats", "pe", "price", "bundle_size",
            "channel", "room", "who", "t", "quantity", "sold"]].copy()
    iv["t2"] = nxt["t"].values
    iv["sold2"] = nxt["sold"].values
    iv["qty2"] = nxt["quantity"].values
    iv = iv[(iv.sold == 0) & iv.t2.notna()].copy()
    iv["dt_h"] = (iv.t2 - iv.t) * 24
    iv["event"] = (iv.sold2 == 1) | (iv.qty2 < iv.quantity)
    iv["qty_sold"] = np.where(iv.sold2 == 1, iv.quantity, np.where(iv.qty2 < iv.quantity, iv.quantity - iv.qty2, 0))
    iv["full_sold"] = iv.sold2 == 1
    # as-of book position at the interval start
    u = asof_index()
    ub = {k: x for k, x in u.groupby("key")}
    # trailing fair reference
    ev = book.sale_events()
    ts = ev[~ev.kind.isin(("sold_on_first_sight", "partial_on_first_sight"))].sort_values("se")
    tsb = {k: (x.se.values, x.pe.values) for k, x in ts.groupby("key")}
    cols = {f"{a}_{s}": np.full(len(iv), np.nan) for a in ("rank", "ratio", "nask") for s in ("room", "chan", "any")}
    fair = np.full(len(iv), np.nan)
    nfair = np.zeros(len(iv))
    keys = iv.key.values
    T = iv.t.values
    PE = iv.pe.values
    WHO = iv.who.values
    CH = iv.channel.values
    RM = iv.room.values
    for i in range(len(iv)):
        b = ub.get(keys[i])
        if b is not None:
            m = (b.t.values <= T[i] + 1e-9) & (b.t_end.values > T[i]) & (b.who.values != WHO[i])
            pe = b.pe.values[m]
            ch = b.channel.values[m]
            rm = b.room.values[m]
            for s, mm in (("room", (ch == CH[i]) & (rm == RM[i])), ("chan", ch == CH[i]), ("any", np.ones(len(pe), bool))):
                p = pe[mm]
                cols[f"nask_{s}"][i] = len(p)
                cols[f"rank_{s}"][i] = 1 + (p <= PE[i] + 1e-9).sum()
                cols[f"ratio_{s}"][i] = PE[i] / p.min() if len(p) else np.nan
        f = tsb.get(keys[i])
        if f is not None:
            n = np.searchsorted(f[0], T[i])
            nfair[i] = n
            if n >= 3:
                fair[i] = np.median(f[1][:n])
    for k, v in cols.items():
        iv[k] = v
    iv["fair_med"] = fair
    iv["n_prior_sales"] = nfair
    iv["rel_fair"] = iv.pe / iv.fair_med
    return iv


if __name__ == "__main__":
    iv = run()
    iv.to_pickle(load.CACHE + "/intervals.pkl")
    print(len(iv), iv.event.mean())
