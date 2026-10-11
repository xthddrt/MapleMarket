"""Sell-side fill rates from other sellers' listings: a row unsold at one visit of a shop session, and the next visit
of the same session: did it sell (greyed or quantity down)? By the row's price relative to the item's median sale price
(full-sample median: descriptive only, not causal). Rows whose session ended before the next visit are censored (dropped)."""
import numpy as np, pandas as pd
from q import q, T_END
sc = q("""select id, session_id, julianday(scanned_at) t, julianday(coalesce(started_at, scanned_at)) t0 from scans
          where excluded is null and complete is not 0 and session_id is not null""").sort_values(['session_id', 't', 'id'])
sc['next_id'] = sc.groupby('session_id').id.shift(-1)
sc['next_t'] = sc.groupby('session_id').t.shift(-1)
pairs = sc[sc.next_id.notna()]
l = q("""select l.scan_id, l.position, l.item_id, l.quantity, l.bundle_size, l.price, l.sold, g.category from listings l
         left join game_items g on g.item_id = l.item_id""")
a = pairs.merge(l, left_on='id', right_on='scan_id')
b = l.rename(columns={c: c + '_n' for c in l.columns})
a = a.merge(b, left_on=['next_id', 'position'], right_on=['scan_id_n', 'position_n'])
a = a[a.sold == 0]
a['gap_h'] = (a.next_t - a.t) * 24
a['sold_next'] = (a.sold_n == 1).astype(int)
a['part_next'] = ((a.sold_n == 0) & (a.quantity_n < a.quantity)).astype(int)
ev = pd.read_csv('sales_evidence.csv')
med = ev[ev.extreme_price == 0].groupby('item_id').price_each.median()
a['pe'] = np.where((a.item_id // 10000).isin([207, 233]), a.price, a.price / a.bundle_size)
a = a.join(med.rename('sale_med'), on='item_id')
a = a[a.sale_med.notna()]
a['rel'] = a.pe / a.sale_med
bins = [0, 0.5, 0.7, 0.85, 0.95, 1.05, 1.2, 1.5, 2, 1e9]
a['bucket'] = pd.cut(a.rel, bins, right=False)
a['test'] = a.t >= T_END - 0.5
a['grp'] = np.where(a.category == 'Equip', 'Equip', np.where(a.category.isin(['Etc', 'Use']), 'Etc/Use', 'Other'))
print('row-intervals (unsold row, next visit of the same session):', len(a), ' median gap h:', round(a.gap_h.median(), 2))
t = a.groupby(['grp', 'bucket'], observed=True).agg(n=('sold_next', 'size'), p_sold=('sold_next', 'mean'), p_partial=('part_next', 'mean'),
                                                     gap_h=('gap_h', 'median')).round(3)
t['hazard_per_h'] = (-np.log(1 - (t.p_sold + t.p_partial).clip(upper=0.999)) / t.gap_h).round(4)
print(t.to_string())
t.to_csv('listing_hazard_by_relprice.csv')
