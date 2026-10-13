"""Research (owner, 2026-10-13): beyond the price premium (location_by_group.py, store_location_factors.json), do NX and
stat scrolls simply SELL MORE OFTEN in some channels / rooms, at the same price vs fair? I.e. is there an edge in
choosing where to open the store, not only in pricing for it.

Unit: one listing (a quote_id: one row of one shop session) of an NX item (segment Cash/NX) or a stat scroll
(item_id 204xxxx), first seen at t0 at log10 price lp. Outcome: sold (a sale seen happening, kind sold/partial, whose
previous listing reading is this listing's) at the look that found it sold, else gone/changed at its next look
(valid_until), else still there at its last look. Exposure: t0 to that look, days (capped at CAP_D). Price vs fair: r =
lp - log10 fair(item, t0) (fair_v3, just before t0), in bins; and r_loc = r - the store table's log10 factor of the
listing's channel and room (what our store's pricing removes).

Model (per group and both together): sales ~ Poisson(exposure x exp(price bin + channel + room)), the location effects
ridge-penalized toward 0 (PEN): the rate ratio of a channel / room at the same price vs fair (A) or at the same price vs
the location-adjusted fair (B: our store's pricing). Checked by fitting each half of the time on its own.

    MM_WORK=<snapshot folder> .venv-research/Scripts/python.exe research/location/conversion_by_location.py
Writes research/location/results/conversion_by_location_<date>.txt."""
import json
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(R, "fairprice"), os.path.join(R, "fairprice", "harness"), R]
import data as H  # noqa: E402
import fair_v3  # noqa: E402
import mm_paths  # noqa: E402

CAP_D = 3.0
PEN = 30.0     # ridge on each location effect (log rate): like ~30 pseudo-sales at no effect
BINS = [-9, -0.15, -0.08, -0.04, -0.02, 0, 0.02, 0.04, 0.08, 0.15, 9]
FACTORS = json.load(open(os.path.join(HERE, "store_location_factors.json"), encoding="utf-8"))


def listings():
    raw = H.load_events(index=False)
    ev = fair_v3.item_events(raw)
    q = ev.quotes
    q = q[(q.segment == "Cash/NX") | ((q.item_id // 10000) == 204)].copy()
    q["group"] = np.where(q.segment == "Cash/NX", "NX", "scroll")
    q = q[q.channel.notna() & q.room.notna()]
    q = q.sort_values(["quote_id", "t"])
    g = q.groupby("quote_id")
    L = pd.DataFrame({"key": g.key.first(), "item_id": g.item_id.first(), "group": g.group.first(),
                      "channel": g.channel.first().astype(int), "room": g.room.first().astype(int),
                      "t0": g.t.min(), "t_last": g.t.max(), "vu": g.valid_until.last(), "lp": g.lp.first()})
    # sales seen happening, tied to the listing reading before them
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    s = pd.read_sql("SELECT prev_listing_id AS obs_id, julianday(seen_at) AS t_sale FROM sales "
                    "WHERE kind IN ('sold', 'partial') AND prev_listing_id IS NOT NULL", db)
    obs = q[["obs_id", "quote_id"]]
    s = s.merge(obs, on="obs_id").groupby("quote_id").t_sale.min()
    L["t_sale"] = s.reindex(L.index)
    L["sold"] = L.t_sale.notna()
    end = np.where(L.sold, L.t_sale, np.where(L.vu.notna(), L.vu, L.t_last))
    L["exposure"] = np.clip(end - L.t0, 0, CAP_D)
    # censored at CAP_D: a sale after it doesn't count
    L.loc[L.sold & (L.t_sale - L.t0 > CAP_D), "sold"] = False
    L = L[L.exposure > 1e-4].copy()
    model = fair_v3.FairModel.from_db(t_fit=H.T_END + 1e-6)
    fair = np.full(len(L), np.nan)
    for key, gg in L.groupby("key"):
        fl, _ = model.predict(key, gg.t0.values.astype(float) - H.ONE_SECOND)
        fair[L.index.get_indexer(gg.index)] = np.asarray(fl, float)
    L["r"] = L.lp - fair
    L = L[np.isfinite(L.r)].copy()
    cl, rl = FACTORS["channel_log10"], FACTORS["room_log10"]
    L["r_loc"] = L.r - L.channel.astype(str).map(cl).astype(float) - L.room.astype(str).map(rl).astype(float)
    return L


def fit(L, price_col):
    """Poisson rates: price bins (x group, unpenalized) + channel + room (ridge). (channel log effects, room log
    effects, their standard errors)."""
    pb = pd.cut(L[price_col], BINS, labels=False).astype(int)
    cell = L.group + ":" + pb.astype(str)
    cells = sorted(cell.unique())
    chs, rms = sorted(L.channel.unique()), sorted(L.room.unique())
    Xc = pd.get_dummies(cell).reindex(columns=cells, fill_value=0).values.astype(float)
    Xch = pd.get_dummies(L.channel).reindex(columns=chs, fill_value=0).values.astype(float)
    Xrm = pd.get_dummies(L.room).reindex(columns=rms, fill_value=0).values.astype(float)
    X = np.hstack([Xc, Xch, Xrm])
    y, off = L.sold.values.astype(float), np.log(L.exposure.values)
    nc = Xc.shape[1]
    pen = np.r_[np.zeros(nc), np.full(X.shape[1] - nc, PEN)]

    def nll(b):
        eta = X @ b + off
        mu = np.exp(eta)
        return (mu - y * eta).sum() + 0.5 * (pen * b * b).sum(), X.T @ (mu - y) + pen * b
    b0 = np.zeros(X.shape[1])
    b0[:nc] = np.log(max(y.sum(), 1) / L.exposure.sum())
    res = minimize(nll, b0, jac=True, method="L-BFGS-B")
    b = res.x
    mu = np.exp(X @ b + off)
    Hm = (X * mu[:, None]).T @ X + np.diag(pen)
    se = np.sqrt(np.clip(np.diag(np.linalg.pinv(Hm)), 0, None))
    ch = pd.Series(b[nc:nc + len(chs)], index=chs)
    rm = pd.Series(b[nc + len(chs):], index=rms)
    # centred on the average listing-day (the location effects only)
    w_ch = L.groupby("channel").exposure.sum().reindex(chs)
    w_rm = L.groupby("room").exposure.sum().reindex(rms)
    ch -= np.average(ch, weights=w_ch)
    rm -= np.average(rm, weights=w_rm)
    return ch, rm, pd.Series(se[nc:nc + len(chs)], index=chs), pd.Series(se[nc + len(chs):], index=rms)


def table(L, price_col, label, out):
    ch, rm, sch, srm = fit(L, price_col)
    tm = L.t0.median()
    ca, ra, _, _ = fit(L[L.t0 < tm], price_col)
    cb, rb, _, _ = fit(L[L.t0 >= tm], price_col)
    pct = lambda v: f"{100 * (np.exp(v) - 1):+.0f}%"
    out.append(f"\n=== {label}: {len(L):,} listings, {int(L.sold.sum()):,} sold, {L.exposure.sum():,.0f} listing-days")
    out.append(f"halves agree (correlation): channels {np.corrcoef(ca.reindex(cb.index).fillna(0), cb)[0, 1]:.2f}, "
               f"rooms {np.corrcoef(ra.reindex(rb.index).fillna(0), rb)[0, 1]:.2f}")
    g = L.groupby("channel")
    out.append("channel  rate vs avg  (+-1 se)   1st half  2nd half   listings  sold  sold/listing-day")
    for c in ch.index:
        x = L[L.channel == c]
        out.append(f"  {c:>4}   {pct(ch[c]):>6}    ({100 * sch[c]:.0f}%)    {pct(ca.get(c, 0)):>6}   {pct(cb.get(c, 0)):>6}"
                   f"   {len(x):>7,}  {int(x.sold.sum()):>5,}  {x.sold.sum() / x.exposure.sum():.3f}")
    out.append("room     rate vs avg  (+-1 se)   1st half  2nd half   listings  sold  sold/listing-day")
    for r in rm.index:
        x = L[L.room == r]
        out.append(f"  {r:>4}   {pct(rm[r]):>6}    ({100 * srm[r]:.0f}%)    {pct(ra.get(r, 0)):>6}   {pct(rb.get(r, 0)):>6}"
                   f"   {len(x):>7,}  {int(x.sold.sum()):>5,}  {x.sold.sum() / x.exposure.sum():.3f}")
    return ch, rm


if __name__ == "__main__":
    t = time.time()
    L = listings()
    out = [f"listings of NX and stat scrolls: {len(L):,} ({L.group.value_counts().to_dict()}), sold {int(L.sold.sum()):,}; "
           f"{pd.to_datetime((L.t0.min() - 2440587.5) * 864e5, unit='ms')} - {pd.to_datetime((L.t0.max() - 2440587.5) * 864e5, unit='ms')} UTC; "
           f"snapshot {mm_paths.DB}"]
    pb = pd.cut(L.r, BINS)
    out.append("price vs fair (log10 bins): sold per listing-day " +
               ", ".join(f"{b}: {x.sold.sum() / x.exposure.sum():.3f} ({len(x):,})" for b, x in L.groupby(pb, observed=True)))
    res = {}
    for grp in ("both", "NX", "scroll"):
        x = L if grp == "both" else L[L.group == grp]
        res[(grp, "A")] = table(x, "r", f"{grp}: A, at the same price vs fair", out)
        res[(grp, "B")] = table(x, "r_loc", f"{grp}: B, at the same price vs the location-adjusted fair (our store's pricing)", out)
    out.append(f"\n({time.time() - t:.0f} s)")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"conversion_by_location_{time.strftime('%Y-%m-%d')}.txt")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print("\n".join(out))
    L.to_pickle(os.path.join(HERE, "results", "conversion_listings.pkl"))
