"""Item popularity for the selling speed (owner, 2026-10-16: scroll stacks sell to their item's buyers; the pooled curve
by fair band made a Hat Accuracy Scroll's stack ~80x too slow and dead items too fast). Per item, a multiplier on the
pooled (banded) curve: m_i = (units sold of the item + K) / (units the curve predicts for the item's own listings + K)
(its listings' exposure at their price/fair; K pseudo-units shrink thin items toward 1). The curve keeps the price
response and the market's overall level; m_i adds the item's popularity. Steady window (from hour 48). Writes
research/optimize/bt_item_speed.json. The pool weight is estimated (empirical Bayes) and checked on held-out hours.

    .venv-research/Scripts/python.exe research/optimize/bt_item_speed.py
"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.path.join(HERE, '..', 'fairprice')
for p in (os.path.join(FP, 'harness'), FP, HERE):
    sys.path.insert(0, p)
from data import load_events  # noqa: E402
import or_lp as L  # noqa: E402

FROM_H = 48
K = 5.0
LIQ = 'bt_liq_corrected_from48_bands.json'


def eb_alpha(y, pred):
    """Partial pooling strength (empirical Bayes, gamma-Poisson): y_i ~ Poisson(m_i x pred_i), m_i ~ Gamma(alpha, alpha)
    (mean 1): alpha by the marginal (negative binomial) likelihood. Posterior mean m_i = (y_i + alpha) / (pred_i + alpha):
    a sparse item stays near the pool (1), a well-measured one moves to its own rate."""
    from scipy.optimize import minimize_scalar
    from scipy.special import gammaln
    ok = pred > 0                                            # (no listing exposure: nothing to learn from)
    y, pred = y[ok], pred[ok]

    def nll(la):
        a = np.exp(la)
        return -np.sum(gammaln(y + a) - gammaln(a) - gammaln(y + 1) + a * np.log(a / (a + pred)) + y * np.log(pred / (a + pred)))
    return float(np.exp(minimize_scalar(nll, bounds=(-5, 8), method='bounded').x))


def frames(D, Q, h0, h1, liq):
    S = D['sales']
    S = S[(S.h >= h0) & (S.h < h1)]
    q = Q[(Q.h >= h0) & (Q.h < h1)]
    return S.groupby('key').units.sum(), q.groupby('key').pred.sum()


def main():
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    G, hours, kind = D['fair_grid'], D['hours'], D['kind']
    liq = json.load(open(os.path.join(HERE, LIQ), encoding='utf-8'))
    q = load_events(index=False).quotes
    q = q[q.key.isin(G.keys())]
    h = np.floor((q.t.values - hours[0]) * 24).astype(int)
    ok = (h >= FROM_H) & (h < len(hours) - 1)
    q, h = q[ok], h[ok]
    fair = np.array([G[k][i] for k, i in zip(q.key.values, h)])
    e = np.clip((np.where(np.isfinite(q.valid_until.values), q.valid_until.values, q.t.values + 0.25) - q.t.values) * 24, 0, 6)
    Q = pd.DataFrame({'key': q.key.values, 'h': h, 'kind': q.key.map(kind).values, 'r': q.price_each.values / fair,
                      'fair': fair, 'e': e})
    Q = Q[np.isfinite(Q.r) & (Q.fair > 0)]
    Q['pred'] = [float(L.lam(liq, kd, r, f)) * ee for kd, r, f, ee in zip(Q.kind, Q.r.clip(0.5, 1.6), Q.fair, Q.e)]
    end = len(hours) - 1
    mid = (FROM_H + end) // 2
    # out-of-sample check: fit on the first half, predict the second half's units per item
    y1, p1 = frames(D, Q, FROM_H, mid, liq)
    y2, p2 = frames(D, Q, mid, end, liq)
    keys = sorted(set(p1.index) & set(p2.index))
    Y1, P1 = np.array([y1.get(k, 0.0) for k in keys]), np.array([p1[k] for k in keys])
    Y2, P2 = np.array([y2.get(k, 0.0) for k in keys]), np.array([p2[k] for k in keys])
    g = Y1.sum() / P1.sum()                                  # the pool's overall level, first half
    a1 = eb_alpha(Y1, g * P1)

    def dev(mu):                                             # Poisson deviance of the second half (lower = better)
        mu = np.maximum(mu, 1e-6)
        return float(2 * np.sum(np.where(Y2 > 0, Y2 * np.log(Y2 / mu), 0) - (Y2 - mu)))
    tests = {'pooled only': g * P2,
             'item only': np.where(P1 > 0, Y1 / np.maximum(P1, 1e-9), 1.0) * P2,
             f'mix (empirical Bayes, alpha {a1:.1f})': (Y1 + a1) / (g * P1 + a1) * g * P2}
    print(f'held-out check ({len(keys)} items, fit hours {FROM_H}-{mid}, test {mid}-{end}): Poisson deviance (lower = better)')
    for n, mu in tests.items():
        print(f'   {n:36} {dev(mu):12,.0f}')
    # the multipliers on the whole steady window
    y, pr = frames(D, Q, FROM_H, end, liq)
    keys = sorted(set(y.index) | set(pr.index))
    Y, P = np.array([y.get(k, 0.0) for k in keys]), np.array([pr.get(k, 0.0) for k in keys])
    gl = Y.sum() / P.sum()
    a = eb_alpha(Y, gl * P)
    m = (Y + a) / (gl * P + a) * gl                          # x the pooled curve (the overall level included)
    out = {'alpha': a, 'level': gl, 'mult': {str(k): float(v) for k, v in zip(keys, m)}}
    json.dump(out, open(os.path.join(HERE, 'bt_item_speed.json'), 'w'), indent=1)
    v = m
    print(f'{len(keys)} items; pool weight alpha {a:.1f} (an item with alpha expected units is half its own, half the '
          f'pool); multiplier (level {gl:.2f} included) median {np.median(v):.2f}, p10 {np.percentile(v, 10):.2f}, '
          f'p90 {np.percentile(v, 90):.2f}')
    names = D['sales'].groupby('key').name.last()
    for k in ('2040006', '2040002', '2040003', '2040305'):
        if k in out['mult']:
            print(f"  {names.get(k, k)}: x{out['mult'][k]:.2f}")


if __name__ == '__main__':
    main()
