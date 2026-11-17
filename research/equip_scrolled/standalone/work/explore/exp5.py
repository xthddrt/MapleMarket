# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from common import *
ft = pickle.load(open(S + "/feat.pkl", "rb")); g0 = pickle.load(open(S + "/diag.pkl", "rb"))
Ed, stat, m = g0["E"], g0["stat"], g0["m"]
P = final(F)
typ, fams = D.d["typ"], D.d["fams"]
N = np.array([r["N"] for r in D.rows]); Lf = np.array([r["L"] for r in D.rows])
nst = np.array([sum(r["final"].get(f["stat"], 0) != typ[r["item"]].get(f["stat"], 0) for f in {f["stat"]: f for f in fams[r["type"]]}.values()) for r in D.rows])
frac = Ed / (2 * N)                      # points against the perfect 60% copy
used = N - Lf
per = np.where(used > 0, Ed / np.maximum(used, 1), np.nan)     # points per used slot
grp = np.array([{"WATK": "WATK", "MATK": "MATK", "STR": "main", "DEX": "main", "INT": "main", "LUK": "main", "WDEF": "WDEF"}.get(s, "other") for s in stat], object)
def tab(title, key, mask, order=None):
    print(f"\n{title}")
    for k in (order or sorted(set(key[mask]))):
        mm = mask & (key == k) & np.isfinite(F)
        if mm.sum() < 10: continue
        a, b = D.score(F, mm), D.score(P, mm)
        print(f"  {str(k):22s} n {mm.sum():4d} mesos {D.w[mm].sum()/D.w[mask].sum():5.1%} | formula miss {a[1]:6.1f}% lean {a[3]:+6.1f}% median {cells.pct(np.median((D.y-F)[mm])):+6.1f}% | final miss {b[1]:6.1f}% lean {b[3]:+6.1f}%")
def bins(x, edges, fmt="%g"):
    out = np.array(["nan"] * D.n, object)
    for a, b in zip(edges[:-1], edges[1:]):
        out[(x >= a) & (x < b)] = f"{fmt % a}..{fmt % b}"
    return out, [f"{fmt % a}..{fmt % b}" for a, b in zip(edges[:-1], edges[1:])]
for seg in (2, 3):
    mk = gap & (D.seg == seg)
    print(f"\n===== {D.segs[seg]}, the gaps (formula-priced): {mk.sum()} sales")
    tab("by stat group", grp, mk)
    tab("stats with points", nst, mk)
    k, o = bins(frac, [-9, 0, 0.25, 0.5, 0.75, 1.0, 9]); tab("points / perfect 60% copy", k, mk, o)
    k, o = bins(per, [-9, 0, 0.5, 1.0, 1.5, 2.0, 3, 99]); tab("points per used slot", k, mk, o)
    if seg == 3:
        k, o = bins(Lf / N, [0, 0.26, 0.51, 0.76, 1.0]); tab("slots left / slots", k, mk, o)
    k, o = bins(np.log10(m / 10 ** X.b), [-9, -1, 0, 1, 9]); tab("log10 ladder / clean price", k, mk, o)
    k, o = bins(ft["nscr"] / (ft["nall"] + 10), [0, 0.02, 0.1, 0.2, 1.01]); tab("item's scrolled share", k, mk, o)
    k, o = bins(np.array([len(X.nb.get(i, [])) for i in range(D.n)]), [0, 1, 3, 10, 9999]); tab("nearby earlier sales", k, mk, o)
