import sys, math, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data()
s, ev = d['sales'], d['ev']
T_START, T_END = engine.T_START, engine.T_END
res = engine.run(d, dict(record=True))
b, f, ep = res['buys'], res['fills'], res['epochs']
su = s[s.universe.notna()].sort_values(['t_seen','id'], kind='mergesort')
clean = su[~su.fat_finger]; cs = {k: g for k, g in clean.groupby('key')}
bk = ev[ev.universe.notna() & (ev.liftable==1) & ~ev.placeholder]; bks = {k: g for k, g in bk.groupby('key')}
lots = b.set_index('lot_id')
bad = []; spacing_bad = 0
for lid, g in ep.groupby('lot_id'):
    L = lots.loc[lid]
    st = g.start.values
    if abs(st[0] - (L.t + 30/1440)) > 1e-9: spacing_bad += 1
    if len(st) > 1 and np.abs(np.diff(st) - 120/1440).max() > 1e-9: spacing_bad += 1
    if st[-1] >= T_END or (st[-1] + 120/1440 < T_END - 1e-9 and g.remaining_at_start.iloc[-1] > 0 and False): spacing_bad += 1
for r in ep.itertuples():
    L = lots.loc[r.lot_id]
    t = r.start
    g = cs[r.key]; lp = np.log10(g[g.t_seen < t].price_each.values); n = len(lp)
    S = np.median(lp[-20:]); med = np.median(lp); kk = lp[np.abs(lp-med) <= math.log10(3)]
    sig = max(kk.std(ddof=1) if len(kk)>=2 else 0.03, 0.03)*math.sqrt(1+1/n)
    lifted = set(b[(b.key==r.key) & (b.t < t)].lineage_id)
    e = bks[r.key]; e = e[(e.t < t) & ~(e.valid_until_hard <= t) & ((t-e.t)*24 <= 3) & ~e.lineage_id.isin(lifted)]
    Q = np.quantile(np.log10(e.price_each.values), 0.2) if len(e) >= 3 else None
    fair = 10**(0.6*S+0.4*Q) if Q is not None else 10**S
    ce = e[e.channel == L.ch]; cmin = ce.price_each.min() if len(ce) else None
    tgt = fair*10**(0.5*sig)
    if cmin is not None: tgt = min(tgt, cmin-1)
    ask = math.ceil(max(L.floor, tgt) - 1e-9)
    qa = ce[ce.price_each <= ask + 1e-9].qty_items.sum()
    if not (abs(fair-r.fair) < 1e-6*fair and ask == r.ask and abs(qa - r.q_ahead) < 1e-9):
        bad.append((r.lot_id, r.epoch, fair, r.fair, ask, r.ask, qa, r.q_ahead))
print('epochs', len(ep), 'mismatch', len(bad), bad[:5], 'spacing_bad', spacing_bad)
print('epochs with ask >= scope_min', int((ep.scope_min.notna() & (ep.ask >= ep.scope_min) ).sum()), 'of which floor-bound', int((ep.scope_min.notna() & (ep.ask >= ep.scope_min) & (ep.ask == np.ceil(ep.floor-1e-9))).sum()))
print('q_ahead>0 epochs', int((ep.q_ahead>0).sum()))
# lots never listed (t_buy+30 >= T_END)
nl = b[~b.lot_id.isin(ep.lot_id)]
print('lots never listed', len(nl), 'max t_buy+30 - T_END (min)', ((nl.t + 30/1440 - T_END)*1440).min() if len(nl) else None)
# fill timing check: each fill's sale mid within its epoch
ff = f.merge(ep[['lot_id','epoch','start']], on=['lot_id','epoch'])
nxt = ep[['lot_id','epoch','start']].assign(epoch=lambda x: x.epoch-1).rename(columns={'start':'next_start'})
ff = ff.merge(nxt, on=['lot_id','epoch'], how='left')
print('fills with mid outside epoch', int(((ff.sale_mid < ff.start - 1e-9) | (ff.sale_mid >= ff.next_start.fillna(np.inf) + 1e-9)).sum()))
# tape: fills only from sold/partial, not displaced fully, by kind
print('fill sale kinds', f.sale_kind.value_counts().to_dict())
# channel
print('fills cross-channel', int((f.sale_ch.values != lots.loc[f.lot_id,'ch'].values).sum()))
# fat-finger sales that filled
ffid = set(s[s.fat_finger].id)
print('fat-finger fills', int(f.sale_id.isin(ffid).sum()))
