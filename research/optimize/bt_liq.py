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


def fs_exposure(lam, W):
    """Expected hours a listing that appeared uniformly in an unseen window of W hours and sold before we looked was on
    the book, at a selling rate lam: E[T | T < W - a], a ~ U(0, W), T ~ Exp(lam) (by quadrature)."""
    lam = max(lam, 1e-6)
    u = (np.arange(20) + 0.5) / 20 * W          # the time left in the window when it appeared
    p = 1 - np.exp(-lam * u)                    # P(sold before we looked)
    et = 1 / lam - u * np.exp(-lam * u) / np.maximum(p, 1e-12)   # E[T | T < u]
    return float(np.sum(p * et) / max(np.sum(p), 1e-12))


BANDS = {'nx': [0, 12e3, 20e3, 30e3, 45e3, 70e3, 110e3, 170e3, 300e3, 600e3, 1e9],
         'scroll': [0, 8e3, 15e3, 25e3, 40e3, 65e3, 100e3, 150e3, 220e3, 320e3, 1e9]}   # (--bands: fair bands, each its own curve)


def band_fit(yy, ee, rr, L, edges):
    """Per fair band (edges in mesos): log rate = a + b (r-1) + c (L - Lc), Lc = the band's exposure-weighted centre."""
    out = []
    Le = np.log10(np.array(edges, dtype=float).clip(1) / 50_000)
    for lo, hi in zip(Le[:-1], Le[1:]):
        m = (L >= lo) & (L < hi)
        if m.sum() < 5 or yy[m].sum() < 20:
            continue
        Lc = float(np.average(L[m], weights=ee[m]))
        X = np.column_stack([np.ones(m.sum()), rr[m], L[m] - Lc])

        def nll(th):
            eta = X @ th
            return -(yy[m] * eta - ee[m] * np.exp(eta)).sum()
        th = minimize(nll, np.array([np.log(yy[m].sum() / ee[m].sum()), -5, 0]), method='BFGS').x
        out.append({'Lc': Lc, 'a': float(th[0]), 'b': float(th[1]), 'c': float(th[2]), 'units': float(yy[m].sum())})
    return out


def main(mode='all', out_name='bt_liq.json', from_h=0, quad=False, bands=False):
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    hours, grid, kind = D['hours'], D['fair_grid'], D['kind']
    q = load_events(index=False).quotes
    q = q[q.key.isin(grid.keys())]
    h = np.floor((q.t.values - hours[0]) * 24).astype(int)
    ok = (h >= from_h) & (h < len(hours))
    q, h = q[ok], h[ok]
    fair = np.array([grid[k][i] for k, i in zip(q.key.values, h)])
    end = np.where(np.isfinite(q.valid_until.values), q.valid_until.values, q.t.values + CAP_H / 24)
    expo = np.clip((end - q.t.values) * 24, 0, CAP_H)
    Q = pd.DataFrame({'kind': q.key.map(kind).values, 'r': q.price_each.values / fair, 'fair': fair, 'e': expo})
    S = D['sales'].assign(r=lambda x: x.price / x.fair)
    S = S[S.h >= from_h]
    fs = S.skind.isin(('sold_on_first_sight', 'partial_on_first_sight')).values
    if mode == 'seen':
        S = S[~fs]
    W = np.where(np.isfinite(S.t_after), (S.t - S.t_after) * 24, np.nan)
    S = S.assign(W=np.where(np.isfinite(W) & (W > 0), np.minimum(W, 48.0), 12.0),
                 fs=S.skind.isin(('sold_on_first_sight', 'partial_on_first_sight')).values)
    out = {}
    for kd in ('nx', 'scroll'):
        def binned(df, w):
            x = df[(df.kind == kd) & np.isfinite(df.r) & (df.r >= R_LO) & (df.r < R_HI) & (df.fair > 0)]
            rb = np.floor((x.r - R_LO) / R_STEP).astype(int)
            lb = np.floor(np.log10(x.fair / 50_000) / L_STEP).astype(int)
            return x.groupby([rb.values, lb.values])[w].sum()
        y = binned(S, 'units')
        e = binned(Q, 'e')
        if mode == 'corrected':   # each first-sight listing's expected unseen hours, at its bin's rate (fixed point)
            x = S[(S.kind == kd) & S.fs & np.isfinite(S.r) & (S.r >= R_LO) & (S.r < R_HI) & (S.fair > 0)]
            key = list(zip(np.floor((x.r - R_LO) / R_STEP).astype(int), np.floor(np.log10(x.fair / 50_000) / L_STEP).astype(int)))
            x = x.assign(b=key)
            Wb = x.groupby('b').W.apply(list).to_dict()
            nb = x.groupby('b').size().to_dict()
            ee = e.copy()
            for b_, Ws in Wb.items():
                base = float(e.get(b_, 0.0))
                yb = float(y.get(b_, 0.0))
                ex = 0.0
                for _ in range(30):
                    lam_b = yb / max(base + ex, 1e-6)
                    Wm = np.median(Ws)
                    ex_new = nb[b_] * fs_exposure(lam_b, Wm)
                    if abs(ex_new - ex) < 1e-3 * max(ex, 1):
                        break
                    ex = ex_new
                ee.loc[b_] = base + ex
            e = ee
        t = pd.concat([y.rename('y'), e.rename('e')], axis=1).fillna(0)
        t = t[t.e > 0]
        rr = R_LO + (t.index.get_level_values(0).values + 0.5) * R_STEP - 1
        L = (t.index.get_level_values(1).values + 0.5) * L_STEP
        X = np.column_stack([np.ones_like(rr), rr, L, rr * L] + ([L * L, rr * L * L] if quad else []))   # (quad: the price
        #   slope may bend with fair: expensive scrolls react to price far more sharply, 2026-10-16)
        yy, ee = t.y.values, t.e.values

        def nll(th):
            eta = X @ th
            return -(yy * eta - ee * np.exp(eta)).sum()
        th = minimize(nll, np.array([np.log(yy.sum() / ee.sum()), -5, 0, 0] + ([0, 0] if quad else [])), method='BFGS').x
        out[kd] = dict(zip('abcdef', map(float, th)), units=float(yy.sum()), listing_hours=float(ee.sum()))
        if bands:
            out[kd]['bands'] = band_fit(yy, ee, rr, L, BANDS[kd])
            print(f'{kd} bands:', [(round(10 ** z["Lc"] * 50_000), round(z["b"], 2)) for z in out[kd]['bands']])
        # the raw curve at fair ~50k (|L| < 0.15) and overall, for the record
        print(f'{kd}: rate = exp({th[0]:.3f} + {th[1]:.2f}(r-1) + {th[2]:.2f}L + {th[3]:.2f}(r-1)L)  '
              f'units {yy.sum():,.0f} / listing-hours {ee.sum():,.0f}')
        for F in (5_000, 20_000, 50_000, 150_000, 500_000):
            LL = np.log10(F / 50_000)
            rates = [np.exp(th[0] + th[1] * (r - 1) + th[2] * LL + th[3] * (r - 1) * LL
                            + ((th[4] * LL * LL + th[5] * (r - 1) * LL * LL) if len(th) > 4 else 0)) for r in (0.8, 0.9, 0.95, 1.0, 1.1)]
            print(f'   fair {F:>7,}: units per listing-hour at r 0.80/0.90/0.95/1.00/1.10: '
                  + ' / '.join(f'{x:.3f}' for x in rates))
    json.dump(out, open(os.path.join(HERE, out_name), 'w'), indent=1)


if __name__ == '__main__':
    m = sys.argv[sys.argv.index('--mode') + 1] if '--mode' in sys.argv else 'all'
    fh = int(sys.argv[sys.argv.index('--from-hour') + 1]) if '--from-hour' in sys.argv else 0
    qd = '--quad' in sys.argv
    name = ('bt_liq.json' if m == 'all' else f'bt_liq_{m}.json').replace('.json', f'_from{fh}.json' if fh else '.json')
    bd = '--bands' in sys.argv
    if '--bandsq' in sys.argv:   # (generalisable: per kind, NQ bands with equal units sold, from this snapshot's fairs)
        NQ = int(sys.argv[sys.argv.index('--bandsq') + 1]) if len(sys.argv) > sys.argv.index('--bandsq') + 1 and sys.argv[sys.argv.index('--bandsq') + 1].isdigit() else 10
        _D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
        _S = _D['sales'][_D['sales'].h >= fh]
        for _k in ('nx', 'scroll'):
            _x = _S[_S.kind == _k].sort_values('fair')
            _cu = _x.units.cumsum() / _x.units.sum()
            _cuts = [float(_x.fair.values[np.searchsorted(_cu.values, q)]) for q in np.arange(1, NQ) / NQ]
            BANDS[_k] = [0] + _cuts + [1e12]
        bd = True
        name = name.replace('.json', f'_q{NQ}.json')
        print('quantile band edges:', {k: [round(v) for v in BANDS[k][1:-1]] for k in BANDS})
    if '--bandsl' in sys.argv:   # (generalisable: per kind, NL bands evenly spaced in log fair between this snapshot's
        #   cheapest and dearest item with sales; a band with too few sales is skipped and its neighbours interpolate)
        NL = int(sys.argv[sys.argv.index('--bandsl') + 1]) if len(sys.argv) > sys.argv.index('--bandsl') + 1 and sys.argv[sys.argv.index('--bandsl') + 1].isdigit() else 10
        _D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
        _S = _D['sales'][_D['sales'].h >= fh]
        for _k in ('nx', 'scroll'):
            _f = _S[_S.kind == _k].groupby('key').fair.median()
            _e = np.logspace(np.log10(_f.min()), np.log10(_f.max()), NL + 1)
            BANDS[_k] = [0] + [float(v) for v in _e[1:-1]] + [1e12]
        bd = True
        name = name.replace('.json', f'_l{NL}.json')
        print('log band edges:', {k: [round(v) for v in BANDS[k][1:-1]] for k in BANDS})
    if '--bands5' in sys.argv:   # (coarser: 5 fair bands per kind)
        BANDS.update(nx=[0, 20e3, 45e3, 110e3, 300e3, 1e9], scroll=[0, 15e3, 40e3, 100e3, 220e3, 1e9])
        bd = True
        name = name.replace('.json', '_b5.json')
    main(m, name.replace('.json', '_bands.json') if bd else name.replace('.json', '_quad.json') if qd else name, fh, qd, bd)
