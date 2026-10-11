"""Pre-test sweep: fit ML parameters once (on events before V), then vary settings that do not need a
refit (q_scale, n0, lam, ...), refitting only kappa. Never touches the test window.

    $PY sweep.py '{"base": {...KalmanFair kwargs...}, "grid": [{"q_scale": 0.3}, ...]}' tag
"""
import copy
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from validate import score, V, load_events, T_CUTOFF  # noqa: E402
from kalman import KalmanFair  # noqa: E402

if __name__ == '__main__':
    cfg = json.loads(sys.argv[1])
    tag = sys.argv[2]
    ev = load_events()
    pre_v, pre = ev.truncate(V), ev.truncate(T_CUTOFF)
    base = KalmanFair(**cfg.get('base', {}))
    pfile = cfg.get('params_file')
    if pfile and os.path.exists(pfile):
        p = json.load(open(pfile))
        base.sp, base.gp = p['sp'], p['gp']
        base.fit_params = False
        base.fit(pre_v, V)          # p_seen and kappa only
    else:
        base.fit(pre_v, V)
        if pfile:
            json.dump({'sp': base.sp, 'gp': base.gp}, open(pfile, 'w'), indent=1)
    rows = []
    for g in cfg['grid']:
        f = copy.deepcopy(base)
        f.fit_params = False
        f.verbose = False
        for k, v in g.items():
            if k == 'gp':
                f.gp.update(v)
            elif k == 'sp_upd':
                for sg, dd in v.items():
                    f.sp[sg].update(dd)
            elif k == 'sp_all':
                for s in f.sp:
                    f.sp[s].update(v)
            else:
                setattr(f, k, v)
        f.fit(pre_v, V)             # kappa (and p_seen) for this setting
        print(f'[{tag}] {json.dumps(g)} kappa={f.gp["kappa"]:.2f}', end=' ')
        r = score(f, pre)
        r.update(label=f'{tag} {json.dumps(g)}', kappa=f.gp['kappa'])
        rows.append(r)
    out = os.path.join(HERE, 'sweep.csv')
    pd.DataFrame(rows).to_csv(out, mode='a', header=not os.path.exists(out), index=False)
