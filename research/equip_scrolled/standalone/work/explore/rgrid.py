# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
import time
t0 = time.time()
out = {}
for r in (1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8):
    for top in ("linear", "exp", "cap"):
        if top != "linear" and r not in (1.2, 1.3, 1.5): continue
        out[(r, top)] = X.formula(r, 1.0, top)
        print(r, top, round(time.time() - t0), flush=True)
pickle.dump(out, open(S + "/rgrid.pkl", "wb"))
