# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
g0 = pickle.load(open(S + "/diag.pkl", "rb")); ft = pickle.load(open(S + "/feat.pkl", "rb"))
E, stat, m = g0["E"], g0["stat"], g0["m"]
typ = D.d["typ"]
def diff(r):
    t = typ[r["item"]]
    return ", ".join(f"{s}{r['final'].get(s,0)-t.get(s,0):+g}" for s in sorted(set(r["final"]) | set(t)) if r["final"].get(s,0) != t.get(s,0))
for st in ("WDEF",):
    k = np.where((D.seg == 2) & (stat == st) & np.isfinite(F) & (E >= 3))[0]
    print(f"finished copies whose points are in {st}, 3+ steps: {len(k)} sales; sold / clean price, formula / clean price")
    for i in sorted(k, key=lambda i: -E[i])[:45]:
        r = D.rows[i]
        print(f"  {r['name'][:24]:24s} {diff(r)[:44]:44s} E {E[i]:5.1f}  B {10**X.b[i]:>9,.0f} sold {r['price']:>10,.0f} ({r['price']/10**X.b[i]:6.2f}x)  formula {10**F[i]:>11,.0f} ({10**(F[i]-X.b[i]):7.2f}x)  V0 {10**(ft['V0'][i]-X.b[i]):.2f}x")
