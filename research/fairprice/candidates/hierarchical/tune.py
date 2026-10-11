"""Hyperparameter tuning on PRE-TEST data only (never the test window).

Validation window: [T_CUTOFF - VAL_DAYS, T_CUTOFF). The forecaster is fit() on events truncated at the
validation start, prepare()d on events truncated at T_CUTOFF, and scored like the harness: accuracy and
calibration on validation sales (at t_known - 1 s, keys with >= 10 non-fat-finger sales known), smoothness
on a 10-minute grid, NX tracking by 6 h block.

    $PY tune.py                      # default variant grid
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
from hier import HierForecaster  # noqa: E402
from hier2 import Hier2Forecaster  # noqa: E402
MODEL = Hier2Forecaster

VAL_DAYS = 0.75
V_START = T_CUTOFF - VAL_DAYS
JUMP = np.log10(1.05)
Z80 = norm.ppf(0.9)

_EV = None


def events():
    global _EV
    if _EV is None:
        ev = load_events()
        _EV = (ev, ev.truncate(T_CUTOFF))
    return _EV


def score(params, verbose=False, f=None):
    ev, evp = events()
    t0 = time.time()
    f = f or MODEL(**params)
    f.fit(evp.truncate(V_START), V_START)
    f.prepare(evp)
    s = evp.sales[(evp.sales.t_known >= V_START)]
    rows = []
    for k, g in s.groupby('key'):
        t = g.t_known.values - ONE_SECOND
        ok = evp.n_known_sales(k, t) >= 10
        if not ok.any():
            continue
        fa, sg = f.predict(k, t[ok])
        gg = g[ok]
        rows.append(pd.DataFrame({'key': k, 'lp': gg.lp.values, 'fair': fa, 'sig': sg, 'seen': gg.seen.values,
                                  'seg': gg.segment.values, 't': t[ok]}))
    S = pd.concat(rows)
    S['e'] = S.lp - S.fair
    S['z'] = S.e / S.sig
    lo, hi = S.fair - Z80 * S.sig, S.fair + Z80 * S.sig
    S['is80'] = (hi - lo) + 10 * np.maximum(lo - S.lp, 0) + 10 * np.maximum(S.lp - hi, 0)
    r = {'n': len(S), 'n_missing': int(S.fair.isna().sum())}
    S = S[np.isfinite(S.e) & np.isfinite(S.z)]
    ae = S.e.abs()
    r.update(medAE=100 * (10 ** ae.median() - 1), meanAE=ae.mean(), bias=S.e.mean(),
             cov1=100 * (S.z.abs() <= 1).mean(), cov2=100 * (S.z.abs() <= 2).mean(), IS80=S.is80.mean(),
             med_sig=S.sig.median())
    for seg in ['Etc', 'Use', 'Cash/NX', 'Equip']:
        x = S[S.seg == seg]
        r[f'medAE_{seg}'] = 100 * (10 ** x.e.abs().median() - 1)
    r['medAE_seen'] = 100 * (10 ** S[S.seen == 1].e.abs().median() - 1)
    r['medAE_sofs'] = 100 * (10 ** S[S.seen == 0].e.abs().median() - 1)
    nx = S[S.seg == 'Cash/NX']
    blk = np.clip(((nx.t - V_START) / 0.25).astype(int), 0, 2)
    r['nx_err_blocks'] = [round(float(x), 3) for x in nx.e.groupby(blk).mean()]
    # 10-minute grid
    grid = V_START + np.arange(int(VAL_DAYS * 144) + 1) / 144
    st, sst = [], []
    for k in evp.all_keys():
        n = evp.n_known_sales(k, grid)
        ok = np.flatnonzero(n >= 10)
        if len(ok) < 2:
            continue
        fa, sg = f.predict(k, grid[ok])
        cons = np.diff(ok) == 1
        d = np.abs(np.diff(fa))[cons]
        ds = (np.abs(np.diff(sg)) / sg[:-1])[cons]
        if len(d):
            st.append((k, d, ds))
    alld = np.concatenate([d for _, d, _ in st])
    per_j = np.array([(d > JUMP).sum() * 72 / len(d) for _, d, _ in st])
    per_tv = np.array([d.sum() * 72 / len(d) for _, d, _ in st])
    per_sj = np.array([(ds > 0.1).sum() * 72 / len(ds) for _, _, ds in st])
    r.update(step_p95=np.quantile(alld, .95), step_p99=np.quantile(alld, .99), max_step=alld.max(),
             tv12_med=np.median(per_tv), jumps12=per_j.mean(), sig_jumps12=per_sj.mean(), grid_keys=len(st))
    r['smult'] = getattr(f, 'smult', None)
    r['sec'] = round(time.time() - t0, 1)
    out = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()}
    if verbose:
        print(json.dumps(out))
    return out, f, S


if __name__ == '__main__':
    base = {}
    out, f, S = score(base, verbose=True)
    print('dgap', f.dgap, '\nbeta', f.beta, '\nbq', f.bq)
