"""Run fill variants with the engine, then replay each fill allocation independently (DB tape, own displaced,
own queue from the cached book) and compare."""
import pickle, sqlite3, sys
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research')
import mm_paths, math, numpy as np, pandas as pd
sys.path.insert(0, "/Users/sallyliu/MapleMarket/research/backtest")
import engine
pd.set_option('display.width', 250)
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
DROP = mm_paths.duplicate_sales(db, expect=2)   # the double-counted sales, by content (review 1.7)
D = engine.load_data()
ps = D['sales'][['id', 'key', 'universe', 't_lo', 't_lo_src']]
S = pd.read_sql("SELECT id, kind, quantity, unit_price, bundle_size, channel, julianday(sold_after) sa, "
                "julianday(seen_at) se, listing_id, prev_listing_id FROM sales", db)
S = S[~S.id.isin(DROP)].merge(ps, on='id', how='inner')
S['pe'] = S.unit_price / S.bundle_size
ev = pd.read_pickle("/Users/sallyliu/MapleMarket/research/deepdive/quotes/quote_events.pkl")
lid2lin = dict(zip(ev.listing_id, ev.lineage_id))
nxt2lin = {nl: l for nl, l, o in zip(ev.next_listing_id, ev.lineage_id, ev.outcome) if o == 'relisted_then_sold'}
S['lin'] = [lid2lin.get(p) if k in ('sold', 'partial') else nxt2lin.get(l) for k, p, l in zip(S.kind, S.prev_listing_id, S.listing_id)]
SL = {l: g.sort_values(['se', 'id']) for l, g in S[S.lin.notna()].groupby('lin')}
bk = D['ev']; bk = bk[bk.universe.notna() & (bk.liftable == 1) & ~bk.placeholder].copy()
bk['vu'] = bk.valid_until_hard.fillna(np.inf)
BK = {k: g for k, g in bk.groupby('key')}
SK = {k: g for k, g in S[S.universe.notna()].groupby('key')}
FILL_SRC = {"prev_scan", "prev_scan_same_room", "room_absent", "prev_scan_other_room"}

def replay(res, cfg):
    B = res['buys']; F = res['fills']; ep = res['epochs']
    chan = cfg.get('fill', 'C2_chan').endswith('_chan'); queue = cfg.get('fill', 'C2_chan').startswith('C2')
    scale = cfg.get('fill_scale', 1.0); certain = cfg.get('timing') == 'certain'; sofs = cfg.get('sofs_tape', False)
    disp = {}
    for r in B.itertuples():
        g = SL.get(r.lineage_id)
        if g is None: continue
        later = g[g.se > r.t]; keep = max(0, int(r.qty_items_listed) - int(r.units))
        for sid, q in zip(later.id, later.quantity):
            fk = min(q, keep); keep -= fk
            if q - fk > 0: disp[sid] = disp.get(sid, 0) + q - fk
    eps_by = {k: g.sort_values('epoch').to_dict('records') for k, g in ep.groupby('lot_id')}
    qbad = 0; my = []
    for key, bl in B.groupby('key', sort=False):
        lots = []
        for r in bl.itertuples():
            es = [dict(e) for e in eps_by.get(r.lot_id, [])]
            for e in es:      # independent queue ahead at the epoch start
                g = BK[key]
                lifted = set(bl[bl.t < e['start']].lineage_id)
                b = g[(g.t < e['start']) & (g.vu > e['start']) & ((e['start'] - g.t) * 24 <= 3) & ~g.lineage_id.isin(lifted)]
                if chan: b = b[b.channel == r.ch]
                qa = b.loc[b.price_each <= e['ask'] + 1e-9, 'qty_items'].sum() if queue else 0.0
                if abs(qa - e['q_ahead']) > 1e-9: qbad += 1
                e['ql'] = qa
            lots.append(dict(id=r.lot_id, n=int(r.lot_id.split('#')[1]), ch=int(r.ch), tl=r.t + 30/1440, rem=float(r.units), eps=es))
        lots.sort(key=lambda l: l['n'])
        tp = SK.get(key)
        if tp is None: continue
        t1 = tp[tp.kind.isin(['sold', 'partial'])].assign(sae=lambda d: d.sa)
        if sofs:
            t2 = tp[(tp.kind == 'sold_on_first_sight') & tp.t_lo.notna() & tp.t_lo_src.isin(FILL_SRC) & ((tp.se - tp.t_lo) * 24 <= 3 + 1e-9)].assign(sae=lambda d: d.t_lo)
            t1 = pd.concat([t1, t2])
        t1 = t1.assign(mid=(t1.sae + t1.se) / 2)
        t1['asg'] = t1.sae if certain else t1.mid
        t1['proc'] = np.minimum(np.maximum(t1.asg, t1.sae + 2/1440), t1.se)
        for s in t1.sort_values(['proc', 'se', 'id']).itertuples():
            r = s.quantity - disp.get(s.id, 0)
            if r <= 0: continue
            qual = []
            for l in lots:
                if l['rem'] <= 1e-9 or l['tl'] > s.asg + 1e-9 or (chan and l['ch'] != s.channel): continue
                es = [e for e in l['eps'] if e['start'] <= s.asg + 1e-9]
                if not es or s.pe + 1e-9 < es[-1]['ask']: continue
                qual.append((l, es[-1]))
            given = 0.0
            for l, e in qual:
                give = min(l['rem'] / scale, max(0.0, r - e['ql']) - given)
                if give > 1e-9:
                    u = min(give * scale, l['rem']); l['rem'] -= u; given += give
                    my.append((l['id'], s.id, u))
            rest = r - given
            for l, e in qual: e['ql'] -= min(e['ql'], rest)
    mf = pd.DataFrame(my, columns=['lot_id', 'sale_id', 'units'])
    a = mf.groupby(['lot_id', 'sale_id']).units.sum(); b = F.groupby(['lot_id', 'sale_id']).units.sum()
    j = pd.concat([a.rename('mine'), b.rename('engine')], axis=1).fillna(0)
    d = j[(j.mine - j.engine).abs() > 1e-9]
    # per-sale usage vs quantity
    q = S.set_index('id').quantity
    use = F.groupby('sale_id').units.sum() / scale
    over = int((use > q.loc[use.index] - pd.Series(disp).reindex(use.index).fillna(0) + 1e-6).sum())
    return dict(fills_engine=len(F), units_engine=F.units.sum(), units_mine=mf.units.sum(), diff_pairs=len(d),
                queue_mismatch=qbad, sale_over_qty=over, disp_filled=int(F.sale_id.isin(list(disp)).sum()),
                cross_channel=int((F.sale_ch.values != B.set_index('lot_id').loc[F.lot_id, 'ch'].values).sum())), d

VAR = {'default': {}, 'A_any': dict(fill='A_any'), 'C2_any': dict(fill='C2_any'), 'A_chan': dict(fill='A_chan'),
       'x0.5': dict(fill_scale=0.5), 'certain': dict(timing='certain'), 'sofs': dict(sofs_tape=True)}
summ = {}
for name, c in VAR.items():
    res = engine.run(D, dict(c, record=True))
    r, d = replay(res, c)
    F = res['fills']
    if name == 'certain':
        B = res['buys'].set_index('lot_id')
        r['certain_sa_lt_tlist'] = int((F.sale_sold_after < B.loc[F.lot_id, 't'].values + 30/1440 - 1e-9).sum())
    if name == 'sofs':
        sf = F[F.sale_kind == 'sold_on_first_sight']
        r['sofs_fills'] = len(sf); r['sofs_pnl'] = sf.pnl.sum(); r['sofs_max_win_h'] = ((sf.t_credit - sf.sale_sold_after) * 24).max()
        r['sofs_top_pnl'] = sf.pnl.max()
    if name == 'default':
        r['sofs_in_default'] = int((F.sale_kind == 'sold_on_first_sight').sum())
    tt = engine.totals(res)
    r['real_fung'] = round(tt[0]['realized']); r['real_eq'] = round(tt[1]['realized'])
    summ[name] = r
    print(name, r); 
    if len(d): print(d.head(10))
    res['fills'].to_pickle(f"fills_{name}.pkl"); res['buys'].to_pickle(f"buys_{name}.pkl")
