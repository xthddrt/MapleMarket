"""Controlled probes in the test window on item-keyed events (report only; nothing is tuned here).
Uses the smoothness judge's perturbations (judge/probe.py: step +0.1 log10 from T0 = test start + 2 h,
one +0.3 log10 sale at T0, a cheap shop of 5 asks at -0.2 log10 at T0; key choice unchanged) plus a ramp
(+log10(1.3) * min((t - T0)/12 h, 1) on all sales and quotes of the step keys). Writes probe_v3.csv."""
import copy, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa
sys.path.insert(0, os.path.join(common.FP, 'judge'))
import probe as J  # noqa
from data import Events, T_CUTOFF  # noqa

def ramp(ev, keys):
    S, Qd = ev.sales.copy(), ev.quotes.copy()
    sh = lambda t: np.log10(1.3) * np.clip((t - J.T0) / 0.5, 0, 1)
    m = S.key.isin(keys); S.loc[m, 'lp'] += sh(S.loc[m, 't_known'].values)
    m = Qd.key.isin(keys); Qd.loc[m, 'lp'] += sh(Qd.loc[m, 't'].values)
    return Events(S, Qd, ev.keys), sh

def main():
    ev = common.item_ev()
    ks = J.pick_keys(ev)
    rows = []
    for name in ['B2', 'fair_v2', 'fair_v3']:
        f = common.make(name)
        f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
        def pred(e, keys):
            g = copy.copy(f); g.prepare(e)
            return {k: np.asarray(g.predict(k, J.TIMES.copy())[0], float) for k in keys}
        allk = ks[0] + ks[1] + ks[2]
        base = pred(ev, allk)
        for kind, keys in zip(['step', 'sale', 'quotes'], ks):
            p = pred(J.perturb(ev, kind, keys), keys)
            rows += [(name, kind, k, (t - J.T0) * 24, p[k][i] - base[k][i], J.STEP if kind == 'step' else np.nan)
                     for k in keys for i, t in enumerate(J.TIMES)]
        e2, sh = ramp(ev, ks[0])
        p = pred(e2, ks[0])
        rows += [(name, 'ramp', k, (t - J.T0) * 24, p[k][i] - base[k][i], float(sh(t))) for k in ks[0]
                 for i, t in enumerate(J.TIMES)]
    R = pd.DataFrame(rows, columns=['model', 'probe', 'key', 'h', 'dfair', 'true'])
    R['h'] = R.h.round(3)
    R.to_csv(os.path.join(HERE, 'probe_v3_raw.csv'), index=False)
    out = {}
    for m, g in R.groupby('model'):
        r = {}
        for kind in ('step', 'ramp'):
            x = g[(g.probe == kind) & (g.h > 0)]
            share = (x.dfair / x.true).groupby(x.h).median()
            for h in (1, 2, 4, 6, 10):
                r[f'{kind}_{h}h'] = float(share.loc[np.isclose(share.index, h)].iloc[0])
            if kind == 'step':
                r['t50_h'] = float(share[share >= 0.5].index.min()) if (share >= 0.5).any() else np.nan
                r['t90_h'] = float(share[share >= 0.9].index.min()) if (share >= 0.9).any() else np.nan
            else:
                lag = (x.true - x.dfair).groupby(x.h).median()
                r['ramp_lag_10h_log10'] = float(lag.loc[np.isclose(lag.index, 10)].iloc[0])
        for kind, lab in (('sale', 'sale2x'), ('quotes', 'cheapshop')):
            x = g[g.probe == kind]
            r[f'{lab}_peak_med'] = float(x.groupby('key').dfair.apply(lambda v: v.abs().max()).median())
        out[m] = r
    T = pd.DataFrame(out).T
    T.to_csv(os.path.join(HERE, 'probe_v3.csv'))
    print(T.round(3).to_string())

if __name__ == '__main__':
    main()
