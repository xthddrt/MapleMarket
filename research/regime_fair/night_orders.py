"""Tonight's REAL buy orders (ops.db buy_orders from 00:20 UTC 12-09), replayed under each design: what would still be bought.
    python night_orders.py <repo> <replay.json> <pts.npz> <orders.txt>
hold: 3 sellers' orders for one item in 30 min stop its orders until the next refresh, which re-prices it (the R5 fair).
cap: at most CAP mesos of one item bought in an hour (the first buy always goes through)."""
import bisect
import collections
import datetime as D
import json
import sys

import numpy as np

repo, rp, pp, op = sys.argv[1:5]
sys.path.insert(0, repo)
import buy_rule as BR  # noqa: E402

o, Z = json.load(open(rp)), np.load(pp)
MIN, OFF, LAG, CAP = 60_000, 20 * 60_000, 3 * 60_000, 20e6
ts = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
T0 = ts("2026-12-09T00:20:00Z")
rows = [l.rstrip("\n").split("|") for l in open(op)]
rows = [(ts(r[0]), int(r[1]), r[2], int(r[3]), int(r[4] or 1), r[7].startswith("bought"), r[8]) for r in rows if ts(r[0]) >= T0]
worth = {}
for iid in {r[1] for r in rows}:
    a, b = np.searchsorted(Z["s_item"], iid), np.searchsorted(Z["s_item"], iid, "right")
    worth[iid] = 0.97 * BR.store_price(10 ** float(np.median(Z["s_lp"][a:b][-5:])), 1.0) if b > a else None


def fair_at(iid, t, c, ri):
    P = o["paths"].get(str(iid))
    if not P:
        return None
    Bc = (t - LAG - OFF) // c * c + OFF
    i = bisect.bisect_left([p[0] for p in P], Bc)
    return P[min(i, len(P) - 1)][1 + ri]


def run(c, hold, cap, ri):
    recent, spent, held_to = collections.defaultdict(list), collections.defaultdict(list), {}
    tot = [0, 0.0, 0.0]
    for t, iid, seller, price, units, bought, name in rows:
        L = recent[iid] = [(tt, s) for tt, s in recent[iid] if tt > t - 30 * MIN]
        L.append((t, seller))
        if hold and len({s for _, s in L}) >= 3 and held_to.get(iid, 0) < t:
            held_to[iid] = (t - OFF) // c * c + OFF + c + LAG
        if not bought or (hold and t < held_to.get(iid, 0)):
            continue
        if ri:
            f = fair_at(iid, t, c, ri)
            if f and price > 0.80 * f:
                continue
        P = spent[iid] = [(tt, m) for tt, m in spent[iid] if tt > t - 60 * MIN]
        if cap and P and sum(m for _, m in P) + price * units > CAP:
            continue
        P.append((t, price * units))
        tot[0] += units
        tot[1] += price * units
        tot[2] += units * ((worth[iid] or price) - price)
    return tot


print(f"{len(rows)} orders, {sum(r[5] for r in rows)} bought")
for c in (60, 30, 10):
    for label, hold, cap, ri in (("as it ran (live fair)", 0, 0, 0), ("cap 20M per item an hour", 0, 1, 0), ("burst hold + re-price", 1, 0, 5),
                                 ("burst hold + re-price + cap", 1, 1, 5), ("re-price only (R5 fair)", 0, 0, 5), ("R1 fair only", 0, 0, 1)):
        n, m, p = run(c * MIN, hold, cap, ri)
        print(f"refresh {c:>2} min  {label:<28} {n:>3} bought, {m / 1e6:6.1f}M spent, worth now {p / 1e6:+6.1f}M")
    print()
