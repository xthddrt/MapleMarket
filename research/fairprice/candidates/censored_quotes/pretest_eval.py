"""Pre-test scoring for tuning (never touches the test window).

Uses events truncated at T_CUTOFF = T_END - 0.5. Tuning window W = [T_CUTOFF - 0.75, T_CUTOFF): sales scored
at t_known - 1 s if the key has >= 10 non-fat-finger sales known; 10-minute grid over the same window for
smoothness. fit() is run on the same truncated events (all pre-test), so fitted constants are in-sample
for the pre-test window, but nothing from the test window is seen.
"""
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/candidates/censored_quotes')
from data import load_events, T_CUTOFF, ONE_SECOND  # noqa: E402

W0 = T_CUTOFF - 0.75
JUMP = np.log10(1.05)
Z80 = norm.ppf(0.9)
_EV = {}


def pre_events():
    if 'pre' not in _EV:
        _EV['pre'] = load_events().truncate(T_CUTOFF)
    return _EV['pre']


def queries(ev):
    s = ev.sales[(ev.sales.t_known >= W0)].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    s = s[s.n_known >= 10]
    grid = W0 + np.arange(0, 0.75 * 144) / 144
    rows = []
    for k in ev.all_keys():
        n = ev.n_known_sales(k, grid)
        for i in np.flatnonzero(n >= 10):
            rows.append((k, i, grid[i]))
    G = pd.DataFrame(rows, columns=['key', 'k', 't'])
    return s, G


def score(f, verbose=False, fit=True):
    ev = pre_events()
    if 'Q' not in _EV:
        _EV['Q'] = queries(ev)
    s, G = _EV['Q']
    t0 = time.time()
    if fit:
        f.fit(ev, T_CUTOFF)
    f.prepare(ev)
    seg = ev.keys.set_index('key').segment
    fair_s = np.full(len(s), np.nan); sig_s = np.full(len(s), np.nan)
    for k, idx in s.groupby('key').indices.items():
        a, b = f.predict(k, s.t.values[idx])
        fair_s[idx], sig_s[idx] = a, b
    fair_g = np.full(len(G), np.nan); sig_g = np.full(len(G), np.nan)
    for k, idx in G.groupby('key').indices.items():
        a, b = f.predict(k, G.t.values[idx])
        fair_g[idx], sig_g[idx] = a, b
    e = s.lp.values - fair_s
    z = e / sig_s
    ok = np.isfinite(e)
    ae = np.abs(e[ok])
    lo, hi = fair_s - Z80 * sig_s, fair_s + Z80 * sig_s
    is80 = (hi - lo) + 10 * np.maximum(lo - s.lp.values, 0) + 10 * np.maximum(s.lp.values - hi, 0)
    pit = np.histogram(norm.cdf(z[ok]), bins=10, range=(0, 1))[0] / ok.sum()
    sg = s.segment.values
    out = {'n': int(ok.sum()), 'miss': int((~ok).sum()), 'medAE': np.median(ae), 'meanAE': ae.mean(),
           'medAE_seen': np.median(np.abs(e[ok & (s.seen.values == 1)])),
           'medAE_sofs': np.median(np.abs(e[ok & (s.seen.values == 0)])),
           'bias': e[ok].mean(), 'cov1': 100 * (np.abs(z[ok]) <= 1).mean(), 'cov2': 100 * (np.abs(z[ok]) <= 2).mean(),
           'IS80': np.nanmean(is80), 'pit_maxdev': 100 * np.abs(pit - 0.1).max(), 'med_sig': np.nanmedian(sig_s),
           'nx_bias': np.nanmean(e[sg == 'Cash/NX']), 'nx_medAE': np.nanmedian(np.abs(e[sg == 'Cash/NX']))}
    G = G.assign(f=fair_g, sg=sig_g).sort_values(['key', 'k'])
    d = G.groupby('key').f.diff().abs()
    kd = G.groupby('key').k.diff()
    ds = G.groupby('key').sg.diff().abs()
    pv = G.groupby('key').sg.shift(1)
    m = (kd == 1) & np.isfinite(d)
    st = G[m].assign(d=d[m], j=d[m] > JUMP, js=ds[m] > 0.1 * pv[m])
    per = st.groupby('key').agg(n=('d', 'size'), tv=('d', 'sum'), j=('j', 'sum'), js=('js', 'sum'))
    out.update({'p99': st.d.quantile(.99), 'p95': st.d.quantile(.95), 'tv12': (per.tv * 72 / per.n).median(),
                'jumps12': (per.j * 72 / per.n).mean(), 'max_step': st.d.max(),
                'sjumps12': (per.js * 72 / per.n).mean(), 'secs': time.time() - t0})
    if verbose:
        print(' '.join(f'{k}={v:.4g}' if isinstance(v, float) else f'{k}={v}' for k, v in out.items()))
    return out


if __name__ == '__main__':
    from cq_model import CensoredQuoteFair
    import json
    kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    f = CensoredQuoteFair(**kw)
    score(f, verbose=True)
    print(getattr(f, '_fit_diag', None))
