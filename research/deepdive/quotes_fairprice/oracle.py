"""Noise floor (NOT a usable predictor: uses future data): median of the item's OTHER sales within +/- W hours,
other scans only. How close can any f(item, t) get to the next sale price?"""
import sys
import numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT
d = pd.read_pickle(f'{OUT}/targets.pkl')
te = d[d.test & (d.n_prior >= 5) & d.Q_p25.notna()]
g = {k: v.sort_values('t') for k, v in d.groupby('item_name')[['t', 'lp', 'sale_id']]}
for W in (1, 2, 6):
    o = []
    for r in te.itertuples():
        x = g[r.item_name]
        m = (np.abs(x.t.values - r.t) <= W / 24) & (np.abs(x.t.values - r.t) > 1e-6)
        o.append(np.median(x.lp.values[m]) if m.sum() >= 3 else np.nan)
    e = (pd.Series(o, index=te.index) - te.lp).abs()
    print(f'oracle +/-{W}h median of other-scan sales (>=3): available {e.notna().mean():.3f}, MdAE {e.median():.4f} '
          f'({(10**e.median()-1)*100:.1f}%)  on same subset S_med_last20 {(te.S_med_last20-te.lp).abs()[e.notna()].median():.4f}')
