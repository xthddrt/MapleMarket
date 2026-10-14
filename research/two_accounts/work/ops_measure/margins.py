import pandas as pd, numpy as np, sys, json
sys.path.insert(0,'/Users/sallyliu/MapleMarket')
import buy_rule
D=sys.argv[1]
d=pd.read_pickle(f'{D}/deals_mapped.pkl')
mf=json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))
d['m']=[buy_rule.margin(mf,f,p) for f,p in zip(d.fair,d.price_each)]
x=d[(d.ts>='2026-10-11T06:00Z')&(d.ts<'2026-10-14T06:00Z')]
H=94.9; W=52.3
for col,u in (('q500','u500k'),('q1000','u1000k')):
    y=x[x[col]]
    cost=(y[u]*y.price_each); marg=(y[u]*y.m)
    print(col, 'n',len(y),'units',y[u].sum(),'cost/scraper-h %.0f margin/scraper-h %.0f  margin/cost %.2f' % (cost.sum()/H, marg.sum()/H, marg.sum()/cost.sum()))
    for g,z in y.groupby('grp'):
        c=(z[u]*z.price_each).sum(); mm=(z[u]*z.m).sum()
        print('   ',g,'n',len(z),'cost/scraper-h %.0f margin/scraper-h %.0f r(price/fair) median %.2f' % (c/H, mm/H, z.r.median()))
# eligible deals: what discount distribution
e=x[x.elig]
print('eligible deals: median price/fair', e.r.median(), 'share <=0.70', (e.r<=0.70).mean(), 'share <=0.60', (e.r<=0.6).mean())
print(pd.crosstab(e.grp, pd.cut(e.r,[0,0.5,0.6,0.65,0.7,0.75,0.8])))
