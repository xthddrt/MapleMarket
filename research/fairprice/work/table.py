import sys, pandas as pd, numpy as np
sys.path.insert(0, 'harness')
import evaluate as E
O = 'harness/outputs'
names = ['B0_owner_mean_std','B1_median20','B2_spec_blend','robust_ewma_v2_flow','kalman_smooth_q0.1_qb_kseg','hier2_smoothest','cq_v4_outcomes_book_mix','KS_v2','fair_v2',
         'v2abl_G0_hierlike','v2abl_C1_core','v2abl_noguard','v2abl_nosmoother','v2abl_lamfixed','v2abl_bookscan','v2abl_nostatevar','v2abl_noquotes','v2abl_nopool']
short = dict(zip(names, ['B0','B1','B2','EWMA','KAL','HIER','CQ4','KS2','fair_v2','G0 hierlike','C1 core','-guard','-smoother','lam fixed','book scan','-statevar','-quotes','-pool']))
M = [('sales','all','medAE_pct'),('sales','seen','medAE_pct'),('sales','sofs','medAE_pct'),('sales','all','meanAE'),('sales','all','bias_mean'),
     ('sales','all','cov1'),('sales','all','cov2'),('sales','all','IS80'),('sales','all','pit_maxdev'),('sales','all','med_sigma'),
     ('smooth_fair','all','step_p95'),('smooth_fair','all','step_p99'),('smooth_fair','all','tv12_med'),('smooth_fair','all','jumps12_mean'),('smooth_fair','all','keys_with_jump_pct'),('smooth_fair','all','max_step'),
     ('smooth_sigma','all','jumps12_mean'),('smooth_sigma','all','max_step'),
     ('tracking','Cash/NX block0 (h 0-3)','mean_err'),('tracking','Cash/NX block1 (h 3-6)','mean_err'),('tracking','Cash/NX block2 (h 6-9)','mean_err'),('tracking','Cash/NX block3 (h 9-12)','mean_err'),
     ('causality','audit','n_fail'),('meta','all','predict_seconds')]
rows = {}
S = {}
for n in names:
    R = pd.read_csv(f'{O}/{n}/summary.csv')
    idx = {(a,b,c): v for a,b,c,v in R.itertuples(index=False)}
    rows[short[n]] = {(f'{a}.{c} [{b}]' if b!='all' else f'{a}.{c}').replace('smooth_',''): idx.get((a,b,c)) for a,b,c in M}
    S[n] = pd.read_pickle(f'{O}/{n}/sale_errors.pkl')
    S[n] = S[n][~S[n].missing]
T = pd.DataFrame(rows)
for ref in ['B2_spec_blend', 'hier2_smoothest']:
    for n in names:
        if n == ref: continue
        b = E._bootstrap(S[n], S[ref])
        T.loc[f'vs {short[ref]} meanAE diff [CI]', short[n]] = f"{b['mean_diff']:+.4f} [{b['ci_lo']:+.4f},{b['ci_hi']:+.4f}]"
# IS80 paired vs B2
for n in names:
    a, b = S[n], S['B2_spec_blend']
    m = a[['sale_id','key','is80']].merge(b[['sale_id','is80']], on='sale_id', suffixes=('','_b'))
    m['d'] = m.is80 - m.is80_b
    per = m.groupby('key').agg(sd=('d','sum'), n=('d','size'))
    rng = np.random.default_rng(0); w = rng.multinomial(len(per), np.full(len(per), 1/len(per)), size=2000)
    st = (w @ per.sd.values)/(w @ per.n.values)
    T.loc['vs B2 IS80 diff [CI]', short[n]] = f"{m.d.mean():+.4f} [{np.quantile(st,.025):+.4f},{np.quantile(st,.975):+.4f}]"
T.to_csv('work/final_table.csv')
pd.set_option('display.width', 400); pd.set_option('display.max_columns', 30)
def f(v):
    try: v=float(v)
    except: return str(v)
    if not np.isfinite(v): return '-'
    a=abs(v); return f'{v:.1f}' if a>=10 else f'{v:.3f}' if a>=0.01 or a==0 else f'{v:.4f}'
print(T.map(f).to_string())
