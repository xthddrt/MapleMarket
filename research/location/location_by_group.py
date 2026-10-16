"""Research (owner, 2026-10-12): the location premium (location_premium.py) again on all data, and on the traded items
only (trade_items.py: stat scrolls and NX), NX only and stat scrolls only: do they get the same channel / room premium
as everything else?

Same observations and model as location_premium.py (sales seen + first sight, vs fair_v3 just before, within item,
channel + room effects with shrinkage). Per group: the channel and room effects; how stable they are (first vs second
half in time); out of sample on the group's second-half sales: no location, the all-items effects, the group's own
effects (all fitted on the first half). Doesn't write location_factors.json.

    MM_WORK=<frozen snapshot folder with its quote / harness caches> .venv-research/Scripts/python.exe \
        research/location/location_by_group.py [--from-saved] [--with-asks]
"""
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, REPO]
import location_premium as L  # noqa: E402
import trade_items  # noqa: E402
import mm_paths  # noqa: E402  (research/ is on sys.path via location_premium)

OUT = os.path.join(mm_paths.WORK or L.OUT, "location_by_group_obs.pkl")
pct = lambda v: 100 * (10 ** v - 1)


def observations():
    if "--from-saved" in sys.argv:
        return pd.read_pickle(OUT)
    # (the snapshot's last scan may hold only items the event filters drop: the events then end a few seconds
    # before it and check_window refuses; the cache was just built from this snapshot, so that check is skipped)
    L.H.check_window = lambda *a: None
    d = L.observations()
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    kind = trade_items.tradeable_ids(db)
    db.close()
    d["group"] = d.item_id.astype(int).map(kind).fillna("other")
    d.to_pickle(OUT)
    return d


def oos(s, ch_all, rm_all):
    """Second half of s in time: mean |residual| with no location / the all-items effects / its own (first half)."""
    tm = s.t.median()
    a, b = s[s.t < tm], s[s.t >= tm]
    ca, ra = L.fit(a)
    cb, rb = L.fit(b)
    it_b = b.res.groupby(b.key).mean()
    r = lambda x, y: np.corrcoef(x.reindex(y.index).fillna(0), y)[0, 1]
    return {"halves r ch": r(ca, cb), "halves r room": r(ra, rb),
            "MAE none": L.mae(b, it_b), "MAE all-items": L.mae(b, it_b, ch_all, rm_all), "MAE own": L.mae(b, it_b, ca, ra)}


if __name__ == "__main__":
    d = observations()
    # --with-asks (owner, 2026-10-16: "the location grid should be just based on nx and scrolls data and include both
    # quotes and sales"): every observation, sales and asks (each listing's first reading), not the sales alone
    sales = d if "--with-asks" in sys.argv else d[d.src != "ask"]
    if "--with-asks" in sys.argv:
        print(f"WITH ASKS: sales and asks together (by source {d.src.value_counts().to_dict()})")
    print(f"sales: {len(sales):,} ({pd.to_datetime((sales.t.min() - 2440587.5) * 864e5, unit='ms')} - "
          f"{pd.to_datetime((sales.t.max() - 2440587.5) * 864e5, unit='ms')} UTC); by group {sales.group.value_counts().to_dict()}")
    groups = {"all": sales, "scrolls+NX": sales[sales.group != "other"], "NX": sales[sales.group == "NX"],
              "stat scrolls": sales[sales.group == "stat scroll"]}
    fits = {g: L.fit(s) for g, s in groups.items()}
    with open(L.FACTORS, encoding="utf-8") as fh:
        saved = json.load(fh)
    # channel / room tables, % vs the market-wide fair, with each group's sales count
    for by, i in (("channel", 0), ("room", 1)):
        tab = pd.DataFrame({g: pct(f[i]) for g, f in fits.items()})
        tab.insert(0, "saved Oct 11", pd.Series({int(k): pct(v) for k, v in saved[f"{by}_log10"].items()}))
        n = pd.DataFrame({f"n {g}": s.groupby(by).size() for g, s in groups.items() if g != "all"})
        print(f"\n=== {by} premium (% vs fair) and sales counts\n" + pd.concat([tab.round(1), n], axis=1).to_string())
    # do the groups follow the all-items pattern? (weighted by the group's counts)
    print("\n=== correlation of each group's effects with all items' (channels / rooms)")
    for g in groups:
        c = np.corrcoef(fits[g][0], fits["all"][0].reindex(fits[g][0].index))[0, 1]
        r = np.corrcoef(fits[g][1], fits["all"][1].reindex(fits[g][1].index))[0, 1]
        print(f"  {g:13s} channels {c:.2f}  rooms {r:.2f}")
    print("\n=== out of sample (second half in time; effects from the first half): mean |residual| log10, lower = better")
    tm = sales.t.median()
    ch_all, rm_all = L.fit(sales[sales.t < tm])
    rows = {g: oos(s, ch_all, rm_all) for g, s in groups.items()}
    print(pd.DataFrame(rows).T.round(5).to_string())
