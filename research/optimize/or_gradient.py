"""Smooth buy and sell factors from the LP (owner, 2026-10-16: "instead of buckets, give me a gradient so i can adjust my
b and s factors more smoothly"): solve the one-shop LP (or_lp.py, the steady window), then fit each kind's per-item
answers as a curve of x = log10(fair / 50,000), weighted by units sold an hour:

    r(fair) = list price / fair       linear in x (NX) or quadratic in x (scrolls: the better fit)
    b(fair) = buy price / fair        the same; fitted on the items under the 0.80 cap, then clipped to [0.35, 0.80]

Fair is clamped to the range of the items the LP trades (outside it the curve isn't data). Live: s = r / the store
room's location factor; the 3% fee is in the LP, not in r.

    .venv-research/Scripts/python.exe research/optimize/or_gradient.py [--M 5e6] [--open 0.90] [--shops 1]
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import or_lp as L  # noqa: E402

GRID = (5e3, 10e3, 15e3, 20e3, 30e3, 40e3, 50e3, 75e3, 100e3, 150e3, 200e3, 300e3, 500e3, 1e6)
FORM = {'nx': 1, 'scroll': 2}   # polynomial degree in x per kind (the better weighted fit on 2026-10-16)


def fit(M=5e6, open_=0.90, shops=1, hours=(48, 213), liq='bt_liq_corrected_from48.json'):
    L.OPEN, L.SHOP_MAX, L.SEARCH_H = open_, shops, 0.0
    a = pd.DataFrame(L.solve(*hours, M, 'quotes', liq)['per_item'])
    a = a[a.sold_h > 1e-6].assign(b=lambda z: np.minimum(z.b_dual, L.CAP))
    out = {}
    for kd, deg in FORM.items():
        x = a[a.kind == kd]
        f = (lambda F, *p: sum(p[k] * np.log10(F / 50_000) ** k for k in range(len(p))))
        for var, z in (('r', x.rename(columns={'list_r': 'r'})), ('b', x[x.b < L.CAP - 1e-3])):
            p, _ = curve_fit(f, z.fair.values, z[var].values, p0=[0.8] + [0.1] * deg, sigma=1 / np.sqrt(z.sold_h.values))
            out[(kd, var)] = p
        out[(kd, 'range')] = (float(x.fair.min()), float(x.fair.max()))
    return out


def value(fits, kind, var, fair):
    lo, hi = fits[(kind, 'range')]
    x = np.log10(np.clip(fair, lo, hi) / 50_000)
    v = sum(c * x ** k for k, c in enumerate(fits[(kind, var)]))
    return float(np.clip(v, L.ALWAYS_BUY if hasattr(L, 'ALWAYS_BUY') else 0.35, L.CAP)) if var == 'b' else float(v)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--M', type=float, default=5e6)
    ap.add_argument('--open', type=float, default=0.90)
    ap.add_argument('--shops', type=float, default=1)
    a = ap.parse_args()
    F = fit(a.M, a.open, a.shops)
    for kd in FORM:
        terms = lambda p: ' '.join(f"{c:+.4f}" + ('' if k == 0 else ' x' if k == 1 else f' x^{k}') for k, c in enumerate(p))
        lo, hi = F[(kd, 'range')]
        print(f"{kd}: r = {terms(F[(kd, 'r')])};  b = clip({terms(F[(kd, 'b')])}, 0.35, 0.80);  "
              f"x = log10(fair / 50,000), fair clamped to [{lo:,.0f}, {hi:,.0f}]")
    print(f"{'fair':>10} | {'NX r':>6} {'NX b':>6} | {'scroll r':>8} {'scroll b':>8}")
    for g in GRID:
        print(f"{g:>10,.0f} | {value(F, 'nx', 'r', g):6.3f} {value(F, 'nx', 'b', g):6.3f} | "
              f"{value(F, 'scroll', 'r', g):8.3f} {value(F, 'scroll', 'b', g):8.3f}")
