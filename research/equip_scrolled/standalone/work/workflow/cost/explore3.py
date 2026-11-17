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
cu = g["clean unusual"]
print("clean unusual: tree score", std.score(T, T.F_tree, cu))
print("clean unusual: b alone   ", std.score(T, T.b, cu))
# mesos by item in clean unusual and the tree's error mass
res = np.abs(T.y - T.F_tree)
names, inv = np.unique(T.name[cu], return_inverse=True)
mes = np.bincount(inv, weights=T.price[cu]); err = np.bincount(inv, weights=(T.price * res)[cu]); errb = np.bincount(inv, weights=(T.price * np.abs(T.y - T.b))[cu])
cnt = np.bincount(inv)
print("total mesos", mes.sum(), "tree err mass", err.sum(), " b-alone err mass", errb.sum())
for o in np.argsort(-err)[:25]:
    m = cu & (T.name == names[o]); i0 = np.where(m)[0][0]
    print(f"{names[o][:26]:26s} {T.type[i0][:10]:10s} lvl {T.level[i0]:3d} N {T.N[i0]:2d} n {cnt[o]:4d} mesos {100*mes[o]/mes.sum():5.1f}%  tree err share {100*err[o]/err.sum():5.1f}%  tree miss {std.pct(err[o]/mes[o]):6.1f}%  b-alone miss {std.pct(errb[o]/mes[o]):6.1f}%  clean {10**np.median(T.b[m]):>10,.0f}  share_scr {np.median(T.share_scr[m]):.2f}")
print()
print("worst clean unusual for the tree:")
std.worst(T, T.F_tree, cu, 40)
