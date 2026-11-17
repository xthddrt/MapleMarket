# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, sys, collections, sqlite3
import numpy as np
sys.path.insert(0, _e)
import cells, fundamental as fu
S = _W
D, X, L, F = pickle.load(open(S + "/dx.pkl", "rb"))
g = pickle.load(open(S + "/diag.pkl", "rb"))
E, stat, m, lv = g["E"], g["stat"], g["m"], g["lv"]
B = 10 ** X.b
mb = np.log10(m / B)
def diff(r):
    t = D.d["typ"][r["item"]]
    return ", ".join(f"{s}{r['final'].get(s,0)-t.get(s,0):+g}" for s in sorted(set(r["final"]) | set(t)) if r["final"].get(s,0) != t.get(s,0))
k = np.where(np.isin(D.seg, (2, 3)) & (mb >= 1) & np.isfinite(F))[0]
c = collections.defaultdict(list)
for i in k:
    c[D.rows[i]["name"]].append(i)
for name, idx in sorted(c.items(), key=lambda kv: -len(kv[1]))[:14]:
    r = D.rows[idx[0]]
    print(f"{name} (lvl {lv[idx[0]]}, {r['type']}, {r['N']} slots, clean price {B[idx[0]]:,.0f}): {len(idx)} scrolled sales with m/B >= 10; all its sales: {sum(q['name']==name for q in D.rows)}")
    for i in idx[:6]:
        r = D.rows[i]
        print(f"     {diff(r):36s} L {r['L']}/{r['N']}  sold {r['price']:>12,.0f}  formula {10**F[i]:>12,.0f}  E {E[i]:.1f} seller {str(r['seller'])[:10]}")
