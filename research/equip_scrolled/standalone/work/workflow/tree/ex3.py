# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import time, tl, numpy as np, std
T = std.load("sales"); g = std.groups(T); pct = std.pct
mask = (g["finished"] | g["slots left"])
idx = np.where(mask)[0]
t0 = time.time(); rows = tl.rows_of(T, idx); print("rows", len(rows), time.time() - t0)
res = {}
for name, (mixed, tier) in {"mix best": (True, "best"), "one kind best": (False, "best"), "int": (False, "int"), "mix li": (True, "li")}.items():
    t0 = time.time(); f = tl.fund(rows, mixed=mixed, tier=tier).solve(1.5); res[name] = (f, tl.out_of(T, idx, f)); print(name, "pairs", len(f.ri), round(time.time() - t0, 1), "s")
f0 = res["mix best"][0]
print("check vs F_tree:", np.nanmax(np.abs(res["mix best"][1]["fair"][mask] - T.F_tree[mask])))
for name, (f, o) in res.items():
    same = len(f.ri) == len(f0.ri) and all(a == b for a, b in zip(f.names, f0.names))
    print(name, "same pairs as mix best:", same, " m ratio to mix-best (median, by row):", np.nanmedian(o["m"][mask] / res["mix best"][1]["m"][mask]))
np.save("ex3_m.npy", {k: {kk: vv for kk, vv in o.items()} for k, (f, o) in res.items()}, allow_pickle=True)
fin = g["finished"]
print("\nfinished copies, lean (pw / median) and miss pw by family stat, for each anchor")
st = res["mix best"][1]["stat"]
for name, (f, o) in res.items():
    F = o["W"]
    print(f"-- {name}: all finished {std.score(T, F, fin)}")
    for j, s in enumerate(T.STATS):
        mk = fin & (st == j)
        if mk.sum() >= 15:
            sc = std.score(T, F, mk)
            print(f"     {s:5s} n {sc['n']:4d} mesos {T.price[mk].sum() / T.price[fin].sum():5.1%} miss {sc['pw']:6.1f}% lean {sc['lean']:+6.1f}% med lean {sc['lean_med']:+6.1f}%")
