# Final rule check: MU=700 fixed, k = max(0, k1 - 0.15 log2(M/1M)), k1 0.10 / 0.20; fixed vs adaptive sale hours; L=3 vs 6;
# against the best simple pair and the current rule. Then the 36-slot variants.
import sys
src=open('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s8b_robust.py').read().split('L=3\n')[0]; exec(src)
import buy_rule; mf=feed_params()
def kM(M,extra): return max(0.0,(0.20 if extra else 0.10)-0.15*np.log2(M/1e6))
MUs=[300,400,500,600,700,800,900,1000,1200,1500]; ks=[0,0.05,0.1,0.15,0.2,0.25,0.3,0.4,0.5]
FIX=SPEEDS['tue']
rows=[]
for Lw in [3,6]:
  for M in [5e5,7.5e5,1e6,1.5e6,2e6]:
    for extra in [0,1]:
      fac=1+0.9*0.89 if extra else 1.0
      for sp in ['tue','feed_pooled','wkend']:
        W=SPEEDS[sp]
        best=max(fit_profit(rule_acc(a,b,W,Lw),M,fac,W,Lw)[0] for a in MUs for b in ks)
        new_ad=fit_profit(rule_acc(700,kM(M,extra),W,3),M,fac,W,Lw)[0]
        new_fx=fit_profit(rule_acc(700,kM(M,extra),FIX,3),M,fac,W,Lw)[0]
        cur={}
        for Mr in [5e5,M]:
            acc=np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)])
            cur[Mr]=fit_profit(acc,M,fac,W,Lw)[0]
        rows.append(dict(L_world=Lw,M=M,extra=extra,speed=sp,best=round(best),new_adaptive=round(new_ad/best,3),new_fixed_h=round(new_fx/best,3),
                         current_M500k=round(cur[5e5]/best,3),current_Mtrue=round(cur[M]/best,3)))
R=pd.DataFrame(rows); pd.set_option('display.width',250)
print(R.to_string()); R.to_csv('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s10_final.csv',index=False)
print(R.groupby(['L_world','extra'])[['new_adaptive','new_fixed_h','current_M500k','current_Mtrue']].agg(['min','mean']).round(3))
