# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, sys, collections
import numpy as np
sys.path.insert(0, _e)
import cells, fundamental as fu
S = _W
D, X, L, F = pickle.load(open(S + "/dx.pkl", "rb"))
d = D.d
for typ in ("Outfit", "Dagger", "Gloves"):
    r = [r for r in D.rows if r["type"] == typ][-1]
    print(typ, "typ of", r["name"], d["typ"][r["item"]])
    for f in d["fams"][typ]:
        print("   ", f["fam"], f["stat"], "unit", f["unit"], "step", f["step"], [(t[0], t[1], t[2], r["scroll"].get(t[3]), d["vol"].get(str(t[3]), 0)) for t in f["tiers"]])
for name in ("Red Avenger", "Triangular Zamadar"):
    idx = [i for i, r in enumerate(D.rows) if r["name"] == name]
    print(name, len(idx), "sales; B now", 10 ** X.b[idx[-1]], "u0", 10 ** X.u0[idx[-1]])
    c = collections.Counter()
    for i in idx:
        r = D.rows[i]
        t = d["typ"][r["item"]]
        diff = ", ".join(f"{s}{r['final'].get(s,0)-t.get(s,0):+g}" for s in sorted(set(r["final"]) | set(t)) if r["final"].get(s,0) != t.get(s,0))
        c[(diff, r["L"])] += 1
        if D.seg[i] != 0:
            print(f"    seg {D.seg[i]} {diff:40s} L {r['L']}/{r['N']} sold {r['price']:>10,.0f}  F {10**F[i]:>12,.0f}  B {10**X.b[i]:>8,.0f}")
