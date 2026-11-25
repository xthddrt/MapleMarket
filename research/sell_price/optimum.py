"""Sell-price study, step 5: the fine curve around fair, and the price that is worth most once waiting has a cost.

Value of listing at r x fair = 0.97 x r x E[exp(-rho x T)], T the time to sell at r (from the share sold by store age),
rho the cost of waiting a day as a share of the item's value (what the mesos would earn elsewhere)."""
import os
import numpy as np, pandas as pd
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
df = pd.read_pickle(os.path.join(D, "df.pkl"))
one = df[(df.listed == 1) & df.age.notna()].copy()
RB = [.7, .8, .9, .95, .97, .99, 1.0, 1.01, 1.03, 1.05, 1.10, 1.20, 1.5]
RMID = [.75, .85, .925, .96, .98, .995, 1.005, 1.02, 1.04, 1.075, 1.15, 1.35]
AB = [0, .25, .5, 1, 2, 3, 4, 6, 9, 14, 1e9]
AMID = np.array([.125, .375, .75, 1.5, 2.5, 3.5, 5, 7.5, 11.5, 19])
RHOS = [0.0, 0.05, 0.25, 0.75, 2.0]      # per day


def curve(g):
    c = g.assign(ab=pd.cut(g.age, AB)).groupby("ab", observed=False).sold.agg(["mean", "size"])
    ok = c["size"].to_numpy() >= 30
    if ok.sum() < 4:
        return None
    return AMID[ok], np.maximum.accumulate(c["mean"].to_numpy()[ok])


def summary(a, f):
    """(median hours, {rho: E[exp(-rho T)]}); past the last age bucket the last buckets' hazard goes on."""
    h_tail = max(-np.log(max(1 - f[-1], 1e-6)) / a[-1], 1e-4) if len(a) < 3 else \
        max(-np.log(max((1 - f[-1]) / max(1 - f[-3], 1e-6), 1e-6)) / max(a[-1] - a[-3], 1e-6), 1e-4)
    if f[-1] >= 0.5:
        k = int(np.argmax(f >= 0.5))
        med = a[0] * 0.5 / f[0] if k == 0 else a[k - 1] + (0.5 - f[k - 1]) / max(f[k] - f[k - 1], 1e-9) * (a[k] - a[k - 1])
    else:
        med = a[-1] + np.log((1 - f[-1]) / 0.5) / h_tail
    out = {}
    for rho in RHOS:
        rh = rho / 24
        d = np.diff(np.r_[0.0, f])
        v = float((d * np.exp(-rh * a)).sum() + (1 - f[-1]) * np.exp(-rh * a[-1]) * h_tail / (h_tail + rh))
        out[rho] = v
    return med, out


def report(name, g):
    rows = []
    for (lo, hi), mid in zip(zip(RB[:-1], RB[1:]), RMID):
        c = curve(g[(g.r > lo) & (g.r <= hi)])
        if c is None:
            continue
        med, e = summary(*c)
        n = int(((g.r > lo) & (g.r <= hi)).sum())
        rows.append({"price/fair": f"{lo:.2f}-{hi:.2f}", "rows": n, "median h": round(med, 1), **{f"value rho={r:g}": round(mid * e[r], 3) for r in RHOS}})
    t = pd.DataFrame(rows)
    print(f"\n{name}: value of a listing as a share of fair (before the 3% fee), by price and by the daily cost of waiting (rho)")
    print(t.to_string(index=False))
    best = {r: t.loc[t[f"value rho={r:g}"].idxmax(), "price/fair"] for r in RHOS}
    print("  best price band:", best)


report("all single-unit rows", one)
report("liquid items (sell-through over 20%)", one[one.sell_through > .2])
report("middle (10-20%)", one[(one.sell_through > .1) & (one.sell_through <= .2)])
report("illiquid (under 10%)", one[one.sell_through <= .1])
for k in ("scroll", "NX", "equip"):
    report(k, one[one.kind == k])
