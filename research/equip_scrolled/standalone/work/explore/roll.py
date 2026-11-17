# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
ft = pickle.load(open(S + "/feat.pkl", "rb"))
typ, fams = D.d["typ"], D.d["fams"]
shs = ft["nfam"] / (ft["nall"] + 10)
V0 = ft["V0"]
STATS = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "EVA", "SPD", "JMP", "HP", "MP", "WDEF", "MDEF"]
WEAPON = np.array([len(fams[r["type"]]) == 1 for r in D.rows])
Xs = np.array([[r["final"].get(s, 0) - typ[r["item"]].get(s, 0) for s in STATS] for r in D.rows], float)
y = D.y - X.b
c1 = (D.seg == 1) & np.isfinite(X.b)
def lad(A, b):
    w = np.ones(len(b))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(b - A @ beta), 0.02))
    return beta
def table(train):
    out = {}
    for wpn in (True, False):
        m = train & (WEAPON == wpn) & D.real
        cols = [j for j in range(len(STATS)) if (Xs[m][:, j] != 0).sum() >= 25]
        beta = lad(Xs[m][:, cols], y[m])
        for k, j in enumerate(cols): out[(wpn, j)] = beta[k]
    return out
def apply(tb, rows):
    out = np.zeros(D.n)
    for i in np.where(rows)[0]:
        out[i] = sum(Xs[i, j] * tb.get((WEAPON[i], j), 0) for j in np.nonzero(Xs[i])[0])
    return out
def rolled(Fbase, s=0.05, scrolled=False):
    """Fbase with the copies whose points are in a stat the market doesn't scroll on that item priced by the roll table
    (measured on the other fifths of the items): clean copies; scrolled=True: scrolled copies too, on the tree's value of
    the same copy without its points."""
    Fn = Fbase.copy()
    reg = c1 & (shs < s)
    for f in range(5):
        tb = table(reg & (D.fold != f))
        m = reg & (D.fold == f) & np.isfinite(Fbase)
        Fn[m] = X.b[m] + apply(tb, m)[m]
        if scrolled:
            m = np.isin(D.seg, (2, 3)) & (shs < s) & (D.fold == f) & np.isfinite(V0) & np.isfinite(Fbase)
            Fn[m] = V0[m] + apply(tb, m)[m]
    return Fn
