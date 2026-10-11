"""data_lag variant: does the lagged book contain the very quote being lifted (its own earlier observation), so that
its channel minimum sits at or below the quote's own price and the buy test fails?"""
import sys, math
import numpy as np, pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
data = engine.load_data()
base = engine.run(data, {})
lag2 = engine.run(data, {"data_lag_min": 2.0})
b0, b2 = base["buys"], lag2["buys"]
k0 = set(zip(b0.key, b0.quote_id, b0.scan_id)); k2 = set(zip(b2.key, b2.quote_id, b2.scan_id))
lost = b0[[x not in k2 for x in zip(b0.key, b0.quote_id, b0.scan_id)]]
gained = b2[[x not in k0 for x in zip(b2.key, b2.quote_id, b2.scan_id)]]
print("default buys:", len(b0), " lag2 buys:", len(b2), " lost:", len(lost), " gained:", len(gained))
lag = 2 / 1440
own, own_cheapest = 0, 0
rec = []
for r in lost.itertuples():
    kd = data["keys"][r.key]
    lifted = b0[(b0.key == r.key) & (b0.t < r.t - 1e-12)].lineage_id
    mask = np.isin(kd.lin_names, list(lifted))
    idx = engine.book_at(kd, r.t - lag, mask, 3.0)
    ch = idx[kd.bch[idx] == r.ch]
    lc = kd.lin_code[r.lineage_id]
    mine = ch[kd.blin[ch] == lc]
    has_own = len(mine) > 0
    smin = kd.bpe[ch].min() if len(ch) else np.nan
    own += has_own
    own_cheapest += bool(has_own and kd.bpe[mine].min() <= smin + 1e-9)
    rec.append(dict(key=r.key, t=r.t, pe=r.price_each, smin_default=r.scope_min, smin_lag=smin, own_in_lag_book=has_own,
                    own_age_min=(r.t - kd.bt[mine].max()) * 1440 if has_own else np.nan, lot_pnl=r.lot_pnl))
L = pd.DataFrame(rec)
print("lost buys whose own earlier reading is in the lagged channel book:", own, "; and it is the channel minimum:", own_cheapest)
print("lot P&L of lost buys: total", round(lost.lot_pnl.sum()), " of those with own reading:", round(L[L.own_in_lag_book].lot_pnl.sum()))
print(L.head(15).to_string())
# How many of ALL default buys would face their own earlier reading in a lagged book?
cnt = 0
for r in b0.itertuples():
    kd = data["keys"][r.key]
    idx = engine.book_at(kd, r.t - lag, None, 3.0)
    cnt += bool((kd.blin[idx] == kd.lin_code[r.lineage_id]).any())
print("default buys with their own earlier reading in the t-2min book:", cnt, "of", len(b0))
