"""The simplest LP for the buy / sell decision, built to be re-run on any future snapshot (owner, 2026-10-16: "make the
LP as simplified ... as possible so that it is generalizable ... but in its maximal simplify state, I want it to give
as close of a recommendation to what it did"). Each optional piece (OPTS) is switched on only if it moves today's
answer (or_simplify.py measures that against the full model, or_lp.py).

Inputs (all from one snapshot; nothing hard-wired to today's items or prices):
    F_i         each item's fair (median over the hours used)
    T_c         deal classes c = (item, price/fair bin): units an hour our scrapers saw at that price (the quotes)
    V           the share of those deals our B scrapers see (the measured scraper curve; 1 = the data's scrapers)
    lam_k(r,F)  units a listing sells an hour at price r x fair: exp(a + b (r-1) + c L + d (r-1) L), L = log10(F/50k),
                per kind k (bt_liq.py); an NX piece at most 1 an hour
    Dem_i(r)    the item's market units an hour bought at price/fair >= r
    S, SLOTS, OPEN, FEE, M      shops, slots per shop, the share of hours open, the store's fee, mesos

The LP (per hour, steady state):
    max  sum_i,r y_ir lam_i(r) r F_i (1 - FEE)  -  sum_c q_c p_c
    s.t. q_c <= T_c V                                   deals seen
         sum_{c in i} q_c = sum_r y_ir lam_i(r)        each item: bought = sold
         sum_i,r y_ir <= SLOTS x OPEN x S              store slots
         sum_{r'>=r} y_ir' lam_i(r') <= Dem_i(r)       (OPTS 'demand') no more than the item's buyers at >= our price
         sum_c q_c p_c <= sum y lam r F (1 - FEE)       (OPTS 'cash') purchases paid from sales
         mesos tied up <= M                             (OPTS 'capital')
Outputs per item: r (the list price / fair it is kept at) and b (the buy cut-off / fair: the flow-balance dual / F).

    .venv-research/Scripts/python.exe research/optimize/or_simple.py
"""
import json
import os
import pickle

import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
FEE, SLOTS = 0.03, 18
R_GRID = np.round(np.arange(0.50, 1.5001, 0.025), 3)
B_STEP, DEAL_MAX, NX_MAX_RATE = 0.025, 1.50, 1.0
LAM_MIN = 1e-4       # units per listing-hour: slower is treated as this (one sale in 10,000 h)
DEFAULT = dict(hours=(48, 213), shops=1.0, scrapers=2.0, open=0.90, M=5e6, liq='bt_liq_corrected_from48_l10_bands.json',
               demand=True, cash=False, capital=False, bands=True, work_h=2.0, cost_share=0.75, pi=0.08)
# (2026-10-16 simplification, or_simplify.py: cash and capital rows never bind at 5M (off); the selling speed per fair
#  band, bands evenly spaced in log fair across the snapshot (bt_liq.py --bandsl 10); pi 0.08 stands in for the full
#  model's total-profit valuation (a spare mesos is worth ~8% more than face value there))


def lam(c, kind, r, F):
    L = np.log10(np.maximum(F, 1.0) / 50_000)
    x = r - 1
    if c.get('bands'):
        B = c['bands']
        Lc = [z['Lc'] for z in B]
        a_, b_, c_ = (np.interp(L, Lc, [z[k] for z in B]) for k in ('a', 'b', 'c'))
        v = np.exp(a_ + b_ * x + c_ * (L - np.clip(L, Lc[0], Lc[-1])))
    else:
        v = np.exp(c['a'] + c['b'] * x + c['c'] * L + c.get('d', 0.0) * x * L)
    v = np.maximum(v, LAM_MIN)                     # (a rate under LAM_MIN is ~never: kept finite for the solver)
    return np.minimum(v, NX_MAX_RATE) if kind == 'nx' else v


def inputs(o):
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    SG = pickle.load(open(os.path.join(HERE, 'bt_sightings.pkl'), 'rb'))
    h0, h1 = o['hours']
    H = h1 - h0
    S = D['sales']
    S = S[(S.h >= h0) & (S.h < h1)].assign(r=lambda x: x.price / x.fair)
    items = sorted(S.key.unique())
    F = S.groupby('key').fair.median().to_dict()
    kind = {k: D['kind'][k] for k in items}
    Q = SG['sightings']
    Q = Q[(Q.h >= h0) & (Q.h < h1) & (Q.r <= DEAL_MAX) & Q.key.isin(items)].copy()
    Q['bin'] = np.floor(Q.r / B_STEP).astype(int)
    Q['rq'] = Q.r * Q.qty
    deals = Q.groupby(['key', 'bin']).agg(T=('qty', 'sum'), rq=('rq', 'sum')).reset_index()
    deals['r'] = deals.rq / deals['T']
    deals['T'] /= H
    deals['p'] = deals.r * deals.key.map(F)
    cv, nbar = SG['curve'], SG['nbar']
    g = lambda n: np.interp(n, [0, 1, 2, 3], [0, cv[1], cv[2], cv[3]])
    V = float(g(o['scrapers']) / g(nbar))
    dem = {k: np.array([g_.units.values[g_.r.values >= r].sum() / H for r in R_GRID]) for k, g_ in S.groupby('key')}
    liq = json.load(open(os.path.join(HERE, o['liq']), encoding='utf-8'))
    if not o['bands']:
        liq = {k: {kk: v[kk] for kk in 'abcd' if kk in v} for k, v in liq.items()}
    return dict(items=items, F=F, kind=kind, deals=deals, V=V, dem=dem, liq=liq, H=H)


def solve(**kw):
    o = {**DEFAULT, **kw}
    d = inputs(o)
    items, F, kind, deals, dem = d['items'], d['F'], d['kind'], d['deals'], d['dem']
    nq, nR = len(deals), len(R_GRID)
    iy = {k: nq + j * nR for j, k in enumerate(items)}
    nv = nq + len(items) * nR
    c = np.zeros(nv)
    c[:nq] = deals.p.values * (1 + o['pi'])                # (pi: what a mesos earns elsewhere: each one spent costs 1 + pi)
    lamv, rev = {}, {}
    for k in items:
        lamv[k] = lam(d['liq'][kind[k]], kind[k], R_GRID, F[k])
        rev[k] = lamv[k] * R_GRID * F[k] * (1 - FEE)
        c[iy[k]:iy[k] + nR] = -rev[k]
    R, C, Vv, Bv = [], [], [], []

    def ub(cols, vals, b):
        n = len(Bv)
        R.extend([n] * len(cols)); C.extend(cols); Vv.extend(vals); Bv.append(b)
        return n
    slots_row = ub([iy[k] + j for k in items for j in range(nR)], [1.0] * (len(items) * nR), SLOTS * o['open'] * o['shops'])
    if o['demand']:
        for k in items:
            for j in range(nR):
                ub([iy[k] + jj for jj in range(j, nR)], list(lamv[k][j:]), float(dem[k][j]))
    if o['cash']:
        ub(list(range(nq)) + [iy[k] + j for k in items for j in range(nR)],
           list(deals.p.values) + [-v for k in items for v in rev[k]], 0.0)
    cap_row = None
    if o['capital']:
        cols = [iy[k] + j for k in items for j in range(nR)] + list(range(nq))
        vals = [(1.0 if kind[k] == 'nx' else max(1.0, lamv[k][j] * 12)) * o['cost_share'] * F[k]
                for k in items for j in range(nR)] + list(o['work_h'] * deals.p.values)
        cap_row = ub(cols, vals, o['M'])
    q_of = deals.groupby('key').indices
    ER, EC, EV = [], [], []
    for e, k in enumerate(items):
        cols = list(q_of.get(k, [])) + [iy[k] + j for j in range(nR)]
        vals = [1.0] * len(q_of.get(k, [])) + list(-lamv[k])
        ER.extend([e] * len(cols)); EC.extend(cols); EV.extend(vals)
    A_ub = coo_matrix((Vv, (R, C)), shape=(len(Bv), nv)).tocsr()
    A_eq = coo_matrix((EV, (ER, EC)), shape=(len(items), nv)).tocsr()
    bounds = [(0, float(T * d['V'])) for T in deals['T'].values] + [(0, None)] * (len(items) * nR)
    res = linprog(c, A_ub=A_ub, b_ub=np.array(Bv), A_eq=A_eq, b_eq=np.zeros(len(items)), bounds=bounds, method='highs')
    assert res.status == 0, res.message
    x, mu = res.x, res.eqlin.marginals
    pi_cash = -res.ineqlin.marginals[len(Bv) - 1] if o['cash'] and not o['capital'] else 0.0
    rows = []
    for j, k in enumerate(items):
        y = x[iy[k]:iy[k] + nR]
        sold = float((y * lamv[k]).sum())
        rows.append({'key': k, 'kind': kind[k], 'fair': F[k], 'sold_h': sold, 'listings': float(y.sum()),
                     'list_r': float(np.average(R_GRID, weights=y)) if y.sum() > 1e-9 else np.nan,
                     'b_dual': float(mu[j] / (F[k] * (1 + o['pi'])))})
    return {'profit_h': -res.fun, 'slot_hour': -res.ineqlin.marginals[slots_row], 'per_item': rows,
            'spend_h': float((x[:nq] * deals.p.values).sum()), 'vars': nv, 'rows': len(Bv) + len(items)}


BUCKETS = [5e3, 7.5e3, 10e3, 15e3, 20e3, 30e3, 40e3, 50e3, 65e3, 80e3, 100e3, 130e3, 170e3, 220e3, 300e3, 400e3,
           550e3, 750e3, 1e6, 1.5e6, 2e6, 3e6]

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--shops', type=float, default=DEFAULT['shops'])
    ap.add_argument('--scrapers', type=float, default=DEFAULT['scrapers'])
    ap.add_argument('--open', type=float, default=DEFAULT['open'])
    ap.add_argument('--pi', type=float, default=DEFAULT['pi'])
    ap.add_argument('--hours', default='48:213')
    ap.add_argument('--capital', type=float, default=None, help='mesos: turn the capital row on (low-mesos snapshots)')
    a = ap.parse_args()
    kw = dict(shops=a.shops, scrapers=a.scrapers, open=a.open, pi=a.pi, hours=tuple(map(int, a.hours.split(':'))))
    if a.capital:
        kw.update(capital=True, M=a.capital)
    r = solve(**kw)
    P = pd.DataFrame(r['per_item'])
    t = P[P.sold_h > 1e-6]
    print(f"profit {r['profit_h']:,.0f}/h (net of pi), slot-hour {r['slot_hour']:,.0f}, items traded {len(t)}, "
          f"{r['vars']} variables, {r['rows']} rows")
    print('r = list price / fair (live s = r / the room factor); b = buy cut-off / fair; blank: no traded item')
    for kd in ('nx', 'scroll'):
        print(f'--- {kd}: fair bucket | r | b | items')
        for lo, hi in zip(BUCKETS[:-1], BUCKETS[1:]):
            z = t[(t.kind == kd) & (t.fair >= lo) & (t.fair < hi)]
            if len(z):
                print(f"   {lo:>9,.0f} - {hi:>9,.0f} | {np.average(z.list_r, weights=z.sold_h):.3f} | "
                      f"{np.average(z.b_dual, weights=z.sold_h):.3f} | {len(z)}")
