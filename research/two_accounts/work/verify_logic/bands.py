import sys; sys.dont_write_bytecode=True; sys.path.insert(0,'../evaluate')
import numpy as np, pandas as pd
from sim import prep, store_price
import rules as R
P=prep(); d=P['deals']
live=R.all_rules(P['phys']['pooled'])['CUR_live(M=500k)']
def p2k(k):
    return lambda kind,F,p,q: R._floor(kind,F,p,q,9000.0 if kind=='nx' else 2000.0,k)
d['band']=pd.cut(d.fair,[0,5e3,10e3,20e3,50e3,1e9],labels=['<5k','5-10k','10-20k','20-50k','>50k'])
rows=[]
for (kind,b),g in d.groupby(['kind','band'],observed=True):
    r=dict(kind=kind,band=b,deals=len(g))
    r['live']=sum(live(kind,F,p,q,{'M':1e6})>0 for F,p,q in zip(g.fair,g.price_each,g.qty_items))
    for k in (0.114,0.175,0.246):
        r[f'P2 k{k}']=sum(p2k(k)(kind,F,p,q)>0 for F,p,q in zip(g.fair,g.price_each,g.qty_items))
    rows.append(r)
print(pd.DataFrame(rows).to_string(index=False))
print('\nprice ceilings (fraction of fair) for P2+speed, M=1M, by measured NX hours h:')
for s,S in ((1,1.0),(2,1.72)):
    for h in (3.4,6.93,12.2):
        k=0.175*S**0.6*(h/6.93)**0.6
        line=[]
        for F in (5e3,10e3,20e3,50e3,100e3,250e3):
            for kind,A in (('sc',2000),('nx',9000)):
                pm=min(0.75*F,(0.97*store_price(F)-A)/(1+k)); line.append(f"{kind}{int(F/1e3)}k:{max(pm,0)/F:.2f}")
        print(f"s={s} h={h} k={k:.3f}", ' '.join(line))
