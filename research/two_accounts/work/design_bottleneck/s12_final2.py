import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
src=open(B+'/s8b_robust.py').read().split('L=3\n')[0]; exec(src)
import buy_rule; mf=feed_params()
def kM(M,extra,k1a=0.15,k1e=0.20): return max(0.0,(k1e if extra else k1a)-0.15*np.log2(M/1e6))
MUs=[200,300,400,500,600,700,800,900,1000,1200]; ks=[0,0.05,0.1,0.15,0.2,0.25,0.3,0.35,0.4,0.5]
rows=[]
for slots in [18,36]:
 for Lw in [3,6]:
  for M in ([5e5,1e6,2e6] if slots==18 else [1e6]):
    for extra in [0,1]:
      fac=1+0.9*0.89 if extra else 1.0
      for sp in ['tue','feed_pooled','wkend']:
        W=SPEEDS[sp]
        tab={(a,b):fit_profit(rule_acc(a,b,W,Lw),M,fac,W,Lw,slots)[0] for a in MUs for b in ks}
        (ba,bb),best=max(tab.items(),key=lambda z:z[1])
        new=fit_profit(rule_acc(600,kM(M,extra),W,3),M,fac,W,Lw,slots)[0]
        cur={}
        for Mr in [5e5,M]:
            acc=np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)])
            cur[Mr]=fit_profit(acc,M,fac,W,Lw,slots)[0]
        rows.append(dict(slots=slots,L_world=Lw,M=M,extra=extra,speed=sp,best=round(best),best_MU=ba,best_k=bb,
            new=round(new/best,3),cur_live500k=round(cur[5e5]/best,3),cur_trueM=round(cur[M]/best,3),
            new_profit_day=round(24*new)))
        print(rows[-1],flush=True)
R=pd.DataFrame(rows); R.to_csv(B+'/s12_final2.csv',index=False)
pd.set_option('display.width',250); print(R.to_string())
