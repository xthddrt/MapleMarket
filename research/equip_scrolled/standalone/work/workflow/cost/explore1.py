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
print("n", T.n, "ok", T.ok.sum())
print("STATS", T.STATS)
for k, v in T.__dict__.items():
    if isinstance(v, np.ndarray):
        print(k, v.shape, v.dtype)
print("types:", sorted(set(T.type)))
for ty, fams in T.FAMS.items():
    print(ty)
    for f in fams:
        print("   ", f["fam"], f["stat"], f["unit"], f["step"], f["tiers"])
print(T.share)
print({k: (v.shape if hasattr(v, "shape") else type(v)) for k, v in T.ITEM.items()})
