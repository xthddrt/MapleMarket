import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
from s15_lp_bd import *
import s15_lp_bd as S15
def params(M,extra):
    return 600*min(1.0,M/1e6), max(0.0,(0.25 if extra else 0.15)-0.15*np.log2(M/1e6))
def new_acc(M,extra,sp,L=3):
    MU,k=params(M,extra); A=np.where(isnx, MU*(sp['hNX']+L/2), MU*sp['h1']); return m>=k*p+A
mf=feed_params()
cur={Mr:np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)]) for Mr in [5e5,1e6]}
rows=[]
for extra in [0,1]:
  for spn in ['tue','feed_pooled','wkend']:
    sp=SPEEDS[spn]; r=fac_of(extra)*UPTIME/H_SCR
    for name,acc in [('new',new_acc(1e6,extra,sp)),('current M=500k (live)',cur[5e5]),('current M=1M',cur[1e6]),('buy all <=0.75',np.ones(len(x),bool))]:
        f,cu,su,sig,dh,sh=evaluate(acc,1e6,extra,sp,3)
        rows.append(dict(extra=extra,speed=spn,rule=name,profit_day=round(24*f),deals_found_day=round(24*dh,1),NX_day=round(24*r*(acc&isnx).sum(),1),
             scroll_units_day=round(24*r*(u*acc*~isnx).sum(),1),spend_day=round(24*sh),capital_need=round(cu,2),slot_need=round(su,2)))
R=pd.DataFrame(rows); pd.set_option('display.width',250); print(R.to_string()); R.to_csv(B+'/s17_summary.csv',index=False)
# haircut: margins 5% of price lower (deflated realized), same rule
m0=m.copy()
for extra in [0,1]:
    S15.m[:]=m0-0.05*p
    sp=SPEEDS['tue']; f,*_=evaluate(new_acc(1e6,extra,sp),1e6,extra,sp,3); fc,*_=evaluate(cur[1e6],1e6,extra,sp,3); fl,*_=evaluate(cur[5e5],1e6,extra,sp,3)
    print('haircut 5% of price, extra',extra,'new',round(24*f),'cur1M',round(24*fc),'cur500k',round(24*fl))
S15.m[:]=m0
