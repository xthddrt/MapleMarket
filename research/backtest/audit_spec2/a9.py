import sys, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data(); ev = d['ev']; s = d['sales']
su = s[s.universe.notna()]
print('sold/partial with quantity_assumed=1:', int((su.kind.isin(['sold','partial']) & (su.quantity_assumed==1)).sum()))
print('kinds x assumed', pd.crosstab(su.kind, su.quantity_assumed).to_dict())
eq = ev[ev.universe=='equip']
print('equip ev stats_checked', eq.stats_checked.value_counts(dropna=False).to_dict())
tr = pd.read_csv('outputs/trades_default.csv', dtype={'key': str})
b = tr[tr.event=='buy']; f = tr[tr.event=='fill']
lst = ev.set_index('listing_id')
qb = ev.set_index('quote_id')
bl = ev[ev.quote_id.isin(b.quote_id) & ev.scan_id.isin(b.scan_id.astype(int))]
print('bought rows with stats_checked != 1 (equip):', int(((bl.universe=='equip') & (bl.stats_checked!=1)).sum()))
sid = s.set_index('id')
print('fills from equip sales with stats_checked!=1:', int((sid.loc[f.sale_id.astype(int)].pipe(lambda x: (x.universe=='equip') & (x.stats_checked!=1))).sum()))
# fills cost col check
print('fill cost == units*cost_each:', bool(np.allclose(f.cost, f.units*f.cost_each)), ' buy cost == units*price_each:', bool(np.allclose(b.cost, b.units*b.price_each)))
# history files coverage
hs = pd.read_csv('outputs/history_sales.csv.gz', dtype={'key': str}); hq = pd.read_csv('outputs/history_quotes.csv.gz', dtype={'key': str}, nrows=5); hf = pd.read_csv('outputs/history_fair.csv.gz', dtype={'key': str})
print('history_sales has 46676/46677:', bool(hs.sale_id.isin([46676,46677]).any()), 'rows', len(hs))
print('history_fair purposes', hf.purpose.value_counts().to_dict(), 'eligible', hf.eligible.value_counts(dropna=False).to_dict())
print('history_quotes cols', hq.columns.tolist())
it = pd.read_csv('outputs/items_default.csv', dtype={'key': str})
print('items cols', it.columns.tolist())
print('items rows', len(it), 'unique keys', it.key.nunique())
# items whose universe-key has quotes in window but never eligible: count
print('items eligible_obs>0', int((it.eligible_obs>0).sum()))
