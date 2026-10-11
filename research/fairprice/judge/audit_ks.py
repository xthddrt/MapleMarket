"""Judge's own causality spot-check of KS_v2: harness audit with a new seed + targeted valid_until-edge points
on the predictions saved by the candidate (not regenerated)."""
import sys, copy, time, numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/judge')
from data import load_events, T_CUTOFF, T_START, T_END
import evaluate as E
from probe import load
ev = load_events(); Q = E.build_queries(ev)
f = load('/Users/sallyliu/MapleMarket/research/fairprice/candidates/kernel_smoother/kernel_smoother.py', 'KernelSmootherV2')
f.fit(ev.truncate(T_CUTOFF), T_CUTOFF); f.prepare(ev)
P = pd.read_pickle('/Users/sallyliu/MapleMarket/research/fairprice/judge/preds/KS_v2.pkl')
# 1) are the saved predictions reproduced by a fresh fit+prepare? (sample of keys)
rng = np.random.default_rng(11)
keys = rng.choice(P.key.unique(), 25, replace=False)
md = 0
for k in keys:
    g = P[P.key == k].sort_values('t'); a, b = f.predict(k, g.t.values)
    md = max(md, np.nanmax(np.abs(a - g.fair_log10.values)), np.nanmax(np.abs(b - g.sigma_log10.values)))
print('saved vs regenerated, 25 keys: max abs diff', md)
# 2) harness audit with a different seed
t = time.time(); A = E.causality_audit(f, ev, Q, P, n=40, seed=7); print('audit seed 7:', {k: A[k] for k in ['n_checked','n_fail','max_abs_diff']}, round(time.time()-t), 's')
# 3) targeted: times straddling a quote's valid_until for keys with an active book
qq = ev.quotes[(ev.quotes.valid_until > T_START + 0.05) & (ev.quotes.valid_until < T_END - 0.01) & ev.quotes.key.isin(set(Q['grid'].key))]
pick = qq.sample(15, random_state=3)
fails = 0; mx = 0
for _, r in pick.iterrows():
    for dt in (-30/86400, +30/86400):
        tt = r.valid_until + dt
        full = f.predict(r.key, np.array([tt]))
        g = copy.copy(f); g.prepare(ev.truncate(tt)); tr = g.predict(r.key, np.array([tt]))
        d = max(abs(full[0][0] - tr[0][0]), abs(full[1][0] - tr[1][0])); mx = max(mx, d); fails += d > 1e-9
f.prepare(ev)
print('valid_until-edge checks: 30, fails', fails, 'max diff', mx)
