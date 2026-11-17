# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Finished copies: the item's own ladder as a LINE (level and growth) through its other finished copies, against the
level alone; and where the copies without identical ones still miss."""
from anchor_v3 import *
idm = np.isfinite(T.ref_ident)
fin = gp["finished"]
E = s["E"]
def line_fit(n0=3.0, causal=False, clip=0.4, min_spread=1.0):
    out = pred0.copy()
    by = collections.defaultdict(list)
    for i in np.where(kind == "F")[0]: by[group[i]].append(i)
    for g, rows in by.items():
        rows = np.array(rows)
        if len(rows) < 2: continue
        allow = (T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :]) & np.isfinite(v[rows])[None, :]
        if causal: allow &= T.t[rows][None, :] < T.t[rows][:, None]
        n = allow.sum(1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(np.where(allow, v[rows][None, :], np.nan), 1)
            vv = np.clip(np.where(np.isfinite(v[rows]), v[rows], 0)[None, :], (med - clip)[:, None], (med + clip)[:, None])
            a = allow.astype(float); x_ = E[rows][None, :]
            Sx, Sy, Sxx, Sxy = (a * x_).sum(1), (a * vv).sum(1), (a * x_ * x_).sum(1), (a * x_ * vv).sum(1)
            var = Sxx / np.maximum(n, 1) - (Sx / np.maximum(n, 1)) ** 2
            slope = np.where(var >= min_spread, (Sxy / np.maximum(n, 1) - Sx * Sy / np.maximum(n, 1) ** 2) / np.maximum(var, 1e-9), 0)
            slope = np.clip(slope, -0.05, 0.05) * n / (n + 2 * n0)
            pred_v = med + slope * (E[rows] - Sx / np.maximum(n, 1))
            new = np.log10(s["u0"][rows] + 10 ** (n / (n + n0) * pred_v) * lad[rows])
        has = (n > 0) & (E[rows] >= 0.5) & np.isfinite(new)
        out[rows] = np.where(has, new, out[rows])
    return out
print("finished copies with identical ones: price-weighted / each equal / typical")
f = lambda p, m=fin & idm: "{pw:5.1f} / {eq:5.1f} / {med:5.1f}".format(**std.score(T, p, m))
print("  target", f(T.ref_ident), "| ledger alone", f(pred0))
for c in (False, True):
    print(f"  {'earlier sales only' if c else 'every other copy'}: level only n0 3: {f(anchored(3.0, c)[0])} | line n0 3: {f(line_fit(3.0, c))} | line n0 1: {f(line_fit(1.0, c))} | line n0 6: {f(line_fit(6.0, c))}")
    print(f"     without identical ones: level n0 3: {f(anchored(3.0, c)[0], fin & ~idm)} | line n0 3: {f(line_fit(3.0, c), fin & ~idm)} | ledger alone {f(pred0, fin & ~idm)}")
# the copies without identical ones: where the error sits (causal, n0 3)
A3, cnt = anchored(3.0, True)
gapm = gp["NC"] & ~idm
res = np.abs(y - A3)
err = np.where(gapm, P * res, 0)
print("\ncopies without identical ones, earlier sales only: by how many earlier other copies of the same kind the item had")
for lo, hi in ((0, 0), (1, 2), (3, 9), (10, 49), (50, 9999)):
    m = gapm & (cnt >= lo) & (cnt <= hi)
    a_, b_, c_ = std.score(T, A3, m), std.score(T, pred0, m), std.score(T, nudged(tree, causal=True), m)
    print(f"   {lo:3d}-{hi:<5d} n {m.sum():5d} mesos {P[m].sum() / P[gapm].sum():5.1%}  ledger + item {a_['pw']:5.1f} / {a_['eq']:5.1f} / {a_['med']:5.1f} | ledger alone {b_['pw']:5.1f} / {b_['eq']:5.1f} / {b_['med']:5.1f} | today (tree + nearby) {c_['pw']:5.1f} / {c_['eq']:5.1f} / {c_['med']:5.1f}")
print("\nthe biggest misses left among them (price x miss):")
std.worst(T, A3, gapm, 22)
