# Bottleneck LP: which resource binds at M, scrapers, speeds, cycle L; shadow prices NU (per mesos-hour), MU (per slot-hour)
from common import *
import buy_rule
x=pd.read_pickle(f'{HERE}/flow_traded.pkl')
x=x[x.r<=0.75].copy()                       # the owner's 25%-below-fair minimum stays
H_SCR=94.9                                  # scraper-hours behind the flow (s2)
x['kind']=np.where(x.grp=='NX','NX','scroll')
x['units']=np.where(x.kind=='NX',1,x.qty_items)
x=x[x.m_unit>0].copy()
SPEEDS={  # hours to sell one unit at our price, spots like ours, TRADED set (s3); stack exponent from s1
 'tue':dict(hNX=8.14,h1=6.69,e=0.30),'mon':dict(hNX=5.45,h1=4.36,e=0.27),'wkend':dict(hNX=2.02,h1=3.60,e=0.25),
 'feed_pooled':dict(hNX=6.93,h1=5.72,e=0.24)}
SWAP_DOWN=0.15     # h per swap with the store closed (swap 3.2 min + listing 2.5 min + spot ~3 min)
UPTIME=22/24       # share of hours a buyer scrapes (swaps, trips, store opening)

def resources(sp,L,acc):
    """per-unit capital-hours factor T (x price) and slot-hours, given the accepted set acc (for scroll stacking)"""
    hNX,h1,e=sp['hNX'],sp['h1'],sp['e']
    T=np.where(x.kind=='NX',hNX,h1)+1.5*L
    slotNX=L/(1-np.exp(-L/hNX))
    # scroll: units of each item accepted per cycle -> expected stack size given >= 1
    lam=(x[acc&(x.kind=='scroll')].groupby('key').units.sum()*rate_per_deal*L)
    lam=x.key.map(lam).fillna(0).values
    s=np.where(lam>1e-9, lam/(1-np.exp(-np.maximum(lam,1e-9))), 1.0); s=np.maximum(s,1.0)
    slot_sc=(h1*s**e + L/2)/s
    slot=np.where(x.kind=='NX',slotNX,slot_sc)
    return T,slot,s

def solve(M,scrapers,sp,L,slots=18,haircut=0.0):
    global rate_per_deal
    f2=1.0 if scrapers==1 else 1.0+0.9*0.89          # 2nd scraper adds ~90% (s5/phase1), its orders 89% still there
    rate_per_deal=f2*UPTIME/H_SCR                     # deals per hour per observed deal
    m=(x.m_unit-haircut*x.price_each).values; u=x.units.values; p=x.price_each.values
    slot_cap=slots*L/(L+SWAP_DOWN)
    acc=np.ones(len(x),bool)
    best=None
    for it in range(4):
        T,slot,s=resources(sp,L,pd.Series(acc,index=x.index))
        cap_i=p*T*u*rate_per_deal; slot_i=slot*u*rate_per_deal; val_i=m*u*rate_per_deal
        NUg=np.r_[0,np.geomspace(1e-4,0.3,90)]; MUg=np.r_[0,np.geomspace(5,20000,90)]
        red=val_i[None,None,:]-NUg[:,None,None]*cap_i[None,None,:]-MUg[None,:,None]*slot_i[None,None,:]
        dual=NUg[:,None]*M+MUg[None,:]*slot_cap+np.clip(red,0,None).sum(2)
        i,j=np.unravel_index(np.argmin(dual),dual.shape)
        best=(dual[i,j],NUg[i],MUg[j])
        _,nu,mu=best
        acc=(m-nu*p*T-mu*slot)>0
    use_cap=(cap_i*acc).sum(); use_slot=(slot_i*acc).sum()
    return dict(M=M,scrapers=scrapers,L=L,slots=slots,NU=nu,MU=mu,profit_h=(val_i*acc).sum(),dual_h=best[0],
                spend_h=(p*u*rate_per_deal*acc).sum(),deals_h=(rate_per_deal*acc).sum(),
                cap_used=use_cap/M,slot_used=use_slot/slot_cap,
                avail_spend_h=(p*u*rate_per_deal).sum(),avail_profit_h=(val_i).sum(),
                kNX=nu*(sp['hNX']+1.5*L),kSC=nu*(sp['h1']+1.5*L),A_NX=mu*L/(1-np.exp(-L/sp['hNX'])),
                A_SC_new=mu*(sp['h1']+L/2), nNX=(rate_per_deal*acc*(x.kind=='NX').values).sum(),
                stack_mean=float(np.average(s[(x.kind=='scroll').values&acc],weights=u[(x.kind=='scroll').values&acc])) if ((x.kind=='scroll').values&acc).any() else np.nan)

if __name__=='__main__':
    rows=[]
    for spn in ['tue','feed_pooled','wkend']:
        for M in [5e5,1e6,2e6]:
            for sc in [1,2]:
                for L in [2,3,6]:
                    r=solve(M,sc,SPEEDS[spn],L); r['speed']=spn; rows.append(r)
    R=pd.DataFrame(rows)
    pd.set_option('display.width',250)
    print(R[['speed','M','scrapers','L','NU','MU','kNX','kSC','A_NX','A_SC_new','cap_used','slot_used','deals_h','nNX','spend_h','profit_h','avail_spend_h','avail_profit_h','stack_mean']].round(3).to_string())
    R.to_csv(f'{HERE}/s6_lp.csv',index=False)
