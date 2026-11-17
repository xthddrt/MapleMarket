# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""The ladder's level against the fair bet's, by how many slots the item has and by type (finished sales)."""
from anchor_v3 import *
f = (kind == "F") & np.isfinite(v)
print(f"fitted: {dict((k, par[k]) for k in ('ga', 'gw', 'h', 'kw'))}")
print("measured level / ledger level (h included), finished sales: weighted median, median, share of finished mesos [sales, items]")
for N in sorted(set(T.N[f])):
    m = f & (T.N == N)
    print(f"  {N:2d} slots: weighted {10 ** wmedian(v[m], P[m]):5.2f}  median {10 ** np.median(v[m]):5.2f}  spread x{10 ** ((np.percentile(v[m], 84) - np.percentile(v[m], 16)) / 2):4.2f}  mesos {P[m].sum() / P[f].sum():5.1%}  [{m.sum()}, {len(set(T.item_ix[m]))}]")
print("by type:")
for t in sorted(set(T.type[f]), key=lambda t: -P[f & (T.type == t)].sum()):
    m = f & (T.type == t)
    if m.sum() >= 15:
        print(f"  {t:24s} slots {int(np.median(T.N[m])):2d}  weighted {10 ** wmedian(v[m], P[m]):5.2f}  median {10 ** np.median(v[m]):5.2f}  spread x{10 ** ((np.percentile(v[m], 84) - np.percentile(v[m], 16)) / 2):4.2f}  mesos {P[m].sum() / P[f].sum():5.1%}  [{m.sum()}, {len(set(T.item_ix[m]))}]")
print("10-slot items by steps: median ratio [sales]")
m10 = f & (T.N == 10)
for lo, hi in ((0.5, 4.5), (4.5, 8.5), (8.5, 12.5), (12.5, 16.5), (16.5, 99)):
    m = m10 & (s["E"] >= lo) & (s["E"] < hi)
    if m.sum() >= 5: print(f"   steps {lo + .5:.0f}-{hi - .5:.0f}: {10 ** np.median(v[m]):5.2f} [{m.sum()}]")
