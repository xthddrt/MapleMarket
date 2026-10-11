"""Independent replay of the C2 fill allocation from the buys + epochs files and the DB tape."""
import pickle, sqlite3, sys
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research')
import mm_paths, numpy as np, pandas as pd
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
DROP = mm_paths.duplicate_sales(db, expect=2)   # the double-counted sales, by content (review 1.7)
prep = pickle.load(open("/Users/sallyliu/MapleMarket/research/backtest/cache/prepared.pkl", "rb"))
ps = prep['sales'][['id', 'key', 'universe']]
S = pd.read_sql("SELECT id, kind, quantity, unit_price, bundle_size, channel, julianday(sold_after) sa, "
                "julianday(seen_at) se, listing_id, prev_listing_id FROM sales", db)
S = S[~S.id.isin(DROP)].merge(ps, on='id', how='inner')
S['pe'] = S.unit_price / S.bundle_size
ev = pd.read_pickle("/Users/sallyliu/MapleMarket/research/deepdive/quotes/quote_events.pkl")
lid2lin = dict(zip(ev.listing_id, ev.lineage_id))
nxt2lin = {nl: l for nl, l, o in zip(ev.next_listing_id, ev.lineage_id, ev.outcome) if o == 'relisted_then_sold'}
S['lin'] = [lid2lin.get(p) if k in ('sold', 'partial') else nxt2lin.get(l) for k, p, l in zip(S.kind, S.prev_listing_id, S.listing_id)]
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str})
ep = pd.read_csv(f"{OUT}/epochs_default.csv", dtype={'key': str})
B = tr[tr.event == 'buy'].sort_values(['t', 'lot_id'])
F = tr[tr.event == 'fill']
# displaced, independently
disp = {}
for r in B.itertuples():
    later = S[(S.lin == r.lineage_id) & (S.se > r.t)].sort_values(['se', 'id'])
    keep = max(0, int(r.qty_items_listed) - int(r.units))
    for sid, q in zip(later.id, later.quantity):
        fk = min(q, keep); keep -= fk
        if q - fk > 0:
            disp[sid] = disp.get(sid, 0) + q - fk
print("displaced sales (independent):", len(disp), "items", sum(disp.values()))
print("fills on displaced sales:", int(F.sale_id.isin([k for k in disp]).sum()))
MODE = sys.argv[1] if len(sys.argv) > 1 else 'engine'   # engine | midorder
PL = 2 / 1440; DELAY = 30 / 1440
eps_by = {k: g.sort_values('epoch').to_dict('records') for k, g in ep.groupby('lot_id')}
myfills = []
for key, bl in B.groupby('key', sort=False):
    lots = []
    for r in bl.sort_values(['t', 'lot_id']).itertuples():   # buy order
        lots.append(dict(id=r.lot_id, ch=int(r.ch), tl=r.t + DELAY, rem=float(r.units), eps=[dict(e) for e in eps_by.get(r.lot_id, [])]))
    lots.sort(key=lambda l: int(l['id'].split('#')[1]))
    tp = S[(S.key == key) & S.universe.notna() & S.kind.isin(['sold', 'partial'])].copy()
    tp['mid'] = (tp.sa + tp.se) / 2
    tp['proc'] = np.minimum(np.maximum(tp.mid, tp.sa + PL), tp.se)
    tp = tp[tp.mid >= B.t.min() - 1]   # all
    order = ['proc', 'se', 'id'] if MODE == 'engine' else ['mid', 'id']
    for s in tp.sort_values(order).itertuples():
        r = s.quantity - disp.get(s.id, 0)
        if r <= 0:
            continue
        qual = []
        for l in lots:
            if l['rem'] <= 1e-9 or l['tl'] > s.mid + 1e-9 or l['ch'] != s.channel or not l['eps']:
                continue
            # an epoch must have STARTED before the sale is processed
            es = [e for e in l['eps'] if e['start'] <= s.mid + 1e-9]
            if not es:
                continue
            e = es[-1]
            if s.pe + 1e-9 < e['ask']:
                continue
            qual.append((l, e))
        given = 0.0
        for l, e in qual:
            e.setdefault('ql', e['q_ahead'])
            give = min(l['rem'], max(0.0, r - e['ql']) - given)
            if give > 1e-9:
                l['rem'] -= give; given += give
                myfills.append((l['id'], s.id, give, e['epoch']))
        rest = r - given
        for l, e in qual:
            e['ql'] -= min(e['ql'], rest)
mf = pd.DataFrame(myfills, columns=['lot_id', 'sale_id', 'units', 'epoch'])
a = mf.groupby(['lot_id', 'sale_id']).units.sum(); b = F.groupby(['lot_id', 'sale_id']).units.sum()
j = pd.concat([a.rename('mine'), b.rename('engine')], axis=1).fillna(0)
d = j[(j.mine - j.engine).abs() > 1e-9]
print(MODE, "my fills", len(mf), "units", mf.units.sum(), "| engine fills", len(F), "units", F.units.sum(), "| differing (lot,sale):", len(d))
print(d.head(20).to_string())
# queue left compare
if MODE == 'engine':
    ql = {(l, e['epoch']): e.get('ql', e['q_ahead']) for l, es in eps_by.items() for e in es}
