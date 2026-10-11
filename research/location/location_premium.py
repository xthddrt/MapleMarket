"""Research (owner, 2026-10-11): is an item worth more in some channels / rooms / floors? Some get more foot traffic
(channel 1, room 1, the ground floor), so the same item may sell, or be asked, at a different price there. This
measures a location premium against the market-wide fair price and fits a smoothed adjustment:

    adjusted fair(item, channel, room) = fair(item) x 10^(channel effect + room effect)

Data (the frozen research snapshot): every sale (seen happening, and sold on first sight, separately) and every ask
(one per physical listing: its first reading), each as residual = log10(price) - log10(fair just before it) (fair_v3
on all items; regular equipment as its typical copy's price, fair_v3.EQUIP_STATS). Residuals are clipped at +-0.5
log10 (fat fingers, misreads) and measured within their item (item fixed effect), so an item always sold a bit
above fair doesn't look like a location effect.

Model: residual = item + channel + room (+ noise), fitted by alternating weighted means with shrinkage (each effect
pulled toward 0 by K_SHRINK pseudo-observations: a channel or room with little data gets ~no effect). Checked:
  - split halves in time: the effects fitted on the first half vs the second (correlation, and out-of-sample error
    of the second half: no location / channel+room effects / a smooth channel curve a x exp(-(ch - 1) / tau));
  - by kind (stackable / NX / equipment) and by data kind (sales seen / first sight / asks);
  - foot traffic: sales per listing and the median time to sell, by channel and room.

    MM_WORK=<frozen snapshot folder> .venv-research/Scripts/python.exe research/location/location_premium.py
        [--from-saved]   (reuse results/observations.pkl instead of rebuilding the observations)

Writes research/location/location_factors.json (committed; owner, 2026-10-11: kept for the shop-building logic, the
store's prices x the multiplier of where it opens): the channel and room effects (log10) fitted on all sales, the
18 x 11 multiplier grid 10^(channel + room), the smooth channel curve, and how and when it was made.
research/optimize/export_feed.py puts it in the pricing feed's meta (location) on the server.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(R, "fairprice"), os.path.join(R, "fairprice", "harness"), R, os.path.join(R, "backtest")]
import data as H  # noqa: E402
import fair_v3  # noqa: E402

CLIP = 0.5
K_SHRINK = 200        # pseudo-observations at 0 for each channel / room effect
GROUND = set(range(1, 7))   # rooms 1-6 on the ground floor, 7-11 upstairs (room_mover.ENTRANCE_PORTALS)
OUT = os.path.join(HERE, "results")
FACTORS = os.path.join(HERE, "location_factors.json")


def save_factors(d, ch, rm, p):
    """location_factors.json: what the shop logic multiplies its prices by (see the module doc)."""
    ms = lambda jd: int(round((jd - 2440587.5) * 86400000))
    sales = d[d.src != "ask"]
    out = {
        "generated_ms": int(pd.Timestamp.now(tz="UTC").timestamp() * 1000),
        "data": {"first_ms": ms(sales.t.min()), "last_ms": ms(sales.t.max()), "sales": int(len(sales)),
                 "asks": int((d.src == "ask").sum()), "items": int(sales.key.nunique())},
        "method": "sale price vs the market-wide fair (fair_v3; equipment as its typical copy), within item, residuals "
                  f"clipped at +-{CLIP} log10; channel + room effects by alternating shrunk means ({K_SHRINK} "
                  "pseudo-observations at 0), centred on the average sale; multiplier = 10^(channel + room)",
        "use": "a store's price for an item opened in channel c, room r = its fair x multiplier[c][r]",
        "channel_log10": {str(int(c)): round(float(v), 5) for c, v in ch.items()},
        "room_log10": {str(int(r)): round(float(v), 5) for r, v in rm.items()},
        "multiplier": {str(int(c)): {str(int(r)): round(float(10 ** (cv + rv)), 4) for r, rv in rm.items()}
                       for c, cv in ch.items()},
        "smooth_channel_log10": {"a": round(float(p[0]), 5), "tau": round(float(p[1]), 3), "c": round(float(p[2]), 5),
                                 "formula": "a x exp(-(channel - 1) / tau) + c"},
        "rooms": "1-6 ground floor (room 1 by the Entrance's stairs), 7-11 upstairs (route order)",
    }
    with open(FACTORS, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"saved {FACTORS}")


def observations():
    raw = H.load_events(index=False)
    ev = fair_v3.item_events(raw)                       # equipment stat-adjusted (typical copy), others as they are
    model = fair_v3.FairModel.from_db(t_fit=H.T_END + 1e-6)
    s = ev.sales.copy()
    s = s[~s.fat_finger.astype(bool)]
    s["src"] = np.where(s.kind.isin(["sold", "partial"]), "sale seen", "sale first sight")
    s = s.rename(columns={"t_known": "t"})[["key", "item_id", "segment", "t", "lp", "channel", "room", "src", "quantity"]]
    q = ev.quotes.sort_values(["t", "quote_id"]).drop_duplicates("lineage_id")   # one per physical listing: first seen
    q = q.assign(src="ask", quantity=q.qty)[["key", "item_id", "segment", "t", "lp", "channel", "room", "src", "quantity"]]
    d = pd.concat([s, q], ignore_index=True)
    d = d[d.channel.notna() & d.room.notna()]
    d["channel"], d["room"] = d.channel.astype(int), d.room.astype(int)
    fair = np.full(len(d), np.nan)
    for key, g in d.groupby("key"):
        fl, _ = model.predict(key, g.t.values.astype(float) - H.ONE_SECOND)
        fair[d.index.get_indexer(g.index)] = np.asarray(fl, float)
    d["res"] = (d.lp - fair).clip(-CLIP, CLIP)
    d = d[np.isfinite(fair)].copy()
    d["floor"] = np.where(d.room.isin(GROUND), "ground", "upper")
    return d


def fit(d, k=K_SHRINK, iters=30):
    """Item + channel + room effects (alternating shrunk means). Returns (channel effects, room effects) as Series."""
    ch = pd.Series(0.0, index=sorted(d.channel.unique()))
    rm = pd.Series(0.0, index=sorted(d.room.unique()))
    it = pd.Series(0.0, index=d.key.unique())
    for _ in range(iters):
        it = (d.res - d.channel.map(ch) - d.room.map(rm)).groupby(d.key).mean()          # (items: no shrinkage)
        r1 = d.res - d.key.map(it) - d.room.map(rm)
        g = r1.groupby(d.channel)
        ch = g.sum() / (g.size() + k)
        ch -= np.average(ch, weights=g.size())             # (centred: the market-wide fair is the average location)
        r2 = d.res - d.key.map(it) - d.channel.map(ch)
        g = r2.groupby(d.room)
        rm = g.sum() / (g.size() + k)
        rm -= np.average(rm, weights=g.size())
    return ch, rm


def smooth_channel(ch, n):
    """a x exp(-(ch - 1) / tau) + c fitted to the channel effects (weighted by their counts)."""
    x, y, w = ch.index.values.astype(float), ch.values, np.sqrt(n.reindex(ch.index).values)
    f = lambda x, a, tau, c: a * np.exp(-(x - 1) / tau) + c
    try:
        p, _ = curve_fit(f, x, y, p0=[0.02, 2.0, 0.0], sigma=1 / w, maxfev=20000, bounds=([-1, 0.1, -1], [1, 50, 1]))
    except Exception:
        p = (0.0, 1.0, float(np.average(y, weights=w)))
    return p, (lambda c: f(np.asarray(c, float), *p))


def mae(d, it, ch=None, rm=None):
    pred = d.key.map(it).fillna(0)
    if ch is not None:
        pred = pred + d.channel.map(ch).fillna(0)
    if rm is not None:
        pred = pred + d.room.map(rm).fillna(0)
    return float((d.res - pred).abs().mean())


def report(d, label):
    ch, rm = fit(d)
    n_ch, n_rm = d.groupby("channel").size(), d.groupby("room").size()
    p, fch = smooth_channel(ch, n_ch)
    pct = lambda v: f"{100 * (10 ** v - 1):+.1f}%"
    print(f"\n=== {label}: {len(d):,} observations, {d.key.nunique()} items")
    print("channel effects (price vs the market-wide fair):  " + "  ".join(f"ch{c} {pct(v)}" for c, v in ch.items()))
    print(f"smooth channel curve: {pct(p[0])} at ch1 decaying with tau {p[1]:.1f} channels, floor {pct(p[2])}")
    print("room effects:  " + "  ".join(f"r{r} {pct(v)}" for r, v in rm.items()))
    flo = d.groupby("floor").res.mean() - d.res.mean()
    print("floor (raw, before item / channel):  " + "  ".join(f"{f} {pct(v)}" for f, v in flo.items()))
    return ch, rm, p


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if "--from-saved" in sys.argv:
        d = pd.read_pickle(os.path.join(OUT, "observations.pkl"))
    else:
        d = observations()
        d.to_pickle(os.path.join(OUT, "observations.pkl"))
    print(f"observations: {len(d):,} ({d.src.value_counts().to_dict()}); channels {sorted(d.channel.unique())}; "
          f"rooms {sorted(d.room.unique())}; {pd.to_datetime((d.t.min() - 2440587.5) * 864e5, unit='ms')} - "
          f"{pd.to_datetime((d.t.max() - 2440587.5) * 864e5, unit='ms')} UTC")
    res = {}
    for src in ("sale seen", "sale first sight", "ask"):
        res[src] = report(d[d.src == src], src)
    sales = d[d.src != "ask"]
    res["all sales"] = report(sales, "all sales (seen + first sight)")
    save_factors(d, *res["all sales"])
    for seg in ("Etc", "Use", "Equip", "Cash/NX"):
        x = sales[sales.segment == seg]
        if len(x) > 2000:
            report(x, f"sales of segment {seg}")
    # stability and out of sample: first half of time vs second half (sales)
    tm = sales.t.median()
    a, b = sales[sales.t < tm], sales[sales.t >= tm]
    ca, ra = fit(a)
    cb, rb = fit(b)
    print(f"\n=== stability (sales, first vs second half in time): channel effects correlation "
          f"{np.corrcoef(ca.reindex(cb.index).fillna(0), cb)[0, 1]:.2f}, rooms {np.corrcoef(ra.reindex(rb.index).fillna(0), rb)[0, 1]:.2f}")
    it_b = b.res.groupby(b.key).mean()   # (item levels of the second half: only the location part is out of sample)
    _, fch = smooth_channel(ca, a.groupby("channel").size())
    smooth = pd.Series(fch(cb.index.values), index=cb.index)
    print(f"out of sample, second half's sales, mean |residual| (log10): no location {mae(b, it_b):.5f} | channel + room "
          f"(first half's) {mae(b, it_b, ca, ra):.5f} | smooth channel + rooms {mae(b, it_b, smooth, ra):.5f} | "
          f"channel only {mae(b, it_b, ca):.5f} | room only {mae(b, it_b, None, ra):.5f}")
    # foot traffic: sales per listing and median minutes to sell (seen happening) by channel / room
    print("\n=== foot traffic by channel: sales, asks (listings), sales per listing")
    for by in ("channel", "room", "floor"):
        g = d.groupby([by, "src"]).size().unstack(fill_value=0)
        g["sales per listing"] = (g.get("sale seen", 0) + g.get("sale first sight", 0)) / g["ask"].clip(lower=1)
        g["share of sales"] = (g.get("sale seen", 0) + g.get("sale first sight", 0)) / (len(sales))
        print(f"-- by {by}"); print(g.round(3).to_string())
