"""Smooth buy and sell factors from the simple LP, to apply at each item's exact fair (owner, 2026-10-16: "a smoothed
version of the simple LP model's factors so i can apply it to each individual fair value").

From the simple LP (or_simple.py) solved on the snapshot: the slot-hour value pi_slot and the cash value pi. At any
fair F, the LP's own logic gives the best list price and buy cut-off (it reproduces the LP's per-item answers to within
0.007 / 0.001, 2026-10-16):

    value of a unit  v(F) = max_r [ r F (1 - FEE) - pi_slot / lam(r, F) ]
    r(F) = its argmax                       (list price / fair; live s = r / the store room's location factor)
    b(F) = v(F) / (F (1 + pi))              (buy cut-off / fair)

Written as KNOTS anchor points per kind, evenly spaced in log10(fair) from the cheapest item the LP trades to the
dearest item of the kind in the snapshot;
between them, straight-line interpolation in log10(fair); outside the range, the end value. A light smoothing (a
3-point running mean in log fair) takes out the kinks of the banded selling-speed curve. Writes or_smooth.json.

    .venv-research/Scripts/python.exe research/optimize/or_smooth.py [--knots 13]
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import or_simple as Sm  # noqa: E402

R = np.arange(0.40, 1.6001, 0.0025)


def curve(liq, kind, F, pi_slot, pi, rho=0.0, o=Sm.DEFAULT):
    """(r, b) at fair F: the LP's closed form. A listing-hour pays its slot (pi_slot) and, with the capital row on, the
    mesos its stock ties up (rho x the LP's capital use of a listing); a buy pays 1 + pi + rho x its hours in transit."""
    lam = Sm.lam(liq[kind], kind, R, F)
    tied = (1.0 if kind == 'nx' else np.maximum(1.0, lam * 12)) * o['cost_share'] * F
    v = R * F * (1 - Sm.FEE) - (pi_slot + rho * tied) / lam
    j = int(np.argmax(v))
    return float(R[j]), max(0.0, float(v[j] / (F * (1 + pi + rho * o['work_h']))))   # (b: 0 = never bought)


def build(knots=13, **kw):
    o = {**Sm.DEFAULT, **kw}
    res = Sm.solve(**kw)
    P = pd.DataFrame(res['per_item'])
    t = P[P.sold_h > 1e-6]
    liq = Sm.load_liq(o)
    out = {'slot_hour': res['slot_hour'], 'pi': o['pi'], 'rho': res.get('rho', 0.0), 'shops': o['shops'], 'scrapers': o['scrapers'], 'open': o['open']}
    for kind in ('nx', 'scroll'):
        x = t[t.kind == kind]
        lo = float(P[P.kind == kind].fair.min())                        # from the cheapest item of the kind (owner,
        #   2026-10-17: "LP covers all fairs": below what the LP trades, b comes out 0 or less (never bought) and r is
        #   still the best list price)
        hi = max(float(P[P.kind == kind].fair.max()), latest_max(kind))   # to the dearest item of the kind, at its
        #   median or latest fair, whichever is higher (owner,
        #   2026-10-16: "extend it to the most expensive items"; the LP's formula, on the selling-speed data up there)
        fine = np.logspace(np.log10(lo), np.log10(hi), 4 * knots)       # the curve, finely
        cr = np.array([curve(liq, kind, f, res['slot_hour'], o['pi'], res.get('rho', 0.0), o) for f in fine])
        sm = cr.copy()                                                  # 3-point running mean (ends kept)
        sm[1:-1] = (cr[:-2] + cr[1:-1] + cr[2:]) / 3
        kf = np.logspace(np.log10(lo), np.log10(hi), knots)
        kr = np.interp(np.log10(kf), np.log10(fine), sm[:, 0])
        kb = np.interp(np.log10(kf), np.log10(fine), sm[:, 1])
        out[kind] = {'fair': kf.tolist(), 'r': kr.tolist(), 'b': kb.tolist()}
        out[kind + '_check'] = check(out[kind], x)
    return out, t


def latest_max(kind):
    """The highest latest fair (the snapshot's last hour) among the kind's items."""
    import pickle
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    best = 0.0
    for k, g in D['fair_grid'].items():
        if D['kind'].get(k) == kind:
            f = np.asarray(g, dtype=float)
            f = f[np.isfinite(f)]
            if len(f):
                best = max(best, float(f[-1]))
    return best


def value(table, kind, var, fair):
    k = table[kind]
    return float(np.interp(np.log10(fair), np.log10(k['fair']), k[var]))


def check(k, x):
    w = x.sold_h.values
    r = np.interp(np.log10(x.fair.values), np.log10(k['fair']), k['r'])
    b = np.interp(np.log10(x.fair.values), np.log10(k['fair']), k['b'])
    return {'items': int(len(x)), 'mean_abs_dr': float(np.average(abs(r - x.list_r.values), weights=w)),
            'mean_abs_db': float(np.average(abs(b - x.b_dual.values), weights=w))}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--knots', type=int, default=13)
    a = ap.parse_args()
    T, t = build(a.knots)
    json.dump(T, open(os.path.join(HERE, 'or_smooth.json'), 'w'), indent=1)
    print(f"slot-hour {T['slot_hour']:,.0f}, pi {T['pi']}; vs the LP's own items (sold-weighted):",
          {k: {kk: round(vv, 3) for kk, vv in T[k + '_check'].items()} for k in ('nx', 'scroll')})
    for kind in ('nx', 'scroll'):
        k = T[kind]
        print(f'--- {kind} anchor points (straight lines in log fair between them; the end values beyond):')
        for f, r, b in zip(k['fair'], k['r'], k['b']):
            print(f'   fair {f:>11,.0f} | r {r:.3f} | b {b:.3f} | margin {r * 0.97 - b:+.3f}')
