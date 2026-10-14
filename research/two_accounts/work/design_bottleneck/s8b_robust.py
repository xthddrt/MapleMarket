# How flat is profit around the optimum? Fixed simple rule (MU, k) evaluated in each world (speeds x setups), capacity-limited
import s6_lp as S
from s6_lp import *
u=x.units.values; p=x.price_each.values; m=x.m_unit.values; isnx=(x.kind=='NX').values; q=x.qty_items.values
def rule_acc(MU,k,sp,L):
    sh=np.where(isnx, sp['hNX']+L/2, sp['h1']*q**sp['e']+L/2)      # slot-hours the offer's stack will hold its slot
    return q*m >= k*q*p + MU*sh
def fit_profit(acc,M,fac,sp,L,slots=18):
    S.rate_per_deal=fac*UPTIME/H_SCR; r=S.rate_per_deal
    T,slot,s=resources(sp,L,pd.Series(acc,index=x.index))
    capM=M; capS=slots*L/(L+SWAP_DOWN)
    dc=p*T*u*r/capM; ds=slot*u*r/capS; v=m*u*r
    # every bought unit ties capital; if the accepted deals need more than M, the buyer runs out and misses deals at
    # random (beta); the store lists the best per slot-hour of what was bought, the excess waits (no profit, capital tied)
    beta=min(1.0, 1.0/max((dc*acc).sum(),1e-12))
    order=np.argsort(-(v/(ds+1e-12))); ss=0; tot=0
    for i in order:
        if not acc[i]: continue
        if ss+beta*ds[i]<=1: ss+=beta*ds[i]; tot+=beta*v[i]
    return tot, (v*acc).sum(), (dc*acc).sum(), (ds*acc).sum()
L=3
worlds=[(sp,fac) for sp in ['tue','feed_pooled','wkend'] for fac in [1.0,1+0.9*0.89]]
best={}
for sp,fac in worlds:
    b=0
    for MU in [0,300,500,700,900,1100,1300,1600,2000]:
        for k in [0,0.05,0.1,0.15,0.2,0.3]:
            b=max(b,fit_profit(rule_acc(MU,k,SPEEDS[sp],L),1e6,fac,SPEEDS[sp],L)[0])
    best[(sp,fac)]=b
rows=[]
for MU in [500,700,900,1100,1300]:
    for k in [0,0.1,0.15,0.2,0.3]:
        row={'MU':MU,'k':k}
        for sp,fac in worlds:
            f,_,cu,su=fit_profit(rule_acc(MU,k,SPEEDS[sp],L),1e6,fac,SPEEDS[sp],L)
            row[f'{sp}|{fac:.2f}']=round(f/best[(sp,fac)],3)
        row['worst']=min(v for kk,v in row.items() if '|' in kk); rows.append(row)
R=pd.DataFrame(rows).sort_values('worst',ascending=False); pd.set_option('display.width',250)
print({k:round(v) for k,v in best.items()})
print(R.head(15).to_string())
# the current rule in the same terms
import buy_rule; mf=feed_params()
for Mr in [5e5,1e6]:
    acc=np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)])
    print('current rule M', Mr, {f'{sp}|{fac:.2f}': round(fit_profit(acc,1e6,fac,SPEEDS[sp],L)[0]/best[(sp,fac)],3) for sp,fac in worlds})
