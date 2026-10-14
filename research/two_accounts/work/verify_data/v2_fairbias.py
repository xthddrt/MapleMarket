"""Is fair biased by day? Each real sale of a traded, dealt item (sold / partial with a known 'sold_after') vs the item's
causal fair at sold_after (fair_grid, 30-min grid, only data before). Also the deals' own subsequent sales vs deal-time fair."""
from common import *
sc, nx, unt, lab = traded()
fg = pd.read_pickle(O + 'fair_grid.pkl'); grid, F = fg['grid'], fg['fair']
def jd(s):
    return pd.to_datetime(s, utc=True).map(lambda x: x.value / 1e9 / 86400 + 2440587.5).values
s = pd.read_sql("select kind, quantity, unit_price, bundle_size, item_id, sold_after, seen_at from sales where item_id is not null "
                "and kind in ('sold','partial') and sold_after is not null and quantity > 0", db())
s['key'] = s.item_id.astype(int).astype(str)
s = s[s.key.isin((sc | nx) & set(F))].copy()
s['ta'], s['tb'] = jd(s.sold_after), jd(s.seen_at)
s = s[(s.tb - s.ta) * 24 < 6]
s['pe'] = s.unit_price / s.bundle_size
i = np.clip(np.searchsorted(grid, s.ta.values, side='right') - 1, 0, len(grid) - 1)
s['fair'] = [10 ** F[k][j] for k, j in zip(s.key, i)]
s = s[np.isfinite(s.fair)]
s['lr'] = np.log(s.pe / s.fair)
s['kind2'] = np.where(s.key.isin(sc), 'scroll', 'NX')
s['day'] = (jd2ts(s.tb.values) - pd.Timedelta('6h')).strftime('%m-%d')
g = s[s.day >= '10-10'].groupby(['kind2', 'day'])
out = g.agg(n=('lr', 'size'), med_sale_over_fair=('lr', lambda x: round(math.exp(x.median()), 3)),
            unit_wtd_mean=('lr', lambda x: round(math.exp(np.average(x, weights=s.loc[x.index, 'quantity'])), 3)),
            share_at_or_above_0_92=('lr', lambda x: round((x >= math.log(0.92)).mean(), 3)))
print('Real sales of traded, dealt items vs causal fair at the sale (day = MT day, 06Z cut)')
print(out.to_string())
s.to_pickle('v2_sales.pkl')
