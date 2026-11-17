# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
g = pickle.load(open(S + "/diag.pkl", "rb"))
E, stat, m, lv = g["E"], g["stat"], g["m"], g["lv"]
B = 10 ** X.b
typ, fams = D.d["typ"], D.d["fams"]
# listed copies per item: serials clean / scrolled with points
def cell_kind(item, c, type_, N):
    f, Lc = D.finals[item][c]
    pts = any(f.get(x["stat"], 0) != typ[item].get(x["stat"], 0) for x in fams[type_])
    return 0 if Lc == N and not pts else 1 if Lc == N else 2 if pts else 3     # clean normal / clean unusual / scrolled points / scrolled none
first = {}
for r in D.rows: first.setdefault(r["item"], r)
lst = {}
for item, (T, P, Sn, G, W, C) in D.asks.items():
    r = first[item]
    k = np.array([cell_kind(item, c, r["type"], r["N"]) for c in range(len(D.finals[item]))])
    ser = {}
    for s, c in zip(Sn, C): ser[s] = k[c]
    v = np.bincount(list(ser.values()), minlength=4)
    lst[item] = v
rows = []
for item in set(D.items):
    k = D.items == item
    up = k & (D.seg == 1) & (E >= 0.5) & (E < 1.5) & np.isfinite(X.b) & np.isfinite(F)
    if up.sum() < 8: continue
    r = first[item]
    v = lst.get(item, np.zeros(4, int))
    rows.append((r["name"], r["type"], lv[k][0], np.median(B[up]), k.sum(), (k & np.isin(D.seg, (2, 3))).sum() / k.sum(), v[2] / max(v.sum(), 1), v.sum(),
                 10 ** np.median((D.y - X.b)[up]), 10 ** np.median((F - X.b)[up]), up.sum(), collections.Counter(stat[up]).most_common(1)[0][0], np.median(m[up]) ))
print(f"{'item':26s} {'type':10s} lvl {'clean B':>9s} {'sales':>5s} {'scr% sold':>9s} {'scr% listed':>11s} {'listed':>6s} | +1 point clean: sold/B  tree/B   n  stat   m/B")
for x in sorted(rows, key=lambda x: -x[8]):
    print(f"{x[0][:26]:26s} {x[1][:10]:10s} {x[2]:3d} {x[3]:9,.0f} {x[4]:5d} {x[5]:9.1%} {x[6]:11.1%} {x[7]:6d} | {x[8]:8.2f} {x[9]:8.2f} {x[10]:4d}  {x[11]:5s} {x[12]/x[3]:8.2f}")
