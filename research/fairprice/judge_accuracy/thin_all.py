"""Judge: thin keys (1-9 known non-fat-finger sales; the harness scores only >= 10) for every candidate and B2.
Each model is fit on events truncated at T_CUTOFF, prepared on the full events, and queried at seen_at - 1 s.
Reports accuracy and band calibration on the common set where every model gives a finite prediction, and
each model's own coverage (share of thin sales it can price at all)."""
import importlib.util
import os
import sys
import time
import numpy as np
import pandas as pd
from scipy.stats import norm

H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
C = '/Users/sallyliu/MapleMarket/research/fairprice/candidates'
sys.path.insert(0, H)
from data import load_events, T_START, T_END, T_CUTOFF, ONE_SECOND  # noqa

Z80 = norm.ppf(0.9)


def load(path, cls):
    sys.path.insert(0, os.path.dirname(path))
    mod_name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(mod_name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = m
    spec.loader.exec_module(m)
    return getattr(m, cls)


MODELS = {
    'B2': (f'{H}/baselines.py', 'B2SpecBlend', {}),
    'EWMA': (f'{C}/robust_ewma/model.py', 'RobustEWMA', {}),
    'KAL': (f'{C}/kalman/kalman.py', 'KalmanFair', dict(q_scale=0.1, fix_p=0.5, pd0_drift=1.6e-5, qd_min=1e-7,
                                                          quote_bias_state=True, kappa_per_segment=True,
                                                          load_params=f'{C}/kalman/params_pretest_qb.json')),
    'HIER': (f'{C}/hierarchical/hier2.py', 'Hier2Forecaster', dict(dmax=0.008, dmax_q=0.006, tau_I=0.04)),
    'CQ': (f'{C}/censored_quotes/variants.py', 'CQ_OutcomesBookMix', {}),
    'KS': (f'{C}/kernel_smoother/kernel_smoother.py', 'KernelSmootherV2', {}),
}


def main():
    ev = load_events()
    s = ev.sales[(ev.sales.t_known >= T_START) & (ev.sales.t_known <= T_END)].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    thin = s[s.n_known < 10].reset_index(drop=True)
    print('thin test sales', len(thin), 'keys', thin.key.nunique(), thin.groupby('n_known').size().to_dict())
    pre = ev.truncate(T_CUTOFF)
    for name, (path, cls, kw) in MODELS.items():
        t0 = time.time()
        f = load(path, cls)(**kw)
        f.fit(pre, T_CUTOFF)
        f.prepare(ev)
        fa = np.full(len(thin), np.nan)
        sg = np.full(len(thin), np.nan)
        for k, idx in thin.groupby('key').indices.items():
            g = thin.iloc[idx].sort_values('t')
            try:
                a, b = f.predict(k, g.t.values)
            except Exception as e:  # noqa
                print(name, k, 'error', repr(e)[:80]); continue
            fa[g.index.values] = a
            sg[g.index.values] = b
        thin['f_' + name] = fa
        thin['s_' + name] = sg
        print(name, f'{time.time() - t0:.0f} s', 'finite', np.isfinite(fa).mean().round(3))
        sys.stdout.flush()
    thin.to_pickle(os.path.join(os.path.dirname(__file__), 'thin_preds.pkl'))
    report(thin)


def st(d, n):
    e = d.lp - d['f_' + n]
    z = e / d['s_' + n]
    lo, hi = d['f_' + n] - Z80 * d['s_' + n], d['f_' + n] + Z80 * d['s_' + n]
    is80 = (hi - lo) + 10 * np.maximum(lo - d.lp, 0) + 10 * np.maximum(d.lp - hi, 0)
    return dict(medAE=100 * (10 ** e.abs().median() - 1), meanAE=e.abs().mean(), bias=e.mean(),
                cov1=100 * (z.abs() <= 1).mean(), cov2=100 * (z.abs() <= 2).mean(), IS80=is80.mean())


def report(thin):
    names = list(MODELS)
    thin = thin[~thin.fat_finger]
    ok = np.all([np.isfinite(thin['f_' + n]) & (thin['s_' + n] > 0) for n in names], axis=0)
    print('\nown coverage (% of thin sales priced):')
    for nb, g in thin.groupby(pd.cut(thin.n_known, [-1, 0, 4, 9], labels=['0', '1-4', '5-9']), observed=True):
        print(f'  n_known {nb} ({len(g)} sales):', {n: round(100 * np.isfinite(g['f_' + n]).mean(), 1) for n in names})
    c = thin[ok]
    print(f'\ncommon set: {len(c)} sales, {c.key.nunique()} keys')
    rows = []
    for lab, d in [('ALL', c)] + [(f'nk {a}-{b}', c[c.n_known.between(a, b)]) for a, b in ((1, 4), (5, 9))] + \
            [(seg, c[c.segment == seg]) for seg in ['Etc', 'Use', 'Cash/NX', 'Equip']]:
        for n in names:
            r = {'group': lab, 'n': len(d), 'model': n}
            r.update(st(d, n))
            rows.append(r)
    R = pd.DataFrame(rows)
    out = R.pivot(index='group', columns='model')
    pd.set_option('display.width', 250)
    for m in ['medAE', 'meanAE', 'bias', 'cov1', 'cov2', 'IS80']:
        print(f'\n{m}'); print(out[m][names].round(3).to_string())
    print('\nn per group', R.groupby('group').n.first().to_dict())
    R.to_csv(os.path.join(os.path.dirname(__file__), 'thin_breakdown.csv'), index=False)
    # items resampled paired meanAE vs B2 on common set
    print('\npaired meanAE vs B2 on thin common set (items resampled):')
    rng = np.random.default_rng(0)
    for n in names[1:]:
        dd = (c.lp - c['f_' + n]).abs() - (c.lp - c['f_B2']).abs()
        per = pd.DataFrame({'d': dd, 'key': c.key}).groupby('key').d.agg(['sum', 'size'])
        w = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=2000)
        stt = (w @ per['sum'].values) / (w @ per['size'].values)
        print(f'  {n}: {dd.mean():+.4f} [{np.quantile(stt, .025):+.4f}, {np.quantile(stt, .975):+.4f}]')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'report':
        report(pd.read_pickle(os.path.join(os.path.dirname(__file__), 'thin_preds.pkl')))
    else:
        main()
