"""Judge's own causality spot-check of the censored-quote candidate (CQ_OutcomesBookMix), the candidate that
uses valid_until-derived outcomes, an adaptive market-wide hazard intercept and the standing book.
1) reproduce the saved predictions from the code (fit on truncated pre-test, prepare on full events);
2) adversarial truncation audit at times right before/after valid_until instants, sale knowledge times and
   scan times (where a leak of 'valid_until > t' or 't_known <= t' would show), plus a different random seed;
3) batch independence at the adversarial times."""
import copy
import sys
import time
import numpy as np
import pandas as pd

H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
sys.path.insert(0, H)
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/candidates/censored_quotes')
from data import load_events, T_START, T_END, T_CUTOFF, ONE_SECOND  # noqa
import evaluate  # noqa
from variants import CQ_OutcomesBookMix  # noqa

ev = load_events()
Q = evaluate.build_queries(ev)
f = CQ_OutcomesBookMix()
t0 = time.time()
f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
f.prepare(ev)
print('fit+prepare', round(time.time() - t0, 1), 's')

# 1) reproduce
flat = pd.concat([Q['sales'][['key', 't']], Q['grid'][['key', 't']], Q['events'][['key', 't_pre']].rename(columns={'t_pre': 't'}),
                  Q['events'][['key', 't_post']].rename(columns={'t_post': 't'})]).drop_duplicates()
saved = pd.read_pickle(f'{H}/outputs/cq_v4_outcomes_book_mix/predictions.pkl')
keys = saved.key.drop_duplicates().sample(60, random_state=3)
S = saved[saved.key.isin(keys)].sort_values(['key', 't'])
mx = 0.0
for k, g in S.groupby('key'):
    a, b = f.predict(k, g.t.values)
    mx = max(mx, np.nanmax(np.abs(a - g.fair_log10.values)), np.nanmax(np.abs(b - g.sigma_log10.values)))
print('reproduce saved predictions on 60 keys: max |diff| =', mx)

# 2) adversarial times
rng = np.random.default_rng(11)
elig = Q['sales'].key.unique()
q = ev.quotes[ev.quotes.key.isin(elig) & ev.quotes.valid_until.between(T_START, T_END - 1e-4)]
s = ev.sales[ev.sales.key.isin(elig) & ev.sales.t_known.between(T_START, T_END - 1e-4)]
eps = 0.05 / 86400  # 50 ms
pts = []
for _, r in q.sample(15, random_state=1).iterrows():
    pts += [(r.key, r.valid_until - eps, 'vu-'), (r.key, r.valid_until + eps, 'vu+')]
for _, r in s.sample(8, random_state=2).iterrows():
    pts += [(r.key, r.t_known - eps, 'sale-'), (r.key, r.t_known + eps, 'sale+')]
for _, r in q.sample(6, random_state=4).iterrows():
    pts += [(r.key, r.t + eps, 'scan+')]
# a key's outcome affects OTHER keys via adaptive alpha: query a different key right after another key's vu
other = rng.choice(elig, 6)
for k2, (_, r) in zip(other, q.sample(6, random_state=5).iterrows()):
    pts += [(k2, r.valid_until + eps, 'xvu+')]
fails = []
t0 = time.time()
for k, t, lab in pts:
    full = f.predict(k, np.array([t]))
    g = copy.copy(f)
    g.prepare(ev.truncate(t))
    tr = g.predict(k, np.array([t]))
    d = max(abs(full[0][0] - tr[0][0]), abs(full[1][0] - tr[1][0]))
    if not np.isfinite(d) and not (np.isnan(full[0][0]) and np.isnan(tr[0][0])):
        d = np.inf
    if d > 1e-9:
        fails.append((lab, k, t, d))
f.prepare(ev)
print(f'adversarial audit: {len(pts)} points, {len(fails)} fail, {time.time() - t0:.0f} s')
for x in fails[:10]:
    print('  FAIL', x)
by = pd.Series([p[2] for p in pts]).value_counts().to_dict()
print('  point types', by)

# 3) batch independence at those times (grouped per key with random extra times)
bad = 0
for k, t, lab in pts[:30]:
    extra = np.sort(np.r_[t, rng.uniform(T_START, T_END, 20)])
    a = f.predict(k, extra)[0][np.searchsorted(extra, t)]
    b = f.predict(k, np.array([t]))[0][0]
    bad += abs(a - b) > 1e-9
print('batch dependence failures:', bad, '/ 30')

# 4) harness audit with a different seed
P = saved
au = evaluate.causality_audit(f, ev, Q, P, n=40, seed=7)
print('harness audit seed 7:', {k: v for k, v in au.items()})
