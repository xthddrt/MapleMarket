# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import sys; sys.path.insert(0, os.path.join(_e, "standalone"))
import numpy as np, std
T = std.load("sales")
g = std.groups(T)
print("n", T.n, "ok", T.ok.sum())
print("STATS", T.STATS)
for k in sorted(T.__dict__):
    v = getattr(T, k)
    if isinstance(v, np.ndarray):
        print(f"  {k:16s} {v.dtype} {v.shape}")
    else:
        print(f"  {k:16s} {type(v).__name__}")
print("ITEM keys", {k: (v.shape if hasattr(v, 'shape') else type(v)) for k, v in T.ITEM.items()})
print("share", T.share)
import collections
print("types", collections.Counter(T.type[g["NC"]]).most_common(40))
for t, fams in T.FAMS.items():
    print(t, [(f["fam"], f["stat"], f["unit"], f["step"], [(x[0], x[1], x[2], x[4]) for x in f["tiers"]]) for f in fams])
