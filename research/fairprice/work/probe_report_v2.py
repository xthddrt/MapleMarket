import pandas as pd, numpy as np, glob
R = pd.concat([pd.read_pickle(f) for f in glob.glob('judge/probe/*.pkl') + glob.glob('work/probe/*.pkl')])
R['h'] = R.h.round(3)
order = ['B0','B2','EWMA2','KAL','HIER','CQ4','KS2','V2_G0','V2_noguard','V2']
st = R[R.probe=='step'].groupby(['model','h']).dfair.median().unstack(0)[order] / 0.1
pts = [0.5, 1.0, 2.0, 4.0, 6.0, 10.0]
out = st.loc[[h for h in st.index if any(abs(h-p)<1e-3 for p in pts)]].T
out.columns = [f'step_{c:g}h' for c in out.columns]
def tc(col, lvl):
    s = st[col]; s = s[s.index > 0]; x = s[s >= lvl]; return x.index[0] if len(x) else np.nan
out['t50_h'] = [tc(c,.5) for c in order]; out['t90_h'] = [tc(c,.9) for c in order]
g = R[R.probe=='step'].sort_values(['model','key','h']); g['d'] = g.groupby(['model','key']).dfair.diff().abs()
out['step_resp_max10min_med'] = g.groupby('model').apply(lambda x: x.groupby('key').d.max().median())
for kind, lab in [('sale','sale2x'), ('quotes','cheapshop')]:
    x = R[R.probe==kind]
    out[f'{lab}_peak_med'] = x.groupby(['model','key']).dfair.apply(lambda v: v.abs().max()).groupby('model').median()
    out[f'{lab}_at6h'] = x[(x.h-6).abs()<1e-3].groupby('model').dfair.median()
print(out.round(4).to_string()); out.to_csv('work/probe_table.csv')
