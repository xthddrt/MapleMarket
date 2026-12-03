"""One fair formula for every item (owner, 2026-12-01: "i want equipment and nx and scrolls and etc to all have the exact
same fair price formula ... see what formulation best gets fair price for all items meso weighted in terms of miss metric.
for all our entire quote and sales history ... as good if not slightly better than the formulation that is currently
used live").

The items' half (everything the Fair tab prices; equipment copies are equip_points.py's): the live lean build
(research/lean/fair.py) run from the start on central.db with fairmodel.raw_fair hooked. At every 15-minute tick of every
item the hook keeps the PARTS every candidate formula is made of, from the sales and the asks live's own build hands it:
    S5   the weighted middle of the last 20 sales, each weighing half as much every 5 sales back (equipment's today)
    Sa   the same with the Fair tab's half-life: H = max(5, a tenth of the sales in the 24 h before), its last max(6 H, 20)
    the asks (each listing's latest reading, read under 6 h before and still up, as live): how many, their 10th
    percentile; and, per S, how many are at most 10 x S and the 10th percentile of those
and live's own raw fair (to score live's smoothed fair, the bar). parts.pkl: per item its ticks, parts, sales, mesos.

    systemd-run --user --scope -p MemoryMax=3G .venv-research/bin/python items_hook.py <central.db> <lean state.db for its scan chain> <outdir>
"""
import os
import pickle
import sqlite3
import sys
import time

import numpy as np

LEAN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lean")   # (this checkout's: live = its fair model)
sys.path.insert(0, LEAN)
import fairmodel as M  # noqa: E402
import fair as F  # noqa: E402

PARTS = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2", "U3n", "U3", "B3n", "B3", "B5n", "B5", "c1", "c2", "A20", "live")
PURE = (0.5, 1.0, 2.0)   # (a simpler S: every sale weighing half as much every PURE days of age, nothing else; its last 3,000)
TAUS = (2.0, 4.0, 1.0)   # (the stalled-fair test, 2026-12-01: Sa's sales also fading by age, half every TAU days; Sr7: only the last 7 days' sales when 3+)
STORE = {}
_orig = M.raw_fair
_checked = [0]
DROP = 1.0   # log10(10): an ask over 10 x S dropped (equipment's ASK_MAX)


def pct10(x):
    """numpy.percentile(x, 10) of sorted x (NaN when empty)."""
    if not len(x):
        return np.nan
    pos = M.ASK_Q * (len(x) - 1); a = int(pos)
    return x[a] + (x[min(a + 1, len(x) - 1)] - x[a]) * (pos - a)


def far(x, S):
    """The asks kept by the far-ask filters (score_far.py: an ask over K x S, or outside S / K .. S x K, left out instead of
    held): (how many, 10th percentile) for: up to 3 x S; within S / 3 .. 3 x S; within S / 5 .. 5 x S (x sorted logs)."""
    l3, l5 = np.log10(3.0), np.log10(5.0)
    u3 = int(np.searchsorted(x, S + l3, side="right")); a3 = int(np.searchsorted(x, S - l3, side="left"))
    a5, u5 = int(np.searchsorted(x, S - l5, side="left")), int(np.searchsorted(x, S + l5, side="right"))
    return u3, pct10(x[:u3]), u3 - a3, pct10(x[a3:u3]), u5 - a5, pct10(x[a5:u5]), \
        (x[0] if len(x) else np.nan), (x[1] if len(x) > 1 else np.nan), \
        (np.nan if not len(x) else x[int(0.2 * (len(x) - 1))] + (x[min(int(0.2 * (len(x) - 1)) + 1, len(x) - 1)] - x[int(0.2 * (len(x) - 1))]) * (0.2 * (len(x) - 1) - int(0.2 * (len(x) - 1))))   # (and the 20th-percentile ask)


def parts(ts, lp, qt, qlp, qvu, qid, ticks):
    """[tick][PARTS[:-1]] for one item."""
    out = np.full((len(ticks), len(PARTS) - 1), np.nan); was5 = wasa = None; S5 = Sa = None
    for i, t in enumerate(ticks):
        k = int(np.searchsorted(ts, t, side="left"))
        if k == 0:
            continue
        n5 = min(k, 20)
        if (k, n5) != was5:
            S5 = M._wmed(lp[k - n5:k], 0.5 ** (np.arange(n5)[::-1] / 5.0)); was5 = (k, n5)
        H = max(M.HALF_LIFE_MIN, M.HALF_LIFE_SHARE * (k - int(np.searchsorted(ts, t - M.S_DAY, side="left"))))
        na = int(min(k, max(6 * H, M.N_SALES)))
        if (k, na, H) != wasa:
            Sa = M._wmed(lp[k - na:k], 0.5 ** (np.arange(na)[::-1] / H)); wasa = (k, na, H)
        wc = 0.5 ** (np.arange(na)[::-1] / H); age = t - ts[k - na:k]
        St = [M._wmed(lp[k - na:k], wc * 0.5 ** (age / tau)) for tau in TAUS]
        r7 = age <= 7.0
        Sr7 = M._wmed(lp[k - na:k][r7], wc[r7]) if r7.sum() >= 3 else Sa
        lo, hi = np.searchsorted(qt, t - M.AGE_CAP, side="right"), np.searchsorted(qt, t, side="left")
        x = np.zeros(0)
        if hi > lo:
            lin = qid[lo:hi][::-1]
            _, first = np.unique(lin, return_index=True)
            idx = lo + (hi - lo - 1 - first)
            x = np.sort(qlp[idx[qvu[idx] > t]])
        k5, ka = int(np.searchsorted(x, S5 + DROP, side="right")), int(np.searchsorted(x, Sa + DROP, side="right"))
        k0 = max(0, k - 3000); ag = t - ts[k0:k]
        Sp = [M._wmed(lp[k0:k], 0.5 ** (ag / tau)) for tau in PURE]
        out[i] = (S5, Sa, len(x), pct10(x), k5, pct10(x[:k5]), ka, pct10(x[:ka]), St[0], St[1], Sr7, St[2], lp[k - 1], float(np.median(lp[max(0, k - 3):k])), *Sp, *far(x, Sa))
    return out


def raw_fair(ts, lp, qt, qlp, qvu, qid, ticks, group):
    f = sys._getframe(1).f_locals
    live = _orig(ts, lp, qt, qlp, qvu, qid, ticks, group)
    P = parts(ts, lp, qt, qlp, qvu, qid, ticks)
    if _checked[0] < 300:   # (the parts rebuild live's raw where live's formula applies: Sa, 3+ asks, 0.8 / 0.2, clamped)
        ok = (P[:, 2] >= M.MIN_ASKS) & (group not in M.HL_SCALE_GROUP)   # (an equipment item's H is twice: not checked)
        far = np.abs(np.nan_to_num(P[:, 3]) - P[:, 1]) > M.ASK_FAR   # (fair.VERSION 5: an ask 5 x off ignored)
        want = np.where(far, P[:, 1], (1 - M.ASK_W) * P[:, 1] + M.ASK_W * P[:, 3])
        assert np.allclose(live[ok], want[ok], atol=1e-9, equal_nan=True), f["item"]
        _checked[0] += 1
    d = STORE.setdefault(f["item"], {"group": group, "ticks": [], "P": []})
    d["ticks"].append(np.asarray(ticks, float)); d["P"].append(np.c_[P, live].astype(np.float32))
    d["ts"], d["lp"], d["mesos"] = ts, lp, f["mesos"]
    return live


if __name__ == "__main__":
    db, lean_state, outdir = sys.argv[1:4]
    os.makedirs(outdir, exist_ok=True)
    seed = dict(sqlite3.connect(f"file:{lean_state}?mode=ro", uri=True).execute("SELECT scan, pred FROM pred").fetchall())
    F.M.raw_fair = raw_fair
    t0 = time.time()
    F.run(db, os.path.join(outdir, "state"), os.path.join(outdir, "out"), eq=None, whole=True, pred_seed=seed,
          log=lambda s: print(f"[{time.time() - t0:6.0f} s] {s}", flush=True))
    print(f"lean build done in {time.time() - t0:.0f} s; parts checked against live's raw on {_checked[0]} calls", flush=True)
    res = {}
    for item, d in STORE.items():
        tk = np.concatenate(d["ticks"]); P = np.concatenate(d["P"])
        assert np.all(np.diff(tk) > 0), item
        L, T = M.smooth(P[:, -1].astype(float))   # (live's smoothing, from the item's first tick: its fair to the number)
        res[item] = {"group": d["group"], "tk": tk, "P": P, "L": L.astype(np.float32), "T": T.astype(np.float32), "ts": d["ts"], "lp": d["lp"], "mesos": d["mesos"]}
    pickle.dump(res, open(os.path.join(outdir, "parts.pkl"), "wb"))
    print(f"{len(res)} items saved", flush=True)
