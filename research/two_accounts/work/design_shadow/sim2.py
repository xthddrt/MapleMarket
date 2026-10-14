"""Two-account swap system simulator (stationary), traded set only.

World: deals arrive as a Poisson stream (rate lam per hour) drawn from pool.pkl (traded-set deals <= 0.80 x fair, 10+
known sales, Oct 11-13). One account is the SHOP (store open, S slots, holds all stock), the other the BUYER (cash).
Buyer buys by a rule, cash-limited. Swap (shop closes, all items to buyer, buyer opens store, roles flip; mesos never
move) when buyer cash <= 25k or an unaffordable Mac order arrives, at least 1 h after the last swap; downtime tau h
(no buying, store closed). Store lists the S stock lines with the most mesos back if all sell (units x store price),
never refilled until the next swap. Sales: NX piece at rate 1/h_nx per hour; scroll stack of s sells units at rate
s^gamma / H1 per hour. Proceeds = phi_kind x 0.97 x store_price(F). Trading mesos held at M: a sale returns its cost to
the shop's cash, the margin goes to a profit tally.
"""
import math
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket')
import buy_rule as BR  # read-only use of the live rule's functions

FEE, LOC, CAP = 0.03, 0.94, 0.75


def sp(F):
    return BR.store_price(F, LOC)


def load_pool(path='pool.pkl'):
    p = pd.read_pickle(path)
    P = dict(nx=(p.cls.values == 'nx'), F=p.fair.values.astype(float), p=p.price_each.values.astype(float),
             q=p.qty_items.values.astype(int), key=p.key.astype(int).values)
    P['SP'] = np.array([sp(f) for f in P['F']], float)
    return P


# ------------------------------------------------------------------ rules: (is_nx, qty, F, SP, p) -> units wanted
def rule_simple(k, A_nx, A_sc, cap=CAP):
    def r(nx, q, F, SPv, p):
        if p > cap * F:
            return 0
        m = (1 - FEE) * SPv - p
        if m < (A_nx if nx else A_sc) + k * p:
            return 0
        return 1 if nx else q
    return r


def rule_current(M_rule, mf):
    def r(nx, q, F, SPv, p):
        return BR.units_trigger(mf, not nx, q, F, p, M_rule)
    return r


# ------------------------------------------------------------------ the simulation
def simulate(rule, P, M=1_000_000, lam=16.3, mac_share=0.0, slots=18, h_nx=6.93, H1=5.72, gamma=0.759,
             phi_nx=0.937, phi_sc=0.968, tau=0.1, cooldown=1.0, swap_at=25_000, swap_rule='current', list_by='mesos_back',
             hours=3000.0, warm=300.0, dt=0.05, seed=0):
    rng = np.random.default_rng(seed)
    drng = np.random.default_rng(seed + 10_000)        # deals: common random numbers across rules
    nP = len(P['F'])
    cash = [float(M), 0.0]                              # [buyer, shop] by role; flip on swap
    stock = []          # shop's stock lines: [is_nx, key, units, unit_cost, proceeds_each]
    listed = []         # indices into stock currently listed
    binv = []           # buyer's purchases since the last swap: same line format
    last_swap, pending, down_until = -99.0, False, -1.0
    profit = 0.0
    st = dict(bought_units=0, bought_cost=0.0, deals_pass=0, lost_cash=0, lost_down=0, swaps=0, broke_h=0.0,
              listed_slot_h=0.0, unlisted_cost_h=0.0, sold_cost=0.0, nx_bought=0, sc_bought=0, proceeds=0.0,
              stack_units_max=0, cash_idle_shop_h=0.0, buyer_cash_h=0.0, profit_by_kind=[0.0, 0.0])
    t = 0.0
    steps = int(hours / dt)

    def do_swap():
        nonlocal stock, listed, binv, cash, last_swap, pending, down_until
        # merge buyer's buys into the stock, scroll lines by key
        lines = {}
        allv = stock + binv
        new = []
        for ln in allv:
            if ln[2] <= 0:
                continue
            if ln[0]:
                new.append(list(ln))
            else:
                if ln[1] in lines:
                    a = lines[ln[1]]
                    tot = a[2] + ln[2]
                    a[3] = (a[3] * a[2] + ln[3] * ln[2]) / tot
                    a[4] = (a[4] * a[2] + ln[4] * ln[2]) / tot
                    a[2] = tot
                else:
                    a = list(ln)
                    lines[ln[1]] = a
                    new.append(a)
        stock = new
        binv = []
        if list_by == 'rate':      # mesos back per hour the line would bring: proceeds x units sold per hour
            order = sorted(range(len(stock)), key=lambda i: -(stock[i][4] / h_nx if stock[i][0] else stock[i][4] * stock[i][2] ** gamma / H1))
        else:
            order = sorted(range(len(stock)), key=lambda i: -stock[i][2] * stock[i][4])
        listed = order[:slots]
        cash = [cash[1], cash[0]]
        last_swap = t
        down_until = t + tau
        pending = False
        st['swaps'] += 1

    for step in range(steps):
        t = step * dt
        meas = t >= warm
        if cash[0] <= swap_at:
            pending = True
        # pending swap allowed?
        if pending and t >= last_swap + cooldown and t >= down_until:
            do_swap()
        if swap_rule == 'richer' and not pending and t >= last_swap + cooldown and t >= down_until \
                and cash[1] > max(cash[0], 50_000):
            do_swap()
        open_ = t >= down_until
        # sales
        if open_:
            for i in listed:
                ln = stock[i]
                if ln[2] <= 0:
                    continue
                if ln[0]:
                    k = 1 if rng.random() < dt / h_nx else 0
                else:
                    k = min(ln[2], rng.poisson(dt * ln[2] ** gamma / H1))
                if k:
                    ln[2] -= k
                    cash[1] += k * ln[3]
                    if meas:
                        g = k * (ln[4] - ln[3])
                        profit += g
                        st['profit_by_kind'][0 if ln[0] else 1] += g
                        st['sold_cost'] += k * ln[3]
                        st['proceeds'] += k * ln[4]
        if meas:
            lset = set(listed)
            nl = sum(1 for i in listed if stock[i][2] > 0) if open_ else 0
            st['listed_slot_h'] += nl * dt
            if step % 20 == 0:
                st['unlisted_cost_h'] += 20 * dt * (sum(ln[2] * ln[3] for ln in binv) +
                                               sum(stock[i][2] * stock[i][3] for i in range(len(stock)) if i not in lset))
                st['stock_lines'] = st.get('stock_lines', 0) + 20 * dt * sum(1 for ln in stock if ln[2] > 0)
            st['cash_idle_shop_h'] += cash[1] * dt
            st['buyer_cash_h'] += cash[0] * dt
            if cash[0] <= swap_at:
                st['broke_h'] += dt
        # deals
        nd = drng.poisson(lam * dt)
        for _ in range(nd):
            j = drng.integers(nP)
            is_mac = drng.random() < mac_share
            if not open_ and t < down_until:
                if meas and rule(P['nx'][j], P['q'][j], P['F'][j], P['SP'][j], P['p'][j]):
                    st['lost_down'] += 1
                continue
            u = rule(P['nx'][j], P['q'][j], P['F'][j], P['SP'][j], P['p'][j])
            if not u:
                continue
            if meas:
                st['deals_pass'] += 1
            p = P['p'][j]
            afford = int(cash[0] // p)
            if afford < 1 and is_mac:
                if t >= last_swap + cooldown:
                    do_swap()                      # the shop closes and takes the order with its cash
                    afford = int(cash[0] // p)
                else:
                    pending = True
            u = min(u, afford)
            if u < 1:
                if meas:
                    st['lost_cash'] += 1
                continue
            nx = bool(P['nx'][j])
            phi = phi_nx if nx else phi_sc
            binv.append([nx, int(P['key'][j]), u, p, phi * (1 - FEE) * P['SP'][j]])
            cash[0] -= u * p
            if meas:
                st['bought_units'] += u
                st['bought_cost'] += u * p
                st['nx_bought' if nx else 'sc_bought'] += 1
            if cash[0] <= swap_at:
                if t >= last_swap + cooldown:
                    do_swap()
                else:
                    pending = True
        # stack sizes
    H = hours - warm
    out = dict(profit_h=profit / H, bought_cost_h=st['bought_cost'] / H, sold_cost_h=st['sold_cost'] / H,
               units_h=st['bought_units'] / H, nx_h=st['nx_bought'] / H, sc_h=st['sc_bought'] / H,
               pass_h=st['deals_pass'] / H, lost_cash_h=st['lost_cash'] / H, lost_down_h=st['lost_down'] / H,
               swaps_per_day=24 * st['swaps'] / hours, broke_share=st['broke_h'] / H,
               listed_slots_avg=st['listed_slot_h'] / H, unlisted_cost_avg=st['unlisted_cost_h'] / H,
               shop_cash_avg=st['cash_idle_shop_h'] / H, buyer_cash_avg=st['buyer_cash_h'] / H,
               profit_nx_h=st['profit_by_kind'][0] / H, stock_lines_avg=st.get('stock_lines', 0) / H, profit_sc_h=st['profit_by_kind'][1] / H)
    return out


if __name__ == '__main__':
    import time, json
    P = load_pool()
    mf = json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))
    t0 = time.time()
    print(simulate(rule_current(500_000, mf), P, hours=1000, warm=100))
    print('%.1f s' % (time.time() - t0))
    print(simulate(rule_simple(0.25, 6000, 0), P, hours=1000, warm=100))
