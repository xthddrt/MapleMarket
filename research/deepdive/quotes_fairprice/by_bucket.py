"""Where do quotes help? Error by number of prior sales and by staleness of the last sale (test window)."""
import sys
import numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT
from sweep_quotes import qfeats
pd.set_option('display.width', 250)
d = pd.read_pickle(f'{OUT}/targets.pkl')
B = pd.read_pickle(f'{OUT}/books.pkl')
te = d[d.test].copy()
F = pd.DataFrame([qfeats(B[i], 3.0) for i in te.sale_id], index=te.index)
te['q20'] = F.q20; te['q15'] = F.q15
S = te.S_med_last20.where(te.n_prior >= 1)
te['blend'] = np.where(te.n_prior >= 5, 0.6 * S + 0.4 * te.q20, te.q20)   # fall back to quotes when < 5 sales
te['blend_shrink'] = (te.n_prior.clip(upper=20) / (te.n_prior.clip(upper=20) + 5)) * S.fillna(0) + \
                     (5 / (te.n_prior.clip(upper=20) + 5)) * te.q20
te['np_b'] = pd.cut(te.n_prior, [-1, 0, 2, 4, 9, 19, 49, 10**6])
te['age_b'] = pd.cut(te.age_last_sale_h, [-1, 0.5, 1, 2, 4, 8, 1000])
for col in ('np_b', 'age_b'):
    rows = []
    for k, g in te.groupby(col, observed=True):
        r = {col: str(k), 'n': len(g), 'q20_avail': g.q20.notna().mean()}
        for p in ('S_med_last20', 'S_med', 'q20', 'blend', 'blend_shrink'):
            e = (g[p] - g.lp).abs()
            r[p] = e.median(); r[p + '_n'] = int(e.notna().sum())
        rows.append(r)
    print(pd.DataFrame(rows).round(4).to_string(index=False)); print()
