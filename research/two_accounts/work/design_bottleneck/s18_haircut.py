import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
from s15_lp_bd import *
import s15_lp_bd as S15
m0=m.copy()
# realized-minus-expected margin per mesos paid (12 h, market rise removed), traded set, by kind and band (s4)
def hc(kind,r):
    if kind: return np.select([r<=0.6,r<=0.7],[0.10,0.06],0.09)
    return np.select([r<=0.6,r<=0.7],[0.045,0.04],0.055)
HC=np.where(isnx,hc(True,x.r.values),hc(False,x.r.values))
def rule(MU,k,sp,L=3):
    A=np.where(isnx, MU*(sp['hNX']+L/2), MU*sp['h1']); return m0>=k*p+A
MUs=[400,500,600,700,800]; ks=[0.1,0.15,0.2,0.25,0.3,0.35,0.4]
for M in [1e6]:
  for extra in [0,1]:
    tab={}; best={}
    for world in ['expected','deflated']:
        S15.m[:]=m0-(HC*p if world=='deflated' else 0)
        for spn in ['tue','feed_pooled','wkend']:
            sp=SPEEDS[spn]
            for a in MUs:
                for b in ks: tab[(world,spn,a,b)]=evaluate(rule(a,b,sp),M,extra,sp,3)[0]
            best[(world,spn)]=max(v for (w,s_,a,b),v in tab.items() if (w,s_)==(world,spn))
    S15.m[:]=m0
    sc={(a,b):{wk:round(tab[wk+(a,b)]/best[wk],3) for wk in best} for a in MUs for b in ks}
    ranked=sorted(sc.items(),key=lambda z:-min(z[1].values()))
    print('extra',extra)
    for (a,b),d in ranked[:8]: print(a,b,'worst',min(d.values()),d)
    pd.to_pickle((tab,best),B+f'/s18_{extra}.pkl')
