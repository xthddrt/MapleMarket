"""Slot earnings per hour at our price, capital turnover, store capacity vs deal flow vs market depth.
Inputs: d_realized.pkl (buy-list deals <= 0.80 x fair, 10-10 on, expected and realized margins), b_store_survival.csv
(hours to sell at our price by regime), the stack law R(s) = R(1) x s^gamma (gamma measured: live params 0.758)."""
import numpy as np
import pandas as pd

from common import OUTD

R = pd.read_pickle(OUTD + "/d_realized.pkl")
S = pd.read_csv(OUTD + "/b_store_survival.csv")
GAMMA = 0.758
D = 1.0
rows = []
for kind in ["NX", "scroll"]:
    for cap, bands in [(0.75, ["<=0.60", "0.60-0.70", "0.70-0.75"]), (0.70, ["<=0.60", "0.60-0.70"])]:
        x = R[(R.kind == kind) & R.band.isin(bands)]
        m_exp = x.exp_margin.mean()                 # mesos per unit, expected at the buy
        p = x.p.mean()
        ok = x.defl_12.notna()
        haircut = x.defl_12[ok].sum() / x.exp_margin[ok].sum()     # realized (drift removed, 12 h) / expected
        for reg in ["wkend", "mon", "tue"]:
            h1 = float(S[(S.kind == kind) & (S.regime == reg)].mean_h.iloc[0])
            for s in ([1] if kind == "NX" else [1, 3, 9]):
                upd = 24 / h1 * s ** GAMMA                 # units a slot sells per day (stack of s kept topped up)
                per_unit_slot_h = 24 / upd
                # capital: a unit waits D, then (stack of s, FIFO, constant rate) on average (s+1)/2 x per-unit time
                hold_h = D + (s + 1) / 2 * per_unit_slot_h
                rows.append(dict(kind=kind, buy_cap=cap, regime=reg, stack=s, deals=len(x), avg_price=p,
                                 exp_margin_unit=m_exp, exp_m_per_p=m_exp / p, realized_share=haircut,
                                 hours_per_unit=per_unit_slot_h, units_slot_day=upd,
                                 slot_earn_h_exp=m_exp / per_unit_slot_h,
                                 slot_earn_h_real=m_exp * haircut / per_unit_slot_h,
                                 hold_h=hold_h, roi_day_exp=(m_exp / p) * 24 / hold_h,
                                 roi_day_real=(m_exp * haircut / p) * 24 / hold_h,
                                 roi_day_real_wait6=(m_exp * haircut / p) * 24 / (hold_h + 6)))
T = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
print(T.round(3).to_string())
T.to_csv(OUTD + "/e_slot_earnings.csv", index=False)

# capacity of 18 / 36 slots in units/day vs observed deal flow (buy list) and the cost of that flow
print("\n== store sell capacity, units/day (18 slots all NX, or all scroll stacks of s)")
for reg in ["wkend", "mon", "tue"]:
    hn = float(S[(S.kind == "NX") & (S.regime == reg)].mean_h.iloc[0])
    hs = float(S[(S.kind == "scroll") & (S.regime == reg)].mean_h.iloc[0])
    print(f"{reg}: NX {18*24/hn:6.0f}/day per 18 slots;  scrolls s=1 {18*24/hs:6.0f}, s=3 {18*24/hs*3**GAMMA:6.0f}, "
          f"s=9 {18*24/hs*9**GAMMA:6.0f} per 18 slots")
