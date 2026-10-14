"""Deal pool on the traded set + per-scraper-hour arrival rates (Oct 11-13 MT, as ops_measure)."""
import sys, numpy as np, pandas as pd, traded
O = sys.argv[1]
s, n, u, o = traded.traded()
d = pd.read_pickle(f'{O}/deals_mapped.pkl'); cr = pd.read_pickle(f'{O}/crawls.pkl')
d['day'] = d.ts.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
cr['day'] = cr.a.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
k = d.key.astype(int)
d['cls'] = np.where(k.isin(s), 'scroll', np.where(k.isin(n), 'nx', np.where(k.isin(u), 'untradable', 'other')))
def active_hours(g):
    t = np.sort(np.concatenate([g.a.values, g.b.dropna().values]))
    dd = np.diff(t).astype('timedelta64[s]').astype(float); return dd[dd <= 600].sum() / 3600
days = ['10-11', '10-12', '10-13']
crd = cr[cr.day.isin(days)]
sh = crd.groupby('machine')[['a', 'b']].apply(active_hours).sum()
x = d[d.day.isin(days)]
print('scraper-hours', round(sh, 1))
print(x.groupby(['cls', x.n_sales >= 10]).size().unstack())
pool = x[x.cls.isin(['scroll', 'nx']) & (x.n_sales >= 10)].copy()
pool['cost'] = pool.price_each * pool.qty_items
print('pool', len(pool), 'per scraper-hour %.2f' % (len(pool) / sh), pool.groupby('cls').agg(n=('t', 'size'), cost=('cost', 'sum'), med_fair=('fair', 'median'), mean_qty=('qty_items', 'mean')).assign(per_h=lambda q: q.n / sh, cost_per_h=lambda q: q.cost / sh))
old = x[x.in_buy & (x.n_sales >= 10)]
print('old (buy list incl untradable / all scrolls?) per scraper-hour %.2f' % (len(old) / sh), old.groupby('grp').size() / sh)
pool['rb'] = pd.cut(pool.r, [0, .5, .6, .65, .7, .75, .8])
print((pool.groupby(['rb', 'cls'], observed=True).size().unstack() / sh).round(2))
print('scroll qty dist', pool[pool.cls == 'scroll'].qty_items.value_counts().sort_index().to_dict())
pool[['key', 'item_name', 'cls', 'price_each', 'qty_items', 'fair', 'r', 'machine', 'ts']].to_pickle('pool.pkl')
open('pool_rate.txt', 'w').write(str(sh))
