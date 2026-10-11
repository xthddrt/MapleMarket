"""Judge: sigma reliability. Bin test sales by predicted sigma (quintiles per model) and by fair-vs-recent-sales
regime; report coverage +-1 sigma and the robust z scale (1.4826*MAD of z) per bin. Honest bands: cov1 ~ 68 in
every bin, z-scale ~ 1."""
import os, numpy as np, pandas as pd
OUT='/Users/sallyliu/MapleMarket/research/fairprice/harness/outputs'
N={'B2':'B2_spec_blend','EWMA':'robust_ewma_v2_flow','KAL':'kalman_smooth_q0.1_qb_kseg','HIER':'hier2_smoothest','CQ':'cq_v4_outcomes_book_mix','KS':'KS_v2'}
rows=[]
for s,n in N.items():
    d=pd.read_pickle(f'{OUT}/judge_{n}/sale_errors.pkl'); d=d[~d.missing]
    d['q']=pd.qcut(d.sigma_log10,5,labels=False)
    for q,g in d.groupby('q'):
        z=g.z; rows.append(dict(model=s,quint=q,sig=g.sigma_log10.median(),cov1=100*(z.abs()<=1).mean(),
             cov2=100*(z.abs()<=2).mean(),zscale=1.4826*np.median(np.abs(z-np.median(z))),zmed=np.median(z)))
    # Spearman between per-key sigma and per-key realized dispersion
    per=d.groupby('key').agg(s=('sigma_log10','median'),r=('e',lambda x:1.4826*np.median(np.abs(x-np.median(x)))),n=('e','size'))
    per=per[per.n>=20]
    rows.append(dict(model=s,quint='key_spearman',sig=per.s.corr(per.r,method='spearman'),cov1=np.nan,
                     cov2=np.nan,zscale=(per.r/per.s).median(),zmed=len(per)))
R=pd.DataFrame(rows); pd.set_option('display.width',200)
print(R.pivot(index='quint',columns='model',values='cov1').round(1).to_string())
print(R.pivot(index='quint',columns='model',values='cov2').round(1).to_string())
print(R.pivot(index='quint',columns='model',values='zscale').round(3).to_string())
print(R.pivot(index='quint',columns='model',values='sig').round(3).to_string())
R.to_csv('sigma_reliability.csv',index=False)
