# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from anchor_v3 import *
idm = np.isfinite(T.ref_ident)
A3 = anchored(3.0, True)[0]
today = nudged(tree, causal=True)
print("the formula's numbers fitted on the EARLIER half only; scored on the LATER half; the item's numbers from earlier sales only")
print(f"  {'':34s} {'target':>22s} {'today (tree + nearby)':>24s} {'ledger alone':>22s} {'ledger + item':>22s}")
f = lambda p, m: "{pw:5.1f} / {eq:5.1f} / {med:5.1f}".format(**std.score(T, p, m))
for nm, m in (("with identical copies", gp["NC"] & idm & T.late), ("   clean unusual", gp["clean unusual"] & idm & T.late), ("   finished", gp["finished"] & idm & T.late),
              ("   slots left", gp["slots left"] & idm & T.late), ("without identical copies", gp["NC"] & ~idm & T.late)):
    print(f"  {nm:34s} {f(T.ref_ident, m) if 'without' not in nm else '':>22s} {f(today, m):>24s} {f(pred0, m):>22s} {f(A3, m):>22s}   n {int(m.sum())}")
