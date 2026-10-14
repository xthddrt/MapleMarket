# LP and simple-rule search again with scroll stacks in steady state (carry-over merges units of the same scroll)
import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
from common import *
from bd import item_stats
import buy_rule
x=pd.read_pickle(B+'/flow_traded.pkl'); x=x[(x.r<=0.75)].copy()
x['kind']=np.where(x.grp=='NX','NX','scroll'); x['units']=np.where(x.kind=='NX',1,x.qty_items); x=x[x.m_unit>0].reset_index(drop=True)
SPEEDS={'tue':dict(hNX=8.14,h1=6.69,e=0.30),'mon':dict(hNX=5.45,h1=4.36,e=0.27),'wkend':dict(hNX=2.02,h1=3.60,e=0.25),
        'feed_pooled':dict(hNX=6.93,h1=5.72,e=0.24)}
H_SCR=94.9; UPTIME=22/24; SWAP_DOWN=0.15
isnx=(x.kind=='NX').values; u=x.units.values; p=x.price_each.values; m=x.m_unit.values; q=x.qty_items.values; keys=x.key.values
def res(sp,L,acc,r):
    T=np.full(len(x),sp['hNX']+1.5*L); slot=np.full(len(x),L/(1-np.exp(-L/sp['hNX'])))
    lam=pd.Series(u*acc*r*(~isnx)).groupby(keys).sum()
    sigma_w=[]
    for k_,l in lam.items():
        if l<=0: continue
        sl,ch,Es,pi0=item_stats(l,sp['h1'],sp['e'],L)
        idx=(keys==k_)&~isnx; slot[idx]=sl; T[idx]=ch; sigma_w.append((sl,l))
    # items not accepted: charge as a lone unit
    na=(~isnx)&~np.isin(keys,list(lam[lam>0].index))
    slot[na]=sp['h1']+L/2; T[na]=sp['h1']+1.5*L
    sig=np.average([a for a,_ in sigma_w],weights=[b for _,b in sigma_w]) if sigma_w else np.nan
    return T,slot,sig
def fac_of(extra): return 1+0.9*0.89 if extra else 1.0
def evaluate(acc,M,extra,sp,L,slots=18):
    """honest capacity-limited profit/h for a bought set acc (see s8b)"""
    r=fac_of(extra)*UPTIME/H_SCR
    T,slot,sig=res(sp,L,acc,r)
    dc=p*T*u*r/M; ds=slot*u*r/(slots*L/(L+SWAP_DOWN)); v=m*u*r
    beta=min(1.0,1.0/max((dc*acc).sum(),1e-12))
    order=np.argsort(-(v/(ds+1e-12))); ss=0; tot=0
    for i in order:
        if acc[i] and ss+beta*ds[i]<=1: ss+=beta*ds[i]; tot+=beta*v[i]
    return tot,(dc*acc).sum(),(ds*acc).sum(),sig,r*acc.sum(),r*(p*u*acc).sum()
def lp(M,extra,sp,L,slots=18):
    r=fac_of(extra)*UPTIME/H_SCR; acc=np.ones(len(x),bool)
    for it in range(5):
        T,slot,sig=res(sp,L,acc,r)
        cap_i=p*T*u*r; slot_i=slot*u*r; val_i=m*u*r; Sc=slots*L/(L+SWAP_DOWN)
        NUg=np.r_[0,np.geomspace(1e-4,0.3,90)]; MUg=np.r_[0,np.geomspace(5,20000,90)]
        red=val_i[None,None,:]-NUg[:,None,None]*cap_i[None,None,:]-MUg[None,:,None]*slot_i[None,None,:]
        dual=NUg[:,None]*M+MUg[None,:]*Sc+np.clip(red,0,None).sum(2)
        i,j=np.unravel_index(np.argmin(dual),dual.shape); nu,mu=NUg[i],MUg[j]
        acc=(m-nu*p*T-mu*slot)>0
    return dict(NU=nu,MU=mu,sigma_scroll=sig,profit_h=(val_i*acc).sum(),deals_h=r*acc.sum(),spend_h=(p*u*r*acc).sum(),
                cap_used=(cap_i*acc).sum()/M,slot_used=(slot_i*acc).sum()/Sc,nx_h=r*(acc&isnx).sum())
if __name__=='__main__':
    rows=[]
    for sp in ['tue','feed_pooled','wkend']:
        for M in [5e5,1e6,2e6]:
            for extra in [0,1]:
                for L in [3,6]:
                    d=lp(M,extra,SPEEDS[sp],L); d.update(speed=sp,M=M,extra=extra,L=L); rows.append(d)
    R=pd.DataFrame(rows); pd.set_option('display.width',250)
    print(R[['speed','M','extra','L','NU','MU','sigma_scroll','deals_h','nx_h','spend_h','profit_h','cap_used','slot_used']].round(3).to_string())
    R.to_csv(B+'/s15_lp_bd.csv',index=False)
