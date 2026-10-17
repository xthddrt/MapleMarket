"""The LP's buy and sell factors in many narrow fair buckets, out to the most expensive items (owner, 2026-10-16: "give
me a gradient ... the most expensive item is 2.5mil ... the most expensive scroll is 700k ... instead of doing fits
across the 4 buckets, can you not just give me more buckets in the LP").

Solve the one-shop LP (or_lp.py, steady window, the banded selling-speed curve), then per kind and per fair bucket
(log-spaced edges BUCKETS): the sold-weighted r and b of the items the LP trades there. A bucket where the LP trades no
item (held items, the dearest ones, no deals) is left empty; with --fill it gets the LP's own logic at the
bucket's middle fair, marked '*':

    break-even buy price  p(fair) = max_r (r fair (1 - FEE) - pi / lam(r, fair)) / (1 + RHO_H t)   (pi: the LP's slot-hour
    value; t: hours the mesos is tied up, 1/lam for an NX piece, STACK_H for a scroll unit, + WORK_H)
    r = its argmax;  b = p / fair  (with --owner-rules: clipped to the owner's 0.35 floor and 0.80 cap)

(that formula reproduces the LP's per-item answers: b exactly, r within the LP's price step). r = list price / fair
(live s = r / the store room's location factor; the 3% fee is in the LP); b = buy price / fair.

    .venv-research/Scripts/python.exe research/optimize/or_gradient.py [--M 5e6] [--open 0.90] [--shops 1]
    -> prints the table, writes research/optimize/or_gradient.json
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import or_lp as L  # noqa: E402

FLOOR = 0.35                          # the owner's always-buy floor (buy_rule.ALWAYS_BUY)
TOP = {'nx': 3e6, 'scroll': 1e6}      # the dearest NX ~2.45M, the dearest scroll ~0.7M
# (b is the LP's own break-even, unclipped, unless or_lp.OWNER_RULES: then the owner's floor 0.35 and cap 0.80)
BUCKETS = [5e3, 7.5e3, 10e3, 15e3, 20e3, 30e3, 40e3, 50e3, 65e3, 80e3, 100e3, 130e3, 170e3, 220e3, 300e3, 400e3,
           550e3, 750e3, 1e6, 1.5e6, 2e6, 3e6]
LIQ = 'bt_liq_corrected_from48_bands.json'
FILL = False   # --fill: buckets without a traded item get the LP's break-even formula ('*')
R = np.arange(0.50, 1.6001, 0.0025)


def closed(liq, pi, kind, F):
    """The LP's logic for one unit: pay p, list at r x F; it holds a slot 1/lam hours (pi each) and ties up p for
    t hours (RHO_H each; t = 1/lam for an NX piece, STACK_H for a scroll unit, + WORK_H in transit). Break-even price:
    p = (r F (1 - FEE) - pi / lam) / (1 + RHO_H t); r maximises it; b = p / F."""
    lam = L.lam(liq, kind, R, F)
    t = (1 / lam if kind == 'nx' else L.STACK_H) + L.WORK_H
    p = (R * F * (1 - L.FEE) - pi / lam) / (1 + L.RHO_H * t)
    j = int(np.argmax(p))
    return float(R[j]), float(p[j] / F)


def build(M=5e6, open_=0.90, shops=1, hours=(48, 213), liq_file=LIQ):
    L.OPEN, L.SHOP_MAX, L.SEARCH_H = open_, shops, 0.0
    res = L.solve(*hours, M, 'quotes', liq_file)
    pi = res['pi_slot_hour']
    liq = json.load(open(os.path.join(HERE, liq_file), encoding='utf-8'))
    P = pd.DataFrame(res['per_item'])
    P = P[P.sold_h > 1e-6]   # (an item bought only to hold has no list price; held stock is ~0 in the shared-shop model)
    out = {'slot_hour_value': pi, 'profit_h': res['objective_h'], 'M': M, 'open': open_, 'shops': shops,
           'hours': list(hours), 'liq': liq_file}
    for kind in ('nx', 'scroll'):
        rows = []
        for lo, hi in zip(BUCKETS[:-1], BUCKETS[1:]):
            if lo >= TOP[kind]:
                break
            z = P[(P.kind == kind) & (P.fair >= lo) & (P.fair < hi)]
            mid = float(np.sqrt(lo * hi))
            if len(z):
                r = float(np.average(z.list_r, weights=z.sold_h))
                bb = np.clip(z.b_dual, FLOOR, L.CAP) if L.OWNER_RULES else z.b_dual   # (no owner floor/cap by default)
                b = float(np.average(bb, weights=z.sold_h))
                src = f'LP {len(z)} item' + 's' * (len(z) > 1)
            elif FILL:   # (off by default, owner 2026-10-16: "if there is no traded item in that bucket then don't have a value")
                r, braw = closed(liq, pi, kind, mid)
                b = float(np.clip(braw, FLOOR, L.CAP)) if L.OWNER_RULES else braw
                src = '* formula' + (' (worth a slot only at the floor)' if braw < FLOOR else '')
            else:
                r = b = None
                src = 'no traded item'
            rows.append({'lo': lo, 'hi': hi, 'r': r, 'b': b, 'source': src})
        out[kind] = rows
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--M', type=float, default=5e6)
    ap.add_argument('--open', type=float, default=0.90)
    ap.add_argument('--shops', type=float, default=1)
    ap.add_argument('--rho', type=float, default=L.RHO_H)
    ap.add_argument('--fill', action='store_true')
    ap.add_argument('--owner-rules', action='store_true')
    a = ap.parse_args()
    L.OWNER_RULES = a.owner_rules
    FILL = a.fill
    L.RHO_H = a.rho
    T = build(a.M, a.open, a.shops)
    json.dump(T, open(os.path.join(HERE, 'or_gradient.json'), 'w'), indent=1)
    print(f"one-shop LP: total profit {T['profit_h']:,.0f}/h (MTM {L.MTM}, mark {L.MARK_MODE}), slot-hour value {T['slot_hour_value']:,.0f}, "
          f"slot use cap {L.SLOT_UTIL:.0%}, capital charge {L.RHO_H:.2%}/h")
    for kind in ('nx', 'scroll'):
        print(f'--- {kind}: fair bucket | r (list / fair) | b (buy / fair) | margin r x 0.97 - b | source')
        for z in T[kind]:
            if z['r'] is None:
                print(f"   {z['lo']:>9,.0f} - {z['hi']:>9,.0f} |   -   |   -   |   -    | {z['source']}")
            else:
                print(f"   {z['lo']:>9,.0f} - {z['hi']:>9,.0f} | {z['r']:.3f} | {z['b']:.3f} | {z['r'] * 0.97 - z['b']:+.3f} | {z['source']}")
