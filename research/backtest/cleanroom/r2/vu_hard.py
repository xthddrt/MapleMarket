"""Clean-room (round 2) valid_until without look-ahead, built from the scans/crawls tables only.

For a usable scan s of a shop (scanned_at t_s), the reading stops being current knowledge at the
earliest of:
  (a) the shop's next usable look (successor in quote_events: next_t),
  (b) the seller's next usable scan anywhere (same lower-case name, t > t_s),
  (c) the finish of the room's first complete crawl started after t_s, when no scan of the seller
      (any kind) happened in (t_s, that finish]: the crawl did not find the shop.
Writes vu_hard.pkl {scan_id: valid_until}.
"""
import sqlite3
import numpy as np
import pandas as pd

R = "/Users/sallyliu/MapleMarket"
db = sqlite3.connect(f"file:{R}/central/research.db?mode=ro", uri=True)
sc = pd.read_sql("""SELECT s.id scan_id, julianday(s.scanned_at) t, s.channel, s.room, lower(s.seller) who,
        (s.excluded IS NULL AND s.complete IS NOT 0) usable FROM scans s""", db)
cr = pd.read_sql("""SELECT channel, room, julianday(started_at) ts, julianday(finished_at) tf FROM crawls
        WHERE finished_all = 1 AND channel_confirmed IS NOT 0 AND finished_at IS NOT NULL""", db)
ev = pd.read_pickle(R + "/research/deepdive/quotes/quote_events.pkl")
nxt = ev.groupby("scan_id").next_t.first()

by_who_all = {w: np.sort(g.t.values) for w, g in sc.groupby("who")}
by_who_use = {w: np.sort(g.t.values) for w, g in sc[sc.usable == 1].groupby("who")}
crawls = {k: g.sort_values("ts")[["ts", "tf"]].values for k, g in cr.groupby(["channel", "room"])}

out = {}
src = {}
for r in sc[sc.usable == 1].itertuples():
    cands = []
    a = nxt.get(r.scan_id, np.nan)
    if not np.isnan(a):
        cands.append((a, "next_look"))
    u = by_who_use.get(r.who)
    if u is not None:
        j = np.searchsorted(u, r.t, side="right")
        if j < len(u):
            cands.append((u[j], "seller_next_usable"))
    c = crawls.get((r.channel, r.room))
    if c is not None:
        j = np.searchsorted(c[:, 0], r.t, side="right")
        if j < len(c):
            tf = c[j, 1]
            al = by_who_all.get(r.who)
            k = np.searchsorted(al, r.t, side="right")
            if not (k < len(al) and al[k] <= tf):
                cands.append((tf, "crawl_finish"))
    if cands:
        v, s_ = min(cands)
        out[r.scan_id] = v
        src[r.scan_id] = s_
    else:
        out[r.scan_id] = np.nan
        src[r.scan_id] = "none"
pd.to_pickle(dict(vu=out, src=src), R + "/research/backtest/cleanroom/r2/vu_hard.pkl")
print(pd.Series(src).value_counts())
