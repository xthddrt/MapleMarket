import pandas as pd, numpy as np, traded
s, n, u, o = traded.traded()
R = pd.read_pickle('../demand/d_realized.pkl')
R['k'] = R.key.astype(int)
def tab(x, lab):
    q = x[x.real_12.notna() & x.band.isin(['<=0.60', '0.60-0.70', '0.70-0.75'])]
    out = q.groupby('kind').apply(lambda z: pd.Series(dict(n=len(z), exp=z.exp_margin.sum() / z.p.sum(), defl=z.defl_12.sum() / z.p.sum(),
        kept=z.defl_12.sum() / z.exp_margin.sum(), proceeds_mult=(z.defl_12 + z.p).sum() / (z.exp_margin + z.p).sum())), include_groups=False)
    print(lab); print(out.round(3))
    b = x[x.real_12.notna()].groupby(['kind', 'band'], observed=True).apply(lambda z: pd.Series(dict(n=len(z), exp=z.exp_margin.sum() / z.p.sum(), defl=z.defl_12.sum() / z.p.sum(), pm=(z.defl_12 + z.p).sum() / (z.exp_margin + z.p).sum())), include_groups=False)
    print(b.round(3))
tab(R, 'OLD: buy list (incl untradable NX)')
tab(R[R.k.isin(s | n)], 'NEW: traded set')
