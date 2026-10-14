# Refined: best simple (MU, k) per M and setup, robust over speed regimes (honest capital accounting from s8b)
import importlib.util, sys
spec=importlib.util.spec_from_file_location('rb', '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s8b_robust.py')
src=open('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s8b_robust.py').read().split('L=3\n')[0]
exec(src)
MUs=[300,400,500,600,700,800,900,1000,1200,1500]; ks=[0,0.05,0.1,0.125,0.15,0.175,0.2,0.25,0.3,0.4]
out=[]
for L in [3,6]:
  for M in [5e5,1e6,2e6]:
    for fac,setup in [(1.0,'2 accounts'),(1+0.9*0.89,'2 accounts + scraper')]:
        tab={}
        for sp in ['tue','feed_pooled','wkend']:
            for MU in MUs:
                for k in ks:
                    tab[(sp,MU,k)]=fit_profit(rule_acc(MU,k,SPEEDS[sp],L),M,fac,SPEEDS[sp],L)[0]
        bests={sp:max(v for (s_,a,b),v in tab.items() if s_==sp) for sp in ['tue','feed_pooled','wkend']}
        sc={(MU,k):min(tab[(sp,MU,k)]/bests[sp] for sp in bests) for MU in MUs for k in ks}
        (MU,k),w=max(sc.items(),key=lambda z:z[1])
        tue_best=max(((a,b) for (s_,a,b) in tab if s_=='tue'), key=lambda z: tab[('tue',)+z])
        out.append(dict(L=L,M=M,setup=setup,MU=MU,k=k,worst_share=round(w,3),tue_opt=tue_best,
                        profit_tue=round(tab[('tue',MU,k)]),profit_pooled=round(tab[('feed_pooled',MU,k)]),profit_wkend=round(tab[('wkend',MU,k)]),
                        best_tue=round(bests['tue']),best_wkend=round(bests['wkend'])))
        print(out[-1], flush=True)
pd.DataFrame(out).to_csv('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s9_grid.csv',index=False)
