import sys
src=open('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s8b_robust.py').read().split('L=3\n')[0]; exec(src)
ks=[0,0.05,0.1,0.15,0.2,0.25,0.3,0.35,0.4,0.5,0.6]; MUs=[300,400,500,600,700,800,900,1000,1200]
res=[]
for L in [3,6]:
  for M in [5e5,7.5e5,1e6,1.5e6,2e6]:
    for extra in [0,1]:
      fac=1+0.9*0.89 if extra else 1.0
      tab={(sp,a,b):fit_profit(rule_acc(a,b,SPEEDS[sp],L),M,fac,SPEEDS[sp],L)[0] for sp in ['tue','feed_pooled','wkend'] for a in MUs for b in ks}
      best={sp:max(v for (s_,a,b),v in tab.items() if s_==sp) for sp in ['tue','feed_pooled','wkend']}
      for MU in [500,600,700]:
        sc={b:min(tab[(sp,MU,b)]/best[sp] for sp in best) for b in ks}
        b,w=max(sc.items(),key=lambda z:z[1])
        res.append(dict(L=L,M=M,extra=extra,MU=MU,k=b,worst=round(w,3)))
      print(res[-3:],flush=True)
R=pd.DataFrame(res); R.to_csv('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck/s11_k.csv',index=False)
print(R.pivot_table(index=['L','extra','M'],columns='MU',values=['k','worst']).to_string())
