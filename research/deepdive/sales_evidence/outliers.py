"""Sale prices far from the item's typical price: how many, what they look like (raw price text, verified flags),
and whether they look like misreads (digit drop/insert) or real cheap/expensive listings."""
import numpy as np, pandas as pd
from q import q, T_END
s = q("""select id, kind, item_id, item_name, category, is_cash, unit_price, bundle_size, 1.0*unit_price/bundle_size pe,
                quantity, quantity_assumed, raw_price, price_verified, name_verified, stats is not null has_stats, seller, channel, room,
                julianday(seen_at) se, scan_id, listing_id from sales""")
# offers: every unsold listing row of usable scans (each distinct listing session counted once: first scan of session)
o = q("""select l.item_id, 1.0*l.price/l.bundle_size pe, sc.session_id, l.position from listings l join scans sc on sc.id = l.scan_id
         where l.sold = 0 and sc.excluded is null and sc.complete is not 0 and l.price > 0 and l.bundle_size > 0""")
o = o.drop_duplicates(['session_id', 'position', 'item_id'])
omed = o.groupby('item_id').pe.median().rename('offer_med')
on = o.groupby('item_id').size().rename('offer_n')
s = s.join(omed, on='item_id').join(on, on='item_id')
# leave-one-out sale median per item
g = s.groupby('item_id').pe
s['n_item'] = g.transform('size')
def loo_median(x):
    v = x.values; out = np.empty(len(v))
    for i in range(len(v)):
        out[i] = np.median(np.delete(v, i)) if len(v) > 1 else np.nan
    return pd.Series(out, index=x.index)
s['sale_med_loo'] = g.transform(loo_median)
s['r_sale'] = s.pe / s.sale_med_loo
s['r_offer'] = s.pe / s.offer_med
ok = s[s.n_item >= 6]
print('sales with >=5 other sales of the item:', len(ok), 'of', len(s))
lr = np.log10(ok.r_sale)
print('log10(price / item median of other sales) percentiles:')
print(lr.describe(percentiles=[.005, .01, .05, .25, .5, .75, .95, .99, .995]).round(3).to_string())
for lo, hi in ((0, 0.1), (0.1, 0.33), (3, 10), (10, 1e9)):
    m = ok[(ok.r_sale >= lo) & (ok.r_sale < hi)]
    print(f'ratio in [{lo}, {hi}): {len(m)} sales ({len(m) / len(ok):.2%}); by kind {m.kind.value_counts().to_dict()}; by category {m.category.value_counts().to_dict()}')
# is it a digit misread? price looks like median with a digit dropped/added: ratio near 10^k
def digit_like(r):
    k = np.round(np.log10(r))
    return (k != 0) & (np.abs(np.log10(r) - k) < 0.05)
far = ok[(ok.r_sale < 0.1) | (ok.r_sale > 10)].copy()
far['near_power_of_10'] = digit_like(far.r_sale)
print('far (<0.1x or >10x):', len(far), ' near an exact power-of-10 ratio:', far.near_power_of_10.sum(),
      ' price_verified=1:', (far.price_verified == 1).sum())
print('\nexamples, cheapest relative to median:')
cols = ['id', 'kind', 'item_name', 'category', 'raw_price', 'pe', 'sale_med_loo', 'offer_med', 'n_item', 'quantity', 'price_verified', 'seller', 'channel', 'room']
print(far.sort_values('r_sale').head(25)[cols].to_string())
print('\nexamples, dearest relative to median:')
print(far.sort_values('r_sale').tail(25)[cols].to_string())
far[cols + ['r_sale', 'r_offer', 'near_power_of_10']].to_csv('price_outlier_sales.csv', index=False)
# unit_price patterns: repeated-digit "fat finger" prices
s['digits'] = s.unit_price.astype(str)
rep = s[s.digits.str.fullmatch(r'(\d)\1{3,}')]
print('\nsales whose unit price is one digit repeated 4+ times (9999, 99999, 1111...):', len(rep), rep.digits.value_counts().head(8).to_dict())
s.to_pickle('sales_rel.pkl')
