import sys, math, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data()
s, ev = d['sales'], d['ev']
T_START, T_END = engine.T_START, engine.T_END
# --- fat finger independent recompute: universe rows only, stable sort by (t_seen,id), price_each
su = s[s.universe.notna()].sort_values(['t_seen','id'], kind='mergesort')
flag = {}
hist = {}
for i, k, p in zip(su.id, su.key, su.price_each):
    h = hist.setdefault(k, [])
    x = math.log10(max(p,1e-3))
    if len(h) >= 3 and abs(x - np.median(h)) > 1: flag[i] = True
    else: flag[i] = False; h.append(x)
mine = pd.Series(flag)
eng = su.set_index('id').fat_finger
print('fat-finger flags mine', int(mine.sum()), 'engine', int(eng.sum()), 'disagree', int((mine != eng.reindex(mine.index)).sum()))
# --- buys recompute
tr = pd.read_csv('outputs/trades_default.csv', dtype={'key': str})
b = tr[tr.event=='buy'].copy()
st = ev.drop_duplicates('scan_id').set_index('scan_id').t
b['t'] = b.scan_id.astype(int).map(st).values
clean = su[~su.fat_finger]
cs = {k: g for k, g in clean.groupby('key')}
alls = {k: g for k, g in su.groupby('key')}
bk = ev[ev.universe.notna() & (ev.liftable==1) & ~ev.placeholder]
bks = {k: g for k, g in bk.groupby('key')}
bad = []
kfat = 0
for r in b.itertuples():
    g = cs[r.key]; h = g[g.t_seen < r.t]
    lp = np.log10(h.price_each.values)
    n = len(lp)
    na = (alls[r.key].t_seen < r.t).sum()
    if na != n: kfat += 1
    S = np.median(lp[-20:]); med = np.median(lp); kk = lp[np.abs(lp-med) <= math.log10(3)]
    sd = kk.std(ddof=1) if len(kk) >= 2 else 0.03
    sig = max(sd, 0.03)*math.sqrt(1+1/n)
    lifted = set(b[(b.key==r.key) & (b.t < r.t)].lineage_id)
    e = bks[r.key]
    e = e[(e.t < r.t) & ~(e.valid_until_hard <= r.t) & ((r.t - e.t)*24 <= 3) & ~e.lineage_id.isin(lifted)]
    Q = np.quantile(np.log10(e.price_each.values), 0.2) if len(e) >= 3 else None
    fl = 0.6*S + 0.4*Q if Q is not None else S
    fair = 10**fl
    thr = fair*10**(-sig)
    ce = e[e.channel == r.ch]
    cmin = ce.price_each.min() if len(ce) else None
    tgt = fair*10**(0.5*sig)
    if cmin is not None: tgt = min(tgt, cmin-1)
    planned = math.ceil(tgt - 1e-9)
    ok = (n >= 10) and (r.price_each <= thr*(1+1e-12)) and (0.97*planned > r.price_each)
    if not (abs(fair - r.fair) < 1e-6*fair and abs(sig - r.sigma) < 1e-9 and planned == r.planned_ask and ok and n == r.n_sales):
        bad.append((r.lot_id, fair, r.fair, sig, r.sigma, planned, r.planned_ask, n, r.n_sales, ok))
print('buys', len(b), 'mismatches', len(bad)); print(bad[:10])
print('buys where fat-finger-inclusive count differs', kfat)
# snipe check
print('snipe mismatch', int(((b.price_each < 0.25*b.fair) != b.snipe.astype(bool)).sum()))
# floor
print('floor mismatch', float((b.floor - (b.price_each/0.97+1)).abs().max()))
# rounding band: planned < ceil(floor)
rb = b[b.planned_ask < np.ceil(b.floor - 1e-9)]
print('rounding-band buys', len(rb), rb.universe.value_counts().to_dict(), 'lot pnl', rb.lot_pnl.sum())
# universe filters on trades
iid = b.key.str.split('|').str[0].astype(int)
print('recharge buys', int((iid//10000).isin([207,233]).sum()))
