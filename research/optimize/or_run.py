"""One entry point for the buy / sell / shop decision (OR_PIPELINE.md): solve the steady-state LP (or_lp.py) on the
steady market (from day 2) and print the comparison table: flexible shops (with and without a search cost) and exactly
one shop, with the list price r and the buy factor b by kind and fair band (owner, 2026-10-16).

    .venv-research/Scripts/python.exe research/optimize/or_run.py [--M 5e6] [--open 0.90] [--hours 0:213]

r: list price / fair (the LP's decision); live s = r / the store room's location factor. The 3% fee is charged in the
LP's objective, not in r or s.
b: buy at or under b x fair (no fee on buying); capped at 0.80 (owner rule).
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import or_lp as L  # noqa: E402

BANDS = ((0, 25e3), (25e3, 60e3), (60e3, 150e3), (150e3, 1e12))


def row(name, h0, h1, M, shop_max, search_h, episode_h=6.0, liq='bt_liq_corrected.json'):
    L.SHOP_MAX, L.SEARCH_H, L.EPISODE_H = shop_max, search_h, episode_h
    r = L.solve(h0, h1, M, 'quotes', liq)
    P = pd.DataFrame(r['per_item'])
    a = P[P.sold_h > 1e-6]
    cells = []
    for kd in ('nx', 'scroll'):
        for lo, hi in BANDS:
            z = a[(a.kind == kd) & (a.fair >= lo) & (a.fair < hi)]
            cells.append(f"{np.average(z.list_r, weights=z.sold_h):.2f}/"
                         f"{min(L.CAP, np.average(z.b_dual, weights=z.sold_h)):.2f}" if len(z) else '  -  ')
    print(f"{name:42} {r['profit_h']:8,.0f}/h  scrapers {r['B']:.2f} shops {r['S']:.2f}  slot-hour {r['pi_slot_hour']:5,.0f}  "
          f"spend {r['spend_h']:8,.0f}/h | " + '  '.join(cells))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--M', type=float, default=5e6)
    ap.add_argument('--open', type=float, default=0.90)
    ap.add_argument('--hours', default='48:213')   # (the steady market: from day 2)
    ap.add_argument('--liq', default='bt_liq_corrected_from48.json')
    a = ap.parse_args()
    L.OPEN = a.open
    h0, h1 = map(int, a.hours.split(':'))
    print(f'M {a.M:,.0f}, open {a.open:.0%}, hours {h0}-{h1}; r/b (r = list price / fair; live s = r / the room factor) by fair band: NX <25k 25-60k 60-150k 150k+ | '
          f'scroll <25k 25-60k 60-150k 150k+')
    for name, mx, sh, ep in (('flexible shops, no search cost', 3, 0.0, 6.0), ('flexible shops, 1 h search per 6 h stint', 3, 1.0, 6.0),
                             ('flexible shops, 1 h search per 3 h stint', 3, 1.0, 3.0), ('exactly 1 shop (permanent spot)', 1, 0.0, 6.0)):
        row(name, h0, h1, a.M, mx, sh, ep, a.liq)
