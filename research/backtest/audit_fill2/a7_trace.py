"""End-to-end traces of concrete lots, from DB queries (no engine code)."""
import sqlite3, sys, pickle, pandas as pd, numpy as np
pd.set_option('display.width', 250)
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str}); ep = pd.read_csv(f"{OUT}/epochs_default.csv", dtype={'key': str})
B = tr[tr.event == 'buy'].set_index('lot_id'); F = tr[tr.event == 'fill']
prep = pickle.load(open("/Users/sallyliu/MapleMarket/research/backtest/cache/prepared.pkl", "rb"))
skey = prep['sales'].set_index('id').key
ev = pd.read_pickle("/Users/sallyliu/MapleMarket/research/deepdive/quotes/quote_events.pkl")
H = lambda t: (t - 2461323.7639930556) * 24
for lot in sys.argv[1:]:
    b = B.loc[lot]
    print(f"\n===== {lot} {b['name']}: buy at h{H(b.t):.3f}, ch{int(b.ch)} rm{int(b.room)}, quote {b.quote_id}, lineage {b.lineage_id}")
    sid, pos = map(int, b.quote_id.split(':'))
    # the listing row in the buy scan
    row = pd.read_sql(f"SELECT l.id, l.position, l.item_id, l.price, l.bundle_size, l.quantity, l.sold, l.name_checked, l.price_checked, l.item_id_checked, julianday(s.scanned_at) t, s.channel, s.room, s.excluded, s.complete FROM listings l JOIN scans s ON s.id=l.scan_id WHERE l.scan_id={int(b.scan_id)} AND l.item_id={int(b.key.split('|')[0])}", db)
    print(" DB rows of the item in the buy scan:"); print(row.to_string(index=False))
    print(f" engine: {int(b.bundles)} bundles x {int(b.bundle_size)} = {int(b.units)} units @ {b.price_each} each (row price {b.price_bundle}); t matches scan: {abs(row.t.iloc[0]-b.t)<1e-9}")
    # lineage's later sales from DB (displaced)
    lin_lids = set(ev.loc[ev.lineage_id == b.lineage_id, 'listing_id'])
    ls = pd.read_sql("SELECT id, kind, quantity, unit_price, channel, room, julianday(sold_after) sa, julianday(seen_at) se, prev_listing_id, listing_id FROM sales", db)
    nxt = set(ev.loc[(ev.lineage_id == b.lineage_id) & (ev.outcome == 'relisted_then_sold'), 'next_listing_id'])
    d = ls[(ls.prev_listing_id.isin(lin_lids) & ls.kind.isin(['sold','partial']) | ls.listing_id.isin(nxt)) & (ls.se > b.t)]
    print(f" later sales of the bought lineage (displaced): {d.id.tolist()} qty {d.quantity.tolist()}")
    E = ep[ep.lot_id == lot].sort_values('epoch')
    print(" epochs:", [(int(e.epoch), f"h{H(e.start):.2f}", e.ask, e.q_ahead, e.q_ahead_left) for e in E.itertuples()])
    print(f"   t_list - t_buy = {(E.start.iloc[0]-b.t)*1440:.2f} min; reprice gaps (min): {np.round(np.diff(E.start.values)*1440,2).tolist()}")
    # channel tape of the key
    k = b.key
    ids = skey[skey == k].index
    tp = ls[ls.id.isin(ids) & ls.kind.isin(['sold','partial']) & (ls.channel == b.ch)].copy()
    tp['mid'] = (tp.sa + tp.se) / 2; tp['pe'] = tp.unit_price / pd.read_sql("SELECT id, bundle_size FROM sales", db).set_index('id').bundle_size.loc[tp.id].values
    tp = tp[(tp.mid >= b.t + 30/1440)]
    def ask_at(m):
        e = E[E.start <= m]
        return (e.ask.iloc[-1], int(e.epoch.iloc[-1])) if len(e) else (np.nan, -1)
    tp['ask'], tp['ep'] = zip(*[ask_at(m) for m in tp.mid]) if len(tp) else ([], [])
    q = tp[tp.pe >= tp.ask - 1e-9].sort_values('mid')
    fl = F[F.lot_id == lot]
    allf = F[F.sale_id.isin(q.id)].groupby('sale_id').apply(lambda g: ', '.join(f"{l}:{u:g}" for l, u in zip(g.lot_id, g.units)))
    print(" qualifying channel tape sales (mid >= t_list, pe >= epoch ask):")
    for s in q.itertuples():
        print(f"   sale {s.id} {s.kind:7s} rm{s.room} qty {s.quantity} pe {s.pe:g} mid h{H(s.mid):.2f} seen h{H(s.se):.2f} ep{s.ep} ask {s.ask:g} -> fills [{allf.get(s.id, '')}]{'  DISPLACED' if s.id in set(d.id) else ''}")
    print(f" lot: units {int(b.units)}, sold {fl.units.sum():g}, realized {fl.pnl.sum():.1f} (check {sum(u*(0.97*a-b.price_each) for u,a in zip(fl.units, fl.ask)):.1f})")
