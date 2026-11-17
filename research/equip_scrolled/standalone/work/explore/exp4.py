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
nall, nscr, nfam = ft["nall"], ft["nscr"], ft["nfam"]
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT (the tree for every copy)", F)
c1 = (D.seg == 1) & np.isfinite(X.b) & np.isfinite(F)
for label, n in (("item scrolled (any stat)", nscr), ("item scrolled in this stat", nfam)):
    for k0 in (10, 30):
        for s in (0.02, 0.05, 0.10, 0.20):
            sh = n / (nall + k0)
            for nm, E, g in (("own steps", Ed, 1.3), ("own steps", Ed, 1.5), ("dearest steps", Ea, 1.5)):
                Fn = F.copy(); m = c1 & (sh < s) & np.isfinite(E)
                Fn[m] = X.b[m] + E[m] * math.log10(g)
                show(f"{label} < {s:.0%} (+{k0}): B x {g}^{nm} [{m.sum()}]", Fn)
