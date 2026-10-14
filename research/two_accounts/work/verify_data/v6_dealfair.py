"""Adverse selection: after a deal, do that item's real sales come in below what its (causal) fair said?
For each traded deal (>=10 sales): real sales of the item in (t, t+24h] (sold/partial with sale time known within 6 h),
each sale's price / the item's fair just before that sale (= the fair the replay values our sale at), vs the same ratio for
all sales of that kind that day (v2). Also price / fair at the deal, with the traded group index change removed."""
from common import *
import buy_rule
d = pd.read_pickle('v4_deals.pkl')
s = pd.read_pickle('v2_sales.pkl')
fg = pd.read_pickle(O + 'fair_grid.pkl'); grid, F = fg['grid'], fg['fair']
sc, nx, unt, lab = traded()
def index_of(ks):
    L = np.vstack([F[k] - F[k][-1] for k in ks])
    with np.errstate(all='ignore'): ix = np.nanmean(L, axis=0)
    first = int(np.argmax(np.isfinite(ix))); ix[:first] = ix[first]
    return pd.Series(ix).ffill().values
idx = {'scroll': index_of([k for k in F if k in sc]), 'nx': index_of([k for k in F if k in nx])}
gi = lambda t: np.clip(np.searchsorted(grid, t, side='right') - 1, 0, len(grid) - 1)
s['kind'] = np.where(s.key.isin(sc), 'scroll', 'nx')
base = s.groupby(['kind', 'day']).lr.median()
by = {k: g.sort_values('ta') for k, g in s.groupby('key')}
rows = []
for r in d.itertuples():
    g = by.get(r.key)
    if g is None: continue
    w = g[(g.ta > r.t) & (g.ta <= r.t + 1)]
    if not len(w): continue
    day = (jd2ts([r.t])[0] - pd.Timedelta('6h')).strftime('%m-%d')
    ix = idx[r.kind]
    defl = ix[gi(w.ta.values)] - ix[gi(r.t)]
    rows.append(dict(kind=r.kind, p2=r.p2, r=r.r, day=day, n=len(w),
                     sale_vs_fair_then=np.median(w.lr) - base.get((r.kind, day), np.nan),
                     sale_vs_dealfair_defl=np.median(np.log(w.pe / r.fair) - defl * np.log(10)),
                     share_ge_store=np.mean(w.pe / 10 ** defl >= buy_rule.store_price(r.fair, 0.94))))
R = pd.DataFrame(rows)
R['band'] = pd.cut(R.r, [0, 0.6, 0.7, 0.75, 0.8])
f = lambda x: round(math.exp(x.median()), 3)
print('deals with >=1 later sale in 24 h:', len(R), 'of', len(d))
print(R.groupby(['kind', 'band'], observed=True).agg(deals=('n', 'size'), sales=('n', 'sum'),
      later_sale_over_fair_rel_day=('sale_vs_fair_then', f), later_sale_over_dealfair_defl=('sale_vs_dealfair_defl', f),
      share_sales_ge_ourprice=('share_ge_store', 'mean')).round(3).to_string())
print('P2-qualifying only:')
print(R[R.p2].groupby(['kind'], observed=True).agg(deals=('n', 'size'), later_sale_over_fair_rel_day=('sale_vs_fair_then', f),
      later_sale_over_dealfair_defl=('sale_vs_dealfair_defl', f), share_sales_ge_ourprice=('share_ge_store', 'mean')).round(3).to_string())
print(R[R.p2].groupby(['kind', 'day'], observed=True).agg(deals=('n', 'size'), later_sale_over_dealfair_defl=('sale_vs_dealfair_defl', f),
      share=('share_ge_store', 'mean')).round(3).to_string())
