"""Shared loading for the demand / sale-speed study (read-only on the repo)."""
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = "/Users/sallyliu/MapleMarket"
OUTD = os.path.dirname(os.path.abspath(__file__))
MF = os.path.join(REPO, "research/optimize/mesos_filter_out")
sys.path.insert(0, REPO)


def ro(path=os.path.join(REPO, "central/research.db")):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def loc_table():
    d = json.load(open(os.path.join(REPO, "research/location/store_location_factors.json")))
    return {(int(c), int(r)): float(v) for c, rows in d["factor"].items() for r, v in rows.items()}


def store_price(fair, loc):
    """buy_rule.store_price, vectorised-ish (copied, not imported, to stay read-only safe)."""
    p = int(fair * loc)
    nines = len(str(p)) - 2
    if nines < 1:
        return max(1, p)
    step = 10 ** nines
    return (p + 1) // step * step - 1


def load_readings():
    rd = pd.read_pickle(os.path.join(MF, "readings.pkl"))
    ev = pd.read_pickle(os.path.join(REPO, "research/deepdive/quotes/quote_events.pkl"))
    j = ev.loc[rd.index, ["price_each", "channel", "room", "seller", "machine", "item_name", "session_id"]]
    rd = rd.join(j)
    rd["fair"] = rd.price_each / rd.r
    L = loc_table()
    rd["L"] = [L.get((int(c), int(r)), np.nan) if pd.notna(c) and pd.notna(r) else np.nan
               for c, r in zip(rd.channel, rd.room)]
    rd["rl"] = rd.r / rd.L          # ask relative to the location-adjusted fair (fair x L of where it stands)
    rd["kind"] = np.where(rd.grp == "stat scroll", "scroll", "NX")
    import trade_items
    b = trade_items.buy_ids(ro())
    rd["buy"] = rd.key.astype(int).isin(b)
    return rd, ev


BANDS = [(0.0, 0.80), (0.80, 0.90), (0.90, 0.96), (0.96, 1.04), (1.04, 1.15), (1.15, 1.40), (1.40, 99)]


def band_label(lo, hi):
    if lo == 0:
        return f"<{hi:.2f}"
    if hi > 10:
        return f">={lo:.2f}"
    return f"{lo:.2f}-{hi:.2f}"
