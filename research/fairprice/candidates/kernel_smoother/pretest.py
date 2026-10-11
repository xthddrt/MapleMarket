"""Pre-test validation for hyperparameter choice (never touches the test window).

Events are truncated at T_CUTOFF (= test start). The validation window is V = [T_CUTOFF - 0.5, T_CUTOFF), the last
12 h before the test, scored with the harness's own metric functions: every sale in V with >= 10 earlier
non-fat-finger sales at t_known - 1 s; a 10-minute grid over V for the eligible keys.
Fitting (s0, kappa) uses the window before V (fit(ev.truncate(V_START), V_START)), so V is out of sample.
"""
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/candidates/kernel_smoother')
from data import load_events, T_CUTOFF, ONE_SECOND  # noqa: E402
import evaluate as E  # noqa: E402

V_END = T_CUTOFF
V_START = T_CUTOFF - 0.5

_EV = {}


def events():
    if 'pre' not in _EV:
        ev = load_events()
        _EV['pre'] = ev.truncate(V_END)
        _EV['fit'] = ev.truncate(V_START)
        _EV['Q'] = _queries(_EV['pre'])
    return _EV['pre'], _EV['fit'], _EV['Q']


def _queries(ev):
    s = ev.sales[(ev.sales.t_known >= V_START) & (ev.sales.t_known < V_END)].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    sq = s[s.n_known >= 10].copy()
    sq['block'] = np.clip(((sq.t_known - V_START) / 0.125).astype(int), 0, 3)
    grid_t = V_START + np.arange(72) * E.GRID_STEP
    rows = []
    for k in ev.all_keys():
        n = ev.n_known_sales(k, grid_t)
        for i in np.flatnonzero(n >= 10):
            rows.append((k, int(i), grid_t[i]))
    gq = pd.DataFrame(rows, columns=['key', 'k', 't'])
    gq['segment'] = gq.key.map(ev.keys.set_index('key').segment)
    flat = pd.concat([sq[['key', 't']], gq[['key', 't']]]).drop_duplicates().sort_values(['key', 't'])
    nv = sq.groupby('key').size()
    busy = set(nv[nv >= 30].index)              # keys with >= 30 validation sales (~2.5+/h): test-like activity
    return {'sales': sq.reset_index(drop=True), 'grid': gq, 'flat': flat.reset_index(drop=True), 'busy': busy}


def score(f, verbose=False):
    ev, evf, Q = events()
    t0 = time.time()
    f.fit(evf, V_START)
    f.prepare(ev)
    P, rt = E.run_forecaster(f, ev, Q['flat'], verbose=False)
    S = E._sale_table(Q, P, 'lognormal')
    S = S[~S.missing]
    r = {}
    a = E._acc_cal(S)
    r.update({k: a[k] for k in ('medAE_pct', 'meanAE', 'bias_mean', 'cov1', 'cov2', 'IS80', 'pit_maxdev', 'med_sigma')})
    for kind, d in (('seen', S[S.seen == 1]), ('sofs', S[S.seen == 0])):
        r[f'medAE_pct_{kind}'] = E._acc_cal(d)['medAE_pct']
    nx = S[S.segment == 'Cash/NX']
    r['NX_bias'] = nx.e.mean()
    r['NX_bias_b3'] = nx[nx.block == 3].e.mean()
    G = Q['grid'].merge(P, on=['key', 't'], how='left')
    sf, _ = E._smooth(G, 'fair_log10')
    ss, _ = E._smooth(G, 'sigma_log10', rel=True)
    busy = Q['busy']
    sb, _ = E._smooth(G[G.key.isin(busy)], 'fair_log10')
    r['jumps12_busy'] = sb['jumps12_mean']
    r['step_p99_busy'] = sb['step_p99']
    r.update({'jumps12': sf['jumps12_mean'], 'tv12': sf['tv12_med'], 'step_p99': sf['step_p99'],
              'max_step': sf['max_step'], 'sig_jumps12': ss['jumps12_mean'], 'kappa': getattr(f, 'kappa', np.nan),
              'n': len(S), 'sec': round(time.time() - t0, 1)})
    if verbose:
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    return r
