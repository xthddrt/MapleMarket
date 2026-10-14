import sys; sys.path.insert(0, '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_sim')
from common import *
sc, nx = traded()
dm = pd.read_pickle('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_sim/../ops_measure/deals_mapped.pkl')
cr = pd.read_pickle('/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_sim/../ops_measure/crawls.pkl')
dm = dm[dm.key.isin(sc | nx)].copy()
dm['kind'] = np.where(dm.key.isin(sc), 'scroll', 'nx')
print('traded deals', len(dm), dm.kind.value_counts().to_dict(), 'machine', dm.machine.value_counts(dropna=False).to_dict())
# scraping minutes per machine per clock hour: crawl intervals
cr = cr[cr.a >= '2026-10-10T06:00Z']
hrs = pd.date_range('2026-10-10T06:00Z', '2026-10-14T03:00Z', freq='h')
act = pd.DataFrame(0.0, index=hrs, columns=sorted(cr.machine.dropna().unique()))
for r in cr.itertuples():
    if pd.isna(r.b) or r.machine is None: continue
    a, b = r.a, r.b
    h = a.floor('h')
    while h < b:
        lo, hi = max(a, h), min(b, h + pd.Timedelta('1h'))
        if h in act.index and hi > lo: act.loc[h, r.machine] += (hi - lo).total_seconds() / 3600
        h += pd.Timedelta('1h')
# a machine counts as scraping in an hour if crawling >= 30 min of it (crawl ~63 s; gaps are walking)
on = act >= 0.5
n = on.sum(axis=1)
dm = dm[dm.ts >= '2026-10-10T06:00Z']
dm['hour'] = dm.ts.dt.floor('h')
el = dm[(dm.n_sales >= 10)]
cnt = el.groupby(['hour', 'kind']).size().unstack(fill_value=0).reindex(hrs, fill_value=0)
cost = el.assign(c=el.price_each * el.qty_items).groupby(['hour', 'kind']).c.sum().unstack(fill_value=0).reindex(hrs, fill_value=0)
units = el.groupby(['hour', 'kind']).qty_items.sum().unstack(fill_value=0).reindex(hrs, fill_value=0)
tab = pd.DataFrame({'hours': n.value_counts().sort_index()})
for k in ['scroll', 'nx']:
    tab[k + '_deals/h'] = cnt[k].groupby(n).mean()
    tab[k + '_cost/h'] = cost[k].groupby(n).mean()
print('traded deals (<=0.80 fair, >=10 known sales) per clock hour by number of PCs scraping that hour')
print(tab.round(2))
print('scraping-hours by machine', on.sum().to_dict())
# per machine single-scraper hours: which machine
for m in on.columns:
    sel = (n == 1) & on[m]
    print('alone', m, int(sel.sum()), 'h: scroll', round(cnt.scroll[sel].mean(), 2), 'nx', round(cnt.nx[sel].mean(), 2))
pd.to_pickle({'n': n, 'on': on}, '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_sim/scrapers_by_hour.pkl')
