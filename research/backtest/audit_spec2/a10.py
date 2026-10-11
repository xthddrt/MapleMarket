import sys, math, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data(); ev = d['ev']; s = d['sales']; T_END = engine.T_END
it = pd.read_csv('outputs/items_default.csv', dtype={'key': str})
tr = pd.read_csv('outputs/trades_default.csv', dtype={'key': str})
b = tr[tr.event=='buy']; f = tr[tr.event=='fill']
st = ev.drop_duplicates('scan_id').set_index('scan_id').t
b = b.assign(t=b.scan_id.astype(int).map(st).values)
su = s[s.universe.notna()]; clean = su[~su.fat_finger]
bk = ev[ev.universe.notna() & (ev.liftable==1) & ~ev.placeholder]
bad = 0; n = 0
for r in it[it.buys > 0].itertuples():
    g = clean[(clean.key==r.key) & (clean.t_seen < T_END)].sort_values(['t_seen','id'])
    lp = np.log10(g.price_each.values); nn = len(lp)
    S = np.median(lp[-20:]); med = np.median(lp); kk = lp[np.abs(lp-med) <= math.log10(3)]
    sig = max(kk.std(ddof=1) if len(kk)>=2 else 0.03, 0.03)*math.sqrt(1+1/nn)
    lifted = set(b[b.key==r.key].lineage_id)
    e = bk[(bk.key==r.key) & (bk.t < T_END) & ~(bk.valid_until_hard <= T_END) & ((T_END-bk.t)*24 <= 3) & ~bk.lineage_id.isin(lifted)]
    Q = np.quantile(np.log10(e.price_each.values), 0.2) if len(e) >= 3 else None
    fair = 10**(0.6*S+0.4*Q) if Q is not None else 10**S
    mark = 0.97*fair*10**(-sig)
    real = f[f.key==r.key].pnl.sum()
    sold = f[f.key==r.key].units.sum(); bought = b[b.key==r.key].units.sum()
    left_c = (b[b.key==r.key].units*b[b.key==r.key].price_each).sum() - (f[f.key==r.key].units*f[f.key==r.key].cost_each).sum()
    net = real + (bought-sold)*mark - left_c
    n += 1
    if abs(net - r.net) > 0.01 + 1e-6*abs(net) or abs(mark - r.mark_per_unit_end) > 1e-3: bad += 1; print(r.key, net, r.net, mark, r.mark_per_unit_end)
print('items checked', n, 'bad', bad)
# realized formula per fill
print('fill pnl formula ok', bool(np.allclose(f.pnl, f.units*(0.97*f.ask - f.cost_each))))
# ex snipes / tape_sales_filled / sell_through spot
x = it[it.buys>0]
print('sell_through ok', bool(np.allclose(x.sell_through, x.units_sold/x.units_bought)))
ts = f.groupby('key').sale_id.nunique()
print('tape_sales_filled ok', bool((x.set_index('key').tape_sales_filled.reindex(ts.index) == ts).all()))
