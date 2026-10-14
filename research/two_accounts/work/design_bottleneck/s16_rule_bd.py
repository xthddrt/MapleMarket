import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
from s15_lp_bd import *
def rule_acc(MU,k,sp,L=3):
    A=np.where(isnx, MU*(sp['hNX']+L/2), MU*sp['h1'])
    return m >= k*p + A
mf=feed_params()
cur_acc={Mr:np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)]) for Mr in [5e5,1e6,2e6]}
MUs=[300,500,600,700,800,1000]; ks=[0,0.05,0.1,0.15,0.2,0.25,0.3,0.4]
rows=[]
for slots,L,M in [(18,3,1e6),(18,6,1e6),(18,3,5e5),(18,3,2e6),(36,3,1e6)]:
   for extra in [0,1]:
    tab={}; best={}
    for spn in ['tue','feed_pooled','wkend']:
        sp=SPEEDS[spn]
        for a in MUs:
            for b in ks: tab[(spn,a,b)]=evaluate(rule_acc(a,b,sp,L),M,extra,sp,L,slots)[0]
        best[spn]=max(v for (s_,a,b),v in tab.items() if s_==spn)
    sc={(a,b):min(tab[(s_,a,b)]/best[s_] for s_ in best) for a in MUs for b in ks}
    (a,b),w=max(sc.items(),key=lambda z:z[1])
    curs={s_:{Mr:round(evaluate(cur_acc[Mr],M,extra,SPEEDS[s_],L,slots)[0]/best[s_],3) for Mr in cur_acc} for s_ in best}
    rows.append(dict(slots=slots,L=L,M=M,extra=extra,MU=a,k=b,worst=round(w,3),
        profit_tue=round(tab[('tue',a,b)]),profit_pooled=round(tab[('feed_pooled',a,b)]),profit_wkend=round(tab[('wkend',a,b)]),
        cur500k=[curs[s_][5e5] for s_ in best], cur_at_M=[curs[s_].get(M,None) for s_ in best]))
    print(rows[-1],flush=True)
    # store the full table for k(M) shaping
    pd.to_pickle(sc,B+f'/s16_sc_{slots}_{L}_{int(M)}_{extra}.pkl')
pd.DataFrame(rows).to_csv(B+'/s16_rule_bd.csv',index=False)
