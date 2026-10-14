"""p_avail and order conversion from buy_orders (all rows; categories from the result text)."""
from common import *
o = pd.read_sql("select * from buy_orders", db())
def cat(r):
    r = (r or '').lower()
    for k, v in (("can't afford", 'cant_afford'), ('not bought', 'not_bought_other'), ('bought', 'bought'), ('not seen', 'not_seen'), ('skipped: seen', 'stale'),
                 ('cancelled', 'cancelled'), ("couldn't get", 'room_fail'), ('failed', 'failed'), ('changed', 'row_changed')):
        if k in r: return v
    return 'other:' + r[:60]
o['cat'] = o.result.map(cat)
o['ts'] = pd.to_datetime(o.created_at, utc=True)
o['day'] = (o.ts - pd.Timedelta('6h')).dt.strftime('%m-%d')
print(pd.crosstab(o.day, o.cat, margins=True).to_string())
print(o[o.cat.str.startswith('other')].result.value_counts().head(20).to_string())
looked = o[o.cat.isin(['bought', 'not_seen', 'row_changed'])]
for nm, g in [('all', looked)] + list(looked.groupby('day')):
    b = (g.cat == 'bought').sum(); n = len(g)
    lo, hi = (np.nan, np.nan)
    from scipy.stats import beta
    if n: lo, hi = beta.ppf(0.025, b, n - b + 1), beta.ppf(0.975, b + 1, n - b)
    print(f'p_avail {nm}: {b}/{n} = {b / max(n, 1):.3f} (95% {lo:.2f}-{hi:.2f})')
# time from seen to claim / done for bought and not seen
for c in ('created_at', 'seen_at', 'claimed_at', 'done_at'):
    o[c + '_t'] = pd.to_datetime(o[c], utc=True, errors='coerce')
o['seen_to_done_min'] = (o.done_at_t - o.seen_at_t).dt.total_seconds() / 60
print(o[o.cat.isin(['bought', 'not_seen'])].groupby('cat').seen_to_done_min.describe().round(2).to_string())
real = o[o.cat != 'cancelled']
print('conversion of all non-cancelled orders:', f"{(real.cat == 'bought').mean():.3f} ({(real.cat == 'bought').sum()}/{len(real)})")
print('by machine sent:', pd.crosstab(real.machine, real.cat).to_string())
