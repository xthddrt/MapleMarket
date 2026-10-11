"""Sustained -30% shift (all sales and quotes of the key from t0 on) for busy and mid-activity keys; t0 early in
the test window so 10 h of response are visible. Also: false buy signals created by the lag = share of the
key's (shifted) new asks in (t0, t0+6h] with z <= -1.5 under the shifted fair, minus the same share unshifted."""
import os, sys, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from models import build
from data import load_events, Events, T_START, T_END
import evaluate as E
name = sys.argv[1]
ev = load_events(); Q = E.build_queries(ev)
f = build(name, ev)
t0 = T_START + 0.05
cnt = Q['sales'].groupby('key').size()
rng = np.random.default_rng(1)
busy = list(cnt[cnt >= 150].index); mid = list(cnt[(cnt >= 15) & (cnt <= 40)].index)
keys = [('busy', k) for k in rng.choice(sorted(busy), 6, replace=False)] + [('mid', k) for k in rng.choice(sorted(mid), 10, replace=False)]
tt = np.linspace(t0 + 1e-6, T_END - 1e-6, 400)
rows = []
for grp, k in keys:
    s = ev.sales.copy(); q = ev.quotes.copy()
    m = (s.key == k) & (s.t_known >= t0); s.loc[m, 'lp'] -= 0.155; s.loc[m, 'price_each'] *= 10 ** -0.155
    mq = (q.key == k) & (q.t >= t0); q.loc[mq, 'lp'] -= 0.155; q.loc[mq, 'price_each'] *= 10 ** -0.155
    evx = Events(s, q, ev.keys)
    a0, s0 = f.predict(k, tt)
    g = copy.copy(f); g.prepare(evx); a1, s1 = g.predict(k, tt)
    frac = (a0 - a1) / 0.155
    # buy-signal inflation on the key's own new asks in the 6 h after the shift
    qa = q[mq & (q.t < t0 + 0.25)].drop_duplicates('lineage_id')
    zt = qa.t.values + 0.0
    if len(zt):
        o = np.argsort(zt); zt = zt[o]; lp = qa.lp.values[o]
        fa, sa = g.predict(k, zt)
        fb, sb = f.predict(k, zt)
        z1 = (lp - fa) / sa; z0 = (lp + 0.155 - fb) / sb
        infl = float(np.mean(z1 <= -1.5) - np.mean(z0 <= -1.5))
    else:
        infl = np.nan
    rows.append(dict(model=name, grp=grp, key=k, n_sales_after=int(m.sum()),
                     **{f'abs_{h}h': float(np.interp(t0 + h / 24, tt, frac)) for h in (1, 3, 6, 10)},
                     n_asks6h=len(zt), sig_inflation_pp=100 * infl))
R = pd.DataFrame(rows); R.to_csv(f'stress2_{name}.csv', index=False)
print(R.round(3).to_string(index=False))
print(R.groupby('grp')[['abs_1h', 'abs_3h', 'abs_6h', 'abs_10h', 'sig_inflation_pp']].median().round(3))
