"""Does sale speed follow the raw ask/fair or the location-adjusted one? Is the hazard flat with listing age?
Is it different by day (time drift) and by item (heterogeneity)?"""
import math

import numpy as np
import pandas as pd

from common import OUTD

rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
rd = rd[rd.L.notna()]


def pfit(X, y, h, iters=60):
    X = np.column_stack([np.ones(len(y))] + list(X))
    beta = np.zeros(X.shape[1]); beta[0] = math.log(max(y.sum(), .5) / h.sum())
    for _ in range(iters):
        mu = h * np.exp(X @ beta)
        g = X.T @ (y - mu)
        Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(X.shape[1])
        st = np.linalg.solve(Hm, g)
        beta += st
        if np.abs(st).max() < 1e-9:
            break
    mu = h * np.exp(X @ beta)
    ll = float(np.sum(y * np.log(np.maximum(mu, 1e-300)) - mu))
    se = np.sqrt(np.diag(np.linalg.inv((X * mu[:, None]).T @ X)))
    return beta, se, ll


print("== Poisson: purchases per listing-hour = exp(a + b log(ask/fair) + c log(L)), ask/fair 0.7-1.5, stack 1 / pieces")
for kind in ["scroll", "NX"]:
    d = rd[(rd.kind == kind) & rd.r.between(0.7, 1.5) & (rd.qty_items == 1)]
    y, h = d.purchase.values.astype(float), d.hours.values
    b1, s1, l1 = pfit([np.log(d.r.values)], y, h)
    b2, s2, l2 = pfit([np.log(d.r.values), np.log(d.L.values)], y, h)
    b3, s3, l3 = pfit([np.log(d.rl.values)], y, h)
    print(f"{kind}: n={len(d)} readings, {d.lineage_id.nunique()} listings")
    print(f"   raw r only:   b={b1[1]:.2f}±{s1[1]:.2f}  rate at r=1 {math.exp(b1[0]):.3f}/h  loglik {l1:.1f}")
    print(f"   r and L:      b={b2[1]:.2f}±{s2[1]:.2f}  c={b2[2]:.2f}±{s2[2]:.2f} (c = -b means location-adjusted)  loglik {l2:.1f}")
    print(f"   rl only:      b={b3[1]:.2f}±{s3[1]:.2f}  rate at rl=1 {math.exp(b3[0]):.3f}/h  loglik {l3:.1f}")

# foot traffic: rate at rl in 0.9-1.1 by spot group
print("\n== purchases per listing-hour at ask/(fair x L) 0.90-1.10, by where the listing stands (stack 1 / pieces)")
d = rd[rd.rl.between(0.9, 1.1) & (rd.qty_items == 1)].copy()
d["spot"] = np.select([(d.channel == 1), (d.channel <= 3), (d.room <= 3)], ["ch1", "ch2-3", "ch4+ room1-3"], "ch4+ room4-11")
g = d.groupby(["kind", "spot"]).agg(readings=("purchase", "size"), listings=("lineage_id", "nunique"),
                                    purchases=("purchase", "sum"), hours=("hours", "sum"))
g["per_h"] = g.purchases / g.hours
print(g.round(3).to_string())

# hazard by listing age (hours since the listing was first seen), rl 0.85-1.15
print("\n== hazard by hours since first seen (same listing), ask/(fair x L) 0.85-1.15, stack 1 / pieces")
first = rd.groupby("lineage_id").t.transform("min")
rd["age_h"] = (rd.t - first) * 24
d = rd[rd.rl.between(0.85, 1.15) & (rd.qty_items == 1)]
d = d.assign(ab=pd.cut(d.age_h, [-0.01, 1, 3, 6, 12, 24, 200]))
g = d.groupby(["kind", "ab"], observed=True).agg(readings=("purchase", "size"), purchases=("purchase", "sum"), hours=("hours", "sum"))
g["per_h"] = g.purchases / g.hours
print(g.round(3).to_string())

# by day (drift / data regime)
print("\n== by UTC day, ask/(fair x L) 0.90-1.10, stack 1 / pieces")
d = rd[rd.rl.between(0.9, 1.1) & (rd.qty_items == 1)].copy()
d["day"] = pd.to_datetime((d.t - 2440587.5 - 6 / 24) * 86400, unit="s").dt.strftime("%m-%d")   # local (-06:00) day
g = d.groupby(["kind", "day"]).agg(readings=("purchase", "size"), purchases=("purchase", "sum"), hours=("hours", "sum"))
g["per_h"] = g.purchases / g.hours
print(g.round(3).to_string())

# by hour of day (local -06:00)
print("\n== by local hour block, ask/(fair x L) 0.90-1.10, stack 1 / pieces")
d["hr"] = (pd.to_datetime((d.t - 2440587.5 - 6 / 24) * 86400, unit="s").dt.hour // 4) * 4
g = d.groupby(["kind", "hr"]).agg(readings=("purchase", "size"), purchases=("purchase", "sum"), hours=("hours", "sum"))
g["per_h"] = g.purchases / g.hours
print(g.round(3).to_string())
