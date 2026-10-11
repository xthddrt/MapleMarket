import pandas as pd, numpy as np
names=['B0_owner_mean_std','B1_median20','B2_spec_blend','robust_ewma_v2_flow','kalman_smooth_q0.1_qb_kseg','hier2_smoothest','cq_v4_outcomes_book_mix','KS_v2']
short=['B0','B1','B2','EWMA2','KAL','HIER','CQ4','KS2']
rows={}
for n,s in zip(names,short):
    E=pd.read_pickle(f'harness/outputs/judge_{n}/sale_errors.pkl'); E=E[~E.missing.astype(bool)].copy(); E["seen"]=E.seen.astype(bool)
    r={}
    for seg,sub in [('NX',E[E.segment=='Cash/NX']),('oth',E[E.segment!='Cash/NX'])]:
        for kd,ss in [('seen',sub[sub.seen]),('sofs',sub[~sub.seen])]:
            for b in range(4):
                x=ss[ss.block==b].e; r[f'{seg}_{kd}_b{b}']=x.median()
    # per-item median abs error, heavy tail share
    r['share|e|>0.3']=(E.e.abs()>0.3).mean()*100
    r['cov_seen1']=(E[E.seen].z.abs()<1).mean()*100; r['cov_sofs1']=(E[~E.seen].z.abs()<1).mean()*100
    rows[s]=r
D=pd.DataFrame(rows); pd.set_option('display.width',300); print(D.round(3).to_string())
E=pd.read_pickle('harness/outputs/judge_KS_v2/sale_errors.pkl'); E['seen']=E.seen.astype(bool)
print(pd.crosstab(E.segment=='Cash/NX',[E.block,E.seen]))
