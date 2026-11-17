# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
Ea = np.load(S + "/Ea.npy")
c1 = (D.seg == 1) & np.isfinite(Ea) & np.isfinite(X.b)
Fn = F.copy(); Fn[c1] = X.b[c1] + Ea[c1] * math.log10(1.5)
P0, P1 = final(F), final(Fn)
ok = np.isfinite(P0) & np.isfinite(P1)
d = np.where(ok, D.w * (np.abs(D.y - P1) - np.abs(D.y - P0)), 0)
tot = (D.w[ok] * np.abs(D.y - P0)[ok]).sum()
by = collections.defaultdict(float); cnt = collections.Counter()
for i in np.where(d != 0)[0]:
    by[(D.rows[i]["name"], D.seg[i])] += d[i]; cnt[(D.rows[i]["name"], D.seg[i])] += 1
def diff(r):
    t = D.d["typ"][r["item"]]
    return ", ".join(f"{s}{r['final'].get(s,0)-t.get(s,0):+g}" for s in sorted(set(r["final"]) | set(t)) if r["final"].get(s,0) != t.get(s,0))
print("the items where the new clean-roll rule changes the weighted error most (share of all error; + worse)")
for (name, seg), v in sorted(by.items(), key=lambda kv: -abs(kv[1]))[:14]:
    print(f"  {name:26s} seg {seg} n {cnt[(name, seg)]:4d}  {v / tot:+6.2%}")
    idx = [i for i in np.where(d != 0)[0] if D.rows[i]["name"] == name and D.seg[i] == seg]
    for i in sorted(idx, key=lambda i: -abs(d[i]))[:3]:
        r = D.rows[i]
        print(f"        {diff(r):34s} L {r['L']}/{r['N']} sold {r['price']:>11,.0f}  B {10**X.b[i]:>9,.0f}  tree {10**F[i]:>11,.0f} -> final {10**P0[i]:>11,.0f} | new {10**Fn[i]:>10,.0f} -> final {10**P1[i]:>11,.0f}  nearby {len(X.nb.get(i, []))}")
