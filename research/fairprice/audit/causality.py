"""Adversarial causality audit of fair_v2: 200+ (key, t) incl. instants right at/after quote removals,
around valid_until, right after quote additions and sale prints. Compares the full-data prediction with
a model prepared on events.truncate(t). Also checks batch independence."""
import copy
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, T_CUTOFF, T_END, ONE_SECOND  # noqa: E402
import fair_v2  # noqa: E402

MOD = sys.argv[1] if len(sys.argv) > 1 else 'fair_v2'
kw = eval(sys.argv[2]) if len(sys.argv) > 2 else {}
FM = __import__(MOD).FairModel

ev = load_events()
m = FM(**kw)
m.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
m.prepare(ev)
rng = np.random.default_rng(7)

q = ev.quotes
s = ev.sales
keys_ok = set(ev.keys.key)
picks = []
# 1) at / just after quote removals (valid_until) in the window T_END-1.5 .. T_END
qv = q[q.valid_until.notna() & (q.valid_until > T_END - 1.5) & (q.valid_until < T_END)]
for _, r in qv.sample(40, random_state=1).iterrows():
    for d in (-ONE_SECOND, 0.0, 1e-7, ONE_SECOND, 60 * ONE_SECOND):
        picks.append((r.key, r.valid_until + d, 'vu%+g' % (d * 86400)))
# 2) right after quote additions
qa = q[(q.t > T_END - 1.5)]
for _, r in qa.sample(25, random_state=2).iterrows():
    for d in (0.0, 1e-7, ONE_SECOND):
        picks.append((r.key, r.t + d, 'qadd%+g' % (d * 86400)))
# 3) right at/after sales
sa = s[(s.t_known > T_END - 1.5)]
for _, r in sa.sample(25, random_state=3).iterrows():
    for d in (0.0, 1e-7, ONE_SECOND):
        picks.append((r.key, r.t_known + d, 'sale%+g' % (d * 86400)))
# 4) on the 30-minute book/index tick clock and random times
for k in rng.choice(sorted(keys_ok), 30):
    tick = fair_v2.ANCHOR + np.floor((T_END - 1.4 - fair_v2.ANCHOR) * 48 + rng.integers(0, 60)) / 48
    picks.append((k, tick, 'tick0'))
    picks.append((k, tick + 1e-7, 'tick+'))
for k in rng.choice(sorted(keys_ok), 30):
    picks.append((k, T_END - 2.0 + 2.0 * rng.random(), 'rand'))

t0 = time.time()
rows = []
for k, t, tag in picks:
    a = m.predict(k, np.array([t]))
    g = copy.copy(m)
    g.prepare(ev.truncate(t))
    b = g.predict(k, np.array([t]))
    df = abs(a[0][0] - b[0][0]) if np.isfinite(a[0][0]) and np.isfinite(b[0][0]) else (0.0 if np.isnan(a[0][0]) and np.isnan(b[0][0]) else np.inf)
    ds = abs(a[1][0] - b[1][0]) if np.isfinite(a[1][0]) and np.isfinite(b[1][0]) else (0.0 if np.isnan(a[1][0]) and np.isnan(b[1][0]) else np.inf)
    rows.append((k, t, tag, a[0][0], b[0][0], df, ds))
R = pd.DataFrame(rows, columns=['key', 't', 'tag', 'full', 'trunc', 'dfair', 'dsig'])
R['fail'] = (R.dfair > 1e-9) | (R.dsig > 1e-9)
print(f'checked {len(R)} in {time.time() - t0:.0f} s; fails {int(R.fail.sum())}; max dfair {R.dfair.max():.3g} dsig {R.dsig.max():.3g}')
print(R.groupby(R.tag.str.replace(r'[+-].*', '', regex=True)).agg(n=('fail', 'size'), fails=('fail', 'sum'), maxdf=('dfair', 'max')))
print(R[R.fail].head(20).to_string())
# batch independence
bad = 0
for k in rng.choice(sorted(keys_ok), 40):
    tt = np.sort(T_END - 1.5 + 1.5 * rng.random(50))
    fa, sa_ = m.predict(k, tt)
    for j in rng.choice(50, 5):
        f1, s1 = m.predict(k, tt[j:j + 1])
        if not (np.allclose(f1, fa[j:j + 1], equal_nan=True, atol=1e-12) and np.allclose(s1, sa_[j:j + 1], equal_nan=True, atol=1e-12)):
            bad += 1
print('batch dependence failures:', bad)
R.to_csv('/Users/sallyliu/MapleMarket/research/fairprice/audit/causality_%s.csv' % MOD, index=False)
