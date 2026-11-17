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
g = pickle.load(open(S + "/diag.pkl", "rb"))
E, stat, m, lv, P = g["E"], g["stat"], g["m"], g["lv"], g["P"]
B = 10 ** X.b
gap = ~np.isfinite(L)
print("segment table at the kept numbers, split by how the copy is priced")
for s, name in enumerate(D.segs):
    for nm, mk in (("identical copies", ~gap), ("formula (gaps)", gap)):
        k = (D.seg == s) & mk
        sc = D.score(P, k); sf = D.score(F, k)
        print(f"  {name:30s} {nm:18s} n {k.sum():6d}  mesos {D.w[k].sum()/D.w.sum():5.1%}  miss {sc[1]:6.1f}%  lean {sc[3]:+6.1f}%  each sale equal {sc[2]:6.1f}%   formula alone {sf[1]:6.1f}% / equal {sf[2]:6.1f}%  | share of all error {(D.w[k & np.isfinite(P)] * np.abs(D.y - P)[k & np.isfinite(P)]).sum() / (D.w[np.isfinite(P)] * np.abs(D.y - P)[np.isfinite(P)]).sum():5.1%}")
def diff(r):
    t = D.d["typ"][r["item"]]
    return ", ".join(f"{s}{r['final'].get(s,0)-t.get(s,0):+g}" for s in sorted(set(r["final"]) | set(t)) if r["final"].get(s,0) != t.get(s,0))
k = np.where((D.seg == 1) & (stat == "CR") & np.isfinite(F))[0]
c = collections.Counter((D.rows[i]["name"], diff(D.rows[i])) for i in k)
print("\nclean unusual, CR family:")
for (name, df), n in c.most_common(12):
    idx = [i for i in k if D.rows[i]["name"] == name and diff(D.rows[i]) == df]
    print(f"   {name:22s} {df:28s} n {n:4d}  median sold {np.median([D.rows[i]['price'] for i in idx]):>10,.0f}  B {np.median(B[idx]):>9,.0f}  formula {np.median(10**F[idx]):>10,.0f} typ {D.d['typ'][D.rows[idx[0]]['item']]}")
