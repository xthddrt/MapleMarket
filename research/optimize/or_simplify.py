"""How close each simplified LP (or_simple.py) comes to the full model's recommendation (or_lp.py, the 2026-10-16 grid):
per item, the list price r and the buy cut-off b (weighted by the full model's units sold), which items are traded,
and profit; plus the 21-bucket grid's largest differences.

    .venv-research/Scripts/python.exe research/optimize/or_simplify.py
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import or_simple as Sm  # noqa: E402

BUCKETS = [5e3, 7.5e3, 10e3, 15e3, 20e3, 30e3, 40e3, 50e3, 65e3, 80e3, 100e3, 130e3, 170e3, 220e3, 300e3, 400e3,
           550e3, 750e3, 1e6, 1.5e6, 2e6, 3e6]


def reference():
    import or_lp as L
    L.OPEN, L.SHOP_MAX = 0.90, 1
    r = L.solve(48, 213, 5e6, 'quotes', 'bt_liq_corrected_from48_bands.json', iters=6)
    return r['objective_h'], pd.DataFrame(r['per_item'])


def grid(P):
    a = P[P.sold_h > 1e-6]
    out = {}
    for kd in ('nx', 'scroll'):
        for lo, hi in zip(BUCKETS[:-1], BUCKETS[1:]):
            z = a[(a.kind == kd) & (a.fair >= lo) & (a.fair < hi)]
            if len(z):
                out[(kd, lo)] = (np.average(z.list_r, weights=z.sold_h), np.average(z.b_dual, weights=z.sold_h))
    return out


def compare(ref_P, P):
    m = ref_P[['key', 'sold_h', 'list_r', 'b_dual']].merge(P[['key', 'sold_h', 'list_r', 'b_dual']], on='key', suffixes=('', '_s'))
    tr, ts = m.sold_h > 1e-6, m.sold_h_s > 1e-6
    both = m[tr & ts]
    w = both.sold_h
    jac = (tr & ts).sum() / max((tr | ts).sum(), 1)
    dr = float(np.average(abs(both.list_r - both.list_r_s), weights=w)) if len(both) else np.nan
    db = float(np.average(abs(both.b_dual - both.b_dual_s), weights=w)) if len(both) else np.nan
    sold_share = float(m[tr & ts].sold_h.sum() / max(m[tr].sold_h.sum(), 1e-9))
    g0, g1 = grid(ref_P), grid(P)
    keys = set(g0) & set(g1)
    gmax = max((max(abs(g0[k][0] - g1[k][0]), abs(g0[k][1] - g1[k][1])) for k in keys), default=np.nan)
    gmiss = len(set(g0) ^ set(g1))
    return dict(item_overlap=jac, ref_units_covered=sold_share, mean_abs_dr=dr, mean_abs_db=db, grid_max_diff=gmax,
                grid_cells_differ=gmiss)


VARIANTS = {
    'A core: 4-param speed, demand cap': dict(),
    'B core + cash (purchases paid by sales)': dict(cash=True),
    'C core + banded speed': dict(bands=True, liq='bt_liq_corrected_from48_bands.json'),
    'D core + banded speed + cash': dict(bands=True, liq='bt_liq_corrected_from48_bands.json', cash=True),
    'E core without the demand cap': dict(demand=False),
    'F core + capital row (M 5M)': dict(capital=True),
}

if __name__ == '__main__':
    obj, ref = reference()
    print(f'reference (full model): profit {obj:,.0f}/h, items traded {int((ref.sold_h > 1e-6).sum())}')
    for name, kw in VARIANTS.items():
        r = Sm.solve(**kw)
        P = pd.DataFrame(r['per_item'])
        c = compare(ref, P)
        print(f"{name:42} profit {r['profit_h']:8,.0f}/h | items traded {int((P.sold_h > 1e-6).sum()):3d}, overlap {c['item_overlap']:.2f}, "
              f"ref units covered {c['ref_units_covered']:.2f} | per item |dr| {c['mean_abs_dr']:.3f} |db| {c['mean_abs_db']:.3f} | "
              f"grid: max diff {c['grid_max_diff']:.3f}, cells present/absent differ {c['grid_cells_differ']}")
