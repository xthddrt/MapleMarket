import pandas as pd, numpy as np, sys
D=sys.argv[1]
d=pd.read_pickle(f'{D}/deals_mapped.pkl')
x=d[(d.ts>='2026-10-11T06:00Z')&(d.ts<'2026-10-14T06:00Z')&d.elig]
H=94.9
x=x.assign(band=pd.cut(x.r,[0,0.5,0.6,0.65,0.7,0.75,0.8]), cost=x.price_each*x.qty_items)
t=x.groupby(['grp','band'],observed=True).agg(n=('r','size'),cost=('cost','sum'),med_fair=('fair','median'))
t['per_scraper_h']=t.n/H; t['cost_per_scraper_h']=t.cost/H
print(t.round(2).to_string())
print(x.groupby('grp').agg(n=('r','size'),cost=('cost','sum')).assign(per_h=lambda z:z.n/H, cost_h=lambda z:z.cost/H).round(1))
print('stack sizes of eligible scroll deals:', x[x.grp=='stat scroll'].qty_items.describe().round(2).to_dict())
