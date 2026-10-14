import sys; sys.dont_write_bytecode=True
sys.path.insert(0,'../evaluate')
import numpy as np, pandas as pd
from sim import prep, store_price
P=prep(); d=P['deals']
print(d.groupby('kind').qty_items.describe())
print('scroll offers q>9:', ((d.kind=='scroll')&(d.qty_items>9)).sum(), 'max q', d.qty_items.max())
def pmax(F,A,k): return min(0.75*F,(0.97*store_price(F)-A)/(1+k))
for kind,A in (('scroll',2000),('nx',9000)):
    x=d[d.kind==kind]
    for k in (0.12,0.175,0.243):
        ok=np.array([p<=pmax(F,A,k) for F,p in zip(x.fair,x.price_each)])
        cheap = x.fair < (2300 if kind=='scroll' else 12000)
        print(kind,'k',k,'qualify',ok.sum(),'of',len(x),'| deals at r<=0.75 with fair under cutoff:',((x.r<=0.75)&cheap).sum(),
              'cost',int((x.price_each*x.qty_items)[(x.r<=0.75)&cheap].sum()))
    print(kind,'fair quantiles', x.fair.quantile([.1,.25,.5,.75,.9]).round(0).tolist())
