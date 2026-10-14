import pandas as pd, numpy as np, sys
D=sys.argv[1]
d=pd.read_pickle(f'{D}/deals_mapped.pkl'); cr=pd.read_pickle(f'{D}/crawls.pkl')
cr=cr.sort_values('a'); cr['prev_complete']=cr.groupby('key').finished_all.shift(1)
cr['prev_logged']=cr.groupby('key').shops_logged.shift(1); cr['prev_found']=cr.groupby('key').shops_found.shift(1)
ok=cr[(cr.a>='2026-10-11T06:00Z')&(cr.prev_complete==1)&(cr.finished_all==1)&(cr.prev_logged>=cr.prev_found-1)].copy()
ok['gb']=pd.cut(ok.gap_h,[0,0.5,1,1.5,2,2.5,3,4,5,6,9])
dd=d.merge(ok[['id','gb']],left_on='crawl_id',right_on='id')
g=ok.groupby('gb',observed=True).size().rename('visits').to_frame()
for col in ['elig','q1000']:
    g[col]=dd.groupby('gb',observed=True)[col].sum()
g['all']=dd.groupby('gb',observed=True).size()
g['sc_elig']=dd[dd.grp=='stat scroll'].groupby('gb',observed=True).elig.sum()
g['nx_elig']=dd[dd.grp=='NX'].groupby('gb',observed=True).elig.sum()
for col in ['all','elig','q1000','sc_elig','nx_elig']: g[col+'/visit']=g[col]/g.visits
print(g.round(3).to_string())
# simple regression of elig per visit on gap
x=ok.gap_h.clip(upper=9).values
y=ok.id.map(dd.groupby('id').elig.sum()).fillna(0).values
A=np.vstack([np.ones_like(x),x]).T
coef,*_=np.linalg.lstsq(A,y,rcond=None); print('elig per visit = %.3f + %.3f * gap_h' % tuple(coef))
