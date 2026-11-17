# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT (the tree for every copy)", F)
for s in (0.03, 0.05, 0.10):
    show(f"roll table, clean copies, stat scrolled < {s:.0%}", rolled(F, s))
    show(f"   and scrolled copies in such a stat", rolled(F, s, True))
