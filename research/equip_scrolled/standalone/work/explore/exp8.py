# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
from roll import *
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT (the tree for every copy)", F)
for s in (0.03, 0.05, 0.10):
    show(f"roll table, clean copies, stat scrolled < {s:.0%}", rolled(F, s))
    show(f"   and scrolled copies in such a stat", rolled(F, s, True))
