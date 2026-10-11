"""Leak test: do any of our fills come from a sale by the very seller we lifted from (same item, same bundle price,
seen after the lift)? Those would be our own bought units being 'sold' to us via a missed displacement link."""
import sqlite3
import pandas as pd
R = '/Users/sallyliu/MapleMarket/'
db = sqlite3.connect(f'file:{R}central/research.db?mode=ro', uri=True)
ev = pd.read_pickle(R + 'research/deepdive/quotes/quote_events.pkl')
tr = pd.read_csv(R + 'research/backtest/outputs/trades_default.csv', dtype={'key': str, 'quote_id': str})
buys = tr[tr.event == 'buy']; fills = tr[tr.event == 'fill']
s = pd.read_sql('SELECT id sale_id, lower(seller) who, item_id, unit_price, bundle_size, kind, quantity, '
                'julianday(seen_at) t_seen, prev_listing_id FROM sales', db)
who_by_q = ev.drop_duplicates('quote_id').set_index('quote_id').who
b = buys.assign(who=buys.quote_id.map(who_by_q), item_id=buys.key.str.split('|').str[0].astype(int))
f = fills.merge(s, on='sale_id', how='left')
x = f.merge(b[['who', 'item_id', 'price_bundle', 'bundle_size', 't', 'lot_id']].rename(columns={'t': 't_lift', 'lot_id': 'lifted_lot'}),
            left_on=['who', 'item_id', 'unit_price', 'bundle_size_y'] if 'bundle_size_y' in f else ['who', 'item_id', 'unit_price', 'bundle_size'],
            right_on=['who', 'item_id', 'price_bundle', 'bundle_size'], how='inner')
x = x[x.t_seen > x.t_lift]
print('fills from a sale by a seller we lifted the same item+price from, after the lift:', len(x),
      'units', x.units.sum(), 'pnl', round(x.pnl.sum()))
x2 = f.merge(b[['who', 'item_id', 't']].rename(columns={'t': 't_lift'}), on=['who', 'item_id'])
x2 = x2[x2.t_seen > x2.t_lift].drop_duplicates(['lot_id', 'sale_id'])
print('... same seller and item at any price:', len(x2), 'units', x2.units.sum(), 'pnl', round(x2.pnl.sum()))
# linked status of all sold/partial sales of lifted sellers' items after the lift
sl = pd.read_csv(R + 'research/deepdive/quotes/sales_linked.csv.gz')
print('sold/partial sales with no linked quote (link_sales):',
      int(sl[sl.kind.isin(['sold', 'partial'])].quote_id.isna().sum()), 'of', int(sl.kind.isin(['sold', 'partial']).sum()))
cols = ['key', 'name', 'lot_id', 'sale_id', 'units', 'ask', 'sale_pe', 'pnl', 't_lift', 't_seen', 'kind', 'prev_listing_id']
print(x2[cols].to_string())
lid = dict(zip(ev.listing_id, ev.quote_id))
for r in x2.itertuples():
    q = lid.get(r.prev_listing_id)
    lots = b[(b.who == r.who) & (b.item_id == r.item_id)]
    print('sale', r.sale_id, 'from quote', q, 'lineage', ev.loc[ev.quote_id == q, 'lineage_id'].iloc[0] if q else None,
          '| lifted quotes', lots.quote_id.tolist(), 'lineages', lots.lineage_id.tolist(), 'prices', lots.price_bundle.tolist())
    g = ev[(ev.quote_id == q)]
    print('   that quote first seen h after lift:', round((g.t.min() - lots.t.min()) * 24, 2), 'price', g.price_bundle.iloc[0],
          'stats differ?', g.stats.iloc[0] != ev.loc[ev.quote_id == lots.quote_id.iloc[0], 'stats'].iloc[0])
