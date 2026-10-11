import sys, time
import numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/fairprice'); sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/fairprice/harness')
MOD = sys.argv[1] if len(sys.argv) > 1 else 'fair_v2'
FM = __import__(MOD).FairModel
from data import load_events, T_CUTOFF, T_END, T_START, ONE_SECOND
ev=load_events()
t0=time.time(); m=FM().fit(ev.truncate(T_CUTOFF),T_CUTOFF).prepare(ev); print('fit+prepare %.1fs'%(time.time()-t0))
grid=np.arange(ev.sales.t_known.min(), T_END, 10/1440)
t0=time.time(); rows=[]
for k in ev.all_keys():
    f,s=m.predict(k,grid)
    n=ev.n_known_sales(k,grid)
    rows.append(pd.DataFrame({'key':k,'t':grid,'f':f,'s':s,'n':n}))
P=pd.concat(rows); dt=time.time()-t0
print('predict all %d keys x %d grid times = %d queries in %.1fs (%.3f ms/query)'%(ev.keys.shape[0],len(grid),len(P),dt,1000*dt/len(P)))
ok=P[np.isfinite(P.f)]
print('sigma over all finite (key,t): min %.4f p0.1 %.4f p1 %.4f med %.4f p99 %.4f p99.9 %.4f max %.4f'%tuple([ok.s.min()]+list(ok.s.quantile([.001,.01,.5,.99,.999]))+[ok.s.max()]))
print('non-finite sigma among finite fair:', int((~np.isfinite(ok.s)).sum()), ' fair range', ok.f.min(), ok.f.max())
print(ok.loc[ok.s.idxmax(),['key','t','f','s','n']].to_dict(), ok.loc[ok.s.idxmin(),['key','t','f','s','n']].to_dict())
# coverage at test end by segment / bucket / known sales
E=P[P.t==grid[grid<T_END][-1]].merge(ev.keys,on='key')
E['nb']=pd.cut(E.n,[-1,0,4,9,1e9],labels=['0','1-4','5-9','10+'])
print(E.groupby(['segment','nb'],observed=True).agg(keys=('f','size'),priced=('f',lambda x: np.isfinite(x).mean().round(3)),med_sigma=('s','median')).to_string())
eq=E[E.bucket.isin(['-','0','+'])]
print('equip buckets:', eq.groupby('bucket').agg(keys=('f','size'),priced=('f',lambda x: np.isfinite(x).mean().round(3))).to_string())
# thin-key test sales (not scored by the harness)
S=ev.sales[(ev.sales.t_known>=T_START)]
out=[]
for k,g in S.groupby('key'):
    t=g.t_known.values-ONE_SECOND; f,s=m.predict(k,t); n=ev.n_known_sales(k,t)
    out.append(pd.DataFrame({'key':k,'lp':g.lp.values,'f':f,'s':s,'n':n}))
T=pd.concat(out); T['e']=T.lp-T.f; T['z']=T.e/T.s
T['nb']=pd.cut(T.n,[-1,0,4,9,1e9],labels=['0','1-4','5-9','10+'])
from scipy.stats import norm
z80=norm.ppf(.9)
T['is80']=2*z80*T.s+10*np.maximum(np.abs(T.e)-z80*T.s,0)
print(T.groupby('nb',observed=True).apply(lambda d: pd.Series({'sales':len(d),'priced':np.isfinite(d.f).mean(),'medAE_pct':100*(10**d.e.abs().median()-1),'cov1':100*(d.z.abs()<=1).mean(),'cov2':100*(d.z.abs()<=2).mean(),'IS80':d.is80.mean()})).round(3).to_string())
