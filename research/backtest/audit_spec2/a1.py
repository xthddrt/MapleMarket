import sys, sqlite3, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data()
s, ev = d['sales'], d['ev']
print(s.columns.tolist()); print(ev.columns.tolist())
print('categories sales', s.category.value_counts(dropna=False).to_dict())
print('categories ev', ev.category.value_counts(dropna=False).to_dict())
print('universe by cat (sales)'); print(pd.crosstab(s.category.fillna('NA'), s.universe.fillna('none')))
print('universe by cat (ev)'); print(pd.crosstab(ev.category.fillna('NA'), ev.universe.fillna('none')))
# '?' keys
print('? keys in universe sales', s[s.universe.notna() & s.key.str.endswith('?')].shape, 'ev', ev[ev.universe.notna() & ev.key.astype(str).str.endswith('?')].shape)
# rechargeables in universe
iid = pd.to_numeric(s.item_id, errors='coerce')
print('recharge in universe sales', ((iid//10000).isin([207,233]) & s.universe.notna()).sum())
iide = pd.to_numeric(ev.item_id, errors='coerce')
print('recharge in universe ev', ((iide//10000).isin([207,233]) & ev.universe.notna()).sum())
# who matching
con = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
sc = pd.read_sql("select id scan_id, lower(seller) who from scans", con)
m = ev[['scan_id','who']].drop_duplicates().merge(sc, on='scan_id', suffixes=('','_db'))
print('who mismatch', (m.who != m.who_db).sum(), 'of', len(m))
# verification flags of universe sales
su = s[s.universe.notna()]
for c in ['name_verified','price_verified','item_id_verified','stats_checked','quantity_assumed']:
    print(c, su[c].value_counts(dropna=False).to_dict())
# ev placeholder / liftable
print('placeholder & liftable', (ev.placeholder & (ev.liftable==1)).sum())
print('price_each float check', (s.price_each - s.unit_price/s.bundle_size).abs().max())
# NX equip check
print('NX equip keys sample', ev[(ev.category=='Equip')&(ev.is_cash==1)].key.head(3).tolist())
print('is_cash NaN for Equip', ev[(ev.category=='Equip')&ev.is_cash.isna()].shape)
