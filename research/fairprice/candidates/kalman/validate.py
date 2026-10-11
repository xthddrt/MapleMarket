"""Pre-test validation (never touches the test window): fit on events known before V = T_CUTOFF - 0.5,
prepare on events known before T_CUTOFF, score sales seen in [V, T_CUTOFF) and a 10-min grid over that
window, with the harness's definitions (>= 10 known non-fat-finger sales, t = seen_at - 1 s).

    $PY validate.py '{"q_scale": 1.0}' [label]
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

V = T_CUTOFF - 0.5
JUMP = np.log10(1.05)
Z80 = norm.ppf(0.9)


def score(f, ev_pre=None, verbose=True):
    ev = load_events()
    ev_pre = ev_pre or ev.truncate(T_CUTOFF)
    f.prepare(ev_pre)
    s = ev_pre.sales[(ev_pre.sales.t_known >= V)]
    rows = []
    for k, g in s.groupby('key'):
        t = g.t_known.values - ONE_SECOND
        ok = ev_pre.n_known_sales(k, t) >= 10
        if not ok.any():
            continue
        fa, sg = f.predict(k, t[ok])
        rows.append(pd.DataFrame({'key': k, 'e': g.lp.values[ok] - fa, 'sig': sg, 'seen': g.seen.values[ok],
                                  'seg': g.segment.values[ok], 't': t[ok]}))
    S = pd.concat(rows)
    S = S[np.isfinite(S.e)]
    z = S.e / S.sig
    lo, hi = -Z80 * S.sig, Z80 * S.sig
    is80 = (hi - lo) + 10 * np.maximum(lo - S.e, 0) + 10 * np.maximum(S.e - hi, 0)
    r = {'n': len(S), 'medAE%': 100 * (10 ** S.e.abs().median() - 1), 'meanAE': S.e.abs().mean(),
         'bias': S.e.mean(), 'cov1': 100 * (z.abs() <= 1).mean(), 'cov2': 100 * (z.abs() <= 2).mean(),
         'IS80': is80.mean(), 'med_sig': S.sig.median(),
         'seen_medAE%': 100 * (10 ** S[S.seen == 1].e.abs().median() - 1),
         'sofs_medAE%': 100 * (10 ** S[S.seen == 0].e.abs().median() - 1),
         'NX_bias': S[S.seg == 'Cash/NX'].e.mean()}
    # grid
    grid = V + np.arange(73) / 144
    st = []
    for k in ev_pre.all_keys():
        n = ev_pre.n_known_sales(k, grid)
        ok = n >= 10
        if ok.sum() < 2:
            continue
        fa, sg = f.predict(k, grid)
        fa = np.where(ok, fa, np.nan)
        sg = np.where(ok, sg, np.nan)
        d = np.abs(np.diff(fa))
        ds = np.abs(np.diff(sg))
        good = np.isfinite(d)
        if good.sum() == 0:
            continue
        st.append((k, d[good], (ds[good] > 0.1 * sg[:-1][good])))
    alld = np.concatenate([x[1] for x in st])
    r.update({'step_p95': np.quantile(alld, .95), 'step_p99': np.quantile(alld, .99), 'max_step': alld.max(),
              'tv12_med': np.median([x[1].sum() * 72 / len(x[1]) for x in st]),
              'jumps12': np.mean([(x[1] > JUMP).sum() * 72 / len(x[1]) for x in st]),
              'sig_jumps12': np.mean([x[2].sum() * 72 / len(x[2]) for x in st])})
    if verbose:
        print(' '.join(f'{k}={v:.4g}' if isinstance(v, float) else f'{k}={v}' for k, v in r.items()), flush=True)
    return r


if __name__ == '__main__':
    from kalman import KalmanFair
    kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    label = sys.argv[2] if len(sys.argv) > 2 else json.dumps(kw)
    ev = load_events()
    t0 = time.time()
    f = KalmanFair(**kw)
    f.fit(ev.truncate(V), V)
    print(f'[{label}] fit {time.time() - t0:.0f} s')
    r = score(f, ev.truncate(T_CUTOFF))
    r['label'] = label
    r['sp'] = json.dumps(f.sp)
    r['gp'] = json.dumps(f.gp)
    out = os.path.join(HERE, 'validation.csv')
    pd.DataFrame([r]).to_csv(out, mode='a', header=not os.path.exists(out), index=False)
