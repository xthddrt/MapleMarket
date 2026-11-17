# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import sys; sys.path.insert(0, os.path.join(_e, "standalone"))
import numpy as np, std
np.set_printoptions(linewidth=200, suppress=True)
T = std.load("sales")
g = std.groups(T)
nc = g["NC"]
# mesos by item among NC
tot = T.price[nc].sum()
names, inv = np.unique(T.name[nc], return_inverse=True)
mes = np.bincount(inv, weights=T.price[nc])
order = np.argsort(-mes)[:14]
for o in order:
    nm = names[o]
    m = nc & (T.name == nm)
    i0 = np.where(m)[0][0]
    ty = T.type[i0]
    print(f"\n=== {nm}  type {ty}  N {T.N[i0]}  level {T.level[i0]}  clean {10**np.median(T.b[m]):,.0f}  share of NC mesos {100*mes[o]/tot:.1f}%  n {m.sum()}  segs {np.bincount(T.seg[m], minlength=5)}")
    for fi, fm in enumerate(T.FAMS[ty]):
        sp = np.nanmedian(T.sp[m][:, fi, :], axis=0)
        print(f"   {fm['fam']:28s} {fm['stat']:5s} unit {fm['unit']}  prices L/I/G/C: " + " ".join(f"{v:>12,.0f}" for v in sp))
    # finished ladder: by dominant stat and tree_E
    fin = m & (T.seg == 2)
    for st in np.unique(T.tree_stat[fin]):
        mm = fin & (T.tree_stat == st)
        print(f"   finished, valued in {T.STATS[int(st)]}:")
        for E in np.unique(np.round(T.tree_E[mm])):
            q = mm & (np.round(T.tree_E) == E)
            if q.sum() >= 1:
                print(f"      E {E:4.0f}  n {q.sum():4d}  median sold {np.median(T.price[q]):>13,.0f}  tree {10**np.median(T.F_tree[q]):>13,.0f}")
