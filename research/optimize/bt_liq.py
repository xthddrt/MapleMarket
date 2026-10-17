"""How fast a listing sells by its price vs the (new) fair, from the whole market (owner, 2026-10-16: "estimate
liquidation by listing price vs fair price ... check all sales data"; no calibration to our own records):

    rate(r, fair) = units sold at price/fair r  /  listing-hours on the book at price/fair r        (per kind)
    fitted:  log rate = a + b (r - 1) + c L + d (r - 1) L,   L = log10(fair / 50k)   (Poisson, exposure-weighted)

Sales: every recorded sale (sold, partial, first sight; bt_inputs.pkl, fair 1 s before). Exposure: every quote
reading of a traded item, from its scan to its next look (at most CAP_H), at the fair of that hour. Writes
research/optimize/bt_liq.json.

    .venv-research/Scripts/python.exe research/optimize/bt_liq.py
"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.path.join(HERE, '..', 'fairprice')
for p in (os.path.join(FP, 'harness'), FP):
    sys.path.insert(0, p)
from data import load_events  # noqa: E402

CAP_H = 6.0
R_LO, R_HI, R_STEP = 0.5, 1.6, 0.025
L_STEP = 0.1


def main():
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    hours, grid, kind = D['hours'], D['fair_grid'], D['kind']
    q = load_events(index=False).quotes
    q = q[q.key.isin(grid.keys())]
    h = np.floor((q.t.values - hours[0]) * 24).astype(int)
    ok = (h >= 0) & (h < len(hours))
    q, h = q[ok], h[ok]
    fair = np.array([grid[k][i] for k, i in zip(q.key.values, h)])
    end = np.where(np.isfinite(q.valid_until.values), q.valid_until.values, q.t.values + CAP_H / 24)
    expo = np.clip((end - q.t.values) * 24, 0, CAP_H)
    Q = pd.DataFrame({'kind': q.key.map(kind).values, 'r': q.price_each.values / fair, 'fair': fair, 'e': expo})
    S = D['sales'].assign(r=lambda x: x.price / x.fair)[['kind', 'r', 'fair', 'units']]
    out = {}
    for kd in ('nx', 'scroll'):
        def binned(df, w):
            x = df[(df.kind == kd) & np.isfinite(df.r) & (df.r >= R_LO) & (df.r < R_HI) & (df.fair > 0)]
            rb = np.floor((x.r - R_LO) / R_STEP).astype(int)
            lb = np.floor(np.log10(x.fair / 50_000) / L_STEP).astype(int)
            return x.groupby([rb.values, lb.values])[w].sum()
        y = binned(S, 'units')
        e = binned(Q, 'e')
        t = pd.concat([y.rename('y'), e.rename('e')], axis=1).fillna(0)
        t = t[t.e > 0]
        rr = R_LO + (t.index.get_level_values(0).values + 0.5) * R_STEP - 1
        L = (t.index.get_level_values(1).values + 0.5) * L_STEP
        X = np.column_stack([np.ones_like(rr), rr, L, rr * L])
        yy, ee = t.y.values, t.e.values

        def nll(th):
            eta = X @ th
            return -(yy * eta - ee * np.exp(eta)).sum()
        th = minimize(nll, np.array([np.log(yy.sum() / ee.sum()), -5, 0, 0]), method='BFGS').x
        out[kd] = dict(zip('abcd', map(float, th)), units=float(yy.sum()), listing_hours=float(ee.sum()))
        # the raw curve at fair ~50k (|L| < 0.15) and overall, for the record
        print(f'{kd}: rate = exp({th[0]:.3f} + {th[1]:.2f}(r-1) + {th[2]:.2f}L + {th[3]:.2f}(r-1)L)  '
              f'units {yy.sum():,.0f} / listing-hours {ee.sum():,.0f}')
        for F in (5_000, 20_000, 50_000, 150_000, 500_000):
            LL = np.log10(F / 50_000)
            rates = [np.exp(th[0] + th[1] * (r - 1) + th[2] * LL + th[3] * (r - 1) * LL) for r in (0.8, 0.9, 0.95, 1.0, 1.1)]
            print(f'   fair {F:>7,}: units per listing-hour at r 0.80/0.90/0.95/1.00/1.10: '
                  + ' / '.join(f'{x:.3f}' for x in rates))
    json.dump(out, open(os.path.join(HERE, 'bt_liq.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
