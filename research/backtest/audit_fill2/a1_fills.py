"""Audit (fill lens, round 2): independent per-fill checks against the DB."""
import sqlite3, sys, numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research')
import mm_paths
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
DROP = mm_paths.duplicate_sales(db, expect=2)   # the double-counted sales, by content (review 1.7)
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str})
ep = pd.read_csv(f"{OUT}/epochs_default.csv", dtype={'key': str})
b = tr[tr.event == 'buy'].set_index('lot_id'); f = tr[tr.event == 'fill'].copy()
print("buys", len(b), "fills", len(f))
S = pd.read_sql("SELECT id, kind, quantity, unit_price, bundle_size, channel, room, item_id, lower(seller) who, "
                "julianday(sold_after) sa, julianday(seen_at) se, listing_id, prev_listing_id, stats FROM sales", db)
S = S.set_index('id')
x = f.drop(columns=['room','bundle_size']).join(S, on='sale_id')
x['pe'] = x.unit_price / x.bundle_size
x['mid'] = (x.sa + x.se) / 2
x['t_buy'] = b.loc[x.lot_id, 't'].values
x['lot_ch'] = b.loc[x.lot_id, 'ch'].values
x['item'] = x.key.str.split('|').str[0].astype(int)
chk = {
 'kind sold/partial': x.kind.isin(['sold', 'partial']).all(),
 'item id matches': (x.item == x.item_id).all(),
 'channel = lot channel': (x.channel == x.lot_ch).all(),
 'sale_ch col = db': (x.channel == x.sale_ch).all(),
 'pe matches': np.allclose(x.pe, x.sale_pe),
 'mid >= t_list': (x.mid >= x.t_buy + 30/1440 - 1e-9).all(),
 'pe >= ask': (x.pe >= x.ask - 1e-9).all(),
 'credit = seen_at': np.allclose(x.se, x.t_credit),
 'not dropped': (~x.sale_id.isin(DROP)).all(),
}
print(chk)
# epoch containing the midpoint, from epochs_default
eps = {k: g.sort_values('start') for k, g in ep.groupby('lot_id')}
bad = []
for r in x.itertuples():
    g = eps[r.lot_id]
    e = g[g.start <= r.mid + 1e-9].iloc[-1]
    if int(e.epoch) != int(r.epoch) or abs(e.ask - r.ask) > 1e-9:
        bad.append((r.lot_id, r.sale_id, r.epoch, e.epoch))
print("epoch/ask mismatches", len(bad), bad[:5])
# per sale usage
tot = x.groupby('sale_id').units.sum()
q = S.loc[tot.index, 'quantity']
print("sales over quantity", int((tot > q + 1e-9).sum()))
# a sale fills lots in at most one channel and one key
print("sales hitting >1 key", int((x.groupby('sale_id').key.nunique() > 1).sum()))
# equip: sale's stat sign consistent with key? (key built by item_key; just check same sign suffix exists)
# self-sale: sale seller == seller of one of OUR bought lots of the same key, bought before the sale was seen
bs = pd.read_sql("SELECT id scan_id, lower(seller) who FROM scans", db).set_index('scan_id').who
b2 = b.copy(); b2['who'] = bs.loc[b2.scan_id.astype(int)].values
x['lot_who'] = b2.loc[x.lot_id, 'who'].values
same = []
for r in x.itertuples():
    m = b2[(b2.key == r.key) & (b2.who == r.who) & (b2.t < r.se)]
    if len(m):
        same.append(dict(lot=r.lot_id, sale=r.sale_id, kind=r.kind, sale_pe=r.pe, sale_q=r.quantity, units=r.units,
                         sale_ch=r.channel, sale_room=r.room, sa=r.sa, se=r.se,
                         our_lots=';'.join(m.index), our_pe=';'.join(map(str, m.price_each)),
                         our_t=';'.join(f"{t:.4f}" for t in m.t), our_lin=';'.join(m.lineage_id),
                         bought_room=';'.join(map(str, m.room.astype(int))), pnl=r.pnl))
same = pd.DataFrame(same)
print("fills from a shop we bought the same key from (earlier):", len(same))
if len(same):
    print(same.drop(columns=[]).to_string())
x.to_pickle("/Users/sallyliu/MapleMarket/research/backtest/audit_fill2/fills_joined.pkl")
