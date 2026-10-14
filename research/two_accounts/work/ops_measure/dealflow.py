import sqlite3, pandas as pd, numpy as np, sys, json
sys.path.insert(0,'/Users/sallyliu/MapleMarket')
import buy_rule, trade_items
D=sys.argv[1]
c=sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro',uri=True)
buy=trade_items.buy_ids(c)
d=pd.read_pickle('/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_out/deals.pkl')
d['ts']=pd.to_datetime((d.t-2440587.5)*86400,unit='s',utc=True)
d['item_id']=d.key.astype(int)
d['in_buy']=d.item_id.isin(buy.keys())
print('deals', len(d), d.ts.min(), d.ts.max())
print(d.groupby(['grp','in_buy']).size())
cr=pd.read_pickle(f'{D}/crawls.pkl')
cr['b2']=cr.b.fillna(cr.a+pd.Timedelta(minutes=3))+pd.Timedelta(seconds=60)
cr['a2']=cr.a-pd.Timedelta(seconds=30)
# map
d['crawl_id']=np.nan; d['machine']=None; d['gap_h']=np.nan
crk={k:g.sort_values('a') for k,g in cr.groupby(['channel','room'])}
for i,r in d.iterrows():
    g=crk.get((r.channel,r.room))
    if g is None: continue
    m=g[(g.a2<=r.ts)&(g.b2>=r.ts)]
    if len(m):
        z=m.iloc[-1]; d.at[i,'crawl_id']=z.id; d.at[i,'machine']=z.machine; d.at[i,'gap_h']=z.gap_h
print('mapped', d.crawl_id.notna().mean())
mf=json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))
def q(r,M):
    return buy_rule.units_trigger(mf, bool(r.stackable), int(r.qty_items), float(r.fair), float(r.price_each), M)
for M in (500_000, 1_000_000):
    d[f'u{M//1000}k']=[q(r,M) for r in d.itertuples()]
d['elig']=(d.n_sales>=10)&((d.grp=='NX')|d.in_buy)
d['q500']=d.elig&(d.u500k>0); d['q1000']=d.elig&(d.u1000k>0)
d['cost500']=np.where(d.q500, d.u500k*d.price_each, 0); d['cost1000']=np.where(d.q1000, d.u1000k*d.price_each,0)
d['tier']=pd.cut(d.fair,[0,10000,30000,100000,1e12],labels=['<10k','10-30k','30-100k','>100k'])
d.to_pickle(f'{D}/deals_mapped.pkl')
print(d.groupby('grp')[['elig','q500','q1000']].sum())
print(pd.crosstab([d.grp,d.tier],[d.q500]))
