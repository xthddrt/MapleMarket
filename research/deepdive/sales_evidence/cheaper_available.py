"""Do buyers take the cheapest offer? For each sold/partial sale in the test window, was the same item offered cheaper
(by another shop) in the same room's crawl at the start of the sale's window, in the same channel, or anywhere,
in readings from [t_lo - 3h, t_hi]? (Equipment: same item name, stats ignored.)"""
import numpy as np, pandas as pd
from q import q, T_END
ev = pd.read_csv('sales_evidence.csv')
ev = ev[(ev.test == 1) & ev.kind.isin(['sold', 'partial'])]
o = q("""select l.item_id, case when l.item_id/10000 in (207,233) then 1.0*l.price else 1.0*l.price/l.bundle_size end pe,
                sc.channel, sc.room, sc.crawl_id, sc.session_id, lower(sc.seller) who, julianday(sc.scanned_at) t
         from listings l join scans sc on sc.id = l.scan_id
         where l.sold = 0 and sc.excluded is null and sc.complete is not 0 and l.price > 0""")
prev = q("select id, crawl_id from scans").set_index('id').crawl_id
o_by = {k: g for k, g in o.groupby('item_id')}
rows = []
for r in ev.itertuples():
    g = o_by.get(r.item_id)
    res = dict(id=r.id, category=r.category, pe=r.price_each)
    if g is None:
        rows.append(res); continue
    g = g[(g.session_id != r.session_id) & (g.t >= r.t_lo - 3 / 24) & (g.t <= r.t_hi)]
    pc = prev.get(r.prev_scan_id)
    for name, m in (('room', g[g.crawl_id == pc]), ('channel', g[g.channel == r.channel]), ('any', g)):
        res[f'min_{name}'] = m.pe.min() if len(m) else np.nan
    rows.append(res)
x = pd.DataFrame(rows)
x['grp'] = np.where(x.category == 'Equip', 'Equip', np.where(x.category.isin(['Etc', 'Use']), 'Etc/Use', 'Other'))
for name in ('room', 'channel', 'any'):
    x[f'cheaper_{name}'] = x[f'min_{name}'] < x.pe
    x[f'cheaper10_{name}'] = x[f'min_{name}'] < 0.9 * x.pe
print('sold/partial sales in the test window:', len(x))
print(x.groupby('grp')[[c for c in x.columns if c.startswith('cheaper')]].mean().round(3).to_string())
print('\nmedian sale price / cheapest offer anywhere in [t_lo-3h, t_hi]:', x.groupby('grp').apply(lambda d: (d.pe / d.min_any).median()).round(3).to_dict())
x.to_csv('cheaper_available.csv', index=False)
