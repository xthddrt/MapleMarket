"""Bandwidth trade-off curve: smoothness vs accuracy vs NX tracking, for variants of the kernel smoother.

    python tradeoff.py pretest     # choice data (validation = last 12 h before the test window)
    python tradeoff.py test        # same variants on the test window, for illustration only (no choice made here)

Writes tradeoff_<which>.csv next to this file. Uses the harness's metric functions; on 'test' it does not write
into harness/outputs (only the reported variants are scored there with evaluate.py and the audit).
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')

V1 = dict(N0=40, h_min=3, tau_in=1.5, p_q=0.25, lam_max=0.5, h_q=6, c_q=1, p_sig=0.75, n0_sig=10, nx_index=True)
VARIANTS = {
    'v1 (chosen)': V1,
    'v1 no NX drift': {**V1, 'nx_index': False},
    'v1 no quotes': {**V1, 'lam_max': 0.0},
    'fixed h=2h': {**V1, 'h_min': 2, 'h_max': 2},
    'fixed h=6h': {**V1, 'h_min': 6, 'h_max': 6},
    'fixed h=12h': {**V1, 'h_min': 12, 'h_max': 12},
    'fixed h=24h': {**V1, 'h_min': 24, 'h_max': 24},
    'fixed h=6h no NX': {**V1, 'h_min': 6, 'h_max': 6, 'nx_index': False},
    'fixed h=24h no NX': {**V1, 'h_min': 24, 'h_max': 24, 'nx_index': False},
    'adaptive N0=10 h_min=1': {**V1, 'N0': 10, 'h_min': 1},
    'adaptive N0=20 h_min=1': {**V1, 'N0': 20, 'h_min': 1},
    'adaptive N0=40 h_min=1': {**V1, 'N0': 40, 'h_min': 1},
    'adaptive N0=80 h_min=3': {**V1, 'N0': 80},
    'adaptive N0=40 h_min=6': {**V1, 'h_min': 6},
    'v1 tau_in=0.1h (no ramp)': {**V1, 'tau_in': 0.1, 'tau_in_q': 0.1, 'tau_out': 0.1},
    'v1 b=0.005 (~hard median)': {**V1, 'b': 0.005},
}


def _test_score(kw):
    import evaluate as E
    from data import load_events, T_CUTOFF
    from kernel_smoother import KernelSmoother
    ev = load_events()
    Q = E.build_queries(ev)
    f = KernelSmoother(**kw).fit(ev.truncate(T_CUTOFF), T_CUTOFF).prepare(ev)
    P, rt = E.run_forecaster(f, ev, Q['flat'], verbose=False)
    S = E._sale_table(Q, P, 'lognormal')
    S = S[~S.missing]
    a = E._acc_cal(S)
    r = {k: a[k] for k in ('medAE_pct', 'meanAE', 'bias_mean', 'cov1', 'cov2', 'IS80', 'pit_maxdev', 'med_sigma')}
    nx = S[S.segment == 'Cash/NX']
    r['NX_bias'] = nx.e.mean()
    for b in range(4):
        r[f'NX_b{b}'] = nx[nx.block == b].e.mean()
    G = Q['grid'].merge(P, on=['key', 't'], how='left')
    sf, _ = E._smooth(G, 'fair_log10')
    ss, _ = E._smooth(G, 'sigma_log10', rel=True)
    r.update({'jumps12': sf['jumps12_mean'], 'tv12': sf['tv12_med'], 'step_p99': sf['step_p99'],
              'max_step': sf['max_step'], 'sig_jumps12': ss['jumps12_mean'], 'kappa': f.kappa})
    return r


def one(args):
    which, label, kw = args
    if which == 'pretest':
        import pretest
        from kernel_smoother import KernelSmoother
        r = pretest.score(KernelSmoother(**kw))
    else:
        r = _test_score(kw)
    return {'variant': label, **{k: float(v) for k, v in r.items()}, 'cfg': json.dumps(kw)}


if __name__ == '__main__':
    which = sys.argv[1]
    jobs = [(which, k, v) for k, v in VARIANTS.items()]
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 6) as p:
        rows = p.map(one, jobs, chunksize=1)
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(HERE, f'tradeoff_{which}.csv'), index=False)
    cols = ['variant', 'medAE_pct', 'meanAE', 'IS80', 'cov1', 'cov2', 'bias_mean', 'NX_bias', 'NX_b0', 'NX_b3',
            'jumps12', 'tv12', 'step_p99', 'max_step', 'sig_jumps12']
    pd.set_option('display.width', 250)
    print(D[[c for c in cols if c in D]].round(4).to_string())
