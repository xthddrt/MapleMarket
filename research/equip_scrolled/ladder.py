"""One or more items' price ladders: what each scroll state sold for against the option-value model (ov.py).

    python research/equip_scrolled/ladder.py data.pkl "Black Napoleon,Work Gloves" [q] [kappa]

Per item: its base price and the scrolls' fair prices at its latest sale, then one line per state (points over the
typical clean copy, slots left, the scroll family it's valued in): sales, median sold, median model, the ladder level m.
"""
import collections
import os
import pickle
import statistics as St
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402

d = pickle.load(open(sys.argv[1], "rb"))
names = sys.argv[2].split(",")
q = float(sys.argv[3]) if len(sys.argv) > 3 else ov.Q
kappa = float(sys.argv[4]) if len(sys.argv) > 4 else ov.KAPPA
used = [r for r in d["rows"] if r["L"] < r["N"] and r["name"] in names]
pr = ov.Pairs(d, used)
p = pr.value(q, kappa)
dom = {}
for kk, i in enumerate(pr.ri):
    if i not in dom or pr.v[kk] > pr.v[dom[i]]:
        dom[i] = kk
for nm in names:
    idx = [i for i, r in enumerate(used) if r["name"] == nm and i in dom]
    if not idx:
        continue
    r = used[idx[-1]]
    print(f"\n{nm} ({r['type']}, {r['N']} slots), base {pr.B[idx[-1]]:,.0f}; scroll fairs then:")
    for f in d["fams"][r["type"]]:
        print("   ", f["fam"], " ".join(f"{t[0][:3]} {int(t[1] * 100)}% +{t[2]} {round(r['scroll'][t[3]]):,}" if r["scroll"].get(t[3])
                                         else f"{t[0][:3]} -" for t in f["tiers"]))
    st = collections.defaultdict(list)
    for i in idx:
        r, kk, typ = used[i], dom[i], d["typ"][used[i]["item"]]
        dif = "+".join(f"{s}{r['final'].get(s, 0) - typ.get(s, 0):g}" for s in sorted(set(r["final"]) | set(typ))
                       if r["final"].get(s, 0) != typ.get(s, 0)) or "-"
        st[(dif, r["L"], pr.names[kk])].append((r["price"], 10 ** p[i], pr.m[kk]))
    for (dif, L, fam), v in sorted(st.items(), key=lambda kv: (kv[0][2], -kv[0][1], kv[0][0])):
        print(f"   {dif:22s} L{L:2d} via {fam[-14:]:14s} n {len(v):3d} sold {St.median(x[0] for x in v):>11,.0f} "
              f"model {St.median(x[1] for x in v):>11,.0f}  m {St.median(x[2] for x in v):>9,.0f}")
