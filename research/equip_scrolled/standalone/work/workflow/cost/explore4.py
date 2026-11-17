# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import sys; sys.path.insert(0, os.path.join(_e, "standalone"))
import numpy as np, std
np.set_printoptions(linewidth=220, suppress=True)
T = std.load("sales")
g = std.groups(T)
cu = g["clean unusual"]
S = T.STATS
nz = (T.x != 0).sum(1)
B = 10 ** T.b
print("clean unusual: copies by number of stats off normal:", np.bincount(nz[cu]))
# single-stat rolls: by stat, by sign/size, by share_scr bucket, by B bucket: median price/B and (price-B)/ppp
bb = [0, 3e3, 3e4, 3e5, 1e12]
for j, s in enumerate(S):
    m0 = cu & (nz == 1) & (T.x[:, j] != 0)
    if m0.sum() < 40:
        continue
    print(f"\n--- {s}: {m0.sum()} single-stat clean rolls; ppp median {np.nanmedian(T.ppp[m0, j]):,.0f}")
    for wp in (True, False):
        for lo_sh, hi_sh in ((0, 0.05), (0.05, 0.15), (0.15, 1.01)):
            for xv in sorted(set(T.x[m0, j])):
                if abs(xv) > 5:
                    continue
                for k in range(4):
                    m = m0 & (T.weapon == wp) & (T.share_scr >= lo_sh) & (T.share_scr < hi_sh) & (T.x[:, j] == xv) & (B >= bb[k]) & (B < bb[k + 1])
                    if m.sum() >= 8:
                        ratio = np.median(T.price[m] / B[m])
                        prem = np.median((T.price[m] - B[m]) / T.ppp[m, j])
                        print(f"   {'weapon' if wp else 'armor ':6s} share_scr {lo_sh:.2f}-{hi_sh:.2f}  x {xv:+.0f}  B {bb[k]:>9,.0f}-{bb[k+1]:>13,.0f}  n {m.sum():4d}  price/B {ratio:7.2f}  (price-B)/ppp {prem:7.3f}  tree/B {np.median(10**T.F_tree[m]/B[m]):7.2f}  items {len(set(T.item[m]))}")
