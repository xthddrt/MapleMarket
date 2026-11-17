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
sh = ft["nscr"] / (ft["nall"] + 10)
STATS = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "EVA", "SPD", "JMP", "HP", "MP", "WDEF", "MDEF"]
WEAPON = np.array([len(fams[r["type"]]) == 1 for r in D.rows])       # (one scroll family: weapons)
Xs = np.array([[r["final"].get(s, 0) - typ[r["item"]].get(s, 0) for s in STATS] for r in D.rows], float)
y = D.y - X.b
c1 = (D.seg == 1) & np.isfinite(y) & D.real
def fit(mask, cols):
    A, b = Xs[mask][:, cols], y[mask]
    w = np.ones(len(b)); beta = np.zeros(len(cols))
    for _ in range(30):                               # least absolute deviations (each sale equal), by reweighting
        beta = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(b - A @ beta), 0.02))
    return beta
unit = {}
for t, fl in fams.items():
    for f in fl: unit.setdefault(f["stat"], f["unit"])
for name, mk in (("items the market does not scroll (under 10% of its copies)", c1 & (sh < 0.10)), ("items the market scrolls (10% and more)", c1 & (sh >= 0.10))):
    print(f"\n{name}: clean copies with an unusual roll, {mk.sum()} sales. What one more point of each stat multiplies the price by (up / down separately)")
    for cls, cm in (("weapons", WEAPON), ("armor and accessories", ~WEAPON)):
        m = mk & cm
        up, dn = np.maximum(Xs, 0), np.minimum(Xs, 0)
        cols = [j for j in range(len(STATS)) if (Xs[m][:, j] != 0).sum() >= 25]
        A = np.hstack([up[m][:, cols], dn[m][:, cols]])
        b = y[m]; w = np.ones(len(b))
        for _ in range(30):
            beta = np.linalg.lstsq(A * w[:, None], b * w, rcond=None)[0]
            w = 1 / np.sqrt(np.maximum(np.abs(b - A @ beta), 0.02))
        print(f"  {cls} ({m.sum()} sales):")
        for k, j in enumerate(cols):
            print(f"     {STATS[j]:5s} per point: above normal x{10 ** beta[k]:.3f} [{(Xs[m][:, j] > 0).sum():5d}]   below normal x{10 ** -beta[len(cols) + k]:.3f} down [{(Xs[m][:, j] < 0).sum():5d}]   (a Lesser scroll step = {unit.get(STATS[j], '-')} points)")
