import sys, numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
from fair_v2 import FairModel, load_events, T_CUTOFF
from scipy.stats import norm
Z80 = norm.ppf(0.9)
T = pd.read_pickle('judge_accuracy/thin_preds.pkl')
ev = load_events(); pre = ev.truncate(T_CUTOFF)
for nm, kw in (('V2', {}), ('V2_nostatevar', {'state_var': False})):
    f = FairModel(**kw).fit(pre, T_CUTOFF).prepare(ev)
    fa = np.full(len(T), np.nan); sg = fa.copy()
    for k, idx in T.groupby('key').indices.items():
        g = T.iloc[idx].sort_values('t')
        a, b = f.predict(k, g.t.values); fa[g.index.values] = a; sg[g.index.values] = b
    T['f_' + nm] = fa; T['s_' + nm] = sg
T['bk'] = pd.cut(T.n_known, [-1, 0, 4, 9], labels=['0', '1-4', '5-9'])
models = ['B2', 'EWMA', 'KAL', 'HIER', 'CQ', 'KS', 'V2', 'V2_nostatevar']
rows = []
for bk, d in T.groupby('bk', observed=True):
    for m in models:
        ok = np.isfinite(d['f_' + m]) & np.isfinite(d['s_' + m])
        x = d[ok]; e = x.lp - x['f_' + m]; z = e / x['s_' + m]
        lo, hi = x['f_' + m] - Z80 * x['s_' + m], x['f_' + m] + Z80 * x['s_' + m]
        is80 = ((hi - lo) + 10 * np.maximum(lo - x.lp, 0) + 10 * np.maximum(x.lp - hi, 0)).mean() if len(x) else np.nan
        rows.append((bk, m, len(d), 100 * ok.mean(), 100 * (10 ** e.abs().median() - 1) if len(x) else np.nan,
                     e.abs().mean() if len(x) else np.nan, 100 * (z.abs() <= 1).mean() if len(x) else np.nan,
                     100 * (z.abs() <= 2).mean() if len(x) else np.nan, is80))
R = pd.DataFrame(rows, columns=['known', 'model', 'n', 'priced_pct', 'medAE_pct', 'meanAE', 'cov1', 'cov2', 'IS80'])
print(R.round(3).to_string()); R.to_csv('work/thin_v2.csv', index=False)
# common set 1-9 for models that price ~all
d = T[(T.n_known >= 1)]
c = ['B2', 'EWMA', 'HIER', 'KS', 'KAL', 'V2']
ok = np.all([np.isfinite(d['f_' + m]) for m in c], axis=0); x = d[ok]
print('common 1-9 known', ok.sum(), {m: (round(100 * (10 ** (x.lp - x['f_' + m]).abs().median() - 1), 1), round(float((x.lp - x['f_' + m]).abs().mean()), 4), round(100*float(((x.lp - x['f_' + m]).abs()/x['s_'+m] <= 2).mean()),1)) for m in c})
