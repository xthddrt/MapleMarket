"""Independent causality spot-check (not the harness's truncation audit): keep everything known before t exactly,
POISON everything else (future sales re-priced at random, extra fake future sales, future quote readings re-priced,
and the not-yet-known valid_until of earlier readings replaced by random later times or NaN), then require the
prediction at t to equal the prediction from the true full events. Points: 40 random sale/grid queries plus
20 instants just at / just after a valid_until of a grid key (where a leak of supersession would show)."""
import os, sys, copy, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from models import build
from data import load_events, Events, T_START, T_END
import evaluate as E
name = sys.argv[1]
ev = load_events(); Q = E.build_queries(ev)
f = build(name, ev)
rng = np.random.default_rng(7)
pool = pd.concat([Q['sales'][['key', 't']], Q['grid'][['key', 't']]]).drop_duplicates().reset_index(drop=True)
pts = [tuple(x) for x in pool.iloc[rng.choice(len(pool), 40, replace=False)][['key', 't']].values]
gk = set(Q['grid'].key)
qv = ev.quotes[ev.quotes.key.isin(gk) & (ev.quotes.valid_until > T_START) & (ev.quotes.valid_until < T_END)]
for _, r in qv.iloc[rng.choice(len(qv), 10, replace=False)].iterrows():
    pts += [(r.key, float(r.valid_until)), (r.key, float(r.valid_until) + 2e-7)]
S0, Q0 = ev.sales, ev.quotes
worst, fails, t_start = 0.0, 0, time.time()
for k, t in pts:
    s = S0.copy(); q = Q0.copy()
    fs = s.t_known >= t
    s.loc[fs, 'lp'] += rng.normal(0, 0.5, fs.sum()); s.loc[fs, 'price_each'] = 10 ** s.loc[fs, 'lp']
    s.loc[fs, 'seen'] = rng.integers(0, 2, fs.sum())
    fake = s[s.key == k].iloc[[-1] * 20].copy()
    fake['sale_id'] = -np.arange(1, 21); fake['t_known'] = t + rng.uniform(0, 0.2, 20); fake['lp'] += 2.0
    fake['price_each'] = 10 ** fake.lp; fake['fat_finger'] = False
    s = pd.concat([s, fake], ignore_index=True).sort_values('t_known', kind='stable').reset_index(drop=True)
    fq = q.t >= t
    q.loc[fq, 'lp'] -= rng.uniform(0, 1, fq.sum()); q.loc[fq, 'price_each'] = 10 ** q.loc[fq, 'lp']
    hid = (q.t < t) & (q.valid_until >= t)
    nv = t + rng.uniform(0, 0.3, hid.sum()); nv[rng.random(hid.sum()) < 0.3] = np.nan
    q.loc[hid, 'valid_until'] = nv
    q.loc[fq, 'valid_until'] = q.loc[fq, 't'] + rng.uniform(0, 0.1, fq.sum())
    g = copy.copy(f); g.prepare(Events(s, q.sort_values('t', kind='stable').reset_index(drop=True), ev.keys))
    a = g.predict(k, np.array([t])); b = f.predict(k, np.array([t]))
    d = max(abs(a[0][0] - b[0][0]), abs(a[1][0] - b[1][0]))
    d = 0.0 if (np.isnan(d) and np.isnan(a[0][0]) and np.isnan(b[0][0])) else d
    worst = max(worst, d if np.isfinite(d) else np.inf); fails += int(not (d <= 1e-9))
f.prepare(ev)
print(f'{name}: poisoned-future audit {fails}/{len(pts)} differ, max |diff| {worst:.2e}, {time.time() - t_start:.0f} s')
