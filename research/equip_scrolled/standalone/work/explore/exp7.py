# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
ft = pickle.load(open(S + "/feat.pkl", "rb")); g0 = pickle.load(open(S + "/diag.pkl", "rb"))
Ea = np.load(S + "/Ea.npy"); Ed = g0["E"]
typ, fams = D.d["typ"], D.d["fams"]
shs = ft["nfam"] / (ft["nall"] + 10)
STATS = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "EVA", "SPD", "JMP", "HP", "MP", "WDEF", "MDEF"]
WEAPON = np.array([len(fams[r["type"]]) == 1 for r in D.rows])
Xs = np.array([[r["final"].get(s, 0) - typ[r["item"]].get(s, 0) for s in STATS] for r in D.rows], float)
y = D.y - X.b
c1 = (D.seg == 1) & np.isfinite(X.b) & np.isfinite(F)
reg = c1 & (shs < 0.05)
def lad(A, b):
    w = np.ones(len(b))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(b - A @ beta), 0.02))
    return beta
def table(train, sym):
    """log10 multiplier per point: {(weapon?, stat index, up?)}; a stat with under 25 sales in the class counts 0."""
    out = {}
    for wpn in (True, False):
        m = train & (WEAPON == wpn) & D.real
        cols = [j for j in range(len(STATS)) if (Xs[m][:, j] != 0).sum() >= 25]
        if sym:
            beta = lad(Xs[m][:, cols], y[m])
            for k, j in enumerate(cols): out[(wpn, j, True)] = out[(wpn, j, False)] = beta[k]
        else:
            beta = lad(np.hstack([np.maximum(Xs[m][:, cols], 0), np.minimum(Xs[m][:, cols], 0)]), y[m])
            for k, j in enumerate(cols): out[(wpn, j, True)], out[(wpn, j, False)] = beta[k], beta[len(cols) + k]
    return out
def apply(tb, rows):
    out = np.zeros(D.n)
    for i in np.where(rows)[0]:
        out[i] = sum(Xs[i, j] * tb.get((WEAPON[i], j, Xs[i, j] > 0), 0) for j in np.nonzero(Xs[i])[0])
    return out
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT (the tree for every copy)", F)
for nm, E, g in (("own steps", Ed, 1.5), ("dearest steps", Ea, 1.5), ("dearest steps", Ea, 1.3)):
    Fn = F.copy(); m = reg & np.isfinite(E); Fn[m] = X.b[m] + E[m] * math.log10(g)
    show(f"not scrolled in this stat (<5%): B x {g}^{nm}", Fn)
for sym in (True, False):
    Fn = F.copy()
    for f in range(5):
        tb = table(reg & (D.fold != f), sym)
        m = reg & (D.fold == f); Fn[m] = X.b[m] + apply(tb, m)[m]
    show(f"   measured per stat ({'one number' if sym else 'up and down'}), other items' sales", Fn)
    Fn = F.copy(); early = D.t < np.median(D.t)
    tb = table(reg & early, sym); m = reg & ~early; Fn[m] = X.b[m] + apply(tb, m)[m]
    P = final(Fn); P0 = final(F)
    print(f"      measured on the earlier half, scored on the later half: all {D.score(P, late)[1]:.1f}% (kept {D.score(P0, late)[1]:.1f}%), each sale equal {D.score(P, late)[2]:.1f}% ({D.score(P0, late)[2]:.1f}%), gaps {D.score(P, late & gap)[1]:.1f}% ({D.score(P0, late & gap)[1]:.1f}%), gaps equal {D.score(P, late & gap)[2]:.1f}% ({D.score(P0, late & gap)[2]:.1f}%)")
