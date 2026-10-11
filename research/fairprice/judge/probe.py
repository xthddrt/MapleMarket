"""Judge's controlled-perturbation probes: step (genuine level shift), single 2x sale print, cheap-shop burst.
Runs one model: python probe.py MODEL. Fit is on pre-test only; perturbations are inside the test window."""
import sys, os, json, copy, importlib.util, time
import numpy as np, pandas as pd
H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
C = '/Users/sallyliu/MapleMarket/research/fairprice/candidates'
sys.path.insert(0, H)
from data import load_events, Events, T_START, T_CUTOFF
OUT = '/Users/sallyliu/MapleMarket/research/fairprice/judge/probe'

def load(path, cls, **kw):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m)
    return getattr(m, cls)(**kw)

MODELS = {
 'B2': lambda: load(f'{H}/baselines.py', 'B2SpecBlend'),
 'B0': lambda: load(f'{H}/baselines.py', 'B0OwnerMeanStd'),
 'EWMA2': lambda: load(f'{C}/robust_ewma/model.py', 'RobustEWMA'),
 'KAL': lambda: load(f'{C}/kalman/kalman.py', 'KalmanFair', q_scale=0.1, fix_p=0.5, pd0_drift=1.6e-5, qd_min=1e-7,
                     quote_bias_state=True, kappa_per_segment=True, load_params=f'{C}/kalman/params_pretest_qb.json'),
 'HIER': lambda: load(f'{C}/hierarchical/hier2.py', 'Hier2Smooth'),
 'CQ4': lambda: load(f'{C}/censored_quotes/variants.py', 'CQ_OutcomesBookMix'),
 'KS2': lambda: load(f'{C}/kernel_smoother/kernel_smoother.py', 'KernelSmootherV2'),
}
D = 1/24
T0 = T_START + 2*D
TIMES = T0 + np.arange(-6, 61) * (10/1440)       # t0-1h .. t0+10h
STEP = 0.1; IMP_S = 0.3; IMP_Q = -0.2

def pick_keys(ev):
    s = ev.sales[(~ev.sales.fat_finger) & (ev.sales.segment != 'Cash/NX')]
    pre = s[(s.t_known < T0) & (s.t_known >= T0 - 0.5)].key.value_counts()
    post = s[(s.t_known >= T0) & (s.t_known < T0 + 0.4)].key.value_counts()
    tot = s[s.t_known < T0].key.value_counts()
    c = pd.DataFrame({'pre': pre, 'post': post, 'tot': tot}).fillna(0)
    c = c[(c.tot >= 30) & (c.pre >= 8) & (c.post >= 8)].sort_values('post', ascending=False).head(36)
    ks = list(c.index)
    return ks[0::3], ks[1::3], ks[2::3]

def rebuild(ev, sales, quotes):
    return Events(sales.sort_values('t_known', kind='stable').reset_index(drop=True),
                  quotes.sort_values('t', kind='stable').reset_index(drop=True), ev.keys)

def perturb(ev, kind, keys):
    S = ev.sales.copy(); Qd = ev.quotes.copy()
    if kind == 'step':
        m = S.key.isin(keys) & (S.t_known >= T0); S.loc[m, 'lp'] += STEP; S.loc[m, 'price_each'] *= 10**STEP
        m = Qd.key.isin(keys) & (Qd.t >= T0); Qd.loc[m, 'lp'] += STEP; Qd.loc[m, 'price_each'] *= 10**STEP
    elif kind == 'sale':
        add = []
        for i, k in enumerate(keys):
            g = S[(S.key == k) & (S.t_known < T0) & ~S.fat_finger]
            r = g.iloc[-1].copy(); med = np.median(g.lp.values[-20:])
            r['sale_id'] = 10_000_000 + i; r['t_known'] = T0; r['t_after'] = T0 - 0.01
            r['lp'] = med + IMP_S; r['price_each'] = 10**r['lp'] * r['bundle_size'] if False else r['price_each'] * 10**(med + IMP_S - g.iloc[-1].lp)
            r['kind'] = g.iloc[-1].kind; r['seen'] = g.iloc[-1].seen; r['fat_finger'] = False
            add.append(r)
        S = pd.concat([S, pd.DataFrame(add)], ignore_index=True).astype(ev.sales.dtypes.to_dict())
    elif kind == 'quotes':
        add = []
        for i, k in enumerate(keys):
            g = S[(S.key == k) & (S.t_known < T0) & ~S.fat_finger]; med = np.median(g.lp.values[-20:])
            qk = Qd[(Qd.key == k) & (Qd.t < T0)]
            base = qk.iloc[-1].copy() if len(qk) else Qd.iloc[0].copy()
            for j in range(5):
                r = base.copy(); r['key'] = k; r['obs_id'] = 50_000_000 + 10*i + j; r['t'] = T0; r['valid_until'] = np.nan
                r['lp'] = med + IMP_Q + 0.01*j; r['price_each'] = base['price_each'] * 10**(r['lp'] - base['lp'])
                r['quote_id'] = f'judge{i}_{j}'; r['lineage_id'] = f'judgeL{i}_{j}'; r['shop_session'] = 90_000_000 + i
                add.append(r)
        Qd = pd.concat([Qd, pd.DataFrame(add)], ignore_index=True).astype(ev.quotes.dtypes.to_dict())
    return rebuild(ev, S, Qd)

def run(name):
    ev = load_events(); ks = pick_keys(ev)
    f = MODELS[name](); t = time.time()
    f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
    res = []
    def pred(e, keys):
        g = copy.copy(f); g.prepare(e); out = {}
        for k in keys:
            if getattr(f, 'dist', 'lognormal') == 'normal_mesos':
                a, b = g.predict_full(k, TIMES.copy())[:2]
            else:
                a, b = g.predict(k, TIMES.copy())
            out[k] = (np.asarray(a, float), np.asarray(b, float))
        return out
    allk = ks[0] + ks[1] + ks[2]
    base = pred(ev, allk)
    for kind, keys in zip(['step', 'sale', 'quotes'], ks):
        p = pred(perturb(ev, kind, keys), keys)
        for k in keys:
            for i, tt in enumerate(TIMES):
                res.append((name, kind, k, (tt - T0) * 24, p[k][0][i] - base[k][0][i], p[k][1][i] - base[k][1][i], base[k][1][i]))
    R = pd.DataFrame(res, columns=['model', 'probe', 'key', 'h', 'dfair', 'dsig', 'sig0'])
    R.to_pickle(f'{OUT}/{name}.pkl'); print(name, 'done', round(time.time() - t, 1), 's', [len(x) for x in ks])

if __name__ == '__main__':
    run(sys.argv[1])
