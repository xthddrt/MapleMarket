# Scenarios at M=1M: 36 slots, time-shared stores, haircut; and the CURRENT rule's use of the same capacities
import s6_lp as S
from s6_lp import *
import buy_rule
def run(M,sc_factor,sp,L,slots,haircut=0.0):
    # sc_factor: scraper-hours per clock-hour relative to one full-time scraper (already includes availability)
    global rate_per_deal
    S.rate_per_deal=sc_factor*UPTIME/H_SCR
    m=(x.m_unit-haircut*x.price_each).values; u=x.units.values; p=x.price_each.values
    slot_cap=slots*L/(L+SWAP_DOWN); acc=np.ones(len(x),bool)
    for it in range(4):
        T,slot,s=resources(sp,L,pd.Series(acc,index=x.index))
        r=S.rate_per_deal
        cap_i=p*T*u*r; slot_i=slot*u*r; val_i=m*u*r
        NUg=np.r_[0,np.geomspace(1e-4,0.3,90)]; MUg=np.r_[0,np.geomspace(5,20000,90)]
        red=val_i[None,None,:]-NUg[:,None,None]*cap_i[None,None,:]-MUg[None,:,None]*slot_i[None,None,:]
        dual=NUg[:,None]*M+MUg[None,:]*slot_cap+np.clip(red,0,None).sum(2)
        i,j=np.unravel_index(np.argmin(dual),dual.shape); nu,mu=NUg[i],MUg[j]
        acc=(m-nu*p*T-mu*slot)>0
    return dict(NU=nu,MU=mu,profit_h=(val_i*acc).sum(),spend_h=(p*u*r*acc).sum(),deals_h=(r*acc).sum(),
                cap_used=(cap_i*acc).sum()/M,slot_used=(slot_i*acc).sum()/slot_cap)
sp=SPEEDS['tue']; rows=[]
for name,fac,slots in [('one store, 2 accounts only',1.0,18),('one store, + extra scraper',1+0.9*0.89,18),
                       ('36 slots AND a buyer scraping (only if the shop could also scrape: upper bound)',1.0,36),
                       ('36 slots AND buyer + extra scraper (upper bound)',1+0.9*0.89,36)]:
    r=run(1e6,fac,sp,3,slots); r['case']=name; rows.append(r)
for phi in [0.5,0.6,0.67,0.75]:
    for mac in [0,1]:
        fac=2*(1-phi)+mac*0.9*0.89*(1-phi)
        r=run(1e6,fac,sp,3,36*phi); r['case']=f'time-share: both stores open {phi:.0%} of hours, both buy the rest; extra scraper={mac}'; rows.append(r)
for hc in [0.05]:
    for fac in [1.0,1+0.9*0.89]:
        r=run(1e6,fac,sp,3,18,haircut=hc); r['case']=f'one store, haircut {hc} x price, scrapers factor {fac:.2f}'; rows.append(r)
R=pd.DataFrame(rows); pd.set_option('display.width',250); pd.set_option('display.max_colwidth',90)
print(R[['case','NU','MU','deals_h','spend_h','profit_h','cap_used','slot_used']].round(3).to_string())
# CURRENT rule (live feed params, M=500k and 1M), resources under the same accounting
mf=feed_params()
for Mrule in [5e5,1e6]:
    for fac in [1.0,1+0.9*0.89]:
        S.rate_per_deal=fac*UPTIME/H_SCR; r=S.rate_per_deal
        acc=np.array([buy_rule.units_trigger(mf, k=='scroll', int(q), float(f), float(pp), Mrule)>0 for k,q,f,pp in zip(x.kind,x.qty_items,x.fair,x.price_each)])
        T,slot,s=resources(sp,3,pd.Series(acc,index=x.index))
        u=x.units.values; p=x.price_each.values; m=x.m_unit.values
        cu=(p*T*u*r*acc).sum()/1e6; su=(slot*u*r*acc).sum()/(18*3/3.15); prof=(m*u*r*acc).sum()
        # if over capacity, the store lists the best by margin per slot-hour: keep the best until capacity
        order=np.argsort(-(m/slot)); keep=np.zeros(len(x),bool); cs=0; ss=0
        for i in order:
            if not acc[i]: continue
            dc=p[i]*T[i]*u[i]*r/1e6; ds=slot[i]*u[i]*r/(18*3/3.15)
            if cs+dc<=1 and ss+ds<=1: keep[i]=True; cs+=dc; ss+=ds
        print(f'current rule M_rule={Mrule:,.0f} scrapers={fac:.2f}: deals/h {(r*acc).sum():.2f} NX/h {(r*acc*(x.kind=="NX").values).sum():.2f} spend/h {(p*u*r*acc).sum():,.0f} expected margin/h {prof:,.0f}; capital use {cu:.2f}x, slot use {su:.2f}x of capacity; margin/h that fits capacity (best-first) {(m*u*r*keep).sum():,.0f}')
