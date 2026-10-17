"""Out-of-sample check of the LP's rule (or_lp.py) in the hourly simulator (bt_sim.py), rolling folds: solve the LP on
the fit hours; each rule runs from the 5M start through the fit hours (warm-up) and is then scored on the next 20% of
hours from the state it reached, with the wind-down after (owner, 2026-10-16). Rules: the LP's per-item buy factor
(its dual) and list price; today's rules; with fixed splits.

    .venv-research/Scripts/python.exe research/optimize/or_validate.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bt_sim as B  # noqa: E402
import or_lp  # noqa: E402

TOTAL = 5_000_000
V = 0.75   # stock valued at this x fair at both ends of the test window (the same for every rule)


class LPPolicy(B.Policy):
    """Buy item i at <= b_i x fair (b_i: the LP's dual; items the LP doesn't trade: never), list at s_i."""
    def __init__(self, per_item, shops_rule):
        super().__init__(None, False)
        self.b = {B.KI[z['key']]: z['b_dual'] for z in per_item if z['sold_h'] > 1e-6 and z['key'] in B.KI}
        self.s = {B.KI[z['key']]: z['s'] for z in per_item if z['sold_h'] > 1e-6 and z['key'] in B.KI}
        self.default_s = {k: float(np.nanmedian([z['s'] for z in per_item if z['kind'] == k and z['sold_h'] > 1e-6]))
                          for k in ('nx', 'scroll')}
        self.shops_rule = shops_rule
        self._i = None

    def buys_i(self, i, kind, fair, price, M):
        b = self.b.get(i)
        return b is not None and price <= max(B.ALWAYS_BUY, min(B.CAP, b)) * fair

    def sell_i(self, i, kind, fair):
        return self.s.get(i, self.default_s[kind])

    def slot_priority(self, i, units_i, fair, cost_each):   # (the LP's choice: the most profit per slot-hour)
        kind = 'scroll' if B.IS_SCROLL[i] else 'nx'
        s = self.sell_i(i, kind, fair)
        lam = B.liq_rate(kind, s * B.LOC, fair)
        return lam * (s * B.LOC * fair * (1 - B.FEE) - cost_each)

    def shops(self, cash, stock_cost, fixed=None):
        return self.shops_rule(cash, stock_cost) if fixed is None else fixed


def main():
    cut = [int(round(B.NH * q)) for q in (0, 0.2, 0.4, 0.6, 0.8, 1.0)]
    rows = []
    for fold in (2, 3, 4):
        hf, ht = (0, cut[fold]), (cut[fold], cut[fold + 1])
        lp = or_lp.solve(*hf, TOTAL)
        B.set_demand_hours(*hf)
        cash0, stock0 = B.start_stock(TOTAL, *hf)
        rules = {
            "today": B.Policy(today=True),
            'LP, 1 shop + 2 scrapers': LPPolicy(lp['per_item'], lambda c, s: 1 if s > 0 else 0),
            'LP, 2 shops + 1 scraper': LPPolicy(lp['per_item'], lambda c, s: 2 if s > 0 else 0),
            'LP, 2 shops over 3M stock': LPPolicy(lp['per_item'], lambda c, s: 2 if s > 3e6 else 1 if s > 0 else 0),
            'LP, 3 shops over 6M, 2 over 3M': LPPolicy(lp['per_item'], lambda c, s: 3 if s > 6e6 else 2 if s > 3e6 else 1 if s > 0 else 0),
        }
        for name, pol in rules.items():
            st = {}
            B.run(pol, *hf, cash0, stock0, winddown=False, final=st)            # warm-up through the fit hours
            end = {}
            r, t = B.run(pol, *ht, st['cash'], st['stock'], stats=True, winddown=False, final=end)
            v0 = st['cash'] + sum(u * V * B.FAIR_H[i, ht[0]] for i, (u, c) in st['stock'].items() if np.isfinite(B.FAIR_H[i, ht[0]]))
            v1 = end['cash'] + sum(u * V * B.FAIR_H[i, ht[1] - 1] for i, (u, c) in end['stock'].items() if np.isfinite(B.FAIR_H[i, ht[1] - 1]))
            h = ht[1] - ht[0]
            rows.append((fold, name, (v1 - v0) / h, r))
            print(f"fold {fold} {name:32} net worth gain {(v1 - v0) / h:9,.0f}/h (stock at {V} x fair) | realized {r:9,.0f}/h | "
                  f"bought {t['bought_units']:5.0f} sold {t['sold_units']:5.0f} | stock {sum(c for _, c in st['stock'].values()) / 1e6:5.1f}M -> "
                  f"{sum(c for _, c in end['stock'].values()) / 1e6:5.1f}M, cash {st['cash'] / 1e6:5.1f}M -> {end['cash'] / 1e6:5.1f}M", flush=True)
    import collections
    agg = collections.defaultdict(list)
    for fold, name, g, r in rows:
        agg[name].append(g)
    print('mean net worth gain/h over folds 2-4:', {k: round(float(np.mean(v))) for k, v in agg.items()})


if __name__ == '__main__':
    main()
