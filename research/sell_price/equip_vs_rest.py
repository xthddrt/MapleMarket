"""Is the equipment buy curve in line with scrolls and NX once turnover is counted? (owner, 2026-11-25)

For each kind and fair-value band, single units listed at 0.90-1.00 of fair:
  - the share sold by store age (seen directly), and a Weibull curve fitted to it (ages up to 9 h, where there are rows);
  - the rule's highest buy price (buy_rule.limit_price, equip_feed.share);
  - the rate per day a meso earns in a deal AT that price: rho where price = 0.97 x 0.98 x fair x E[exp(-rho x T)];
  - the equipment price that would earn the same rate as an NX piece or a scroll bought at its own limit.
"""
import os, sys
import numpy as np, pandas as pd
from scipy.optimize import minimize
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
sys.path.insert(0, os.path.join(D, "..", "..", ".."))
import buy_rule as br          # noqa: E402
import equip_feed as ef        # noqa: E402
NET = 0.97 * br.LIST_AT
df = pd.read_pickle(os.path.join(D, "df.pkl"))
one = df[(df.listed == 1) & df.age.notna() & (df.r > 0.9) & (df.r <= 1.0) & (df.age <= 9) & (df.age > 0.05)]
BANDS = [(40e3, 100e3), (100e3, 300e3), (300e3, 1e6), (1e6, 1e9)]
GRID = np.linspace(0.01, 400, 40000)       # hours


def fit(g):
    """Weibull (scale tau hours, shape k) by maximum likelihood on each row's (age, sold)."""
    a, s = g.age.to_numpy(), g.sold.to_numpy().astype(bool)
    def nll(p):
        tau, k = np.exp(p)
        H = (a / tau) ** k
        return -(np.log1p(-np.exp(-H[s]) + 1e-12).sum() - H[~s].sum())
    r = minimize(nll, [np.log(8.0), np.log(0.7)], method="Nelder-Mead")
    return float(np.exp(r.x[0])), float(np.exp(r.x[1]))


def disc(w, rho_day):
    tau, k = w
    F = 1 - np.exp(-(GRID / tau) ** k)
    return float((np.diff(np.r_[0.0, F]) * np.exp(-rho_day / 24 * GRID)).sum())


def irr(w, share):
    lo, hi = 0.0, 2000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if NET * disc(w, mid) > share else (lo, mid)
    return lo


mf = dict(br.SAVED)
rows = []
for lo, hi in BANDS:
    F = (lo * min(hi, 4e6)) ** .5
    row = {"fair": f"{lo / 1e3:,.0f}k-{hi / 1e3:,.0f}k" if hi < 1e9 else f"{lo / 1e3:,.0f}k+"}
    w = {}
    lim = {"equip": ef.share(F), "NX": br.limit_price(mf, False, F, 4e6, "NX item") / F, "scroll": br.limit_price(mf, True, F, 4e6, "Hat DEF Scroll: Greater") / F}
    for k in ("equip", "NX", "scroll"):
        g = one[(one.kind == k) & (one.ref >= lo) & (one.ref < hi)]
        row[f"{k} n"] = len(g)
        if len(g) < 800:
            continue
        w[k] = fit(g)
        tau, sh = w[k]
        row[f"{k} sold@2-4h"] = round(float(g[(g.age > 2) & (g.age <= 4)].sold.mean()), 2)
        row[f"{k} sold@4-9h"] = round(float(g[(g.age > 4)].sold.mean()), 2)
        row[f"{k} median h"] = round(tau * np.log(2) ** (1 / sh), 1)
        row[f"{k} limit"] = round(lim[k], 3)
        row[f"{k} rate/day"] = round(irr(w[k], lim[k]), 2)
    for k in ("NX", "scroll"):
        if k in w and "equip" in w:
            row[f"equip price at {k} rate"] = round(NET * disc(w["equip"], irr(w[k], lim[k])), 3)
    rows.append(row)
t = pd.DataFrame(rows).set_index("fair")
pd.set_option("display.width", 250)
print("single units at 0.90-1.00 of fair: rows, share sold by store age, fitted median hours to sell")
print(t[[c for c in t.columns if c.endswith(" n") or "sold@" in c or "median" in c]].to_string())
print("\neach rule's highest buy price (share of fair) and the rate per day a meso earns in a deal at that price")
print(t[[c for c in t.columns if "limit" in c or "rate/day" in c]].to_string())
print("\nthe equipment price (share of fair) that earns what NX / scrolls earn at their own limits, next to the equipment rule's limit")
print(t[["equip limit"] + [c for c in t.columns if c.startswith("equip price")]].to_string())
