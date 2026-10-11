"""Global comparison of the engine's valid_until_hard with an independent hard supersession time (every book row),
and of the quote_book (v1) valid_until: which rows does the engine remove BEFORE the removal is known?"""
import sys, runpy
import numpy as np, pandas as pd
sys.argv = ["x", "0"]
# reuse only the raw-table part of hard_recompute (no engine run): exec up to the sales section
src = open("/Users/sallyliu/MapleMarket/research/backtest/audit_lookahead_r2/hard_recompute.py").read()
src = src.split("# ------------------------------------------------------------------ sales")[0]
g = {}
exec(compile(src, "hr", "exec"), g)
R, ev, scans = g["R"], g["data"]["ev"], g["scans"]
x = R[["listing_id", "scan_id", "t", "sup", "who"]].merge(ev[["listing_id", "valid_until_hard", "valid_until", "next_t", "outcome"]], on="listing_id")
vh = x.valid_until_hard.fillna(np.inf)
sp = x.sup
vq = x.valid_until.fillna(np.inf)
print("rows:", len(x))
d = (vh - sp) * 1440
print("engine_hard earlier than independent (removed before known):", int((d < -1e-6).sum()))
print("engine_hard later (kept longer, conservative):", int((d > 1e-6).sum()), " median min", float(d[d > 1e-6].median()) if (d > 1e-6).any() else 0)
e = x[d < -1e-6]
if len(e):
    # explain: is the engine time the quote's next look (next_t) by a different seller name?
    nxt = scans.set_index("scan_id")
    print(e.outcome.value_counts().to_string())
    print("engine time == next_t:", int(np.isclose(e.valid_until_hard, e.next_t).sum()))
    print(((e.valid_until_hard - e.t) * 24).describe())
# within 3 h of the reading only (what can matter)
lim = x.t + 3 / 24
eff_h = np.minimum(vh, lim); eff_s = np.minimum(sp, lim); eff_q = np.minimum(vq, lim)
print("rows whose in-book interval differs (3 h cap): engine shorter", int((eff_h < eff_s - 1e-9).sum()),
      " engine longer", int((eff_h > eff_s + 1e-9).sum()))
print("v1 valid_until earlier than independent hard (v1 peeks):", int((eff_q < eff_s - 1e-9).sum()),
      " minutes median", float(((eff_s - eff_q)[eff_q < eff_s - 1e-9] * 1440).median()))
L = x[eff_h > eff_s + 1e-9]
print("engine-longer rows: hours kept longer median/max", float(((eff_h - eff_s)[eff_h > eff_s + 1e-9] * 24).median()),
      float(((eff_h - eff_s)[eff_h > eff_s + 1e-9] * 24).max()), L.outcome.value_counts().head().to_dict())
