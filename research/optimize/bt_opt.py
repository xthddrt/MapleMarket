"""Fit the buy factor b(fair, M, kind), the sell factor s(fair, kind) and the scraper/shop split (bt_sim.py) on the first
rolling folds: fit on the first 20/40/60/80% of the hours, test on the next 20% (owner, 2026-10-16). Nothing calibrated to our own
records: deals and selling speed from the market under the new fair.

    .venv-research/Scripts/python.exe research/optimize/bt_opt.py --fold 1..4 [--overlap 0.5] [--cash 0.8] [--n 600]
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bt_sim as B  # noqa: E402

TOTAL = 5_000_000
NAMES = ['nx_beta', 'nx_A', 'nx_gamma', 'sc_beta', 'sc_A', 'sc_gamma', 'nx_s0', 'nx_s1', 'sc_s0', 'sc_s1', 'logX']
LO = np.array([0.40, 0, 0.0, 0.40, 0, 0.0, 0.70, -0.2, 0.70, -0.2, np.log(2e5)])
HI = np.array([0.90, 40e3, 1.5, 0.90, 20e3, 1.5, 1.10, 0.2, 1.10, 0.2, np.log(2e7)])
START = np.array([0.72, 9e3, 0.5, 0.72, 2e3, 0.5, 0.94, 0.0, 0.97, 0.0, np.log(1.5e6)])


def theta(x):
    return {'nx_b': (x[0], x[1], x[2]), 'scroll_b': (x[3], x[4], x[5]), 'nx_s': (x[6], x[7]),
            'scroll_s': (x[8], x[9]), 'X': float(np.exp(x[10]))}


def score(x, h0, h1, cash, stock):
    return B.run(B.Policy(theta(np.clip(x, LO, HI))), h0, h1, cash, stock)


def fit(h0, h1, cash, stock, n, rng):
    best_x, best = START.copy(), score(START, h0, h1, cash, stock)
    for _ in range(n):                           # random search, the box
        x = LO + rng.random(len(LO)) * (HI - LO)
        f = score(x, h0, h1, cash, stock)
        if f > best:
            best_x, best = x, f
    step = (HI - LO) * 0.15
    for _ in range(n):                           # local: coordinate steps, shrinking
        improved = False
        for j in range(len(LO)):
            for sgn in (1, -1):
                x = best_x.copy()
                x[j] = np.clip(x[j] + sgn * step[j], LO[j], HI[j])
                f = score(x, h0, h1, cash, stock)
                if f > best:
                    best_x, best, improved = x, f, True
        if not improved:
            step *= 0.5
            if (step / (HI - LO)).max() < 0.002:
                break
    return best_x, best


def describe(x):
    th = theta(x)
    out = {'buy factor b (price <= b x fair)': {}, 'sell factor s (list at s x fair x location)': {}}
    for kind in ('nx', 'scroll'):
        for M in (1e6, 3e6, 5e6, 10e6):
            out['buy factor b (price <= b x fair)'][f'{kind} M={M / 1e6:.0f}M'] = \
                {f'{F // 1000}k': round(B.b_of(th, kind, F, M), 3) for F in (5e3, 20e3, 50e3, 150e3, 500e3)}
        out['sell factor s (list at s x fair x location)'][kind] = \
            {f'{F // 1000}k': round(B.s_of(th, kind, F), 3) for F in (5e3, 20e3, 50e3, 150e3, 500e3)}
    out['stock per shop X'] = round(th['X'])
    out['params'] = dict(zip(NAMES, [round(float(v), 4) for v in x]))
    return out


if __name__ == '__main__':
    # rolling validation (owner, 2026-10-16): fit on the first 20% of the hours, test on the next 20%; the first 40%,
    # the next 20%; ... the first 80%, the last 20%. --fold k (1..4) runs one of them (they run in parallel).
    ap = argparse.ArgumentParser()
    ap.add_argument('--fold', type=int, required=True)
    ap.add_argument('--overlap', type=float, default=None)
    ap.add_argument('--cash', type=float, default=0.03)
    ap.add_argument('--n', type=int, default=1500)
    a = ap.parse_args()
    B.OVERLAP = a.overlap
    cut = [int(round(B.NH * q)) for q in (0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    h_fit, h_test = (0, cut[a.fold]), (cut[a.fold], cut[a.fold + 1])
    cash, stock = B.start_stock(TOTAL, *h_fit, frac_cash=a.cash)   # (the start's stock from the fit hours' deals)
    B.set_demand_hours(*h_fit)   # (the demand cap from the fit hours only)
    t = time.time()
    x, f = fit(*h_fit, cash, stock, a.n, np.random.default_rng(a.fold))
    res = {'setup': {'fold': a.fold, 'fit hours': h_fit, 'test hours': h_test, 'overlap': a.overlap,
                     'start cash share': a.cash, 'fit seconds': round(time.time() - t)}}
    for name, (h0, h1) in (('fit', h_fit), ('test', h_test)):
        for who, pol in (('today', B.Policy(today=True)), ('fitted', B.Policy(theta(x)))):
            r, st = B.run(pol, h0, h1, cash, stock, stats=True)
            res[f'{name} {who}'] = {k: round(v) for k, v in st.items()}
    res['fitted'] = describe(x)
    print(json.dumps(res, indent=1))
