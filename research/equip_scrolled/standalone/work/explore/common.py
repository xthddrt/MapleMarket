# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, sys, collections, math
import numpy as np
sys.path.insert(0, _e)
import cells, fundamental as fu
S = _W
D, X, L, F = pickle.load(open(S + "/dx.pkl", "rb"))
gap = ~np.isfinite(L)
late = D.t >= np.median(D.t)

def points(D, ref="max"):
    """Per row: the copy's points against its item's normal clean copy, every stat through its scroll price per point,
    in steps of the type's dearest scroll family (ref "max") ; nan without a priced family."""
    typ, fams = D.d["typ"], D.d["fams"]
    out = np.full(D.n, np.nan)
    for i, r in enumerate(D.rows):
        pp = {}
        unit = 0
        for f in fams[r["type"]]:
            tiers = [(p, pts, r["scroll"].get(sid), ch) for name, p, pts, sid, ch in f["tiers"] if r["scroll"].get(sid)]
            if not tiers:
                continue
            plain = [c / (p * pts) for p, pts, c, ch in tiers if not ch] or [c / (p * pts) for p, pts, c, ch in tiers]
            pp[f["stat"]] = min(min(plain), pp.get(f["stat"], math.inf))
            unit = max(unit, min(plain) * f["unit"])
        if pp:
            t0 = typ[r["item"]]
            out[i] = sum((r["final"].get(s, 0) - t0.get(s, 0)) * v for s, v in pp.items()) / unit
    return out

def final(Fn, n0=fu.N0):
    return X.price(Fn, n0, clip="gap", L=L)[0]

def show(name, Fn, n0=fu.N0):
    P = final(Fn, n0)
    segs = "  ".join(f"{D.score(P, D.seg == s)[1]:5.1f}" for s in range(5))
    gaps = "  ".join(f"{D.score(P, gap & (D.seg == s))[1]:5.1f}" for s in range(5))
    folds = " ".join(f"{D.score(P, D.fold == f)[1]:.1f}" for f in range(5))
    print(f"{name:52s} all {D.score(P)[1]:5.1f}% equal {D.score(P)[2]:5.1f}% | segs {segs} | gaps {D.score(P, gap)[1]:5.1f}% (eq {D.score(P, gap)[2]:5.1f}): {gaps} | later half {D.score(P, late)[1]:5.1f}% | folds {folds}")
    return P
