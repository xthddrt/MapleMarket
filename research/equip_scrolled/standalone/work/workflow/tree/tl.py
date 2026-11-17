# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Exploration helper (not a candidate): the repo's tree with the ladder's level taken apart from the continuation."""
import sys, time
HERE = os.path.join(_e, "standalone")
sys.path.insert(0, HERE)
import numpy as np, std
sys.path.insert(0, std.REPO + "/research/equip_scrolled")
sys.path.insert(0, std.REPO + "/research/rooms")
import fundamental as fu


def rows_of(T, idx, u0=None, final=None, L=None, b=None):
    u0 = T.u0_type if u0 is None else u0
    b = T.b if b is None else b
    fin = T.final if final is None else final
    Ls = T.L if L is None else L
    rows = []
    for i in idx:
        scroll = {}
        for fi, fm in enumerate(T.FAMS[T.type[i]]):
            for ti, tr in enumerate(fm["tiers"]):
                if np.isfinite(T.sp[i, fi, ti]):
                    scroll[tr[3]] = float(T.sp[i, fi, ti])
        rows.append({"item": T.item[i], "type": T.type[i], "N": int(T.N[i]), "L": int(Ls[i]),
                     "final": dict(zip(T.STATS, fin[i].tolist())), "scroll": scroll, "_b": 10 ** b[i], "_u0": 10 ** u0[i]})
    return rows


def fund(rows, top="linear", mixed=True, tier="best"):
    m = std.meta()
    return fu.Fund({"typ": m["typ"], "fams": m["FAMS"], "vol": m["vol"]}, rows, top, mixed, tier)


def out_of(T, idx, f, lam=1.0):
    """arrays over all rows of T from a solved Fund (the row's best family)."""
    out = {k: np.full(T.n, np.nan) for k in ("fair", "W", "V", "m", "E", "stat")}
    best = np.full(len(idx), -np.inf)
    val = f.w0 + lam * (f.v - f.w0)
    si = {s: j for j, s in enumerate(T.STATS)}
    for k, i in enumerate(f.ri):
        if val[k] > best[i]:
            best[i] = val[k]
            j = idx[i]
            out["fair"][j], out["W"][j], out["V"][j] = (np.log10(max(v, 1e-9)) for v in (val[k], f.w0[k], f.v[k]))
            out["m"][j], out["E"][j] = f.m[k], f.E0[k]
            out["stat"][j] = si[next(q["stat"] for q in T.FAMS[T.type[j]] if q["fam"] == f.names[k])]
    return out
