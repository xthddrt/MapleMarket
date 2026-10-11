"""Diagnostics on the pre-test validation window: signed error by segment x kind, for a parameter file."""
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from validate import V, load_events, T_CUTOFF, ONE_SECOND
from kalman import KalmanFair
p = json.load(open(sys.argv[1])); kw = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
ev = load_events(); pre_v, pre = ev.truncate(V), ev.truncate(T_CUTOFF)
f = KalmanFair(fit_params=False, verbose=False, **kw); f.sp, f.gp = p['sp'], p['gp']; f.fit(pre_v, V); f.prepare(pre)
s = pre.sales[pre.sales.t_known >= V]; rows = []
for k, g in s.groupby('key'):
    t = g.t_known.values - ONE_SECOND; ok = pre.n_known_sales(k, t) >= 10
    if ok.any():
        fa, sg = f.predict(k, t[ok]); rows.append(g[ok].assign(e=g.lp.values[ok] - fa, sig=sg))
S = pd.concat(rows)
print(S.groupby(['segment', 'seen']).e.agg(['size', 'mean', 'median', lambda x: x.abs().median()]).round(3))
S['h'] = ((S.t_known - T_CUTOFF) * 24).astype(int)
print(S.groupby('h').e.agg(['size', 'mean', 'median']).round(3))
