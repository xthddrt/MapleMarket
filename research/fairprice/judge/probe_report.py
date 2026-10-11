import pandas as pd, numpy as np, glob
R = pd.concat([pd.read_pickle(f) for f in glob.glob('probe/*.pkl')])
R['h'] = R.h.round(3)
order = ['B0','B2','EWMA2','KAL','HIER','CQ4','KS2']
def resp(kind, scale):
    g = R[R.probe == kind]
    m = g.groupby(['model','h']).dfair.median().unstack(0)[order] / scale
    return m
st = resp('step', 0.1)
pts = [0.167, 0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0]
print('STEP +0.1 (+26%) on 12 non-NX keys at t0: median share of the shift reflected in fair')
print(st.loc[[h for h in st.index if any(abs(h-p)<1e-3 for p in pts)]].round(2).to_string())
def tcross(col, lvl):
    s = st[col]; s = s[s.index > 0]; x = s[s >= lvl]
    return x.index[0] if len(x) else np.nan
print('t50 / t90 (h):', {c: (tcross(c, .5), tcross(c, .9)) for c in order})
# per-key max 10-min step during step response
g = R[R.probe == 'step'].sort_values(['model','key','h'])
g['d'] = g.groupby(['model','key']).dfair.diff().abs()
print('step probe: max 10-min step of the response (log10), median over keys / max:',
      g.groupby('model').apply(lambda x: (round(x.groupby('key').d.max().median(),4), round(x.d.max(),4))).to_dict())
for kind, sc, lab in [('sale', 1, 'ONE 2x SALE (+0.3 log10)'), ('quotes', 1, 'CHEAP SHOP: 5 new asks at -0.2')]:
    g = R[R.probe == kind]
    pk = g.groupby(['model','key']).dfair.apply(lambda x: x.abs().max()).groupby('model')
    at6 = g[(g.h - 6).abs() < 1e-3].groupby('model').dfair.median()
    at1 = g[(g.h - 1).abs() < 1e-3].groupby('model').dfair.median()
    sg = g.groupby(['model','key']).apply(lambda x: (x.dsig.abs()/x.sig0).max()).groupby('model').median()
    print(f'\n{lab}: |dfair| peak median / max, dfair at +1h and +6h (median), peak |dsigma|/sigma (median)')
    print(pd.DataFrame({'peak_med': pk.median(), 'peak_max': pk.max(), 'at1h': at1, 'at6h': at6, 'dsig_rel': sg}).loc[order].round(4).to_string())
g = R[R.probe=='step']; sg = g.groupby(['model','key']).apply(lambda x: (x.dsig/x.sig0).max()).groupby('model').median()
print('\nstep: peak relative sigma increase (median over keys):', sg.round(3).to_dict())
