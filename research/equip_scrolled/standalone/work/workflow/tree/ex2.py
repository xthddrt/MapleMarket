# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import sys; sys.path.insert(0, os.path.join(_e, "standalone"))
import numpy as np, std
T = std.load("sales")
g = std.groups(T)
F = T.F_tree
res = T.y - F
pct = std.pct
def wmed(v, w):
    o = np.argsort(v); c = np.cumsum(w[o]); return v[o][np.searchsorted(c, c[-1] / 2)]
# check W reproduction
r = 1.5
E, m, u0, N = T.tree_E, T.tree_m, 10 ** T.u0_type, T.N
top = 2.0 * N
Ec = np.minimum(E, top)
W = np.where(E >= 0, u0 + m * (r ** Ec - 1), u0 * r ** np.minimum(E, 0)) + np.maximum(E - top, 0) * m * r ** (top - 1) * (r - 1)
ok = g["NC"] & np.isfinite(T.tree_W)
d = np.log10(W[ok]) - T.tree_W[ok]
print("W reproduction: max abs diff", np.nanmax(np.abs(d)), "n", ok.sum(), "nan F in NC", (g["NC"] & ~np.isfinite(F)).sum())
fin = g["finished"]
print("finished: F==W?", np.nanmax(np.abs((F - T.tree_W)[fin])))
print("\n== per segment, top items by mesos: n, share of segment mesos, pw miss, pw lean, median lean, clean price, share_scr (median)")
for seg in ("clean unusual", "finished", "slots left", "no points"):
    mk = g[seg] & np.isfinite(F)
    tot = T.price[mk].sum()
    print(f"-- {seg}: n {mk.sum()}, mesos {tot:,.0f}")
    items = {}
    for i in np.where(mk)[0]:
        items.setdefault(T.name[i], []).append(i)
    rows = sorted(items.items(), key=lambda kv: -T.price[kv[1]].sum())[:22]
    for name, ii in rows:
        ii = np.array(ii); w = T.price[ii]
        print(f"   {name[:26]:26s} {T.type[ii[0]][:10]:10s} lv{T.level[ii[0]]:3d} n {len(ii):4d} {w.sum() / tot:5.1%}  miss {pct(np.average(np.abs(res[ii]), weights=w)):6.1f}%  lean {pct(np.average(res[ii], weights=w)):+7.1f}%  med lean {pct(np.median(res[ii])):+7.1f}%  clean {10 ** np.median(T.b[ii]):>11,.0f}  scr {np.median(T.share_scr[ii]):.2f}")
