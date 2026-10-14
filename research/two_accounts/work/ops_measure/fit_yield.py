import pandas as pd, numpy as np, sys
from scipy.optimize import minimize
D=sys.argv[1]
d=pd.read_pickle(f'{D}/deals_mapped.pkl'); cr=pd.read_pickle(f'{D}/crawls.pkl')
cr=cr.sort_values('a'); cr['prev_complete']=cr.groupby('key').finished_all.shift(1)
ok=cr[(cr.a>='2026-10-11T06:00Z')&(cr.prev_complete==1)&(cr.finished_all==1)&cr.gap_h.notna()].copy()
ok=ok[ok.gap_h<=9]
res={}
def fit(mask,label):
    cnt=ok.id.map(d[mask].groupby('crawl_id').size()).fillna(0).values
    g=ok.gap_h.values
    def nll(p):
        A,lam=np.exp(p); mu=A*(1-np.exp(-lam*g))+1e-12
        return -(cnt*np.log(mu)-mu).sum()
    r=minimize(nll,[np.log(0.3),np.log(0.7)],method='Nelder-Mead')
    A,lam=np.exp(r.x)
    # bootstrap over visits
    rng=np.random.default_rng(0); bs=[]
    for _ in range(200):
        ix=rng.integers(0,len(g),len(g)); gg=g[ix]; cc=cnt[ix]
        def nll2(p):
            A_,l_=np.exp(p); mu=A_*(1-np.exp(-l_*gg))+1e-12; return -(cc*np.log(mu)-mu).sum()
        rr=minimize(nll2,r.x,method='Nelder-Mead'); bs.append(np.exp(rr.x))
    bs=np.array(bs)
    lo,hi=np.quantile(bs,[0.05,0.95],axis=0)
    rate_room=A*lam   # new deals per room per hour
    print(f'{label}: n_visits {len(g)}, deals {cnt.sum():.0f}; plateau A={A:.3f}/visit [{lo[0]:.3f},{hi[0]:.3f}], lambda={lam:.2f}/h [{lo[1]:.2f},{hi[1]:.2f}] (half-life {np.log(2)/lam:.2f} h); market-wide new deals {198*rate_room:.1f}/h [{198*np.quantile(bs[:,0]*bs[:,1],0.05):.1f},{198*np.quantile(bs[:,0]*bs[:,1],0.95):.1f}]')
    res[label]=(A,lam,bs)
    return A,lam
fit(d.elig,'eligible (all <=0.80 fair, buy list, 10+ sales)')
fit(d.elig&(d.grp=='stat scroll'),'eligible scrolls')
fit(d.elig&(d.grp=='NX'),'eligible NX')
fit(d.q500,'qualifying rule M=500k')
fit(d.q1000,'qualifying rule M=1M')
fit(d.q1000&(d.grp=='stat scroll'),'qualifying M=1M scrolls')
# capture per scraper-hour for N scrapers each doing R rooms/h
R=50.0
for label in ['qualifying rule M=500k','qualifying rule M=1M','eligible (all <=0.80 fair, buy list, 10+ sales)']:
    A,lam,bs=res[label]
    print(label)
    for N in (1,2,3):
        T=198/(N*R)
        per_visit=A*(1-np.exp(-lam*T)); tot=N*R*per_visit; market=198*A*lam
        print(f'   {N} scrapers ({R:.0f} rooms/h each): revisit {T:.2f} h, deals per visit {per_visit:.3f}, total {tot:.2f}/h, per scraper {tot/N:.2f}/h, share of market {tot/market:.0%}')
# mean cost per qualifying deal
for col,cc in (('q500','cost500'),('q1000','cost1000')):
    x=d[d[col]&(d.ts>='2026-10-11T06:00Z')]
    print(col,'mean cost per deal %.0f, median %.0f; scrolls %.0f, NX %.0f; n=%d' % (x[cc].mean(), x[cc].median(), x[x.grp=='stat scroll'][cc].mean(), x[x.grp=='NX'][cc].mean(), len(x)))
