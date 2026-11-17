# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, sys, collections
import numpy as np
sys.path.insert(0, _e)
import cells, fundamental as fu
S = _W
D, X, L, F = pickle.load(open(S + "/dx.pkl", "rb"))
g = pickle.load(open(S + "/diag.pkl", "rb"))
E, stat, c60, m = g["E"], g["stat"], g["c60"], g["m"]
B = 10 ** X.b
up = D.y - X.b                    # log10 sold / clean price
fm = F - X.b
mb = np.log10(m / B)
ok = np.isfinite(up) & np.isfinite(E) & D.real
grp = {"WATK": ("WATK",), "MATK": ("MATK",), "main stat": ("STR", "DEX", "INT", "LUK"), "WDEF": ("WDEF",), "ACC/EVA/SPD/JMP/HP/MP": ("ACC", "EVA", "SPD", "JMP", "HP", "MP")}
Lf = np.array([r["L"] for r in D.rows]); N = np.array([r["N"] for r in D.rows])
def show(title, mask, Eb):
    print(f"\n{title}: median sold / clean price (formula / clean price) [n]   columns: log10(m / B) = how big the fair-bet ladder is against the clean price")
    cols = [(-9, -1), (-1, -0.5), (-0.5, 0), (0, 0.5), (0.5, 1), (1, 1.5), (1.5, 9)]
    print("   points        " + "".join(f"{'%g..%g' % c:>22s}" for c in cols))
    for lo, hi in Eb:
        line = f"   E {lo:5.1f}..{hi:5.1f} "
        for a, b in cols:
            k = mask & (E >= lo) & (E < hi) & (mb >= a) & (mb < b)
            line += f"{10 ** np.median(up[k]):8.2f} ({10 ** np.median(fm[k]):8.2f}) [{k.sum():4d}]" if k.sum() >= 5 else " " * 26
        print(line)
Eb = [(-99, -2.5), (-2.5, -0.5), (0.5, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5.5), (5.5, 8.5), (8.5, 12.5), (12.5, 99)]
for name, st in grp.items():
    k = ok & np.isin(stat, st)
    show(f"{name}, CLEAN unusual (all slots left)", k & (D.seg == 1), Eb)
    show(f"{name}, FINISHED (no slots)", k & (D.seg == 2), Eb)
    show(f"{name}, slots left (scrolled)", k & (D.seg == 3), Eb)
