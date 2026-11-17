# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
def line(name, Fn, n0=1):
    P = final(Fn, n0)
    print(f"{name:44s} all {D.score(P)[1]:5.1f}% | formula-priced {D.score(P, gap)[1]:5.1f}% (typical copy {cells.pct(np.median(np.abs(D.y - P)[gap & np.isfinite(P)])):5.1f}%, each equal {D.score(P, gap)[2]:5.1f}%) | slots left {D.score(P, D.seg == 3)[1]:5.1f}% (formula-priced {D.score(P, gap & (D.seg == 3))[1]:5.1f}%) | clean unusual formula-priced {D.score(P, gap & (D.seg == 1))[1]:5.1f}% (each equal {D.score(P, gap & (D.seg == 1))[2]:6.1f}%) | finished f-p {D.score(P, gap & (D.seg == 2))[1]:5.1f}% | later half {D.score(P, late)[1]:5.1f}% | folds " + " ".join(f"{D.score(P, D.fold == f)[1]:.1f}" for f in range(5)))
    return P
P0 = line("KEPT", F)
FA = rolled(F)
PA = line("A: roll table for clean copies", FA)
nb0 = X.nb
pts = np.isin(D.seg, (2, 3)); cl = np.isin(D.seg, (0, 1))
X.nb = {i: (e[pts[e]] if pts[i] else e[cl[e]] if cl[i] else e) for i, e in nb0.items()}
PB = line("A + B: nearby sales of the same kind", FA)
PB3 = line("A + B, n0 3", FA, 3)
X.nb = nb0
tb = table(c1 & (shs < 0.05))
print("\nthe roll table (every sale): one more point multiplies the clean price by")
for wpn in (True, False):
    print("  " + ("weapons: " if wpn else "armor and accessories: ") + ", ".join(f"{STATS[j]} x{10 ** v:.3f}" for (w, j), v in tb.items() if w == wpn))
typ = D.d["typ"]
for name, final_, Lx in (("Triangular Zamadar", {"WATK": 4}, 7), ("Red Avenger", {"STR": 1}, 10), ("Red Avenger", {"WDEF": 2}, 10)):
    i = [j for j, r in enumerate(D.rows) if r["name"] == name][-1]
    f = sum(v * tb.get((bool(WEAPON[i]), STATS.index(s)), 0) for s, v in final_.items())
    print(f"  {name} +{final_} clean: clean price {10 ** X.b[i]:,.0f} x {10 ** f:.2f} = {10 ** (X.b[i] + f):,.0f}")
m = c1 & (shs < 0.05) & np.isfinite(F)
print(f"\nclean unusual copies moved to the roll table: {m.sum()} of {c1.sum()} sales ({D.w[m].sum() / D.w[c1].sum():.0%} of their mesos); formula-priced among them {(m & gap).sum()}")
r_ = (D.y - F)[m & gap]; r2 = (D.y - FA)[m & gap]
print(f"  those formula-priced: the old formula was off by a factor of {10 ** np.median(np.abs(r_)):.2f} on the typical copy (a tenth by {10 ** np.percentile(np.abs(r_), 90):.0f}x or more); the roll table by {10 ** np.median(np.abs(r2)):.2f} ({10 ** np.percentile(np.abs(r2), 90):.1f}x)")
