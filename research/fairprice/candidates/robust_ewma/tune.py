"""Pre-test validation for robust_ewma (never touches the test window).

Data: events truncated at T_CUTOFF (= T_END - 0.5). fit() is called on events truncated at V_LO (VAL_DAYS,
default 0.5, before T_CUTOFF), so the fitted constants (SOFS offset, quote offset, m0, k_sig) never see the
validation window either; then the validation window V = [V_LO, V_LO + 0.5) is scored like the
harness: every sale with >= 10 known non-fat-finger sales at seen_at - 1 s, and a 10-minute grid for smoothness.

    $PY tune.py                         # default config
    $PY tune.py one BASE_JSON           # one config
    $PY tune.py GRID_JSON [BASE_JSON]   # a list of configs, each on top of BASE_JSON
    $PY tune.py baselines               # the harness's baselines
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, T_CUTOFF, ONE_SECOND  # noqa: E402
from model import RobustEWMA  # noqa: E402

V_LO = T_CUTOFF - float(os.environ.get('VAL_DAYS', '0.5'))
V_HI = V_LO + 0.5
Z80 = norm.ppf(0.9)
JUMP = np.log10(1.05)

_EV = {}


def events():
    if not _EV:
        ev = load_events()
        _EV['pre'] = ev.truncate(T_CUTOFF)
        _EV['fit'] = _EV['pre'].truncate(V_LO)
        pre = _EV['pre']
        s = pre.sales[(pre.sales.t_known >= V_LO) & (pre.sales.t_known < V_HI)].copy()
        s['t'] = s.t_known - ONE_SECOND
        s['n'] = 0
        for k, g in s.groupby('key'):
            s.loc[g.index, 'n'] = pre.n_known_sales(k, g.t.values)
        _EV['sales'] = s[s.n >= 10].reset_index(drop=True)
        grid = V_LO + np.arange(73) / 144
        rows = []
        for k in pre.all_keys():
            n = pre.n_known_sales(k, grid)
            for i in np.flatnonzero(n >= 10):
                rows.append((k, i, grid[i]))
        _EV['grid'] = pd.DataFrame(rows, columns=['key', 'k', 't'])
    return _EV


def score(model, verbose=False):
    E = events()
    t0 = time.time()
    model.fit(E['fit'], V_LO)
    model.prepare(E['pre'])
    S, G = E['sales'], E['grid']
    fs, ss = np.empty(len(S)), np.empty(len(S))
    for k, g in S.groupby('key'):
        o = np.argsort(g.t.values, kind='stable')
        f, sg = model.predict(k, g.t.values[o])
        fs[g.index.values[o]] = f
        ss[g.index.values[o]] = sg
    fg, sgg = np.empty(len(G)), np.empty(len(G))
    for k, g in G.groupby('key'):
        f, sg = model.predict(k, g.t.values)
        fg[g.index.values] = f
        sgg[g.index.values] = sg
    e = S.lp.values - fs
    z = e / ss
    ae = np.abs(e)
    lo, hi = fs - Z80 * ss, fs + Z80 * ss
    is80 = (hi - lo) + 10 * np.maximum(lo - S.lp.values, 0) + 10 * np.maximum(S.lp.values - hi, 0)
    pit = np.histogram(norm.cdf(z[np.isfinite(z)]), bins=10, range=(0, 1))[0] / np.isfinite(z).sum()
    seen = S.seen.values == 1
    nx = S.segment.values == 'Cash/NX'
    Gd = G.assign(f=fg, s=sgg).sort_values(['key', 'k'])
    d = Gd.groupby('key').f.diff().abs()
    kd = Gd.groupby('key').k.diff()
    okd = (kd == 1) & np.isfinite(d)
    st = Gd.assign(d=d)[okd]
    per = st.groupby('key').agg(n=('d', 'size'), tv=('d', 'sum'), j=('d', lambda x: (x > JUMP).sum()))
    ds = Gd.groupby('key').s.diff().abs()
    sp = Gd.groupby('key').s.shift(1)
    sj = (ds > 0.1 * sp)[okd]
    r = {'n': len(S), 'missing': int((~np.isfinite(fs)).sum()),
         'medAE%': 100 * (10 ** np.nanmedian(ae) - 1), 'medAE_seen%': 100 * (10 ** np.nanmedian(ae[seen]) - 1),
         'medAE_sofs%': 100 * (10 ** np.nanmedian(ae[~seen]) - 1), 'meanAE': np.nanmean(ae),
         'bias': np.nanmean(e), 'cov1': 100 * np.nanmean(np.abs(z) <= 1), 'cov2': 100 * np.nanmean(np.abs(z) <= 2),
         'IS80': np.nanmean(is80), 'pit_maxdev': 100 * np.abs(pit - 0.1).max(), 'med_sigma': np.nanmedian(ss),
         'nx_bias': np.nanmean(e[nx]), 'nx_medAE%': 100 * (10 ** np.nanmedian(ae[nx]) - 1),
         'step_p99': st.d.quantile(0.99), 'tv12': (per.tv * 72 / per.n).median(),
         'jumps12': (per.j * 72 / per.n).mean(), 'max_step': st.d.max(),
         'sig_jumps12': (sj.groupby(st.key).sum() * 72 / per.n).mean(),
         'sec': time.time() - t0}
    if verbose:
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
        if hasattr(model, 'p'):
            print('fitted:', {k: round(model.p[k], 4) for k in ('off_sofs', 'm0', 'dq', 'k_sig')})
    return r


def sweep(base, grid, label):
    rows = []
    for kw in grid:
        p = dict(base)
        p.update(kw)
        r = score(RobustEWMA(**p))
        rows.append({**kw, **r})
        print(label, kw, {k: round(r[k], 4) for k in ('medAE%', 'medAE_seen%', 'meanAE', 'bias', 'cov1', 'cov2',
                                                     'IS80', 'nx_bias', 'step_p99', 'jumps12', 'tv12',
                                                     'sig_jumps12')}, flush=True)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    base = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    if len(sys.argv) > 1 and sys.argv[1] == 'one':
        score(RobustEWMA(**base), verbose=True)
    elif len(sys.argv) > 1 and sys.argv[1] != 'baselines':
        grid = json.loads(sys.argv[1])
        sweep(base, grid, 'sweep')
    elif len(sys.argv) > 1 and sys.argv[1] == 'baselines':
        import baselines
        for c in baselines.BASELINES:
            print(c.name)
            score(c(), verbose=True)
    else:
        score(RobustEWMA(), verbose=True)
