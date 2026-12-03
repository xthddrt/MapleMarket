"""One fair formula for every item: the equipment copies' half (items_hook.py has the rest). At every identical sale
(same item, stats and slots left), from what was known before it, the same parts as items_hook.py:
    S5, Sa (the group's sales, as items_hook.py), the asks (identical copies listed, seen in the 6 h before and not
    sold by then): how many, their 10th percentile, and per S how many are at most 10 x S and their 10th percentile
twice: leaving out the sale's own seller's sales and copies (equip_feed.price today) and leaving out only the copy itself.
Also n3 (the sales of the 3 days before, the seller left out) for today's demand discount. parts_equip.pkl.

    <repo>/.venv-research/bin/python equip_points.py <lean state.db> <events.pkl> <outdir>
"""
import os
import pickle
import sqlite3
import sys
from collections import defaultdict

import numpy as np

LIVE_MS, DROP, DAY = 6 * 3600e3, 1.0, 86400e3
PARTS = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2", "age", "gap", "wage", "U3n", "U3", "B3n", "B3", "B5n", "B5", "c1", "c2", "A20")


def wmed(y, w):
    o = np.argsort(y, kind="stable"); c = np.cumsum(w[o]); return float(y[o][np.searchsorted(c, 0.5 * c[-1])])


def pct10(x):
    if not len(x):
        return np.nan
    pos = 0.1 * (len(x) - 1); a = int(pos)
    return x[a] + (x[min(a + 1, len(x) - 1)] - x[a]) * (pos - a)


def far(x, S):
    """The asks kept by the far-ask filters (score_far.py, as items_hook.py: an ask over K x S, or outside S / K .. S x K, left out instead of
    held): (how many, 10th percentile) for: up to 3 x S; within S / 3 .. 3 x S; within S / 5 .. 5 x S (x sorted logs)."""
    l3, l5 = np.log10(3.0), np.log10(5.0)
    u3 = int(np.searchsorted(x, S + l3, side="right")); a3 = int(np.searchsorted(x, S - l3, side="left"))
    a5, u5 = int(np.searchsorted(x, S - l5, side="left")), int(np.searchsorted(x, S + l5, side="right"))
    return u3, pct10(x[:u3]), u3 - a3, pct10(x[a3:u3]), u5 - a5, pct10(x[a5:u5]), \
        (x[0] if len(x) else np.nan), (x[1] if len(x) > 1 else np.nan), \
        (np.nan if not len(x) else x[int(0.2 * (len(x) - 1))] + (x[min(int(0.2 * (len(x) - 1)) + 1, len(x) - 1)] - x[int(0.2 * (len(x) - 1))]) * (0.2 * (len(x) - 1) - int(0.2 * (len(x) - 1))))   # (and the 20th-percentile ask)


def part_row(y, T, t, asks):
    """PARTS from the used earlier sales (log prices y at times T, oldest first) and the asks' log prices."""
    k = len(y); n5 = min(k, 20); S5 = wmed(y[-n5:], 0.5 ** (np.arange(n5)[::-1] / 5.0))
    H = max(5.0, 0.1 * int((T > t - DAY).sum())); na = int(min(k, max(6 * H, 20)))
    Sa = wmed(y[-na:], 0.5 ** (np.arange(na)[::-1] / H))
    wc, age = 0.5 ** (np.arange(na)[::-1] / H), (t - T[-na:]) / DAY
    St = [wmed(y[-na:], wc * 0.5 ** (age / tau)) for tau in (2.0, 4.0, 1.0)]
    r7 = age <= 7.0
    Sr7 = wmed(y[-na:][r7], wc[r7]) if r7.sum() >= 3 else Sa
    x = np.sort(asks); k5, ka = int(np.searchsorted(x, S5 + DROP, "right")), int(np.searchsorted(x, Sa + DROP, "right"))
    ag = (t - T) / DAY
    Sp = [wmed(y, 0.5 ** (ag / tau)) for tau in (0.5, 1.0, 2.0)]
    m = min(k, 20); gap = (T[-1] - T[-m]) / max(m - 1, 1) / DAY   # (score_stale.py: days since the newest sale, the usual days between its last 20,
    w4 = wc * 0.5 ** (age / 4.0); wage = float((w4 * age).sum() / w4.sum())   # and the mean age of St4's sales by their weight)
    return (S5, Sa, len(x), pct10(x), k5, pct10(x[:k5]), ka, pct10(x[:ka]), St[0], St[1], Sr7, St[2], float(y[-1]), float(np.median(y[-3:])), *Sp, (t - T[-1]) / DAY, gap, wage, *far(x, Sa))


if __name__ == "__main__":
    # self-check: three sales at 100 and two asks at 80: S 100, the 10th percentile of the asks 80
    r = part_row(np.log10([100.0, 100, 100]), np.zeros(3), 1.0, np.log10([80.0, 80]))
    assert abs(10 ** r[8] - 100) < 1e-6 and abs(10 ** r[10] - 100) < 1e-6
    assert abs(10 ** r[0] - 100) < 1e-6 and r[2] == 2 and abs(10 ** r[3] - 80) < 1e-6 and r[4] == 2
    st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True); sales = defaultdict(list); sold = {}
    for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale WHERE price > 0 ORDER BY t, sid"):
        sales[(item, c)].append((t, p, s, ser))
        if ser: sold.setdefault((item, ser, s), t)
    copies = pickle.load(open(sys.argv[2], "rb")); rows = []
    for gi, ((item, c), G) in enumerate(sales.items()):
        if len(G) < 4: continue
        T = np.array([g[0] for g in G], float); Y = np.log10([g[1] for g in G]); SL = np.array([g[2] for g in G], object); SR = np.array([g[3] for g in G], object)
        cl = copies.get((item, c), [])
        first = np.array([x[2] for x in cl]); last = np.array([x[3] for x in cl]); sold_t = np.array([sold.get((item, x[0], x[1]), np.inf) for x in cl])
        csl = np.array([x[1] for x in cl], object); csr = np.array([x[0] for x in cl], object)
        for j in range(3, len(G)):
            t, p, s, ser = G[j]
            prior = np.arange(len(G)) < j
            own = prior & (SL != s) & (SR != ser); cop = prior & (SR != ser)
            if own.sum() < 3: continue
            if len(cl):
                live = np.flatnonzero((first <= t) & (last >= t - LIVE_MS) & (sold_t >= t) & (csr != ser))
                ap, ok_own = [], []
                for i in live.tolist():
                    q = cl[i][4][0][1]
                    for tt, pp in cl[i][4]:
                        if tt > t: break
                        q = pp
                    if q > 0: ap.append(np.log10(q)); ok_own.append(csl[i] != s)
                ap, ok_own = np.array(ap), np.array(ok_own, bool)
            else:
                ap, ok_own = np.zeros(0), np.zeros(0, bool)
            ro = part_row(Y[own], T[own], t, ap[ok_own] if len(ap) else ap)
            rc = part_row(Y[cop], T[cop], t, ap)
            n3 = int((T[own] > t - 3 * DAY).sum())
            rows.append((item, t / DAY + 2440587.5, Y[j], p, n3) + ro + rc)
        if gi % 5000 == 0: print(f"{gi:,} of {len(sales):,} groups, {len(rows):,} sales", flush=True)
    R = np.array(rows, float)
    cols = ("item", "t", "y", "mesos", "n3") + tuple(f"own_{x}" for x in PARTS) + tuple(f"copy_{x}" for x in PARTS)
    os.makedirs(sys.argv[3], exist_ok=True)
    pickle.dump({"cols": cols, "R": R}, open(os.path.join(sys.argv[3], "parts_equip.pkl"), "wb"))
    print(f"{len(R):,} equipment sales saved", flush=True)
