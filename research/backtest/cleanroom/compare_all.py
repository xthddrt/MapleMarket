"""Compare the all-key clean-room run with the engine's items_default.csv and trades_default.csv."""
import sys
import numpy as np
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 300)
B = '/Users/sallyliu/MapleMarket/research/backtest/'
suf = sys.argv[1] if len(sys.argv) > 1 else ''
it = pd.read_csv(B + 'outputs/items_default.csv', dtype={'key': str}).set_index('key')
cr = pd.read_csv(B + f'cleanroom/all_items{suf}.csv', dtype={'key': str}).set_index('key')
print(len(it), len(cr), 'errors', int(cr['error'].notna().sum()) if 'error' in cr else 0)
if 'error' in cr:
    print(cr[cr.error.notna()].error.value_counts().head())
j = it.join(cr, how='outer', rsuffix='_c')
j['universe'] = j.universe.fillna(j.universe_c)
for c in ['buys', 'units_bought', 'units_sold', 'realized', 'leftover_cost', 'leftover_mark', 'net']:
    a = j[c].fillna(0); b = j[c + '_c'].fillna(0)
    print(c, 'mismatch keys', int(((a - b).abs() > 1e-3).sum()))
bad = j[(j.net.fillna(0) - j.net_c.fillna(0)).abs() > 1e-3]
print(bad[['name', 'universe', 'buys', 'buys_c', 'units_sold', 'units_sold_c', 'realized', 'realized_c', 'net', 'net_c']].to_string())
for u in ['fungible', 'equip']:
    s = j[j.universe == u]
    print(f"{u}: engine realized {s.realized.sum():,.0f} net {s.net.sum():,.0f} buys {s.buys.sum():.0f} | "
          f"cleanroom realized {s.realized_c.sum():,.0f} net {s.net_c.sum():,.0f} buys {s.buys_c.sum():.0f}")
