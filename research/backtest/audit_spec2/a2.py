import sys, sqlite3, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data()
s, ev = d['sales'], d['ev']
print('price_each float check', (s.price_each - s.price_raw/s.bundle_size).abs().max())
eq = s[s.universe=='equip']
print('equip sales slots_used NaN', eq.slots_used.isna().sum(), 'of', len(eq), ' stats_checked', eq.stats_checked.value_counts(dropna=False).to_dict())
print('equip sales main_delta dist', eq.key.str[-1].value_counts().to_dict())
print('fungible Equip is_cash', s[(s.category=='Equip')&(s.universe=='fungible')].is_cash.value_counts().to_dict())
print('none Equip breakdown', s[(s.category=='Equip')&s.universe.isna()][['equip_nostats','scrolled','recharge']].value_counts().to_dict())
print('none Use breakdown', s[(s.category=='Use')&s.universe.isna()].recharge.value_counts().to_dict())
# NX equipment: are there NX items with scrolled? (excluded? no)
nx = ev[(ev.category=='Equip')&(ev.is_cash==1)]
print('NX ev keys with | ', nx.key.astype(str).str.contains(r'\|').sum())
# placeholder & liftable rows in window and their price
p = ev[ev.placeholder & (ev.liftable==1)]
print('placeholder liftable price_bundle min', p.price_bundle.min(), 'n in window', ((p.t>=engine.T_START)).sum())
# sales with placeholder-ish price
print('sales price_raw >= 1e7 in universe', (s.universe.notna() & (s.price_raw>=1e7)).sum())
x = s[s.universe.notna() & (s.price_raw>=1e7)][['id','key','kind','price_raw','bundle_size','fat_finger','t_seen']]
print(x.head(20).to_string())
