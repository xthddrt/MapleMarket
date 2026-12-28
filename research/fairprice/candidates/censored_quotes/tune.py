"""Parallel hyperparameter grid on the PRE-TEST window only (pretest_eval.score).

    python tune.py core|trend|sigma|outcomes|asks [BASE_JSON]   -> tune_<stage>.csv
"""
import itertools
import json
import os
import sys
from multiprocessing import Pool

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def run_one(kw):
    import pretest_eval as pe
    from cq_model import CensoredQuoteFair
    try:
        r = pe.score(CensoredQuoteFair(**kw))
    except Exception as e:  # noqa
        r = {'error': repr(e)}
    r['kw'] = json.dumps(kw, sort_keys=True)
    return r


def grid(stage, base):
    out = []
    if stage == 'core':
        for qd, R, c, rho in itertools.product([0.0015, 0.003, 0.006, 0.012], [0.10 ** 2, 0.13 ** 2, 0.17 ** 2],
                                               [1.5, 2.0, 3.0], [0.3, 0.6, 0.9]):
            out.append(dict(base, q_level={'default': qd, 'Cash/NX': 2 * qd}, R_sale=R, huber_c=c, rho=rho))
    elif stage == 'trend':
        for qn, qs, ps, tr in itertools.product([1, 2, 4], [0.0, 0.001, 0.003, 0.01], [0.02 ** 2, 0.05 ** 2, 0.1 ** 2],
                                                [True, False]):
            qd = base['q_level']['default']
            out.append(dict(base, q_level={'default': qd, 'Cash/NX': qn * qd}, q_slope={'default': 0.0, 'Cash/NX': qs},
                            P_slope0=ps, trend_segments=['Cash/NX'] if tr else []))
    elif stage == 'sigma':
        for N, cl in itertools.product([20, 40, 80, 160], [2.0, 3.0, 4.0]):
            out.append(dict(base, N_sig=N, clip_sig=cl))
    elif stage == 'outcomes':
        for w, hl, ad in itertools.product([0.25, 0.5, 1.0, 2.0, 4.0], [0.125, 0.25, 0.5], [True, False]):
            if not ad and hl != 0.25:
                continue
            out.append(dict(base, use_outcomes=True, w_out=w, alpha_hl_days=hl, adaptive_alpha=ad))
    elif stage == 'asks':
        for w, tau in itertools.product([0.01, 0.03, 0.1, 0.3], [0.2, 0.35, 0.5]):
            out.append(dict(base, use_asks=True, w_ask=w, ask_tau=tau))
    return out


if __name__ == '__main__':
    stage = sys.argv[1]
    base = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    G = grid(stage, base)
    with Pool(8) as p:
        res = p.map(run_one, G, chunksize=1)
    R = pd.DataFrame(res)
    R.to_csv(os.path.join(HERE, f'tune_{stage}.csv'), index=False)
    cols = ['medAE', 'meanAE', 'medAE_seen', 'medAE_sofs', 'bias', 'cov1', 'cov2', 'IS80', 'nx_bias', 'nx_medAE',
            'p99', 'tv12', 'jumps12', 'max_step', 'sjumps12', 'kw']
    pd.set_option('display.width', 250, 'display.max_colwidth', 200, 'display.max_rows', 500)
    print(R.sort_values('meanAE')[cols].to_string())
