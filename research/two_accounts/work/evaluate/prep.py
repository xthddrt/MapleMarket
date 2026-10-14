"""Evaluator data prep (traded set only). Writes prep.pkl:
 - traded set: buy_ids scrolls 2040000-2049999 + buy_ids NX minus the server's untradable labels
 - deals: deals.pkl (first reading <= 0.80 fair) of traded items with >= 10 known sales, from 2026-10-10 06:00Z, with
   the machine that saw them (phase-1 deals_mapped) and the number of PCs scraping in that clock hour (crawls)
 - per deal: ratio table of its fair path relative to its group's traded-only index (30-min steps, 72 h)
 - sale physics per time segment (mesos_filter.rates estimator on traded readings in that segment) and pooled
Run: .venv/bin/python -B prep.py"""
import sys, os, json, math, sqlite3
sys.dont_write_bytecode = True
import numpy as np, pandas as pd
E = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(E)
REPO = '/Users/sallyliu/MapleMarket'
sys.path.insert(0, REPO)
import trade_items  # noqa
O = REPO + '/research/optimize/mesos_filter_out/'
STACK_BUCKETS = [(1, 1), (2, 2), (3, 4), (5, 9)]
T0 = pd.Timestamp('2026-10-10T06:00Z')
SEG_SPLIT = pd.Timestamp('2026-10-12T04:00Z')


def jd2ts(t):
    return pd.to_datetime((np.asarray(t) - 2440587.5) * 86400, unit='s', utc=True)


def _pfit(x, y, h):
    a, b = math.log(max(y.sum(), 0.5) / h.sum()), 0.0
    X = np.column_stack([np.ones_like(x), x])
    for _ in range(50):
        mu = h * np.exp(a + b * x); g = X.T @ (y - mu); Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(2)
        st = np.linalg.solve(Hm, g); a, b = a + st[0], b + st[1]
        if np.abs(st).max() < 1e-8: break
    return a, b


def est(rd):
    """mesos_filter.rates' point estimator: piece purchase rate at fair; stack buckets; R(s) = R1 s^gamma."""
    near = rd[(rd.r >= 0.85) & (rd.r <= 1.15)].copy(); near['x'] = np.log(near.r)
    out = {}
    pc = near[~near.stackable]
    a, b = _pfit(pc.x.values, pc.purchase.values.astype(float), pc.hours.values)
    out['piece_rate'] = math.exp(a)
    st = near[near.stackable]; w = []; s_ = []; u_ = []; rates_ = []; ns = []
    for lo, hi in STACK_BUCKETS:
        q = st[(st.qty_items >= lo) & (st.qty_items <= hi)]
        a, _ = _pfit(q.x.values, q.purchase.values.astype(float), q.hours.values)
        au, _ = _pfit(q.x.values, q.units_sold.values.astype(float), q.hours.values)
        rates_.append(math.exp(a)); u_.append(24 * math.exp(au)); s_.append(float(np.average(q.qty_items, weights=q.hours)))
        w.append(q.hours.sum()); ns.append(len(q))
    g, a = np.polyfit(np.log(s_), np.log(u_), 1, w=np.sqrt(w))
    out['R1'], out['gamma'] = float(np.exp(a)), float(g)
    out['st_rate'] = float(np.average(rates_, weights=ns))
    out['n_piece'] = int(len(pc)); out['n_stack_buckets'] = ns
    return out


def physics(o, slow=1.2):
    h_piece = slow / o['piece_rate']
    R = lambda s: o['R1'] * min(float(s), 9.0) ** o['gamma'] / slow
    st_rate = o['st_rate'] / slow
    kq = [0.0, 0.0] + [min(1.0, max(0.0, (R(s) / (24 * st_rate) - 1) / (s - 1))) for s in range(2, 101)]
    H = [0.0] + [24.0 * s / R(s) for s in range(1, 101)]
    return dict(h_piece=h_piece, st_rate=st_rate, kq=kq, H=H, h_sc1=1.0 / st_rate, R1=o['R1'], gamma=o['gamma'],
                n_piece=o['n_piece'], n_stack=o['n_stack_buckets'])


def traded():
    db = sqlite3.connect(f'file:{REPO}/central/research.db?mode=ro', uri=True)
    ids = trade_items.buy_ids(db)
    lab = json.load(open(os.path.join(W, 'design_sim', 'nx_trade.json')))['labels']   # GET /api/nx_trade (phase 2 read)
    unt = {int(k) for k, v in lab.items() if v.get('untradable')}
    sc = {i for i, k in ids.items() if k == 'stat scroll' and 2040000 <= i <= 2049999}
    nx = {i for i, k in ids.items() if k == 'NX' and i not in unt}
    kinds = pd.Series(list(ids.values())).value_counts().to_dict()
    return {str(i) for i in sc}, {str(i) for i in nx}, unt, kinds, {u: lab[str(u)].get('name') for u in unt}


def main():
    sc, nx, unt, kinds, unt_names = traded()
    print('buy_ids kinds', kinds)
    print(f'traded set: {len(sc)} scrolls, {len(nx)} NX; untradable removed {len(unt)}: {sorted(unt_names.values())}')
    dm = pd.read_pickle(W + '/ops_measure/deals_mapped.pkl')
    dall = dm[dm.ts >= T0]
    d = dall[dall.key.isin(sc | nx) & (dall.n_sales >= 10)].copy()
    print(f'deals from 10-10 06Z: {len(dall)}; traded with >=10 sales: {len(d)}; '
          f'removed non-traded scroll {int((dall.grp == "stat scroll").sum() - dall.key.isin(sc).sum())}, '
          f'untradable NX {int(dall.key.isin({str(u) for u in unt}).sum())}')
    d['kind'] = np.where(d.key.isin(sc), 'scroll', 'nx')
    print(d.groupby('kind').agg(n=('key', 'size'), items=('key', 'nunique'), med_r=('r', 'median'),
                                cost=('price_each', 'sum'), units=('qty_items', 'sum')))
    # ---- scraping PCs per clock hour (crawl time >= 0.5 h of that hour counts the machine as scraping)
    cr = pd.read_pickle(W + '/ops_measure/crawls.pkl')
    cr = cr[cr.b.notna() & cr.machine.notna() & (cr.a >= T0 - pd.Timedelta('1h'))]
    t_last = jd2ts([d.t.max()])[0]
    hrs = pd.date_range(T0, t_last.ceil('h'), freq='h')
    act = pd.DataFrame(0.0, index=hrs, columns=sorted(cr.machine.unique()))
    for r in cr.itertuples():
        h = r.a.floor('h')
        while h < r.b:
            lo, hi = max(r.a, h), min(r.b, h + pd.Timedelta('1h'))
            if h in act.index and hi > lo: act.loc[h, r.machine] += (hi - lo).total_seconds() / 3600
            h += pd.Timedelta('1h')
    on = act >= 0.5
    n = on.sum(axis=1)
    d['hour'] = d.ts.dt.floor('h')
    d['n_hist'] = d.hour.map(n).fillna(0).astype(int)
    cnt = d.groupby('hour').size().reindex(hrs, fill_value=0)
    tab = pd.DataFrame({'hours': n.value_counts().sort_index(), 'deals_per_h': cnt.groupby(n).mean(),
                        'deals': cnt.groupby(n).sum()})
    for seg, (a, b) in {'A': (T0, SEG_SPLIT), 'B': (SEG_SPLIT, hrs[-1] + pd.Timedelta('1h'))}.items():
        m = (hrs >= a) & (hrs < b)
        tab[f'hours_{seg}'] = n[m].value_counts().sort_index()
        tab[f'deals_per_h_{seg}'] = cnt[m].groupby(n[m]).mean()
    print('traded deals per clock hour by PCs scraping that hour'); print(tab.round(2))
    # ---- fair paths relative to the traded-only group index
    fg = pd.read_pickle(O + 'fair_grid.pkl')
    grid, F = fg['grid'], fg['fair']
    def index_of(ks):
        L = np.vstack([F[k] - F[k][-1] for k in ks])
        with np.errstate(all='ignore'): ix = np.nanmean(L, axis=0)
        first = int(np.argmax(np.isfinite(ix))); ix[:first] = ix[first]
        return pd.Series(ix).ffill().values
    idx = {'scroll': index_of([k for k in F if k in sc]), 'nx': index_of([k for k in F if k in nx])}
    NR = 145
    ratio = np.ones((len(d), NR))
    for j, r in enumerate(d.itertuples()):
        f = F[r.key]; ix = idx[r.kind]
        i0 = min(max(int(np.searchsorted(grid, r.t, side='right')) - 1, 0), len(grid) - 1)
        ii = np.minimum(i0 + np.arange(NR), len(grid) - 1)
        lr = (f[ii] - f[i0]) - (ix[ii] - ix[i0])
        ratio[j] = 10 ** np.where(np.isfinite(lr), lr, 0.0)
    gi = lambda t: min(max(int(np.searchsorted(grid, t, side='right')) - 1, 0), len(grid) - 1)
    tA, tB = (T0.value / 1e9) / 86400 + 2440587.5, (SEG_SPLIT.value / 1e9) / 86400 + 2440587.5
    for k in idx:
        print(f'traded {k} index: x{10 ** (idx[k][gi(d.t.max())] - idx[k][gi(tA)]):.2f} over the window, '
              f'segment A x{10 ** (idx[k][gi(tB)] - idx[k][gi(tA)]):.2f}')
    # ---- sale physics on traded readings
    rd = pd.read_pickle(O + 'readings.pkl')
    rd = rd[rd.key.isin(sc | nx)]
    rts = jd2ts(rd.t.values)
    phys = {}
    DAYS = [pd.Timestamp(x) for x in ('2026-10-10T06:00Z', '2026-10-11T06:00Z', '2026-10-12T06:00Z', '2026-10-13T06:00Z', '2026-10-15T00:00Z')]
    wins = {'pooled': np.ones(len(rd), bool), 'A': (rts >= T0) & (rts < SEG_SPLIT), 'B': rts >= SEG_SPLIT}
    for i in range(4):
        wins[f'D{i + 1}'] = (rts >= DAYS[i]) & (rts < DAYS[i + 1])
    for name, m in wins.items():
        o = est(rd[m]); p = physics(o); phys[name] = p
        print(f'physics {name}: h_piece {p["h_piece"]:.2f} h, single-scroll {p["h_sc1"]:.2f} h, H1/3/4/9 '
              f'{[round(p["H"][s], 2) for s in (1, 3, 4, 9)]}, R1 {o["R1"]:.2f}/d gamma {o["gamma"]:.3f}, '
              f'n piece {o["n_piece"]:,} stack {o["n_stack_buckets"]}')
    pd.to_pickle(dict(deals=d.reset_index(drop=True), ratio=ratio, hours=n, phys=phys, tab=tab,
                      traded=dict(sc=sorted(sc), nx=sorted(nx), unt=sorted(unt))), E + '/prep.pkl')


if __name__ == '__main__':
    main()
