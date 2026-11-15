"""The buy / sell / scraper-shop decision as a steady-state (fluid) linear programme, solved exactly with HiGHS
(scipy.optimize.linprog) (owner, 2026-10-16: "use real operations research frameworks and library toolkits").

Per hour, in steady state (all flows are per hour; all numbers from the market under the new fair, bt_inputs.pkl and
bt_liq.json; nothing from our own records):

  variables  B          scrapers (0..3, a time average)          S   shops (0..3)
             q[c]       units/h bought of deal class c = (item i, price/fair bin)
             y[i, r]    listings of item i kept at list price r x fair (r on a grid; r includes the location factor)
  maximise   sum y[i,r] lam(r, F_i) r F_i (1 - FEE)  -  sum q[c] p_c                                     (profit / h)
  subject to B + S <= 3                                                            (each account scrapes or shops)
             q[c] <= d_c B          d_c = the class's units seen per scraper-hour (each hour's deals / the machines
                                    scraping then: more scrapers, more deals)
             q[c] <= D_c            D_c = all the class's units observed per hour (no more than were there)
             sum_c in i q[c] = sum_r y[i,r] lam(r, F_i)                     (each item: units bought = units sold)
             sum y[i,r] <= SLOTS x OPEN x S                                          (store slot-hours)
             sum_{r' >= r} y[i,r'] lam(r', F_i) <= Dem_i(r)     (we sell no more than the market's buyers at >= r)
             sum y[i,r] hold_i(r) cost_i + WORK_H x sum q[c] p_c <= M              (mesos tied up: stock + in transit)
                 hold_i(r) = units a listing holds: an NX piece 1; a scroll stack STACK_H hours of its sales
  owner rules (OWNER_RULES, off by default): deals above CAP x fair not offered; the held NX not traded.

The shadow prices (HiGHS duals) give the rules:  a unit of item i in stock is worth mu_i (the flow-balance dual), so
buy a deal of item i when price <= mu_i - (capital dual) x WORK_H x price, i.e. b_i = mu_i / (F_i (1 + pi_M WORK_H));
and the list price is the r the LP keeps item i at.

    .venv-research/Scripts/python.exe research/optimize/or_lp.py [--M 5e6] [--hours 0:214] [--out file.json]
"""
import argparse
import json
import os
import pickle
import sqlite3
import time

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FEE = 0.03
LOC = 0.97
SLOTS, OPEN = 18, 0.70
# Shops (owner, 2026-10-16: "only 1 shop is active ... huge searching cost in terms of finding a shop spot for an
# originally buying scraper ... over 1 hour"): at most SHOP_MAX shops; the first keeps its spot (handovers, restocked
# by trades), every one beyond it rotates and spends SEARCH_H finding a spot per EPISODE_H open: it sells only
# EPISODE_H / (EPISODE_H + SEARCH_H) of its time (the account is busy either way)
SHOP_MAX, SEARCH_H, EPISODE_H = 3.0, 0.0, 6.0
# Owner trade rules: switchable (owner, 2026-10-16: "remove whatever trade buy or sell rules or heuristics i have" -
# off by default; the LP decides): OWNER_RULES True = deals above 0.80 x fair not offered, the held NX never traded
OWNER_RULES = False
CAP = 0.80           # (only with OWNER_RULES)
DEAL_MAX = 1.50      # deal classes offered up to this x fair (no owner cap: a deal above it is never worth buying)
STACK_H = 12.0        # a scroll stack listed holds this many hours of its sales
COST_START = 0.75     # a listed unit's cost as a share of fair before the first solve (then: what the LP pays)
# The shop lists the most valuable stock first (owner, 2026-10-16: "it will effectively get exactly the best 18 slot
# items ... it is only put in if it deserves a top 18 spot"): a priority queue. An item's units wait for a slot while
# the stock ranked at or above it (by listing value: an NX piece its fair, a scroll stack units x fair) fills the
# slots; the wait (Erlang C, the slots as servers, that load) is charged as tied-up mesos (RHO_H a mesos-hour) on each
# unit bought. As the higher-value load nears the slots' capacity the wait (and the charge) goes to infinity: never
# listed. Fixed point with the LP (solve()).
PRIORITY = False          # (the wait charge as a fixed point oscillates: the LP fills the slots to 100% and the
                         # last-ranked item's wait is infinite; SLOT_UTIL gives the queue its headroom instead)
# Total profit (owner, 2026-10-16: "my objective is to maximize total profit. which includes both realized and
# unrealized ... i don't care if an item doesn't ever get listed"): MTM True lets units bought exceed units sold (held
# stock, valued at MARK x fair: unrealized profit) and makes purchases be paid from sales (spend <= revenue + CASH_IN_H
# an hour: unrealized profit buys nothing); no slot headroom then (SLOT_UTIL 1) and no charge on tied-up mesos (RHO_H 0)
MTM = True           # (owner, 2026-10-16: total profit, held stock at a realistic liquidation value)
MARK = 0.97          # (MARK_MODE 'flat') held stock's value as a share of fair (0.97: sold at fair less the fee)
# MARK_MODE 'liquidation' (owner, 2026-10-16: "go with option 2, realistic liquidation value"): held stock is worth what
# the market would pay to absorb it: per item, price tiers of the grid, each holding at most LIQ_SHARE x LIQ_RATIO x
# the market's units an hour bought in that tier (sales at r_j <= price/fair < r_j+1), valued at r_j x fair x (1-FEE);
# beyond the market's demand, held units are worth nothing. LIQ_SHARE: our share of the buyers when selling it off
# (others sell too); LIQ_RATIO: hours to sell a pile off per hour it took to build (1: a week's pile over a week)
MARK_MODE = 'liquidation'
LIQ_SHARE = 0.5
LIQ_RATIO = 1.0
LIQ_SHARED = True    # the pile is sold by the same shop to the same buyers as the live stock: its slot-hours go in the
                     # store's slot row and its tiers in the item's demand rows (no separate sell-off shop or buyers)
LIQ_SHOPS = 1.0      # (LIQ_SHARED False) shops selling the pile off: a held unit in tier r_j takes 1 / lam(r_j) slot-hours, and the pile's
                     # slot-hours fit in SLOTS x OPEN x LIQ_SHOPS x LIQ_RATIO per hour it took to build
CASH_IN_H = 0.0      # mesos an hour available beyond sales revenue (0: steady state, purchases paid by sales)
SLOT_UTIL = 1.00         # the slots are used at most this much on average: headroom so the lowest-ranked listing
                         # still gets a slot (owner, 2026-10-16: "only put in if it deserves a top 18 spot")
PRIORITY_KEY = 'value'   # 'value': the most valuable listing first (the bot's top 18); 'rate': the most profit per
                         # slot-hour first (sales an hour per listing x margin per unit: the c-mu / Smith's rule)
WAIT_CAP_H = 5000.0   # a wait longer than this counts as never listed (the charge stops growing)
WAIT_DAMP = 0.5       # each round: new wait = DAMP x old + (1 - DAMP) x computed
RHO_H = 0.0           # (0 with MTM: held stock is valued, not idle; 0.001 before) the cost of a mesos tied up in trading stock, per hour (owner, 2026-10-16: spare mesos go into the
                      # held NX, ~0.06-0.37%/h in the wealth layer, or lose inflation as cash: tied-up mesos aren't free)
WORK_H = 2.0          # mesos in transit: a bought unit's cost is tied up this long before it's listed
# The wealth layer (owner, 2026-10-16: "excess mesos are bad to keep as mesos because its inflationary ... buy the most
# expensive nx items (my list of held nx items) as a store of wealth and a long term bet on growth"):
HOLD = dict(
    on=False,
    pi_h=None,         # mesos inflation per hour (cash loses this): None = the market price index over the last PI_DAYS
    pi_days=3.0,
    shrink=0.5,        # an item's expected drift = pi + shrink x (its drift - the market's), last PI_DAYS (noisy: shrunk)
    delta_h=0.0,       # the owner's extra growth bet on the held items, per hour (adjustable; 0 = the data only)
    horizon_h=720.0,   # how long a holding is kept: the round trip's cost is spread over it
    exit_r=0.90,       # a holding is sold at this x fair at the end (an expensive NX: our list price), less FEE
    entry_r=1.00,      # ... and bought at this x fair (the market's asks; deals would be cheaper)
    days_cap=2.0,      # hold at most this many days of the item's market mesos volume (we can get out)
    share_cap=0.25,    # ... and at most this share of M in one item
    cash_min=300_000,  # mesos kept as cash at least (beyond the trading's own working mesos)
)
R_GRID = np.round(np.arange(0.50, 1.5001, 0.025), 3)   # list price / fair (wide enough not to bind)
B_STEP = 0.025        # deal classes: price/fair bins


def machines_by_hour(hours):
    c = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    rows = c.execute("SELECT julianday(scanned_at), machine FROM scans WHERE scanned_at >= '2026-10-07'").fetchall()
    c.close()
    n = np.zeros(len(hours) - 1)
    seen = {}
    for jd, m in rows:
        h = int(np.floor((jd - hours[0]) * 24))
        if 0 <= h < len(n):
            seen.setdefault(h, set()).add(m)
    for h, ms in seen.items():
        n[h] = len(ms)
    return np.maximum(n, 1)


# Item-specific selling speed (owner, 2026-10-16: "scrolls can be stackable up to maximum of 100 ... assume it will
# sell at most 1x its usual 24 hour total volume"): SPEED 'item': a listing of item i at r x fair (a scroll stack or an
# NX piece) sells theta(r) x D_i(>= r) units an hour, D_i(>= r) = the item's market units an hour bought at price/fair
# >= r, theta = one listing's share of those buyers (bt_share.json, from the market's listings); 'pooled': the curve of
# bt_liq by fair band (the same for every item at a fair: a Hat Accuracy Scroll's stack ~80x too slow)
SPEED = 'pooled'     # (held-out check 2026-10-16, bt_item_speed.py: per-listing speed from the pool predicts unseen hours
                     # best: pooled 30,810 < mix 32,752 < item-only 38,552 deviance; popularity lives in each item's volume)
                     # 'mixed' (owner, 2026-10-16: "some sort of mix between pooling and individual item"): the pooled
                     # (banded) curve x the item's popularity multiplier, partially pooled (empirical Bayes,
                     # bt_item_speed.py: a sparse item stays near the pool); 'item': theta x the item's buyers; 'pooled'
DEM_POOL_B = 10.0    # the demand cap's price profile: the item's own share of units sold at >= r, pooled with its kind
                     # and fair band's (weight: this many sales); the item's total volume is its own 7-day count
STACK_MAX = 100      # a scroll stack's most units (the game's), and at most 24 h of the item's market volume
LAM_MIN = 1e-4       # units per listing-hour: slower is treated as this (one sale in 10,000 h)
NX_MAX_RATE = 1.0     # an NX listing is one piece: at most one sale an hour (refilling a slot faster isn't realistic)


def lam(liq, kind, r, F):
    c = liq[kind]
    L = np.log10(np.maximum(F, 1.0) / 50_000)
    x = r - 1
    if c.get('bands'):   # (banded fit: each band's a, b, c interpolated in L between band centres; flat beyond)
        B_ = c['bands']
        Lc = [z['Lc'] for z in B_]
        ia, ib, ic = (np.interp(L, Lc, [z[k] for z in B_]) for k in ('a', 'b', 'c'))
        Lcl = np.clip(L, Lc[0], Lc[-1])
        cc = np.interp(L, Lc, [z['c'] for z in B_])
        v = np.exp(ia + ib * x + cc * (L - Lcl))   # (beyond the end bands: their own fair slope)
    else:
        v = np.exp(c['a'] + c['b'] * x + c['c'] * L + c['d'] * x * L + c.get('e', 0.0) * L * L + c.get('f', 0.0) * x * L * L)
    v = np.maximum(v, LAM_MIN)                     # (a rate under LAM_MIN is ~never: kept finite for the solver)
    return np.minimum(v, NX_MAX_RATE) if kind == 'nx' else v


def _item_mult():
    p = os.path.join(HERE, 'bt_item_speed.json')
    if not os.path.exists(p):
        return {}
    d = json.load(open(p, encoding='utf-8'))
    return {k: v / d['level'] for k, v in d['mult'].items()}   # (relative: the corrected curve keeps its level)


ITEM_MULT = _item_mult()
SHARE = json.load(open(os.path.join(HERE, 'bt_share.json'), encoding='utf-8')) if os.path.exists(os.path.join(HERE, 'bt_share.json')) else None


def build(h0, h1, M, deals_mode='all', liq_file='bt_liq.json', hold_ids=(), unit_cost=None, wait_h=None):
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    liq = json.load(open(os.path.join(HERE, liq_file), encoding='utf-8'))
    S = D['sales']
    S = S[(S.h >= h0) & (S.h < h1)].copy()
    H = h1 - h0
    nh = machines_by_hour(D['hours'])
    S['r'] = S.price / S.fair
    S['per_scraper'] = S.units / nh[S.h.values]
    import sys
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import trade_items
    held = {str(i) for i in set(hold_ids) | (set(trade_items.HOLD_IDS) if OWNER_RULES else set())}   # (owner rule)
    items = sorted(k for k in S.key.unique() if k not in held)
    S = S[~S.key.isin(held)] if held else S
    kind = {k: D['kind'][k] for k in items}
    F = S.groupby('key').fair.median().to_dict()          # each item's typical fair over the hours
    # deal classes
    S['bin'] = np.floor(S.r / B_STEP).astype(int)
    vis = None
    if deals_mode == 'quotes':   # (owner, 2026-10-16: a deal = a listing our scrapers SAW at a price; bt_sightings.py)
        SG = pickle.load(open(os.path.join(HERE, 'bt_sightings.pkl'), 'rb'))
        Q = SG['sightings']
        Q = Q[(Q.h >= h0) & (Q.h < h1) & (Q.r <= (CAP if OWNER_RULES else DEAL_MAX)) & Q.key.isin(items)].copy()
        Q['bin'] = np.floor(Q.r / B_STEP).astype(int)
        Q['rq'] = Q.r * Q.qty
        deals = Q.groupby(['key', 'bin']).agg(T=('qty', 'sum'), rq=('rq', 'sum')).reset_index()
        deals['r_mean'] = deals.rq / deals['T']             # (the class's real unit-weighted price/fair)
        deals['T'] /= H                                     # units an hour seen by the data's nbar machines
        cv, nbar = SG['curve'], SG['nbar']
        g = lambda n: np.interp(n, [0, 1, 2, 3], [0, cv[1], cv[2], cv[3]])
        vis = [g(n) / g(nbar) for n in (0, 1, 2, 3)]          # the share of the data's pool n scrapers see
        deals['d'] = deals['T']                              # (q <= T x V, V <= the curve of B)
        deals['Dall'] = deals['T'] * vis[3]
    else:
        Sd = S if deals_mode == 'all' else S[~S.skind.isin(('sold_on_first_sight', 'partial_on_first_sight'))]   # ('seen': only listings our scrapers saw)
        deals = Sd[Sd.r <= CAP].groupby(['key', 'bin']).agg(d=('per_scraper', 'sum'), Dall=('units', 'sum')).reset_index()
        deals['d'] /= H
        deals['Dall'] /= H
    deals['r'] = deals.r_mean if 'r_mean' in deals else (deals.bin + 0.5) * B_STEP
    deals['p'] = deals.r * deals.key.map(F)
    # market demand at or above each grid price, per item (units/h)
    dem = {}
    edges = {'nx': [0, 12e3, 20e3, 30e3, 45e3, 70e3, 110e3, 170e3, 300e3, 600e3, 1e12],
             'scroll': [0, 8e3, 15e3, 25e3, 40e3, 65e3, 100e3, 150e3, 220e3, 320e3, 1e12]}
    band_of = lambda k: (D['kind'][k], int(np.searchsorted(edges[D['kind'][k]], F.get(k, 0.0), side='right')))
    prof = {}                                               # pooled price profile per kind x fair band
    for k, g in S.groupby('key'):
        if k in F:
            u = g.units.values; rs = g.r.values
            acc = prof.setdefault(band_of(k), np.zeros(len(R_GRID) + 1))
            acc[:-1] += [u[rs >= r].sum() for r in R_GRID]; acc[-1] += u.sum()
    for k, g in S.groupby('key'):
        rs, u = g.r.values, g.units.values
        own = np.array([u[rs >= r].sum() for r in R_GRID])
        n = float(len(g))
        pool = prof.get(band_of(k)) if k in F else None
        shape_pool = pool[:-1] / max(pool[-1], 1e-9) if pool is not None else own / max(u.sum(), 1e-9)
        shape = (n * own / max(u.sum(), 1e-9) + DEM_POOL_B * shape_pool) / (n + DEM_POOL_B)
        dem[k] = shape * u.sum() / H
    # variable layout: [B, S, q (len deals), y (items x R)]
    nq, nR = len(deals), len(R_GRID)
    iy = {k: 2 + nq + j * nR for j, k in enumerate(items)}
    nv = 2 + nq + len(items) * nR
    iV = None
    if vis is not None:                                     # V: the share of the deal pool seen, <= the scraper curve
        iV = nv
        nv += 1
    assets = []                                             # the wealth layer's assets: (key, return/h, cap)
    if HOLD['on']:
        assets, pi_h = hold_assets(D, h1, hold_ids, M)
        iH = {k: nv + j for j, (k, _, _) in enumerate(assets)}
        iC = nv + len(assets)
        nv += len(assets) + 1
    c = np.zeros(nv)
    c[2:2 + nq] = deals.p.values                           # cost (minimise -profit)
    if wait_h:                                              # the wait for a slot (priority queue), as tied-up mesos
        c[2:2 + nq] += RHO_H * deals.p.values * deals.key.map(wait_h).fillna(0.0).values
    lamv, rev, hold = {}, {}, {}
    for k in items:
        if SPEED == 'mixed':                                # the pooled curve x the item's popularity (partially pooled)
            lv = lam(liq, kind[k], R_GRID, F[k]) * ITEM_MULT.get(k, 1.0)
        elif SPEED == 'item':                               # theta(r) x the item's own buyers at >= r
            th = SHARE[kind[k]]
            lv = np.exp(th['a'] + th['b'] * (R_GRID - 1)) * dem[k]
            lv = np.minimum(lv, NX_MAX_RATE) if kind[k] == 'nx' else lv
            lv = np.maximum(lv, 1e-9)
        else:
            lv = lam(liq, kind[k], R_GRID, F[k])
        lamv[k] = lv
        rev[k] = lv * R_GRID * F[k] * (1 - FEE)
        hold[k] = np.ones(nR) if kind[k] == 'nx' else np.clip(lv * STACK_H, 1.0, max(1.0, min(STACK_MAX, 24 * dem[k][0])))
        c[iy[k]:iy[k] + nR] = -rev[k]
    if HOLD['on']:
        for k, ret, _ in assets:
            c[iH[k]] = -ret                                 # a mesos held in item k earns ret an hour
        c[iC] = pi_h                                        # a mesos held as cash loses pi_h an hour
    ub_r, ub_c, ub_v, ub_b = [], [], [], []
    eq_r, eq_c, eq_v, eq_b = [], [], [], []
    row = [0]

    def ub(cols, vals, b):
        ub_r.extend([row[0]] * len(cols)); ub_c.extend(cols); ub_v.extend(vals); ub_b.append(b); row[0] += 1
    names = {}
    names['accounts'] = row[0]; ub([0, 1], [1, 1], 3.0)
    names['slots'] = row[0]
    cols = [iy[k] + j for k in items for j in range(nR)]
    ub(cols + ['Se'], [1.0] * len(cols) + [-SLOTS * OPEN * SLOT_UTIL], 0.0)   # (Se: the selling shops; resolved below)
    names['capital'] = row[0]
    cols, vals = [], []
    for k in items:
        # the cost of a listed unit (its tied-up mesos): what the LP pays for the item's units (solve() iterates it from
        # COST_START x fair; the average of ALL the item's deal classes overstated it once deals went past 0.80 x fair)
        cost_k = (unit_cost or {}).get(k, F[k] * COST_START)
        cols += [iy[k] + j for j in range(nR)]
        vals += list(hold[k] * cost_k)
    cols += list(range(2, 2 + nq)); vals += list(WORK_H * deals.p.values)
    for cc, vv in zip(cols, vals):                         # the capital charge: RHO_H a mesos-hour of trading capital
        c[cc] += RHO_H * vv
    if HOLD['on']:   # the budget: trading's mesos + the holdings + cash = M (as <=: cash takes what's left)
        cols += [iH[k] for k, _, _ in assets] + [iC]; vals += [1.0] * (len(assets) + 1)
    ub(cols, vals, float(M))
    if HOLD['on']:   # ... and with cash's cost in the objective, the budget binds: = M
        names['budget_ge'] = row[0]
        ub(cols, [-v for v in vals], -float(M))
    names['see0'] = row[0]
    for n_, (dv, dall) in enumerate(zip(deals.d.values, deals.Dall.values)):
        if iV is None:
            ub([2 + n_, 0], [1.0, -dv], 0.0)                # q <= d B
        else:
            ub([2 + n_, iV], [1.0, -dv], 0.0)               # q <= T V
    if iV is not None:                                      # V <= vis[k] + (vis[k+1] - vis[k]) (B - k), k = 0, 1, 2
        for k in range(3):
            sl = vis[k + 1] - vis[k]
            ub([iV, 0], [1.0, -sl], vis[k] - sl * k)
    dem_row = {}
    for k in items:                                         # demand caps: for each r, sales at >= r <= demand at >= r
        for j in range(nR):
            cols = [iy[k] + jj for jj in range(j, nR)]
            dem_row[(k, j)] = row[0]
            ub(cols, list(lamv[k][j:]), float(dem[k][j]))
    eqrow = 0
    names['flow0'] = 0
    q_of = deals.groupby('key').indices
    iA = {}
    a_bounds = []
    if MTM:                                                 # held stock (units/h kept, never sold), valued per MARK_MODE
        add_c = []
        for k in items:
            if MARK_MODE == 'flat':
                iA[k] = [nv]; nv += 1; add_c.append(-MARK * F[k]); a_bounds.append((0, None))
            else:                                           # price tiers: the market's demand in each, our share
                tiers = np.append(dem[k][:-1] - dem[k][1:], dem[k][-1])   # units/h at r_j <= r < r_j+1 (last: >= top)
                iA[k] = list(range(nv, nv + nR)); nv += nR
                add_c += list(-R_GRID * F[k] * (1 - FEE))
                a_bounds += [(0, float(max(0.0, t)) * LIQ_SHARE * LIQ_RATIO) for t in tiers]
        c = np.append(c, add_c)
        if MARK_MODE != 'flat' and LIQ_SHARED:              # the same shop and the same buyers as the live stock
            for k in items:
                for j in range(nR):
                    i = iA[k][j]
                    ub_r.append(names['slots']); ub_c.append(i); ub_v.append(1.0 / float(lamv[k][j]))
                    for jj in range(0, j + 1):              # a unit sold at r_j counts in the demand at >= r_jj, jj <= j
                        ub_r.append(dem_row[(k, jj)]); ub_c.append(i); ub_v.append(1.0)
            a_bounds[:] = [(0, None)] * len(a_bounds)        # (the shared rows cap it, not LIQ_SHARE)
        elif MARK_MODE != 'flat':                           # a separate sell-off shop's slot-hours
            cols = [i for k in items for i in iA[k]]
            vals = [1.0 / float(lamv[k][j]) for k in items for j in range(nR)]
            names['liq_slots'] = row[0]
            ub(cols, vals, float(SLOTS * OPEN * LIQ_SHOPS * LIQ_RATIO))
        cols, vals = [], []                                 # cash: purchases <= sales revenue + CASH_IN_H
        cols += list(range(2, 2 + nq)); vals += list(deals.p.values)
        for k in items:
            cols += [iy[k] + j for j in range(nR)]; vals += list(-rev[k])
        names['cash'] = row[0]
        ub(cols, vals, float(CASH_IN_H))
    for k in items:                                         # bought = sold (+ held, with MTM)
        cols = [2 + n_ for n_ in q_of.get(k, [])] + [iy[k] + j for j in range(nR)]
        vals = [1.0] * len(q_of.get(k, [])) + list(-lamv[k])
        if MTM:
            cols = cols + list(iA[k]); vals = vals + [-1.0] * len(iA[k])
        eq_r.extend([eqrow] * len(cols)); eq_c.extend(cols); eq_v.extend(vals); eq_b.append(0.0); eqrow += 1
    f = EPISODE_H / (EPISODE_H + SEARCH_H)
    iSe = nv
    nv += 1
    ub_c[:] = [iSe if cc == 'Se' else cc for cc in ub_c]
    ub([iSe, 1], [1.0, -1.0], 0.0)                          # Se <= S
    ub([iSe, 1], [1.0, -f], 1.0 - f)                        # Se <= 1 + f (S - 1): shops beyond the first search
    c = np.append(c, 0.0)
    A_ub = coo_matrix((ub_v, (ub_r, ub_c)), shape=(row[0], nv)).tocsr()
    A_eq = coo_matrix((eq_v, (eq_r, eq_c)), shape=(eqrow, nv)).tocsr()
    bounds = [(0, 3), (0, SHOP_MAX)] + [(0, float(x)) for x in deals.Dall.values] + [(0, None)] * (len(items) * nR)
    if iV is not None:
        bounds += [(0, None)]
    if HOLD['on']:
        bounds += [(0, cap) for _, _, cap in assets] + [(HOLD['cash_min'], None)]
    bounds += a_bounds                                      # held stock (tiers)
    bounds += [(0, None)]                                   # Se
    return dict(c=c, A_ub=A_ub, b_ub=np.array(ub_b), A_eq=A_eq, b_eq=np.array(eq_b), bounds=bounds, deals=deals,
                items=items, kind=kind, F=F, iy=iy, nR=nR, nq=nq, names=names, lamv=lamv, H=H,
                hold=assets, iH=iH if HOLD['on'] else {}, iA=iA, iC=iC if HOLD['on'] else None,
                pi_h=pi_h if HOLD['on'] else None)


def hold_assets(D, h1, hold_ids, M):
    """The wealth layer's assets from the data up to hour h1: [(key, expected net return per hour, cap in mesos)], and
    pi_h (mesos inflation per hour: the market's mesos-volume-weighted log price drift over the last pi_days)."""
    G, S = D['fair_grid'], D['sales']
    t = (D['hours'][:h1] - D['hours'][0]) * 24
    win = t >= t[-1] - 24 * HOLD['pi_days']

    def drift(f):
        f = f[:h1]
        ok = np.isfinite(f) & (f > 0) & win
        return np.polyfit(t[ok], np.log(f[ok]), 1)[0] if ok.sum() > 12 else np.nan
    S = S[S.h < h1]
    days = max(t[-1] / 24, 1e-6)
    vol = (S.price * S.units).groupby(S.key).sum() / days
    dr = {k: drift(G[k]) for k in vol.index}
    w = np.array([vol[k] for k in vol.index if np.isfinite(dr[k])])
    d = np.array([dr[k] for k in vol.index if np.isfinite(dr[k])])
    market = float(np.sum(w * d) / np.sum(w))
    pi_h = market if HOLD['pi_h'] is None else HOLD['pi_h']
    cost_h = (1 - HOLD['exit_r'] * (1 - FEE) / HOLD['entry_r']) / HOLD['horizon_h']
    out = []
    for i in hold_ids:
        k = str(i)
        if k not in vol.index or not np.isfinite(dr.get(k, np.nan)):
            continue
        g = pi_h + HOLD['shrink'] * (dr[k] - market) + HOLD['delta_h']
        out.append((k, g - cost_h, min(HOLD['days_cap'] * float(vol[k]), HOLD['share_cap'] * float(M))))
    return out, pi_h


def erlang_c_wait(load, servers, mean_service):
    """Mean wait for a slot (M/M/c, Erlang C): load = slots busy on average, servers = slots, mean_service = hours a
    listing holds its slot."""
    c = max(1, int(round(servers)))
    if load <= 0:
        return 0.0
    if load >= c * 0.999:
        return WAIT_CAP_H
    term, ssum = 1.0, 1.0
    for n in range(1, c):
        term *= load / n
        ssum += term
    last = term * load / c * c / (c - load)          # a^c / c! x c / (c - a)
    pw = last / (ssum + last)
    return float(min(WAIT_CAP_H, pw * mean_service / (c - load)))


def priority_waits(m, x, liq, unit_cost=None):
    """{item: hours its units wait for a slot}: items ranked by listing value; each sees the slot load of the items
    ranked at or above it (the LP's listings) as an M/M/c queue on the store's slots."""
    items, iy, nR, F, kind = m['items'], m['iy'], m['nR'], m['F'], m['kind']
    Se = x[-1]                                         # the selling shops (the last variable)
    slots = SLOTS * OPEN * max(Se, 1e-9)
    rows = []
    for k in items:
        y = x[iy[k]:iy[k] + nR]
        lv = m['lamv'][k]
        hold = np.ones(nR) if kind[k] == 'nx' else np.maximum(1.0, lv * STACK_H)
        ys = y.sum()
        cost = (unit_cost or {}).get(k, F[k] * COST_START)
        if ys > 1e-9:
            units = float((y * hold).sum() / ys)       # units a listing holds
            sold = float((y * lv).sum())
            svc = ys / (sold / units)                  # hours a listing holds its slot
            r_avg = float((y * R_GRID).sum() / ys)
            per_slot_h = sold / ys * (r_avg * F[k] * (1 - FEE) - cost)
        else:                                          # (not traded: as if listed near fair)
            j = int(np.argmin(abs(R_GRID - 0.95)))
            units, sold, svc = float(hold[j]), 0.0, float(hold[j] / lv[j])
            per_slot_h = float(lv[j] * (R_GRID[j] * F[k] * (1 - FEE) - cost))
        key = units * F[k] if PRIORITY_KEY == 'value' else per_slot_h
        rows.append((k, key, ys, sold / units if units else 0.0, svc))
    rows.sort(key=lambda z: -z[1])
    out, load, arr = {}, 0.0, 0.0
    for k, val, ys, a, svc in rows:
        load_k, arr_k = load + ys, arr + a
        mean_svc = load_k / arr_k if arr_k > 1e-12 else svc
        out[k] = erlang_c_wait(load_k / slots * round(slots) if slots > 0 else 0.0, round(slots), mean_svc)
        load, arr = load_k, arr_k
    return out


def solve(h0, h1, M, deals_mode='all', liq_file='bt_liq.json', hold_ids=(), iters=40):
    t = time.time()
    unit_cost, wait_h, last = None, None, None
    liq = json.load(open(os.path.join(HERE, liq_file), encoding='utf-8'))
    for it in range(iters):   # (fixed point: listed-unit costs = what the LP pays; the slot waits = the priority queue)
        m = build(h0, h1, M, deals_mode, liq_file, hold_ids, unit_cost, wait_h)
        res = linprog(m['c'], A_ub=m['A_ub'], b_ub=m['b_ub'], A_eq=m['A_eq'], b_eq=m['b_eq'], bounds=m['bounds'],
                      method='highs')
        assert res.status == 0, res.message
        q_ = res.x[2:2 + m['nq']]
        g = m['deals'].assign(q=q_, pq=q_ * m['deals'].p).groupby('key')[['q', 'pq']].sum()
        new = {k: float(z.pq / z.q) for k, z in g.iterrows() if z.q > 1e-9}
        prev = unit_cost or {}
        unit_cost = {**prev, **new}
        done_cost = bool(prev) and all(abs(v - prev.get(k, 0.0)) <= 1e-3 * v for k, v in new.items())
        if PRIORITY:
            w = priority_waits(m, res.x, liq, unit_cost)
            wait_h = w if wait_h is None else {k: WAIT_DAMP * wait_h.get(k, 0.0) + (1 - WAIT_DAMP) * v for k, v in w.items()}
        obj = -res.fun
        if done_cost and (not PRIORITY or (last is not None and abs(obj - last) <= 1e-4 * abs(obj))):
            break
        last = obj
    m['wait_h'] = wait_h or {}
    m['iterations'] = it + 1
    x = res.x
    deals, items, F, kind, iy, nR, nq = m['deals'], m['items'], m['F'], m['kind'], m['iy'], m['nR'], m['nq']
    duals_ub = res.ineqlin.marginals          # <= 0 for a binding <= row in a minimisation
    mu = res.eqlin.marginals                  # value of one more unit of item i in stock (mesos; HiGHS sign)
    pi_slot = -duals_ub[m['names']['slots']]
    pi_acct = -duals_ub[m['names']['accounts']]
    pi_M = -duals_ub[m['names']['capital']]
    q = x[2:2 + nq]
    deals = deals.assign(q=q, bought_share=np.where(deals.Dall > 0, q / deals.Dall, 0))
    pi_cash_ = -duals_ub[m['names']['cash']] if 'cash' in m['names'] else 0.0
    per_item = []
    for j, k in enumerate(items):
        y = x[iy[k]:iy[k] + nR]
        sold = float((y * m['lamv'][k]).sum())
        r_list = float(np.average(R_GRID, weights=y)) if y.sum() > 1e-9 else np.nan
        dk = deals[deals.key == k]
        bought = dk[dk.q > 1e-9]
        per_item.append({'key': k, 'kind': kind[k], 'fair': F[k], 'listings': float(y.sum()), 'sold_h': sold,
                         'list_r': r_list, 's': r_list / LOC if np.isfinite(r_list) else np.nan,   # (live: r / the room's factor)
                         'b_max_bought': float(bought.r.max()) if len(bought) else np.nan,
                         'mu': float(mu[j]), 'b_dual': float(mu[j] / (F[k] * (1 + pi_M * WORK_H + pi_cash_))),
                         'wait_h': float(m['wait_h'].get(k, 0.0)),
                         'held_h': float(sum(x[i] for i in m['iA'][k])) if m.get('iA') else 0.0,
                         'held_value_h': float(-sum(m['c'][i] * x[i] for i in m['iA'][k])) if m.get('iA') else 0.0})
    holdings = {k: float(x[m['iH'][k]]) for k, _, _ in m['hold']} if m['hold'] else {}
    hold_ret = {k: ret for k, ret, _ in m['hold']}
    trading_profit = float(-(m['c'][:2 + nq + len(items) * nR] @ x[:2 + nq + len(items) * nR]))   # (realized)
    unrealized = 0.0   # (realized / unrealized: or_run / or_gradient split them per item from per_item)
    pi_cash = -duals_ub[m['names']['cash']] if 'cash' in m['names'] else 0.0
    return {'objective_h': -res.fun, 'profit_h': trading_profit, 'unrealized_h': unrealized, 'pi_cash': pi_cash, 'B': x[0], 'S': x[1], 'iterations': m['iterations'],
            'slot_load': float(sum(z['listings'] for z in per_item)) / (SLOTS * OPEN * max(x[-1], 1e-9)),
            'holdings': holdings, 'hold_return_h': hold_ret, 'cash': float(x[m['iC']]) if m['iC'] is not None else None,
            'pi_h': m['pi_h'], 'pi_slot_hour': pi_slot, 'pi_account_hour': pi_acct,
            'pi_mesos_hour': pi_M, 'spend_h': float((q * deals.p).sum()), 'units_h': float(q.sum()),
            'per_item': per_item, 'seconds': time.time() - t, 'vars': len(m['c']), 'rows': m['A_ub'].shape[0] + m['A_eq'].shape[0]}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--M', type=float, default=5e6)
    ap.add_argument('--hours', default='0:213')
    ap.add_argument('--out')
    a = ap.parse_args()
    h0, h1 = map(int, a.hours.split(':'))
    r = solve(h0, h1, a.M)
    import pandas as pd
    P = pd.DataFrame(r.pop('per_item'))
    print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}, indent=1))
    act = P[P.sold_h > 1e-6]
    print(f'items traded: {len(act)} of {len(P)}')
    for kd in ('nx', 'scroll'):
        x = act[act.kind == kd].sort_values('fair')
        print(f'--- {kd}: fair, list s, max bought b, dual b, sold/h')
        for _, z in x.iterrows():
            print(f'   {z.fair:>9,.0f}  s {z.s:.3f}  b_bought {z.b_max_bought:.3f}  b_dual {z.b_dual:.3f}  {z.sold_h:.3f}/h')
    if a.out:
        P.to_json(a.out, orient='records')
