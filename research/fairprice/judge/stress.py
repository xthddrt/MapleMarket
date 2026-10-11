"""Judge stress tests on the rebuilt candidates (future information is never involved: we perturb inputs and
compare outputs on the same query times).
 0 reproduce: rebuilt model vs its saved predictions on 3,000 random queries
 A one extreme print: a seen sale at fair/1000 (1-meso style) or at 10x fair, fat_finger=False (detector missed it)
 B dump: 5 sales at fair/1000 in one scan
 C sustained shift: from t0 on every sale and every quote of the key is 30% cheaper (-0.155 log10)
 D coverage drop: all quote readings of the key in the test window removed (rooms not scraped)
"""
import os, sys, time, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from models import build, SAVED, H
from data import load_events, Events, T_START, T_END
import evaluate as E

name = sys.argv[1]
ev = load_events(); Q = E.build_queries(ev)
t0c = time.time(); f = build(name, ev); tb = time.time() - t0c
P = pd.read_pickle(os.path.join(H, 'outputs', SAVED[name], 'predictions.pkl'))
rng = np.random.default_rng(0)
smp = P.iloc[rng.choice(len(P), 3000, replace=False)]
d = []
for k, g in smp.groupby('key'):
    g = g.sort_values('t'); a, b = f.predict(k, g.t.values)
    d.append(np.abs(a - g.fair_log10.values)); d.append(np.abs(b - g.sigma_log10.values))
d = np.concatenate(d)
print(f'{name}: build {tb:.1f}s; reproduce max|diff| {np.nanmax(d):.2e}, nan mismatch {np.isnan(d).sum()}', flush=True)

# keys: the busiest eligible key of each main segment
grid = Q['grid']
cnt = Q['sales'].groupby('key').size()
keys = []
for seg in ['Cash/NX', 'Etc', 'Use', 'Equip']:
    kk = [k for k in cnt.sort_values(ascending=False).index if ev.info(k).segment == seg][:2]
    keys += kk
t0 = T_START + 0.25 + 1e-4
tt = np.linspace(t0 + 1e-6, T_END - 1e-6, 300)


def with_sales(extra=None, shift_key=None, drop_q_key=None):
    s, q = ev.sales, ev.quotes
    if shift_key is not None:
        s = s.copy(); q = q.copy()
        m = (s.key == shift_key) & (s.t_known >= t0); s.loc[m, 'lp'] -= 0.155; s.loc[m, 'price_each'] *= 10 ** -0.155
        m = (q.key == shift_key) & (q.t >= t0); q.loc[m, 'lp'] -= 0.155; q.loc[m, 'price_each'] *= 10 ** -0.155
    if drop_q_key is not None:
        q = q[~((q.key == drop_q_key) & (q.t >= T_START))]
    if extra is not None:
        s = pd.concat([s, extra], ignore_index=True).sort_values('t_known', kind='stable').reset_index(drop=True)
    return Events(s.reset_index(drop=True), q.reset_index(drop=True), ev.keys)


def fake(key, lp, n=1):
    r = ev.sales_of(key).iloc[[-1]].copy()
    r = pd.concat([r] * n, ignore_index=True)
    r['sale_id'] = -np.arange(1, n + 1); r['t_known'] = t0; r['t_after'] = t0 - 0.01
    r['lp'] = lp; r['price_each'] = 10 ** lp; r['kind'] = 'sold'; r['seen'] = 1; r['fat_finger'] = False
    return r


rows = []
for k in keys:
    base_f, base_s = f.predict(k, tt)
    fair0 = float(f.predict(k, np.array([t0]))[0][0])
    for lab, evx in (('A_low1000', with_sales(fake(k, fair0 - 3))), ('A_high10x', with_sales(fake(k, fair0 + 1))),
                     ('B_dump5', with_sales(fake(k, fair0 - 3, 5))), ('C_shift-30%', with_sales(shift_key=k)),
                     ('D_noquotes', with_sales(drop_q_key=k))):
        g = copy.copy(f); g.prepare(evx)
        a, b = g.predict(k, tt)
        df = a - base_f
        r = dict(model=name, key=k, seg=ev.info(k).segment, case=lab, max_dfair=np.nanmax(np.abs(df)),
                 max_dsig_rel=np.nanmax(np.abs(b / base_s - 1)))
        if lab.startswith('C'):
            frac = -df / 0.155
            for hh in (1, 3, 6):
                r[f'absorbed_{hh}h'] = float(np.interp(t0 + hh / 24, tt, frac))
        if lab.startswith('D'):
            r['mean_dfair'] = float(np.nanmean(df))
        rows.append(r)
    print(k, 'done', flush=True)
R = pd.DataFrame(rows)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'stress_{name}.csv')
R.to_csv(out, index=False)
pd.set_option('display.width', 250)
print(R.round(4).to_string(index=False))
