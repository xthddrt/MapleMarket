import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
src=open(B+'/s8b_robust.py').read().split('L=3\n')[0]; exec(src)
import buy_rule; mf=feed_params()
def params(M,extra):
    MU=700*min(1.0,M/1e6); k=max(0.0,(0.20 if extra else 0.10)-0.15*np.log2(M/1e6)); return MU,k
R=pd.read_csv(B+'/s12_final2.csv')
out=[]
for r in R.itertuples():
    fac=1+0.9*0.89 if r.extra else 1.0; W=SPEEDS[r.speed]
    MU,k=params(r.M,r.extra)
    acc=rule_acc(MU,k,W,3)
    f,v,cu,su=fit_profit(acc,r.M,fac,W,r.L_world,r.slots)
    S.rate_per_deal=fac*UPTIME/H_SCR; rr=S.rate_per_deal
    out.append(dict(slots=r.slots,L=r.L_world,M=r.M,extra=r.extra,speed=r.speed,MU=MU,k=round(k,3),share_of_best=round(f/r.best,3),
       cur_live=r.cur_live500k,cur_trueM=r.cur_trueM,profit_day=round(24*f),deals_h=round(rr*acc.sum(),2),
       nx_h=round(rr*(acc&isnx).sum(),2),spend_h=round(rr*(p*u*acc).sum()),cap_need=round(cu,2),slot_need=round(su,2)))
O=pd.DataFrame(out); pd.set_option('display.width',250); print(O.to_string()); O.to_csv(B+'/s13_check.csv',index=False)
