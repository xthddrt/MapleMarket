"""Fixes to the fair's trend overshoot (Tania Cloak, 2026-11-24): today's smoother against
    A  cap:   the trend may carry the fair up to raw, never past it (within the next tick); past raw, trend 0 and the
              level smooths back as usual
    B  snap:  raw over 50% away from the forecast fair -> fair = raw, trend 0
    C  trend capped at +-2% a tick
    A+B
each on today's raw (fair_simple as deployed: w 0.2, interpolated 10th pct, thin 0 scrolls/equipment, equipment H x2),
scored on every sale against the fair just before it (refit_groups.score). Before today vs today (the maintenance).
    MM_DB unset: .venv-research/bin/python smooth_fixes.py
"""
import multiprocessing, os, sys, time
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/fairprice")
import refit_groups as RG  # noqa: E402
FS = RG.FS

MODES = ["today", "A cap", "B snap", "C trend cap", "A+B"]
SNAP, TCAP = np.log10(1.5), np.log10(1.02)
TODAY = 2461368.75        # 2026-11-24 00:00 -06:00
WATCH = ("1107063",)      # Tania Cloak
ITEMS = []


def smooth(raw, mode):
    L, T = np.empty(len(raw)), np.empty(len(raw))
    lv, tr = raw[0], 0.0
    for i, x in enumerate(raw):
        if i:
            e = x - (lv + tr)
            if mode in ("B snap", "A+B") and abs(e) > SNAP:
                lv, tr = x, 0.0
            else:
                lv, tr = lv + tr + FS.ALPHA * e, tr + FS.BETA * FS.ALPHA * e
                if mode == "C trend cap":
                    tr = min(max(tr, -TCAP), TCAP)
                if mode in ("A cap", "A+B") and tr != 0 and (x - lv) * tr <= 0:
                    tr = 0.0                              # the level is past raw in the trend's direction: no more push (it smooths back)
                elif mode in ("A cap", "A+B") and (x - lv - tr) * tr < 0:
                    tr = x - lv                           # the next tick's fair would pass raw: stop at it
        L[i], T[i] = lv, tr
    return L, T


def one(n):
    key, group, a = ITEMS[n]
    ts, lp, mesos = a[0], a[1], a[7]
    ok = (np.arange(len(ts)) >= RG.MIN_PRIOR) & (ts >= RG.T0_EVAL)
    if not ok.any():
        return None
    tk, S, A, n_asks = RG.parts(a[:7])
    thin = 0.0 if group in ("scrolls", "clean equipment") else FS.THIN_BOOK
    s = S[RG.HS.index(2.0 if group == "clean equipment" else 1.0)]
    av = A[RG.QS.index("10")]
    raw = np.where(np.isfinite(av), (1 - FS.ASK_W) * s + FS.ASK_W * av, s + thin)
    first = np.argmax(np.isfinite(raw))
    j = np.searchsorted(tk, ts[ok], side="left") - 1
    good = j >= first
    jj = np.maximum(j, 0)
    miss, peaks = [], {}
    for m in MODES:
        L = np.full(len(tk), np.nan); T = np.full(len(tk), np.nan)
        L[first:], T[first:] = smooth(raw[first:], m)
        fair = L[jj] + T[jj] * (ts[ok] - tk[jj]) / FS.TICK
        miss.append((fair - lp[ok])[good])
        if key in WATCH:
            t = tk >= TODAY
            peaks[m] = float(10 ** np.nanmax(L[t] + T[t]))
    if key in WATCH:
        t = tk >= TODAY
        peaks["raw"] = float(10 ** np.nanmax(raw[t])); peaks["max sale"] = float(10 ** lp[ts >= TODAY].max())
    prev = np.searchsorted(ts, ts[ok], side="left") - 1
    gap_h = ((ts[ok] - ts[np.maximum(prev, 0)]) * 24)[good]
    return group, key, ts[ok][good], mesos[ok][good], np.array(miss, np.float32), gap_h.astype(np.float32), n_asks[jj][good], peaks


if __name__ == "__main__":
    t0 = time.time()
    ITEMS = RG.load()
    print(f"{len(ITEMS)} items, loaded in {time.time() - t0:.0f} s; data to julian day {ITEMS[0][2][6]:.3f}", flush=True)
    with multiprocessing.get_context("fork").Pool(int(os.environ.get("WORKERS", "8"))) as pool:
        res = [r for r in pool.map(one, range(len(ITEMS)), chunksize=8) if r is not None]
    for r in res:
        if r[7]:
            print(r[1], {k: round(v) for k, v in r[7].items()})
    sc = RG.score([r[:7] for r in res], TODAY)
    print(f"scored in {time.time() - t0:.0f} s. miss = mean |fair/sale - 1| over every sale; 'before' 11-17..11-23, 'today' 11-24 (the maintenance)")
    for g in ("scrolls", "NX", "stars", "clean equipment", "others"):
        if g not in sc:
            continue
        s = sc[g]
        print(f"\n== {g}: {s['items']} items, {s['n_train']:,} sales before, {s['n_test']:,} today")
        print(f"   {'':12s} {'miss before':>11s} {'miss today':>10s} {'by mesos':>9s} {'bias':>7s} {'25%+ under':>10s} {'25%+ over':>9s}")
        for c, m in enumerate(MODES):
            r = s["rows"][c]
            print(f"   {m:12s} {r[0]:10.2f}% {r[1]:9.2f}% {r[2]:8.2f}% {r[3]:+6.2f}% {r[5]:9.2f}% {r[6]:8.2f}%" + ("" if not c else f"  ({r[1] - s['rows'][0][1]:+.2f} +- {r[8]:.2f} today)"))
