import pandas as pd, numpy as np, os, sys
O='/Users/sallyliu/MapleMarket/research/fairprice/harness/outputs'
names=['B0_owner_mean_std','B1_median20','B2_spec_blend','robust_ewma_v2_flow','robust_ewma_v4_stable','kalman_smooth_q0.1_qb_kseg','hier2_smoothest','cq_v4_outcomes_book_mix','KS_v2','KS_v3_smoothest']
rows=[('sales','all','medAE_pct'),('sales','seen','medAE_pct'),('sales','sofs','medAE_pct'),('sales','all','meanAE'),('sales','all','bias_mean'),('sales','all','cov1'),('sales','all','cov2'),('sales','all','IS80'),('sales','all','pit_maxdev'),('sales','all','med_sigma'),
('smooth_fair','all','step_p95'),('smooth_fair','all','step_p99'),('smooth_fair','all','tv12_med'),('smooth_fair','all','jumps12_mean'),('smooth_fair','all','keys_with_jump_pct'),('smooth_fair','all','max_step'),
('smooth_sigma','all','step_p99'),('smooth_sigma','all','jumps12_mean'),('smooth_sigma','all','max_step'),
('event','sale_only','dfair_p90'),('event','sale_only','dfair_gt_5pct'),('event','quote_add_only','dfair_p90'),
('tracking','Cash/NX block0 (h 0-3)','mean_err'),('tracking','Cash/NX block1 (h 3-6)','mean_err'),('tracking','Cash/NX block2 (h 6-9)','mean_err'),('tracking','Cash/NX block3 (h 9-12)','mean_err'),
('vs_baseline','B2_spec_blend','mean_diff'),('vs_baseline','B2_spec_blend','ci_lo'),('vs_baseline','B2_spec_blend','ci_hi')]
pre=sys.argv[1] if len(sys.argv)>1 else 'judge_'
T={}
for n in names:
    R=pd.read_csv(os.path.join(O,pre+n,'summary.csv'))
    idx={(a,b,c):v for a,b,c,v in R.itertuples(index=False)}
    T[n]=[idx.get(r,np.nan) for r in rows]
D=pd.DataFrame(T,index=['.'.join(r) for r in rows])
def f(v):
    try: v=float(v)
    except: return str(v)
    return f'{v:.4g}'
D=D.map(f)
pd.set_option('display.width',400); pd.set_option('display.max_columns',30)
D.columns=['B0','B1','B2','EWMA2','EWMA4','KAL','HIER','CQ4','KS2','KS3']
print(D.to_string())
print(D.to_markdown() if hasattr(D,'to_markdown') else '')
