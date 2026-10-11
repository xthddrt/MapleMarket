import sys, pandas as pd, numpy as np
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
import evaluate as E
O = '/Users/sallyliu/MapleMarket/research/fairprice/harness/outputs'
names = sys.argv[1:]
M = [('sales','all','medAE_pct'),('sales','seen','medAE_pct'),('sales','sofs','medAE_pct'),('sales','all','meanAE'),('sales','all','bias_mean'),
     ('sales','all','cov1'),('sales','all','cov2'),('sales','all','IS80'),('sales','all','pit_maxdev'),('sales','all','med_sigma'),
     ('sales','Etc','medAE_pct'),('sales','Use','medAE_pct'),('sales','Cash/NX','medAE_pct'),('sales','Equip','medAE_pct'),('sales','Cash/NX','meanAE'),
     ('smooth_fair','all','step_p95'),('smooth_fair','all','step_p99'),('smooth_fair','all','tv12_med'),('smooth_fair','all','jumps12_mean'),('smooth_fair','all','keys_with_jump_pct'),('smooth_fair','all','max_step'),
     ('smooth_sigma','all','jumps12_mean'),('smooth_sigma','all','max_step'),
     ('tracking','Cash/NX block0 (h 0-3)','mean_err'),('tracking','Cash/NX block1 (h 3-6)','mean_err'),('tracking','Cash/NX block2 (h 6-9)','mean_err'),('tracking','Cash/NX block3 (h 9-12)','mean_err'),
     ('event','sale_only','dfair_mean'),('event','quote_add_only','dfair_mean'),('event','quote_remove_only','dfair_mean'),
     ('causality','audit','n_fail'),('meta','all','predict_seconds')]
rows = {}; S = {}
for n in names:
    R = pd.read_csv(f'{O}/{n}/summary.csv')
    idx = {(a,b,c): v for a,b,c,v in R.itertuples(index=False)}
    rows[n] = {f'{a}.{c} [{b}]': idx.get((a,b,c)) for a,b,c in M}
    S[n] = pd.read_pickle(f'{O}/{n}/sale_errors.pkl'); S[n] = S[n][~S[n].missing]
T = pd.DataFrame(rows)
for ref in ['B2_spec_blend', 'hier2_smoothest', names[0]]:
    Sr = pd.read_pickle(f'{O}/{ref}/sale_errors.pkl'); Sr = Sr[~Sr.missing]
    for n in names:
        if n == ref: continue
        b = E._bootstrap(S[n], Sr)
        T.loc[f'vs {ref} meanAE [CI]', n] = f"{b['mean_diff']:+.4f} [{b['ci_lo']:+.4f},{b['ci_hi']:+.4f}]"
        m = S[n][['sale_id','key','is80']].merge(Sr[['sale_id','is80']], on='sale_id', suffixes=('','_b'))
        m = m.rename(columns={'is80':'e'}).assign(e=lambda d: d.e)  # reuse bootstrap on IS80 as "|e|"
        a = m[['sale_id','key','e']]; bb = m[['sale_id','is80_b']].rename(columns={'is80_b':'e'})
        r = E._bootstrap(a, bb)
        T.loc[f'vs {ref} IS80 [CI]', n] = f"{r['mean_diff']:+.4f} [{r['ci_lo']:+.4f},{r['ci_hi']:+.4f}]"
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 40)
print(T.to_string())
