# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
G = pickle.load(open(S + "/rgrid.pkl", "rb")); G.update(pickle.load(open(S + "/rgrid2.pkl", "rb")))
g0 = pickle.load(open(S + "/diag.pkl", "rb")); E = g0["E"]
rb = pickle.load(open(S + "/rbest.pkl", "rb")); grp = rb["grp"]
types = np.array([r["type"] for r in D.rows], object)
fam = np.array([f"{t} {g}" for t, g in zip(types, grp)], object)
scr = np.isin(D.seg, (2, 3)) & D.real & np.isfinite(F)
# 1. defense: the formula at three r against real sales, finished copies by points
k = scr & (grp == "WDEF") & (D.seg == 2)
print("finished copies with points in WDEF: median sold / clean price, and the formula's at r 1.1, 1.3, 1.5, with the top flat (cap) at r 1.5")
for lo, hi in ((0, 3), (3, 6), (6, 9), (9, 99)):
    m = k & (E >= lo) & (E < hi)
    print(f"   {lo}-{hi} steps  n {m.sum():3d}  sold {10 ** np.median((D.y - X.b)[m]):5.2f}x | " + "  ".join(f"r {r}: {10 ** np.median((G[(r, 'linear')] - X.b)[m]):5.2f}x" for r in (1.1, 1.3, 1.5)) + f"  cap: {10 ** np.median((G[(1.5, 'cap')] - X.b)[m]):5.2f}x")
# 2. the top, per stat
print("\nthe top above the perfect 60% copy (r 1.5), scrolled copies, price-weighted miss / lean: linear | compounding | flat")
for g in ("WATK", "MATK", "STR", "DEX", "INT", "LUK", "WDEF"):
    m = scr & (grp == g)
    print(f"   {g:5s} " + " | ".join(f"{D.score(G[(1.5, t)], m)[1]:5.1f}/{D.score(G[(1.5, t)], m)[3]:+5.1f}" for t in ("linear", "exp", "cap")))
# 3. the ladder's height per stat / per family, measured on the other items' scrolled sales
def line(name, Fn, n0=1):
    P = final(Fn, n0)
    print(f"{name:58s} all {D.score(P)[1]:5.1f}% | formula-priced {D.score(P, gap)[1]:5.1f}% (typical {cells.pct(np.median(np.abs(D.y - P)[gap & np.isfinite(P)])):5.1f}%) | finished {D.score(P, D.seg == 2)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 2))[1]:5.1f}%) | slots left {D.score(P, D.seg == 3)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 3))[1]:5.1f}%) | later half {D.score(P, late)[1]:5.1f}% | folds " + " ".join(f"{D.score(P, D.fold == f)[1]:.1f}" for f in range(5)))
    return P
pts = np.isin(D.seg, (2, 3)); cl = np.isin(D.seg, (0, 1)); nb0 = X.nb
X.nb = {i: (e[pts[e]] if pts[i] else e[cl[e]] if cl[i] else e) for i, e in nb0.items()}
FA = rolled(F)
print()
line("A + B", FA)
res = D.y - F
def level(key, train, how):
    out = {}
    for g in set(key[train]):
        m = train & (key == g)
        if m.sum() >= 20:
            out[g] = np.median(res[m]) if how == "median" else np.average(res[m], weights=D.w[m])
    return out
for nm, key in (("stat", grp), ("type and stat", fam)):
    for how in ("median", "weighted"):
        Fn = FA.copy(); tabs = []
        for f in range(5):
            lv = level(key, scr & (D.fold != f), how); tabs.append(lv)
            m = pts & (D.fold == f) & np.isfinite(Fn)
            Fn[m] += np.array([lv.get(g, 0) for g in key[m]])
        line(f"A + B + ladder height by {nm} ({how}), other items", Fn)
        if nm == "stat":
            print("      height by stat, each fifth: " + "; ".join(f"{g} " + "/".join(f"{10 ** t.get(g, 0):.2f}" for t in tabs) for g in ("WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "SPD", "WDEF")))
early = D.t < np.median(D.t)
lv = level(grp, scr & early, "median"); Fn = FA.copy(); m = pts & np.isfinite(Fn); Fn[m] += np.array([lv.get(g, 0) for g in grp[m]])
P, P1 = final(Fn), final(FA)
print(f"height by stat measured on the earlier half: later half all {D.score(P, late)[1]:.1f}% (A + B: {D.score(P1, late)[1]:.1f}%), formula-priced {D.score(P, late & gap)[1]:.1f}% ({D.score(P1, late & gap)[1]:.1f}%), slots left {D.score(P, late & (D.seg == 3))[1]:.1f}% ({D.score(P1, late & (D.seg == 3))[1]:.1f}%), finished f-p {D.score(P, late & gap & (D.seg == 2))[1]:.1f}% ({D.score(P1, late & gap & (D.seg == 2))[1]:.1f}%)")
