"""data_lag_2min with the shop being read at the decision instant handled as known (the trader is standing in it):
its old reading leaves the book at t, as in the default. Everything else stays lagged 2 min."""
import sys
import numpy as np, pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
data = engine.load_data()
LAG = 2 / 1440
orig = engine.book_at


def book_at_fixed(kd, t, lifted_mask, age_h, bvu=None):
    idx = orig(kd, t, lifted_mask, age_h, bvu)
    if STATE["on"] and len(idx):
        b = kd.bvu if bvu is None else bvu
        ta = t + LAG                                 # the actual decision instant
        cur = set(np.round(kd.bt[(kd.bt > ta - 1e-9) & (kd.bt < ta + 1e-9)], 9))   # a scan of this key at ta
        drop = np.abs(b[idx] - ta) < 1e-9            # superseded exactly at ta: by the scan being read now
        idx = idx[~drop]
    return idx


STATE = {"on": False}
engine.book_at = book_at_fixed
rows = []
for name, cfg, on in [("default", {}, False), ("data_lag_2min (engine)", {"data_lag_min": 2.0}, False),
                      ("data_lag_2min, current shop known", {"data_lag_min": 2.0}, True)]:
    STATE["on"] = on
    r = engine.run(data, cfg)
    for t in engine.totals(r):
        rows.append(dict(run=name, universe=t["universe"], buys=t["buys"], realized=round(t["realized"]), net=round(t["net"])))
print(pd.DataFrame(rows).to_string(index=False))
