"""The replay's one table (replay.py's json): per refresh cadence and rule, the miss, the buys, the breaks.
    python report.py <replay.json>"""
import json
import sys
from collections import defaultdict

import numpy as np

o = json.load(open(sys.argv[1]))
R, C = o["rules"], o["cads"]
KINDS = ("stackable", "NX", "stars")


def pct(h, p):
    c = np.cumsum(h)
    return np.searchsorted(c, p * c[-1]) * 0.005


def miss(ci, ri, kinds=KINDS):
    w = wm = 0.0
    h = np.zeros(400)
    for k in kinds:
        v = o["miss"].get(f"{ci}|{ri}|{k}")
        if v:
            w, wm, h = w + v[0], wm + v[1], h + np.array(v[2])
    return 100 * (10 ** (wm / w) - 1), 100 * (10 ** pct(h, .95) - 1), 100 * (10 ** pct(h, .99) - 1)


def buys(ci, ri, brake, kinds=KINDS):
    T = defaultdict(float)
    for k in kinds:
        for a, b in o["buys"].get(f"{ci}|{ri}|{k}|{brake}", {}).items():
            T[a] += b
    return T


br = defaultdict(list)
for b in o["break_list"]:
    br[b[0]].append(b)
print(f"{'refresh':>7} {'rule':<24} {'miss':>6} {'p95':>6} {'p99':>6} | {'buys':>6} {'spent M':>8} {'profit M':>8} {'losers':>6} {'lost M':>7} | brake: {'buys':>6} {'profit M':>8} {'lost M':>7} | night: {'spent M':>7} {'profit M':>8} / braked {'spent':>6} {'profit':>6}")
for ci in range(len(C)):
    for ri in range(len(R)):
        m = miss(ci, ri)
        a, b = buys(ci, ri, 0), buys(ci, ri, 1)
        n0, n1 = o["night"].get(f"{ci}|{ri}|0", {}), o["night"].get(f"{ci}|{ri}|1", {})
        print(f"{C[ci]:>4} min {R[ri]:<24} {m[0]:6.2f} {m[1]:6.1f} {m[2]:6.1f} | {a['n']:6.0f} {a['spent'] / 1e6:8.1f} {a['profit'] / 1e6:8.1f} {a['losers']:6.0f} {a['loss'] / 1e6:7.1f} |"
              f"        {b['n']:6.0f} {b['profit'] / 1e6:8.1f} {b['loss'] / 1e6:7.1f} |        {n0.get('spent', 0) / 1e6:7.1f} {n0.get('profit', 0) / 1e6:8.1f}          {n1.get('spent', 0) / 1e6:6.1f} {n1.get('profit', 0) / 1e6:6.1f}")
    print()
print("by kind at the 10 min refresh: miss % (mean / p95), profit M, lost M")
for ri in range(len(R)):
    print(f"  {R[ri]:<24} " + "   ".join(f"{k}: {miss(0, ri, (k,))[0]:5.2f} / {miss(0, ri, (k,))[1]:5.1f}, {buys(0, ri, 0, (k,))['profit'] / 1e6:7.1f}, {buys(0, ri, 0, (k,))['loss'] / 1e6:6.1f}" for k in KINDS))
print("\nbreaks (all month, every item): judged = 3+ sales 1-48 h later; right = those sales nearer the fair after the break than before")
for ri in range(1, len(R)):
    B = [b for b in br[ri] if b[6] is not None and b[4] is not None and b[5] is not None]
    big = [b for b in B if abs(b[5] - b[4]) > np.log10(1.05)]
    right = lambda L: sum(abs(b[6] - b[5]) < abs(b[6] - b[4]) for b in L)
    print(f"  {R[ri]:<24} {len(br[ri]):>5} breaks on {len({b[1] for b in br[ri]})} items (down {sum(b[3] < 0 for b in br[ri])}, up {sum(b[3] > 0 for b in br[ri])}); judged {len(B)}, right {right(B) / max(len(B), 1):.0%}; "
          f"moved the fair 5%+: {len(big)}, right {right(big) / max(len(big), 1):.0%}")
