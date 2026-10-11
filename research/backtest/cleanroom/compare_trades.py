"""Trade-level diff: clean-room buys/fills vs engine trades_default.csv for the clean-room keys."""
import numpy as np
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 500)
B = '/Users/sallyliu/MapleMarket/research/backtest/'
tr = pd.read_csv(B + 'outputs/trades_default.csv', dtype={'key': str, 'quote_id': str})
cb = pd.read_csv(B + 'cleanroom/cr_buys.csv', dtype={'key': str, 'quote_id': str})
cf = pd.read_csv(B + 'cleanroom/cr_fills.csv', dtype={'key': str})
keys = cb.key.unique()
print(tr.event.value_counts())
eb = tr[(tr.event == 'buy') & tr.key.isin(keys)]
m = eb.merge(cb, on=['key', 'quote_id'], how='outer', suffixes=('_e', '_c'), indicator=True)
print('buy match:', m._merge.value_counts().to_dict())
m['dt_s'] = (m.t_e - m.t_c) * 86400
for c_e, c_c in [('units_e', 'units_c'), ('price_each', 'pe'), ('fair_e', 'fair_c'), ('sigma', 'sig'),
                 ('planned_ask', 'planned'), ('threshold', 'thr')]:
    d = (m[c_e] - m[c_c]).abs()
    print(f'  {c_e:12s} max |diff| {d.max():.3g}')
print('  t max |diff| s', m.dt_s.abs().max())
print('  snipes engine', int(eb.snipe.sum()), 'cleanroom', int(cb.snipe.sum()))
ef = tr[(tr.event != 'buy') & tr.key.isin(keys)].copy()
print('engine fill rows', len(ef), 'cleanroom', len(cf))
# map engine lot ids to buy quote ids; cleanroom lot index -> quote id
lotq = eb.set_index('lot_id').quote_id
ef['quote_id'] = ef.lot_id.map(lotq)
cbq = cb.groupby('key').quote_id.apply(list).to_dict()
cf['quote_id'] = [cbq[k][i] for k, i in zip(cf.key, cf.lot)]
ef['sale_id'] = ef.sale_id.astype(int)
g_e = ef.groupby(['key', 'quote_id', 'sale_id']).agg(units=('units', 'sum'), ask=('ask', 'first'), pnl=('pnl', 'sum'), t=('t_credit', 'first'))
g_c = cf.groupby(['key', 'quote_id', 'sale_id']).agg(units=('units', 'sum'), ask=('ask', 'first'), pnl=('pnl', 'sum'), t=('t_credit', 'first'))
j = g_e.join(g_c, how='outer', lsuffix='_e', rsuffix='_c')
bad = j[(j.isna().any(axis=1)) | ((j.units_e - j.units_c).abs() > 1e-9) | ((j.ask_e - j.ask_c).abs() > 1e-9)
        | ((j.pnl_e - j.pnl_c).abs() > 1e-6) | ((j.t_e - j.t_c).abs() > 1e-9)]
print('fill (lot, sale) pairs:', len(j), 'mismatched:', len(bad))
print(bad.to_string())
