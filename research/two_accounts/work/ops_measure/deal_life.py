import pandas as pd, numpy as np, sys
D=sys.argv[1]
rd=pd.read_pickle('/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_out/readings.pkl')
print(rd.outcome.value_counts())
rd=rd.sort_values(['lineage_id','t'])
first=rd.groupby('lineage_id').head(1)
dl=first[first.r<=0.80].copy()
dl['gap_h']=np.where(dl.outcome=='sold', dl.hours*2, dl.hours)
dl['gone']=dl.outcome.isin(['sold'])
dl['gb']=pd.cut(dl.gap_h,[0,0.25,0.5,1,2,3,4,6,12])
print('deal listings (first reading <=0.80 fair) with a same-session next look:', len(dl))
print(dl.groupby(['grp','gb'],observed=True).agg(n=('gone','size'),p_sold=('gone','mean'),p_any_units=('purchase','mean')).round(3))
# compare to near-fair listings
nf=first[(first.r>0.9)&(first.r<1.1)].copy(); nf['gap_h']=np.where(nf.outcome=='sold', nf.hours*2, nf.hours); nf['gone']=nf.outcome=='sold'
nf['gb']=pd.cut(nf.gap_h,[0,0.25,0.5,1,2,3,4,6,12])
print('near fair:'); print(nf.groupby(['grp','gb'],observed=True).agg(n=('gone','size'),p_sold=('gone','mean')).round(3))
# hazard estimate: exponential fit of P(sold by gap) for deals: p = 1-exp(-lam*gap)
for grp,g in dl.groupby('grp'):
    # MLE for lam with interval censoring: maximize sum log(1-exp(-lam*g)) for sold + (-lam*g) for not sold
    from scipy.optimize import minimize_scalar
    s=g.gone.values; gg=g.gap_h.values
    f=lambda lam: -(np.log(1-np.exp(-lam*gg[s])+1e-12).sum() - lam*gg[~s].sum())
    res=minimize_scalar(f,bounds=(1e-4,20),method='bounded')
    print(grp,'n',len(g),'exp hazard per h %.3f -> half-life %.2f h' % (res.x, np.log(2)/res.x))
