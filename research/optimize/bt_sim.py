"""Backtest of the buy factor, the sell factor and the scraper/shop split (owner, 2026-10-16), on bt_prep.py's inputs.

Three accounts, each hour each one either scrapes and buys or keeps a store and sells:
  deals:   every recorded sale of a traded item (sold, partial, first sight) is an offer we could have bought at its
           price; the hour's deals were seen by the n_h machines scraping then (scans), so n of our scrapers see
           min(1, n / n_h) of them (OVERLAP = v: (1 - (1 - v)^n) / (1 - (1 - v)^n_h) instead, scrapers overlapping).
           Bought (expected units, in time order, while the cash lasts) when price <= b x fair (fair 1 s before):
             b(fair, M, kind) = clip(beta - A x (M / 2M)^gamma / fair, ALWAYS_BUY, CAP)    M = cash + stock at cost
  selling: our store lists the top SLOTS (by value) of the stock, a scroll stack or an NX piece a slot, at
           P = s x fair x LOC,  s(fair, kind) = s0 + s1 x log10(fair / 50k);  a listing sells, per open hour, the
           market's units per listing-hour at r = P / fair (bt_liq.py, from all sales and quotes), at most what it
           holds, and at most all the market's buyers of that item at or above P (the fit hours' average an hour);
           OPEN of a store's hours are open; a store opened this hour loses SETUP_H. Revenue P x (1 - FEE).
  split:   shops = clip(round(stock at cost / X), 0, 3); the others scrape.
  score:   realized profit (revenue - the units' cost) per hour, the window plus a wind-down after it (three stores,
           no buying, until the stock is sold): every rule pays the time its stock takes to liquidate.
  Nothing is calibrated to our own buy or sell records (owner, 2026-10-16: they reflect the old fair and old rules).
"""
import json
import os
import pickle
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, REPO)
import buy_rule as BR  # noqa: E402

MF = json.load(open(os.path.join(HERE, 'mesos_filter_params.json'), encoding='utf-8'))
FEE = MF['fee']
LOC = 0.97            # the average room's location factor
SLOTS = 18
OPEN = 0.70           # share of a store's hours it is open and selling (measured 0.56 with swaps and buy-order trips)
SETUP_H = 0.2         # a store opened: this much of the hour lost (median opening 6 min + finding the spot)
CAP, ALWAYS_BUY = BR.CAP, BR.ALWAYS_BUY
WIND_LEFT = 0.02      # the wind-down ends with under this share of the start's stock cost left
WIND_MAX = 400       # ... or after this many hours
OVERLAP = None        # None: n scrapers see min(1, n / n_h) of the hour's deals; v: overlapping scrapers
LIQ = json.load(open(os.path.join(HERE, 'bt_liq.json'), encoding='utf-8'))
TODAY_S = {'nx': 0.94, 'scroll': 0.97}   # today's listing: fair x location x (1 - 6% NX / 3% scrolls)

D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
S = D['sales']
NH = len(D['hours']) - 1
GRID = D['fair_grid']
KIND = D['kind']
KEYS = sorted(GRID)
KI = {k: i for i, k in enumerate(KEYS)}
IS_SCROLL = np.array([KIND[k] == 'scroll' for k in KEYS])

# per hour: the deals (time order) as arrays; the market's sales per (hour, item): prices sorted descending + units
_by_h = {h: g.sort_values('t') for h, g in S.groupby('h')}
DEALS = {h: (g.key.map(KI).values, g.price.values, g.units.values, g.fair.values) for h, g in _by_h.items()}
FAIR_H = np.array([GRID[k][:NH] for k in KEYS])   # [item, hour]


def _machines_by_hour():
    import sqlite3
    c = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    rows = c.execute("SELECT julianday(scanned_at), machine FROM scans WHERE scanned_at >= '2026-10-07'").fetchall()
    c.close()
    n = np.zeros(NH)
    seen = {}
    for jd, m in rows:
        h = int(np.floor((jd - D['hours'][0]) * 24))
        if 0 <= h < NH:
            seen.setdefault(h, set()).add(m)
    for h, ms in seen.items():
        n[h] = len(ms)
    return np.maximum(n, 1)


N_H = _machines_by_hour()


def see_share(n, h):
    if OVERLAP is None:
        return min(1.0, n / N_H[h])
    v = OVERLAP
    return min(1.0, (1 - (1 - v) ** n) / (1 - (1 - v) ** N_H[h]))


# demand cap (owner's point, 2026-10-16: liquidation from all sales): per item, the sales' price/fair (sorted, high
# first) and their cumulative units, from the hours set by set_demand_hours (a fold's fit hours): our store can't sell
# more of an item an hour than all the buyers who paid at least our price for it did, on average
DEMAND = {}


def set_demand_hours(h0, h1):
    DEMAND.clear()
    x = S[(S.h >= h0) & (S.h < h1)]
    hrs = max(1, h1 - h0)
    for key, g in x.groupby('key'):
        r = (g.price / g.fair).values
        o = np.argsort(-r)
        DEMAND[KI[key]] = (r[o], np.cumsum(g.units.values[o]) / hrs)


def demand_at_or_above(i, r):
    d = DEMAND.get(i)
    if d is None:
        return 0.0
    rs, cum = d
    n = np.searchsorted(-rs, -r, side='right')
    return float(cum[n - 1]) if n else 0.0


def liq_rate(kind, r, fair):
    """Units a listing at price r x fair sells per open hour (bt_liq.json)."""
    c = LIQ[kind]
    L = np.log10(max(fair, 1.0) / 50_000)
    x = r - 1
    return float(np.exp(c['a'] + c['b'] * x + c['c'] * L + c['d'] * x * L))


def b_of(th, kind, fair, M):
    beta, A, gam = th[kind + '_b']
    return min(CAP, max(ALWAYS_BUY, beta - A * (max(M, 1.0) / 2e6) ** gam / fair))


def s_of(th, kind, fair):
    s0, s1 = th[kind + '_s']
    return min(1.2, max(0.6, s0 + s1 * np.log10(max(fair, 1.0) / 50_000)))


class Policy:
    """th: {'nx_b': (beta, A, gamma), 'scroll_b': ..., 'nx_s': (s0, s1), 'scroll_s': ..., 'X': stock per shop};
    today=True: today's rules (buy_rule.is_buy, today's listing, the shop count by total mesos)."""
    def __init__(self, th=None, today=False):
        self.th, self.today = th, today

    def buys(self, kind, fair, price, M):
        if self.today:
            return BR.is_buy(MF, kind == 'scroll', fair, price, M)
        return price <= b_of(self.th, kind, fair, M) * fair

    def sell(self, kind, fair):
        return TODAY_S[kind] if self.today else s_of(self.th, kind, fair)

    def buys_i(self, i, kind, fair, price, M):   # (per-item rules override these)
        return self.buys(kind, fair, price, M)

    def sell_i(self, i, kind, fair):
        return self.sell(kind, fair)

    def slot_priority(self, i, units_i, fair, cost_each):
        """Which stock gets the store's slots first: today's bot, the most valuable (a stack's units x fair, a piece's
        fair); a rule may override it (e.g. the most profit per slot-hour)."""
        return units_i * fair if IS_SCROLL[i] else fair

    def shops(self, cash, stock_cost, fixed=None):
        if fixed is not None:
            return fixed
        if stock_cost <= 0:
            return 0
        if self.today:   # OWNER_DECISIONS 19: all three's mesos
            return 0 if cash >= 1_350_000 else 1 if cash >= 450_000 else 2 if cash >= 150_000 else 3
        return int(min(3, max(0, round(stock_cost / self.th['X']))))


def _sell(pol, units, cost, fair_col, n_s, open_h, cash, profit, tot):
    """One hour of n_s stores (open_h open store-hours in all): the top SLOTS x n_s listings by value sell at the
    market's rate. Updates units / cost in place; returns (cash, profit)."""
    held = np.nonzero(units > 1e-9)[0]
    fair = fair_col[held]
    ok = np.isfinite(fair)
    held, fair = held[ok], fair[ok]
    cand = []   # (slots: a scroll stack one slot, each NX piece one slot; the top by value)
    for i, f in zip(held, fair):
        pr = pol.slot_priority(i, units[i], f, cost[i] / units[i])
        if IS_SCROLL[i]:
            cand.append((pr, i, units[i]))
        else:
            n = int(np.ceil(units[i] - 1e-9))
            cand += [(pr, i, min(1.0, units[i] - j)) for j in range(n)]
    cand.sort(reverse=True)
    per_store = open_h / n_s
    sells = {}
    for _, i, u in cand[:SLOTS * n_s]:
        kind = 'scroll' if IS_SCROLL[i] else 'nx'
        sells[i] = sells.get(i, 0.0) + min(u, liq_rate(kind, pol.sell_i(i, kind, fair_col[i]) * LOC, fair_col[i]) * per_store)
    for i in sells:   # (at most the market's buyers at or above our price, of that item, in these open hours)
        kind = 'scroll' if IS_SCROLL[i] else 'nx'
        sells[i] = min(sells[i], demand_at_or_above(i, pol.sell_i(i, kind, fair_col[i]) * LOC) * open_h / OPEN)
    for i, sold in sells.items():
        if sold <= 0:
            continue
        kind = 'scroll' if IS_SCROLL[i] else 'nx'
        p = pol.sell_i(i, kind, fair_col[i]) * fair_col[i] * LOC
        c_each = cost[i] / units[i]
        rev = sold * p * (1 - FEE)
        cash += rev
        profit += rev - sold * c_each
        units[i] -= sold
        cost[i] -= sold * c_each
        tot['sold_units'] += sold
        tot['revenue'] += rev
    return cash, profit


def run(pol, h0, h1, cash0, stock0, fixed_shops=None, fixed_scrapers=None, stats=False, winddown=True, final=None):
    """Simulate hours [h0, h1). stock0: {item index: (units, cost)}. Returns profit/hour (and stats)."""
    units = np.zeros(len(KEYS))
    cost = np.zeros(len(KEYS))
    for i, (u, c) in stock0.items():
        units[i] += u
        cost[i] += c
    cash, profit, prev_shops = float(cash0), 0.0, 0
    tot = {'bought_units': 0.0, 'spent': 0.0, 'sold_units': 0.0, 'revenue': 0.0, 'shop_h': 0.0, 'scrape_h': 0.0}
    for h in range(h0, h1):
        stock_cost = cost.sum()
        n_s = pol.shops(cash, stock_cost, fixed_shops)
        n_b = (3 - n_s) if fixed_scrapers is None else fixed_scrapers
        tot['shop_h'] += n_s
        tot['scrape_h'] += n_b
        # selling
        if n_s:
            open_h = OPEN * n_s - SETUP_H * max(0, n_s - prev_shops)
            cash, profit = _sell(pol, units, cost, FAIR_H[:, h], n_s, open_h, cash, profit, tot)
        prev_shops = n_s
        # buying
        if n_b and h in DEALS:
            see = see_share(n_b, h)
            ki, pr, un, fa = DEALS[h]
            M = cash + cost.sum()
            for i, p, u, f in zip(ki, pr, un, fa):
                kind = 'scroll' if IS_SCROLL[i] else 'nx'
                if not pol.buys_i(i, kind, f, p, M):
                    continue
                want = see * u
                spend = min(want * p, cash)
                if spend <= 0:
                    continue
                got = spend / p
                cash -= spend
                units[i] += got
                cost[i] += spend
                tot['bought_units'] += got
                tot['spent'] += spend
    if final is not None:   # (the state at the window's end, before any wind-down: a warm start for the next window)
        final.update(cash=cash, stock={int(i): (float(units[i]), float(cost[i])) for i in np.nonzero(units > 1e-9)[0]})
    # wind-down (owner, 2026-10-16: liquidation takes time): after the window all three keep stores and nothing is
    # bought until the stock is sold (under WIND_LEFT of the start's stock cost left, or WIND_MAX hours); those hours
    # count, so a rule pays for the time its stock takes to turn back into mesos. Stock left after: at cost (no gain).
    wind, start_cost = 0, max(sum(c for _, c in stock0.values()), 1.0)
    if winddown:
        fair_end = FAIR_H[:, h1 - 1]
        prev = prev_shops
        while cost.sum() > WIND_LEFT * start_cost and wind < WIND_MAX:
            before = tot['sold_units']
            cash, profit = _sell(pol, units, cost, fair_end, 3, OPEN * 3 - SETUP_H * max(0, 3 - prev), cash, profit, tot)
            prev = 3
            wind += 1
            if tot['sold_units'] - before < 1e-6:
                break
    hrs = h1 - h0 + wind
    out = profit / hrs
    if stats:
        tot.update(profit_h=out, cash_end=cash, stock_cost_end=cost.sum(), hours=hrs, winddown_h=wind)
        return out, tot
    return out


def start_stock(total, h0, h1, frac_cash=0.03):
    """A representative 5M: frac_cash in mesos; the rest stock made of the deals today's rule buys in [h0, h1), at their
    prices, scaled to the total."""
    today = Policy(today=True)
    picks = {}
    for h in range(h0, h1):
        if h not in DEALS:
            continue
        for i, p, u, f in zip(*DEALS[h]):
            if today.buys('scroll' if IS_SCROLL[i] else 'nx', f, p, total):
                a = picks.setdefault(i, [0.0, 0.0])
                a[0] += u
                a[1] += u * p
    c = sum(x[1] for x in picks.values())
    scale = total * (1 - frac_cash) / c
    return total * frac_cash, {i: (x[0] * scale, x[1] * scale) for i, x in picks.items()}
