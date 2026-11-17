# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
G = pickle.load(open(S + "/rgrid.pkl", "rb")); G.update(pickle.load(open(S + "/rgrid2.pkl", "rb")))
RS = [r for r in sorted(r for r, top in G if top == "linear") if r <= 2.0]
g0 = pickle.load(open(S + "/diag.pkl", "rb")); E = g0["E"]
grp = pickle.load(open(S + "/rbest.pkl", "rb"))["grp"].copy()
grp[np.isin(grp, ("STR", "DEX", "INT", "LUK"))] = "main stat"; grp[np.isin(grp, ("CR", "CD"))] = "crit"
N = np.array([r["N"] for r in D.rows]); frac = E / (2 * N)
sb = np.digitize(E, [2.5, 4.5, 6.5, 8.5, 10.5, 12.5]); fb = np.digitize(frac, [0.2, 0.4, 0.6, 0.8, 1.01])
scr = np.isin(D.seg, (2, 3)) & D.real & np.isfinite(F)
pts = np.isin(D.seg, (2, 3)); cl = np.isin(D.seg, (0, 1)); nb0 = X.nb
X.nb = {i: (e[pts[e]] if pts[i] else e[cl[e]] if cl[i] else e) for i, e in nb0.items()}
def line(name, Fn):
    P = final(Fn)
    print(f"{name:62s} all {D.score(P)[1]:5.1f}% | formula-priced {D.score(P, gap)[1]:5.1f}% | finished {D.score(P, D.seg == 2)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 2))[1]:5.1f}%) | slots left {D.score(P, D.seg == 3)[1]:5.1f}% (f-p {D.score(P, gap & (D.seg == 3))[1]:5.1f}%) | later half {D.score(P, late)[1]:5.1f}% | folds " + " ".join(f"{D.score(P, D.fold == f)[1]:.1f}" for f in range(5)))
def compose(key, train, rows):
    Fn = F.copy()
    for k in set(key[rows & pts]):
        m = train & (key == k) & scr
        r = min(RS, key=lambda r: D.score(G[(r, "linear")], m)[1]) if m.sum() >= 8 else 1.5
        mm = rows & pts & (key == k)
        Fn[mm] = G[(r, "linear")][mm]
    return Fn
line("A + B, r 1.5 everywhere", rolled(F))
for nm, key in (("stat x steps", np.array([f"{g}|{b}" for g, b in zip(grp, sb)], object)), ("stat x share of perfect", np.array([f"{g}|{b}" for g, b in zip(grp, fb)], object)),
                ("steps alone", sb.astype(object)), ("share of perfect alone", fb.astype(object))):
    line(f"best r in each cell of {nm}, picked on every sale", rolled(compose(key, np.ones(D.n, bool), np.ones(D.n, bool))))
    Fn = F.copy()
    for f in range(5):
        Fc = compose(key, D.fold != f, D.fold == f); Fn[D.fold == f] = Fc[D.fold == f]
    line(f"   the same, picked on the other items (honest)", rolled(Fn))
