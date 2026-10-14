"""Deal flow per scraper and the 2-scraper factor S, three ways:
 (1) per room visit by time since ANY PC last visited that room (gap) -> implied S for a 1- vs 2-scraper cycle;
 (2) clock hours with 1 vs 2 PCs, same hour-of-day only;
 (3) the same for deals the P2 rule would buy (M = 1M, k 0.175, A 9k / 2k)."""
from common import *
sys.path.insert(0, REPO)
import buy_rule
sc, nx, unt, lab = traded()
T0 = pd.Timestamp('2026-10-10T06:00Z')
cr = pd.read_pickle(W + '/ops_measure/crawls.pkl')
cr = cr[cr.machine.notna() & cr.a.notna()].sort_values('a').copy()
cr['key'] = cr.channel.astype(str) + '-' + cr.room.astype(str)
cr['prev'] = cr.groupby('key').a.shift()
cr['gapx'] = (cr.a - cr.prev).dt.total_seconds() / 3600
cr = cr[cr.a >= T0]
dm = pd.read_pickle(W + '/ops_measure/deals_mapped.pkl')
d = dm[(dm.ts >= T0) & dm.key.isin(sc | nx) & (dm.n_sales >= 10)].copy()
d['kind'] = np.where(d.key.isin(sc), 'scroll', 'nx')
def p2(r, k=0.175):
    sp = buy_rule.store_price(r.fair, 0.94)
    A = 9000 if r.kind == 'nx' else 2000
    return (r.price_each <= 0.75 * r.fair) and (0.97 * sp - r.price_each >= A + k * r.price_each)
d['p2'] = [p2(r) for r in d.itertuples()]
d['p2mac'] = [p2(r, 0.242) for r in d.itertuples()]
print('deals:', len(d), 'P2 (S=1) qualifying:', int(d.p2.sum()), 'P2 k .242:', int(d.p2mac.sum()), '; with crawl id', int(d.crawl_id.notna().sum()))
cnt = d.groupby('crawl_id').agg(all=('key', 'size'), p2=('p2', 'sum'))
cr = cr.join(cnt, on='id').fillna({'all': 0, 'p2': 0})
cr['gb'] = pd.cut(cr.gapx, [0, 0.5, 1, 1.5, 2, 3, 4, 6, 100])
t1 = cr.groupby('gb', observed=True).agg(visits=('id', 'size'), all_per_visit=('all', 'mean'), p2_per_visit=('p2', 'mean'))
print('(1) yield per room visit by hours since any PC last visited the room'); print(t1.round(3).to_string())
# implied S: one scraper ~ every 3.6 h (gap bucket 3-4), two ~ every 1.8 h (bucket 1.5-2)
for col in ('all_per_visit', 'p2_per_visit'):
    y1 = t1.loc[t1.index[5], col]; y2 = t1.loc[t1.index[3], col]
    print(f'  implied S ({col}) = 2 x y(1.5-2h) / y(3-4h) = {2 * y2 / y1:.2f}')
# (2) clock hours: PCs scraping >= 0.5 h of that hour; compare same hour-of-day
hrs = pd.date_range(T0, d.ts.max().ceil('h'), freq='h')
act = pd.DataFrame(0.0, index=hrs, columns=sorted(cr.machine.unique()))
for r in cr.itertuples():
    if pd.isna(r.b): continue
    h = r.a.floor('h')
    while h < r.b:
        lo, hi = max(r.a, h), min(r.b, h + pd.Timedelta('1h'))
        if h in act.index and hi > lo: act.loc[h, r.machine] += (hi - lo).total_seconds() / 3600
        h += pd.Timedelta('1h')
n = (act >= 0.5).sum(axis=1)
d['hour'] = d.ts.dt.floor('h')
H = pd.DataFrame({'n': n, 'all': d.groupby('hour').size().reindex(hrs, fill_value=0),
                  'p2': d.groupby('hour').p2.sum().reindex(hrs, fill_value=0), 'visits': cr.groupby(cr.a.dt.floor('h')).size().reindex(hrs, fill_value=0),
                  'scr_h': act.sum(axis=1)})
H['hod'] = H.index.hour
print('(2) hours by PCs:', H.n.value_counts().sort_index().to_dict())
both = H[H.n.isin([1, 2])]
hods = [h for h in range(24) if set(both[both.hod == h].n) >= {1, 2}]
m = both[both.hod.isin(hods)]
g = m.groupby(['hod', 'n'])[['all', 'p2', 'visits']].mean().unstack()
r_all = (g['all'][2] / g['all'][1]); r_p2 = (g['p2'][2] / g['p2'][1].replace(0, np.nan))
print(f'  hours-of-day with both 1-PC and 2-PC hours: {len(hods)}; hours used: {len(m)}')
print(f'  S, all traded deals, mean over matched hours-of-day of per-hour means: 2PC {g["all"][2].mean():.1f} / 1PC {g["all"][1].mean():.1f} = {g["all"][2].mean() / g["all"][1].mean():.2f}; median of per-hod ratios {r_all.median():.2f}')
print(f'  S, P2-qualifying: 2PC {g["p2"][2].mean():.2f} / 1PC {g["p2"][1].mean():.2f} = {g["p2"][2].mean() / g["p2"][1].mean():.2f}')
print(f'  room visits per hour: 2PC {g["visits"][2].mean():.0f} / 1PC {g["visits"][1].mean():.0f}')
# unmatched
print('  unmatched (all hours): all', round(H[H.n == 2]['all'].mean() / H[H.n == 1]['all'].mean(), 2), 'p2', round(H[H.n == 2].p2.mean() / H[H.n == 1].p2.mean(), 2))
# per scraper-hour (fractional)
for k in ('all', 'p2'):
    print(f'  {k} per scraper-hour (all hours, fractional scraping time): {H[k].sum() / H.scr_h.sum():.2f}  (n deals {int(H[k].sum())}, {H.scr_h.sum():.1f} scraper-h)')
# per day
H['day'] = (H.index - pd.Timedelta('6h')).strftime('%m-%d')
print(H.groupby('day')[['all', 'p2', 'scr_h', 'visits']].sum().assign(all_per_scrh=lambda x: x['all'] / x.scr_h, p2_per_scrh=lambda x: x.p2 / x.scr_h).round(2).to_string())
d.to_pickle('v4_deals.pkl'); H.to_pickle('v4_hours.pkl')
