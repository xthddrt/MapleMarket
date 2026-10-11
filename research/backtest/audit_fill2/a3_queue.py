"""Independent recomputation of channel min, ask and queue ahead at every epoch start (default run)."""
import pickle, math, numpy as np, pandas as pd
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
prep = pickle.load(open("/Users/sallyliu/MapleMarket/research/backtest/cache/prepared.pkl", "rb"))
ev = prep['ev']
ev = ev[ev.universe.notna() & (ev.liftable == 1) & (ev.price_bundle < 10_000_000)].copy()
ev['vu'] = ev.valid_until_hard.fillna(np.inf)
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str})
ep = pd.read_csv(f"{OUT}/epochs_default.csv", dtype={'key': str})
b = tr[tr.event == 'buy'].set_index('lot_id')
evk = {k: g for k, g in ev.groupby('key')}
mism = []; nq = 0; qsum = 0
for r in ep.itertuples():
    lot = b.loc[r.lot_id]
    g = evk[r.key]
    lifted = set(b[(b.key == r.key) & (b.t < r.start)].lineage_id)
    bk = g[(g.t < r.start) & (g.vu > r.start) & ((r.start - g.t) * 24 <= 3.0) & ~g.lineage_id.isin(lifted)
           & (g.channel == lot.ch)]
    cmin = bk.price_each.min() if len(bk) else None
    tgt = r.fair * 10 ** (0.5 * r.sigma)
    if cmin is not None:
        tgt = min(tgt, cmin - 1)
    ask = float(math.ceil(max(r.floor, tgt) - 1e-9))
    qa = bk.loc[bk.price_each <= ask + 1e-9, 'qty_items'].sum()
    ok = (abs(ask - r.ask) < 1e-9 and abs(qa - r.q_ahead) < 1e-9 and
          ((cmin is None and pd.isna(r.scope_min)) or (cmin is not None and abs(cmin - r.scope_min) < 1e-9)))
    if not ok:
        mism.append((r.lot_id, r.epoch, r.ask, ask, r.q_ahead, qa, r.scope_min, cmin))
    nq += qa > 0; qsum += qa
print("epochs", len(ep), "mismatches", len(mism)); print(mism[:10])
print("epochs with queue>0:", nq, "total queue items", qsum)
print("floor binding epochs:", int((ep.ask > np.ceil(ep.target - 1e-9)).sum()))
# where queue > 0, was it consumed?
qq = ep[ep.q_ahead > 0]
print(qq[['lot_id','epoch','ask','floor','scope_min','q_ahead','q_ahead_left']].head(30).to_string())
print("q consumed total:", (qq.q_ahead - qq.q_ahead_left).sum())
