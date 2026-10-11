"""Diff clean-room per-item numbers against the engine's items_default.csv."""
import sys
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
B = '/Users/sallyliu/MapleMarket/research/backtest/'
it = pd.read_csv(B + 'outputs/items_default.csv', dtype={'key': str}).set_index('key')
cr = pd.read_csv(B + 'cleanroom/' + (sys.argv[1] if len(sys.argv) > 1 else 'cr_items.csv'), dtype={'key': str}).set_index('key')
cols = ['buys', 'units_bought', 'cost_bought', 'units_sold', 'realized', 'leftover_units', 'leftover_cost',
        'leftover_mark', 'net', 'fair_end', 'sigma_end', 'tape_sales_filled', 'displaced_sales', 'displaced_items']
for k in cr.index:
    print(k, cr.loc[k, 'name'])
    print(pd.DataFrame({'engine': it.loc[k, cols], 'cleanroom': cr.loc[k, cols]}).T.to_string())
