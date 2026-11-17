# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, tl, numpy as np, std
T = std.load("sales"); g = std.groups(T); pct = std.pct
out = pickle.load(open("ex4_out.pkl", "rb"))
print("lam grid: fair = W + lam (V - W), per (level, cont): slots left pw/med/lean ; clean unusual pw/med/lean; NC pw/med")
for key in (("mix", "mix"), ("one", "one"), ("one", "mix"), ("li", "li"), ("one", "li")):
    o = out[key]
    W, V = 10 ** o["W"], 10 ** o["V"]
    for lam in (0.0, 0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0):
        Fm = np.log10(W + lam * (V - W))
        s3, s1, sn, s4 = (std.score(T, Fm, g[k]) for k in ("slots left", "clean unusual", "NC", "no points"))
        print(f"  {key} lam {lam:.1f}: slots left {s3['pw']:5.1f} {s3['med']:5.1f} {s3['lean']:+6.1f} {s3['lean_med']:+6.1f} | clean unusual {s1['pw']:5.1f} {s1['med']:5.1f} {s1['lean']:+6.1f} {s1['lean_med']:+6.1f} | no pts {s4['pw']:5.1f} {s4['med']:5.1f} | NC {sn['pw']:5.1f} {sn['med']:5.1f}")
# slots left in detail at level one / cont one
o = out[("one", "one")]
W, V = 10 ** o["W"], 10 ** o["V"]
sl = g["slots left"]
prem = (V - W) / W
print("\nslots left (level one, cont one): premium V/W - 1 quantiles", np.round(np.nanpercentile(prem[sl], [10, 25, 50, 75, 90]), 2))
pos = sl & (prem > 0.05)
lam_i = (T.price - W) / (V - W)
print("copies with premium > 5%:", pos.sum(), "of", sl.sum(), " implied lam quartiles", np.round(np.nanpercentile(lam_i[pos], [10, 25, 50, 75, 90]), 2))
print("by slots left L: n, mesos share, implied lam median, sold/W median, sold/V median")
for L in range(1, 8):
    mk = pos & (T.L == L)
    if mk.sum() >= 5:
        print(f"   L {L}: n {mk.sum():4d} {T.price[mk].sum() / T.price[sl].sum():5.1%} lam {np.median(lam_i[mk]):5.2f}  sold/W {np.median(T.price[mk] / W[mk]):5.2f} sold/V {np.median(T.price[mk] / V[mk]):5.2f} V/W {np.median(V[mk] / W[mk]):5.2f}")
print("by premium size V/W:")
for lo, hi in ((1.0, 1.05), (1.05, 1.3), (1.3, 2), (2, 4), (4, 10), (10, 1e9)):
    mk = sl & (V / W >= lo) & (V / W < hi)
    if mk.sum() >= 5:
        print(f"   V/W {lo}-{hi}: n {mk.sum():4d} {T.price[mk].sum() / T.price[sl].sum():5.1%} sold/W {np.median(T.price[mk] / W[mk]):5.2f} sold/V {np.median(T.price[mk] / V[mk]):5.2f}  pw: sold/W {10 ** np.average((T.y - o['W'])[mk], weights=T.price[mk]):5.2f} sold/V {10 ** np.average((T.y - o['V'])[mk], weights=T.price[mk]):5.2f}")
print("\nworst slots-left at level one/cont one, lam 1:")
std.worst(T, o["fair"], sl, 25)
