"""Hyperparameter sweep on PRE-TEST data only (pretest.py: validation = last 12 h before the test window).

    python sweep.py <stage>        writes sweeps/<stage>.csv
Each config is scored by pretest.score (accuracy, calibration, NX bias, 10-min grid smoothness).
"""
import json
import os
import sys
from multiprocessing import Pool

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BASE = dict(N0=20.0, h_min=1.0, h_max=48.0, H_rate=12.0, tau_in=0.75, b=0.03, p_q=0.20, h_q=3.0,
            tau_in_q=0.75, tau_out=0.75, lam_max=0.4, c_q=3.0, m_sig=2.0, p_sig=0.683, n0_sig=5.0,
            nx_index=True, nx_h=24.0, nx_mult=1.0)


def one(kw):
    import pretest
    from kernel_smoother import KernelSmoother
    try:
        r = pretest.score(KernelSmoother(**kw))
    except Exception as e:  # noqa: BLE001
        r = {'error': repr(e)}
    r = {k: (float(v) if hasattr(v, '__float__') else v) for k, v in r.items()}
    r['cfg'] = json.dumps({k: v for k, v in kw.items() if BASE.get(k) != v})
    return {**kw, **r}


def grid(stage):
    cf = []
    if stage == 'oat':                 # one at a time around BASE
        axes = {'N0': [5, 10, 40, 80], 'h_min': [0.25, 0.5, 2, 4], 'h_max': [12, 24, 96], 'tau_in': [0.25, 1.5, 3],
                'b': [0.01, 0.02, 0.05, 0.08], 'p_q': [0.1, 0.15, 0.25, 0.3, 0.4], 'h_q': [1, 1.5, 6, 12],
                'tau_in_q': [0.25, 1.5], 'tau_out': [0.25, 2], 'lam_max': [0, 0.2, 0.6, 0.8],
                'c_q': [0.5, 1, 6, 12], 'm_sig': [1, 4], 'n0_sig': [1, 20], 'p_sig': [0.6, 0.75],
                'nx_h': [12, 48], 'nx_mult': [0, 0.5, 1.5], 'H_rate': [6, 24]}
        cf.append(dict(BASE))
        for k, vs in axes.items():
            for v in vs:
                cf.append({**BASE, k: v})
    elif stage == 'joint':
        import itertools
        B = {**BASE, 'p_sig': 0.75, 'n0_sig': 10.0, 'c_q': 1.0}
        for N0, hmin, tin, pq, lam, hq, nxm in itertools.product([20, 40], [1, 3], [0.75, 1.5], [0.25, 0.3],
                                                                 [0.5, 0.7], [3, 6], [1.0, 1.5]):
            cf.append({**B, 'N0': N0, 'h_min': hmin, 'tau_in': tin, 'p_q': pq, 'lam_max': lam, 'h_q': hq,
                       'nx_mult': nxm})
    elif stage.startswith('json:'):
        cf = [{**BASE, **d} for d in json.loads(open(stage[5:]).read())]
    return cf


if __name__ == '__main__':
    stage = sys.argv[1]
    cfgs = grid(stage)
    os.makedirs(os.path.join(HERE, 'sweeps'), exist_ok=True)
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 6) as p:
        rows = p.map(one, cfgs, chunksize=1)
    name = os.path.splitext(os.path.basename(stage.split(':')[-1]))[0]
    D = pd.DataFrame(rows)
    D.to_csv(os.path.join(HERE, 'sweeps', f'{name}.csv'), index=False)
    cols = ['cfg', 'medAE_pct', 'meanAE', 'IS80', 'cov1', 'cov2', 'bias_mean', 'NX_bias', 'medAE_pct_seen',
            'jumps12', 'jumps12_busy', 'step_p99_busy', 'tv12', 'step_p99', 'max_step', 'sig_jumps12']
    pd.set_option('display.width', 250, 'display.max_rows', 200, 'display.max_colwidth', 40)
    print(D[[c for c in cols if c in D]].round(4).to_string())
