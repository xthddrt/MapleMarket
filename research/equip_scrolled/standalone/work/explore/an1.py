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
db = sqlite3.connect("file:" + os.path.join(os.path.dirname(os.path.dirname(_e)), "central", "central.db") + "?mode=ro", uri=True)
lvl = dict(db.execute("SELECT item_id, req_level FROM game_items"))
f = X.funds[("linear", True, "best")]
f.w0, f.v, f.E0 = X.solved[(fu.R, "linear", True, "best", None)]
gap = ~np.isfinite(L)
P, G = X.price(F, fu.N0, clip="gap", L=L)
print(D.line("all", P)); print(D.line("gaps final", P, gap)); print(D.line("gaps formula alone", F, gap))
# per row: the pair with the best fair
n = D.n
E = np.full(n, np.nan); m = np.full(n, np.nan); fam = np.array([""] * n, object); c60 = np.full(n, np.nan); cmin = np.full(n, np.nan)
best = np.full(n, -np.inf)
val = f.w0 + fu.LAM * (f.v - f.w0)
for k, i in enumerate(f.ri):
    j = X.sub[i]
    if val[k] > best[j]:
        best[j] = val[k]; E[j] = f.E0[k]; m[j] = f.m[k]; fam[j] = f.names[k]
        c = f.C[k][f.ok[k]]; cmin[j] = c.min()
        c60[j] = (f.C[k][f.ok[k]] / (f.P[k][f.ok[k]] * f.G[k][f.ok[k]] * f.delta[k])).min()   # cheapest mesos per expected point
B = 10 ** X.b
res = D.y - F
def tab(name, key, mask, order=None):
    print(f"\n{name}   (n, mesos share of mask, formula-alone weighted miss, lean; final miss)")
    ks = collections.Counter(key[mask])
    for k in (order or sorted(ks, key=lambda k: -D.w[mask & (key == k)].sum())):
        mm = mask & (key == k)
        if mm.sum() < 8: continue
        a, b = D.score(F, mm), D.score(P, mm)
        print(f"  {str(k):38s} n {mm.sum():5d}  {D.w[mm].sum() / D.w[mask].sum():5.1%}  F miss {a[1]:6.1f}% lean {a[3]:+7.1f}%  median lean {cells.pct(np.nanmedian(res[mm])):+7.1f}% | final {b[1]:6.1f}% lean {b[3]:+6.1f}%")
pts = np.isin(D.seg, (1, 2, 3)) & np.isfinite(F)
stat = np.array([next((x["stat"] for x in D.d["fams"][r["type"]] if x["fam"] == fm), "") for r, fm in zip(D.rows, fam)], object)
tab("by the family's stat, copies with points (every sale)", stat, pts)
tab("by the family's stat, copies with points (gaps)", stat, pts & gap)
ratio = np.log10(c60 / B)       # mesos per expected point against the clean price
rb = np.array(["%+.1f" % x if np.isfinite(x) else "nan" for x in np.clip(np.floor(ratio * 2) / 2, -3, 2)], object)
order = ["%+.1f" % x for x in np.arange(-3, 2.5, 0.5)]
for st in ("WATK", "MATK", "STR", "DEX", "INT", "LUK", "WDEF", "MDEF", "HP", "MP", "ACC", "EVA", "SPD", "JMP"):
    if (pts & (stat == st)).sum() >= 30:
        tab(f"{st}: by log10(scroll mesos per expected point / clean price)", rb, pts & (stat == st), order)
for seg in (1, 2, 3):
    tab(f"seg {D.segs[seg]}: by scroll cost per point / clean price", rb, pts & (D.seg == seg), order)
lv = np.array([lvl.get(r["item"]) or 0 for r in D.rows])
lb = np.array(["lvl %3d-%3d" % (x // 20 * 20, x // 20 * 20 + 19) for x in lv], object)
tab("by required level, copies with points", lb, pts, sorted(set(lb)))
pickle.dump(dict(E=E, m=m, fam=fam, stat=stat, c60=c60, lv=lv, P=P, G=G), open(S + "/diag.pkl", "wb"))
