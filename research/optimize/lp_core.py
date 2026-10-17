"""The trading LP from first principles (owner, 2026-10-17: "completely new Linear Program ... as simple as possible").

The business, per hour in steady state: 2 accounts scrape (and buy what they see), 1 store of 18 slots sells, a fixed
pool of mesos. Per item i we choose how much to buy of each deal seen and at what price to list it.

    variables   x_c   units/h bought of deal class c (item, price bin)
                y_ir  share of the hour item i is listed at price r x fair (one listing of an item at a time)
    max         sum_ir y_ir lam_i(r) r F_i (1 - FEE)  -  sum_c x_c p_c          (sales after the fee - purchases)
    s.t.        x_c <= T_c                                    1 can't buy more than our scrapers see
                sum_r y_ir lam_i(r) <= sum_{c of i} x_c       2 each item: sold <= bought
                sum_r y_ir <= 1                               3 one listing per item (NX: one of each; a scroll: one stack)
                sum_ir y_ir (1 + lam_i(r) EMPTY_H / U_i) <= SLOTS x OPEN
                                                              4 the store's slots: a listing holds its slot while it sells,
                                                                and its row stays empty EMPTY_H after it sells out (until
                                                                the hourly relist or a swap brings stock)
                sum_ir y_ir U_i F_i <= W                  5 the stock can't be worth more than all we own (W = mesos +
                                                                stock, the net worth; owner, 2026-10-17: mesos and stock are
                                                                one pool, any mix that makes the most profit)
One account pays for one deal: deals over M / 3 (M = the mesos) are left out.

Inputs, all measured:
    T_c       units/h our 2 scrapers saw at that price / fair (the fair of that hour; priced p_c = r_c x today's fair:
              prices rose fast this week, a deal is its discount, not its old price): hours when exactly 2 machines
              scraped (bt_sightings.pkl), unsold listings, x CAPTURE (the share of tried buys that go through), only
              deals one account can pay (p_c <= M / 3)
    lam_i(r)  units/h one of our listings sells at r: the market's curve (bt_liq: a + b (r-1) + c L + d (r-1) L), scaled
              to what our store sold (bt_own_store.json: level per kind, + price slope for scrolls), within the fairs
              our store has listed at; never more than the market buys: the item's units/h sold at r x fair or more
    F_i       the item's latest fair;  U_i  units in one of our listings: NX 1, a scroll the units we hold of it
Outputs: the slot's price sigma (mesos per slot-hour) and the net worth's price rho (mesos/h per mesos of stock) are
the duals of 4 and 5. A unit of an item of fair F is worth
    mu(F) = max_r [ r F (1-FEE) - sigma (1 / lam(r, F) + EMPTY_H / U) - rho U F / lam(r, F) ]
(its sale after the fee, minus the slot-hours it takes: 1 / lam selling + EMPTY_H / U empty after): r = the
argmax, b = mu / F (buy any deal under what a unit is worth). Tables by kind on log-spaced fairs, from the cheapest item worth a slot to the dearest item.

    .venv-research/Scripts/python.exe research/optimize/lp_core.py [--mesos 2720000]
"""
import argparse
import json
import os
import pickle
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, REPO)

FEE, SLOTS, OPEN = 0.03, 18, 0.97
CAPTURE = 150 / 168           # pc_log since 10-14: 150 bought, 18 gone at the click
SCRAPERS = 2
EMPTY_H = 0.25                        # hours a sold-out row waits for stock (owner, 2026-10-17)


def held_units():
    """{item key: units we hold} over the money accounts' latest stock records (bags and store; central/ops.db)."""
    db = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'ops.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    out = {}
    for (items,) in db.execute("SELECT items FROM inventory WHERE id IN (SELECT max(id) FROM inventory WHERE "
                               "(reason IS NULL OR reason NOT LIKE 'store rows%') GROUP BY machine)"):
        for r in json.loads(items or '[]'):
            if r.get('item_id') is not None:
                out[str(r['item_id'])] = out.get(str(r['item_id']), 0) + int(r.get('units') or 0)
    return out


def listing_units(kind, held):
    """Units in one of our listings: an NX piece 1; a scroll stack, what we hold of it (owner, 2026-10-17: "based off
    of inventory you have"; none held: 1)."""
    return 1.0 if kind == 'nx' else float(max(1, held))
R = np.round(np.arange(0.40, 1.5001, 0.025), 3)
B_STEP, FROM_H = 0.025, 48
LIQ = 'bt_liq_corrected_from48_l10_bands.json'
OWN = 'bt_own_store.json'


def speed_model():
    base = json.load(open(os.path.join(HERE, LIQ), encoding='utf-8'))
    own = json.load(open(os.path.join(HERE, OWN), encoding='utf-8'))['adj']
    return {k: {**{kk: base[k][kk] for kk in 'abcd'}, 'own': own[k]} for k in ('nx', 'scroll')}


def lam(m, r, F):
    """Units/h one of our listings sells at price/fair r (array), fair F."""
    x, L = np.asarray(r) - 1.0, np.log10(max(F, 1.0) / 50_000)
    v = np.exp(m['a'] + m['b'] * x + m['c'] * L + m['d'] * x * L)
    w = m['own']
    if w['fair_min'] <= F <= w['fair_max']:
        v = v * np.exp(w['alpha'] + w['beta'] * x)
    return np.maximum(v, 1e-6)


def inputs(M):
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    SG = pickle.load(open(os.path.join(HERE, 'bt_sightings.pkl'), 'rb'))
    import trade_items
    db = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    buy = {str(i) for i in trade_items.buy_ids(db)}
    items = sorted(k for k in D['fair_grid'] if k in buy and D['kind'].get(k) in ('nx', 'scroll'))
    F = {}
    for k in items:
        g = np.asarray(D['fair_grid'][k], dtype=float)
        g = g[np.isfinite(g) & (g > 0)]
        if len(g):
            F[k] = float(g[-1])
    items = [k for k in items if k in F]
    kind = {k: D['kind'][k] for k in items}
    S = D['sales']
    S = S[(S.h >= FROM_H) & S.key.isin(items)].assign(r=lambda z: z.price / z.fair)
    Hs = max(int(S.h.max()) + 1 - FROM_H, 1)
    dem = {k: np.array([g.units.values[g.r.values >= r].sum() / Hs for r in R]) for k, g in S.groupby('key')}
    dem = {k: dem.get(k, np.zeros(len(R))) for k in items}   # (no sales: no buyers)
    hrs = {h for h, n in SG['scrapers_by_h'].items() if n == SCRAPERS and h >= FROM_H}
    Q = SG['sightings']
    Q = Q[Q.h.isin(hrs) & Q.key.isin(items)].copy()
    Q['bin'] = np.floor(Q.r / B_STEP).astype(int)
    Q['rq'] = Q.r * Q.qty
    deals = Q.groupby(['key', 'bin']).agg(T=('qty', 'sum'), rq=('rq', 'sum')).reset_index()
    deals['p'] = deals.rq / deals['T'] * deals.key.map(F)
    deals = deals[deals.p <= M / 3].reset_index(drop=True)
    deals['T'] = deals['T'] / len(hrs) * CAPTURE
    return items, F, kind, deals, len(hrs), dem


def solve(M, W):
    items, F, kind, deals, H, dem = inputs(M)
    held = held_units()
    U = {k: listing_units(kind[k], held.get(k, 0)) for k in items}
    sm = speed_model()
    nq, nR, nI = len(deals), len(R), len(items)
    iy = {k: nq + j * nR for j, k in enumerate(items)}
    nv = nq + nI * nR
    lamv = {k: np.minimum(lam(sm[kind[k]], R, F[k]), dem[k]) for k in items}   # (never more than the market buys)
    c = np.zeros(nv)
    c[:nq] = deals.p.values
    for k in items:
        c[iy[k]:iy[k] + nR] = -lamv[k] * R * F[k] * (1 - FEE)
    rows, cols, vals, rhs = [], [], [], []

    def ub(cc, vv, b):
        n = len(rhs)
        rows.extend([n] * len(cc)); cols.extend(cc); vals.extend(vv); rhs.append(b)
        return n
    for k in items:                                                                    # 3 one listing per item
        ub(list(range(iy[k], iy[k] + nR)), [1.0] * nR, 1.0)
    allY = [iy[k] + j for k in items for j in range(nR)]
    slot_row = ub(allY, [1.0 + lamv[k][j] * EMPTY_H / U[k] for k in items for j in range(nR)],
                  SLOTS * OPEN)                                                        # 4 slots
    worth_row = ub(allY, [U[k] * F[k] for k in items for j in range(nR)], W)   # 5 stock <= net worth
    q_of = deals.groupby('key').indices
    flow = {}
    for k in items:                                                                    # 2 sold <= bought
        qc = list(q_of.get(k, []))
        flow[k] = ub(list(range(iy[k], iy[k] + nR)) + qc, list(lamv[k]) + [-1.0] * len(qc), 0.0)
    res = linprog(c, A_ub=coo_matrix((vals, (rows, cols)), shape=(len(rhs), nv)).tocsr(), b_ub=np.array(rhs),
                  bounds=[(0, t) for t in deals['T'].values] + [(0, None)] * (nI * nR), method='highs')   # 1 supply
    assert res.status == 0, res.message
    x = res.x
    sigma, rho = -res.ineqlin.marginals[slot_row], -res.ineqlin.marginals[worth_row]
    per = []
    for j, k in enumerate(items):
        y = x[iy[k]:iy[k] + nR]
        per.append({'key': k, 'kind': kind[k], 'fair': F[k], 'listed': float(y.sum()),
                    'sold_h': float((y * lamv[k]).sum()), 'r': float(np.average(R, weights=y)) if y.sum() > 1e-9 else None,
                    'b': float(-res.ineqlin.marginals[flow[k]] / F[k])})
    bought = x[:nq]
    return {'profit_h': -res.fun, 'sigma': float(sigma), 'rho': float(rho), 'H': H, 'per_item': per,
            'buy_units_h': float(bought.sum()), 'spend_h': float((bought * deals.p.values).sum()),
            'shelf_mesos': float(sum(x[iy[k] + j] * U[k] * F[k] for k in items for j in range(nR))),
            'slot_use': float(sum(x[iy[k] + j] * (1 + lamv[k][j] * EMPTY_H / U[k]) for k in items for j in range(nR))),
            'listings': float(sum(p['listed'] for p in per)), 'speed': sm, 'F': F, 'kind': kind,
            'units': {kd: float(np.mean([U[k] for k in items if kind[k] == kd and held.get(k, 0) > 0] or [1.0]))
                      for kd in ('nx', 'scroll')}}   # (the tables: the average listing of what we hold)


def unit_value(m, kind, F, sigma, rho, units):
    """(r, b) for an item of fair F: the best price to list a unit at, and what a unit is worth / F."""
    lv = lam(m, R, F)
    v = R * F * (1 - FEE) - sigma * (1 / lv + EMPTY_H / units) - rho * units * F / lv
    j = int(np.argmax(v))
    return float(R[j]), max(0.0, float(v[j] / F))


def tables(out, knots=13):
    t = {}
    for kind in ('nx', 'scroll'):
        fs = [f for k, f in out['F'].items() if out['kind'][k] == kind]
        traded = [p['fair'] for p in out['per_item'] if p['kind'] == kind and p['listed'] > 1e-6]
        grid = np.logspace(np.log10(min(traded)), np.log10(max(fs)), knots)   # (from the cheapest item worth a slot:
        #   below it b is 0, never bought; buy_rule.factor holds the first anchor's r for stock we still list)
        rb = [unit_value(out['speed'][kind], kind, f, out['sigma'], out['rho'], out['units'][kind]) for f in grid]
        t[kind] = {'fair': grid.tolist(), 'r': [a for a, _ in rb], 'b': [b for _, b in rb]}
    return t


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--mesos', type=float, default=2.98e6, help='the money accounts mesos together (one deal: at most a third)')
    ap.add_argument('--worth', type=float, default=5.38e6, help='net worth: mesos + stock (the server worth)')
    a = ap.parse_args()
    out = solve(a.mesos, a.worth)
    print(f"{out['H']} two-scraper hours; profit {out['profit_h']:,.0f}/h; buys {out['buy_units_h']:.2f} units/h "
          f"({out['spend_h']:,.0f} mesos/h); listings up {out['listings']:.1f} (slots used incl. empty rows "
          f"{out['slot_use']:.1f} of {SLOTS * OPEN:.1f}); shelf {out['shelf_mesos']:,.0f} mesos; slot price "
          f"{out['sigma']:,.0f} mesos/slot-hour; net worth price {out['rho']:.5f} mesos/h per mesos")
    T = tables(out)
    for kind in ('scroll', 'nx'):
        print(f"\n{kind}: " + "  ".join(f"{f / 1e3:,.0f}k r {r:.2f} b {b:.2f}" for f, r, b in zip(T[kind]['fair'], T[kind]['r'], T[kind]['b'])))
    json.dump({'anchors': T, 'sigma': out['sigma'], 'rho': out['rho']}, open(os.path.join(HERE, 'lp_core_factors.json'), 'w'),
              indent=1)
