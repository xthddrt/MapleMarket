"""Where the option-value model (ov.py) misses: copies with used slots by points, slots left and scroll family.

    python research/equip_scrolled/breakdown.py data.pkl [q] [kappa]

Price-weighted average miss, the price-weighted and median bias (+: sold above the model), each group's share of
the mesos. E = the copy's points in the family it's valued in (units of that family's Lesser gain).
"""
import collections
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402

d = pickle.load(open(sys.argv[1], "rb"))
q = float(sys.argv[2]) if len(sys.argv) > 2 else ov.Q
kappa = float(sys.argv[3]) if len(sys.argv) > 3 else ov.KAPPA
used = [r for r in d["rows"] if r["L"] < r["N"]]
y = np.log10([r["price"] for r in used])
w = np.array([r["price"] for r in used], float)
pr = ov.Pairs(d, used)
p = pr.value(q, kappa)
ok = np.isfinite(p)
res = y - p
dom = {}
for kk, i in enumerate(pr.ri):
    if i not in dom or pr.v[kk] > pr.v[dom[i]]:
        dom[i] = kk
fam = np.array([pr.names[dom[i]] if i in dom else "" for i in range(len(used))])
E = np.array([pr.E0[dom[i]] if i in dom else 0 for i in range(len(used))])
L = np.array([r["L"] for r in used])
WANDS, ARMOR7 = {"Wand", "Staff"}, {"Top", "Bottom", "Hat", "Shield"}
grp = np.array(["magic weapon" if r["type"] in WANDS else "armor 7-slot" if r["type"] in ARMOR7 else r["type"]
                if r["type"] in ("Gloves", "Earrings", "Cape", "Shoes", "Outfit") else "weapon" for r in used])
print(f"q {q} kappa {kappa}: {ok.sum()} copies, price-weighted miss {ov.wmiss(y, p, w, ok):.1f}%")


def line(name, m):
    m = m & ok
    if m.sum() >= 8:
        print(f"  {name:30s} n {m.sum():4d} mesos {w[m].sum() / w[ok].sum():4.0%} wtd miss {ov.wmiss(y, p, w, m):6.1f}% wtd bias "
              f"{ov.pct(np.average(res[m], weights=w[m])):+6.1f}% median bias {ov.pct(np.median(res[m])):+6.1f}%")


print("finished copies, by points:")
for a, b in ((0.5, 3), (3, 5), (5, 7), (7, 9), (9, 10.5), (10.5, 99)):
    line(f"E {a}-{b}, no slots left", (L == 0) & (E >= a) & (E < b))
print("copies with slots left, by points:")
for a, b in ((-99, 0.5), (0.5, 3), (3, 6), (6, 99)):
    line(f"E {a}-{b}, slots left", (L > 0) & (E >= a) & (E < b))
print("by equipment group:")
for g in sorted(set(grp)):
    line(g, grp == g)
print("by scroll family (points > 0.5):")
for f, _ in collections.Counter(fam[ok & (E > 0.5)]).most_common(18):
    line(f, (fam == f) & (E > 0.5))
