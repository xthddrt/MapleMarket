"""After we lift a quote, does the same seller show the same item (same price, bundle) under a NEW lineage that
did not exist in the buy scan? Such a row stays in later books and its sales stay in the tape. Do they fill us?"""
import numpy as np
import pandas as pd
R = '/Users/sallyliu/MapleMarket/'
T_END = 2461324.2639930556; T_START = T_END - 0.5
ev = pd.read_pickle(R + 'research/deepdive/quotes/quote_events.pkl')
sl = pd.read_csv(R + 'research/deepdive/quotes/sales_linked.csv.gz')
tr = pd.read_csv(R + 'research/backtest/outputs/trades_default.csv', dtype={'key': str, 'quote_id': str})
buys = tr[tr.event == 'buy']; fills = tr[tr.event == 'fill']
lin = dict(zip(ev.quote_id, ev.lineage_id))
who_by_q = ev.drop_duplicates('quote_id').set_index('quote_id').who
evk = {w: g for w, g in ev.groupby('who')}
rows = []
for _, b in buys.iterrows():
    g = evk[who_by_q[b.quote_id]]
    item = str(b.key).split('|')[0]
    at_buy = set(g[(g.scan_id == b.scan_id)].lineage_id)
    later = g[(g.t > b.t) & (g.item_key == item) & (g.price_bundle == b.price_bundle) & (g.bundle_size == b.bundle_size)
              & ~g.lineage_id.isin(at_buy)]
    if len(later):
        first = later.sort_values('t').iloc[0]
        # what happened to the lifted quote's own lineage: last obs and outcome
        own = g[g.lineage_id == lin[b.quote_id]].sort_values('t')
        rows.append(dict(lot_id=b.lot_id, key=b.key, universe=b.universe, units=b.units, qty_listed=b.qty_items_listed,
                         new_lineages=later.lineage_id.nunique(), gap_h=(first.t - b.t) * 24,
                         new_qty=first.qty_items, own_last_outcome=own.outcome.iloc[-1],
                         own_last_t_h=(own.t.iloc[-1] - b.t) * 24, same_session=first.session_id == own.session_id.iloc[-1],
                         new_quotes=list(later.quote_id.unique())))
ph = pd.DataFrame(rows)
print(len(ph), 'buys with a later new-lineage same-price same-item row at the same seller')
print(ph.own_last_outcome.value_counts().to_dict())
print('same quantity as the bought row:', int((ph.new_qty == ph.qty_listed).sum()), ' gap_h median', ph.gap_h.median())
print(ph[['key', 'universe', 'units', 'qty_listed', 'new_qty', 'gap_h', 'own_last_outcome', 'same_session']].head(25).to_string())
# sales of those new quotes and whether they filled us (same key)
newq = {q: r.lot_id for r in ph.itertuples() for q in r.new_quotes}
sl['ph_lot'] = sl.quote_id.map(newq)
phs = sl[sl.ph_lot.notna()]
print('sales of those new-lineage quotes:', len(phs), 'kinds', phs.kind.value_counts().to_dict())
f = fills[fills.sale_id.isin(phs.sale_id)]
print('fills of ours by those sales:', len(f), 'units', f.units.sum(), 'pnl', round(f.pnl.sum()),
      'by universe', f.groupby('universe').pnl.sum().round().to_dict())
print(f[['key', 'name', 'lot_id', 'sale_id', 'units', 'ask', 'sale_pe', 'pnl']].to_string())
ph.drop(columns='new_quotes').to_csv(R + 'research/backtest/cleanroom/phantom_relists.csv', index=False)
