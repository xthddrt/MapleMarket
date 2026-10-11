"""Buyer price sensitivity: conditional logit over the asks that were certainly available at each sale.

For each timed fungible sale (sold/partial, test window), the choice set in a scope (room / channel / market) =
the sold listing + other sellers' quote lines of the same item that covered the sale window (seen unsold at or before
sold_after + 15 min and at or after seen_at - 15 min). Utility u_j = -beta * log(p_j / p_min). P(choice) = softmax(u).
beta = 0 means buyers ignore price within the scope; large beta means they buy the cheapest.
Also reports the implied share a quote gets when it is the cheapest by x% against the median competitor set.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

import book
import calibrate
import load

TOL = 0.25 / 24


def choice_sets(scope):
    ev = book.sale_events()
    ql = book.quote_lines()
    ql = ql[ql.q1.notna()].copy()
    ql["key"] = book.item_key(ql)
    S = ev[(ev.se >= load.T_TEST) & ev.kind.isin(["sold", "partial"]) & ev.category.isin(calibrate.FUNG)
           & ~calibrate.rechargeable(ev.item_id)]
    by = {k: g for k, g in ql.groupby("key")}
    sets = []
    for r in S.itertuples():
        g = by.get(r.key)
        if g is None:
            continue
        m = (g.who.values != r.who) & (g.q1.values <= r.sa + TOL) & (g.q2.values >= r.se - TOL)
        if scope in ("room", "chan"):
            m &= g.channel.values == r.channel
        if scope == "room":
            m &= g.room.values == r.room
        alts = g.pe.values[m]
        if len(alts) == 0:
            continue
        sets.append((r.pe, alts))
    return sets


def fit(sets):
    X = [(np.log(np.r_[c, a]) - np.log(np.r_[c, a]).min()) for c, a in sets]

    def nll(beta):
        s = 0.0
        for x in X:
            u = -beta * x
            s -= u[0] - np.log(np.exp(u - u.max()).sum()) - u.max()
        return s
    res = minimize_scalar(nll, bounds=(0, 50), method="bounded")
    n0 = nll(0.0)
    return res.x, res.fun, n0, len(X)


if __name__ == "__main__":
    for scope in ("room", "chan", "any"):
        sets = choice_sets(scope)
        beta, ll, ll0, n = fit(sets)
        med_n = np.median([len(a) for _, a in sets])
        print(f"{scope}: n_sales={n} median competitors={med_n:.0f} beta={beta:.2f} "
              f"logL={-ll:.1f} vs beta=0 {-ll0:.1f} (McFadden R2={1 - ll / ll0:.3f})")
        # implied share for a quote 10% cheaper than N equal-priced competitors
        for N in (1, 5, 30):
            for d in (0.0, 0.1, 0.3):
                w = (1 - d) ** (-beta)
                print(f"    {N} competitors at p, ours at {1 - d:.1f}p: share {w / (w + N):.2f}")
