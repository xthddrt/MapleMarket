# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
G = pickle.load(open(S + "/rgrid.pkl", "rb")); G.update(pickle.load(open(S + "/rgrid2.pkl", "rb")))
RS = sorted(r for r, top in G if top == "linear")
domstat = ft["domstat"]
GROUP = {"WATK": "WATK", "MATK": "MATK", "STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "WDEF": "WDEF", "CR": "CR", "CD": "CD", "ACC": "ACC", "SPD": "SPD"}
grp = np.array([GROUP.get(s, "EVA/JMP/HP/MP") if s else "none" for s in domstat], object)
scr = np.isin(D.seg, (2, 3)) & D.real & np.isfinite(F)
names = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "SPD", "WDEF", "EVA/JMP/HP/MP"]
print("scrolled copies with points, the formula alone, by the stat the points are in: price-weighted miss % / lean % (+: sold above the formula), at each r")
print(f"  {'stat':14s} {'n':>5s} {'mesos':>6s}  " + "".join(f"{'r ' + str(r):>12s}" for r in RS))
best = {}
for g in names:
    m = scr & (grp == g)
    sc = {r: D.score(G[(r, "linear")], m) for r in RS}
    best[g] = min(RS, key=lambda r: sc[r][1])
    print(f"  {g:14s} {m.sum():5d} {D.w[m].sum() / D.w[scr].sum():6.1%}  " + "".join(f"{min(sc[r][1], 9999):6.0f}/{min(sc[r][3], 9999):+5.0f}" for r in RS) + f"   best {best[g]}")
print("  finished only:")
for g in names:
    m = scr & (grp == g) & (D.seg == 2)
    if m.sum() < 20: continue
    sc = {r: D.score(G[(r, "linear")], m) for r in RS}
    print(f"  {g:14s} {m.sum():5d} {D.w[m].sum() / D.w[scr].sum():6.1%}  " + "".join(f"{min(sc[r][1], 9999):6.0f}/{min(sc[r][3], 9999):+5.0f}" for r in RS))
def compose(pick):
    Fn = F.copy()
    for g, r in pick.items():
        m = (grp == g) & np.isin(D.seg, (1, 2, 3))
        Fn[m] = G[(r, "linear")][m]
    return Fn
def line(name, Fn, n0=1):
    P = final(Fn, n0)
    print(f"{name:52s} all {D.score(P)[1]:5.1f}% | formula-priced {D.score(P, gap)[1]:5.1f}% (typical {cells.pct(np.median(np.abs(D.y - P)[gap & np.isfinite(P)])):5.1f}%) | finished {D.score(P, D.seg == 2)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 2))[1]:5.1f}%) | slots left {D.score(P, D.seg == 3)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 3))[1]:5.1f}%) | clean unusual {D.score(P, D.seg == 1)[1]:5.1f}% | later half {D.score(P, late)[1]:5.1f}% | folds " + " ".join(f"{D.score(P, D.fold == f)[1]:.1f}" for f in range(5)))
    return P
pts = np.isin(D.seg, (2, 3)); cl = np.isin(D.seg, (0, 1)); nb0 = X.nb
print()
line("KEPT", F)
X.nb = {i: (e[pts[e]] if pts[i] else e[cl[e]] if cl[i] else e) for i, e in nb0.items()}
line("A + B, r 1.5 for every stat", rolled(F))
for r in (1.3, 1.4, 1.6):
    line(f"A + B, r {r} for every stat", rolled(G[(r, 'linear')]))
line(f"A + B, r by stat (picked on every sale): {best}"[:52], rolled(compose(best)))
# honest: r by stat picked on the other fifths of the items
Fcv = F.copy(); picks = []
for f in range(5):
    pick = {g: min(RS, key=lambda r: D.score(G[(r, "linear")], scr & (grp == g) & (D.fold != f))[1]) for g in names}
    picks.append(pick)
    Fc = compose(pick); Fcv[D.fold == f] = Fc[D.fold == f]
line("A + B, r by stat, picked on the other items", rolled(Fcv))
for g in names: print(f"   {g}: picks by fifth {[p[g] for p in picks]}")
early = D.t < np.median(D.t)
pick = {g: min(RS, key=lambda r: D.score(G[(r, "linear")], scr & (grp == g) & early)[1]) for g in names}
P = final(rolled(compose(pick))); P1 = final(rolled(F))
print(f"picked on the earlier half {pick}: later half all {D.score(P, late)[1]:.1f}% (r 1.5: {D.score(P1, late)[1]:.1f}%), formula-priced {D.score(P, late & gap)[1]:.1f}% ({D.score(P1, late & gap)[1]:.1f}%), slots left {D.score(P, late & (D.seg == 3))[1]:.1f}% ({D.score(P1, late & (D.seg == 3))[1]:.1f}%), finished {D.score(P, late & (D.seg == 2))[1]:.1f}% ({D.score(P1, late & (D.seg == 2))[1]:.1f}%)")
pickle.dump(dict(best=best, grp=grp), open(S + "/rbest.pkl", "wb"))
