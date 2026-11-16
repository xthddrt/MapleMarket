"""When does a clean copy's unusual roll carry the scroll ladder's value? The option-value model (ov.py) against
equip_value's per-point factors, by how much the item is scrolled.

    python research/equip_scrolled/rolls.py data.pkl

The item's scrolled share at a sale: of its sales seen strictly before, the fraction with used slots (>= 10 earlier
sales, else unknown). Found 2026-11-16: copies with used slots: the option model everywhere; clean unusual rolls: the
option model on items with a share of 0.15-0.2 or more, the old factors below that ("switch at share" lines).
"""
import bisect
import collections
import math
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402

d = pickle.load(open(sys.argv[1], "rb"))
typ, rows = d["typ"], d["rows"]
by = collections.defaultdict(list)
for r in sorted(rows, key=lambda r: r["t"]):
    by[r["item"]].append((r["t"], r["L"] < r["N"]))


def share(r):
    h = by[r["item"]]
    n = bisect.bisect_left(h, (r["t"], False))
    return sum(u for _, u in h[:n]) / n if n >= 10 else math.nan


for label, sel in (("copies with used slots", [r for r in rows if r["L"] < r["N"]]),
                   ("clean, unusual roll", [r for r in rows if r["L"] == r["N"] and not r["typical"]])):
    pr = ov.Pairs(d, sel)
    p = pr.value(ov.Q, ov.KAPPA)
    y = np.log10([r["price"] for r in sel])
    w = np.array([r["price"] for r in sel], float)
    alt = np.log10(pr.B) + np.array([ov.ev_roll(r, typ[r["item"]]) for r in sel])
    sh = np.array([share(r) for r in sel])
    ok = np.isfinite(p)
    print(label)
    for a, b in ((0, 0.02), (0.02, 0.05), (0.05, 0.1), (0.1, 0.2), (0.2, 0.4), (0.4, 1.01)):
        m = ok & (sh >= a) & (sh < b)
        if m.sum() >= 5:
            print(f"   earlier share {a:.2f}-{b:.2f}: n {m.sum():5d} {w[m].sum() / w[ok].sum():4.0%} of mesos | option model wtd "
                  f"{ov.wmiss(y, p, w, m):6.1f}% median {ov.pct(np.median(np.abs(y - p)[m])):6.1f}% bias "
                  f"{ov.pct(np.average((y - p)[m], weights=w[m])):+6.1f}% | old factors wtd {ov.wmiss(y, alt, w, m):7.1f}% median "
                  f"{ov.pct(np.median(np.abs(y - alt)[m])):6.1f}%")
    m = ok & ~np.isfinite(sh)
    print(f"   under 10 earlier sales: n {m.sum()} | option wtd {ov.wmiss(y, p, w, m):.1f}% | old wtd {ov.wmiss(y, alt, w, m):.1f}%")
    for cut in (0.05, 0.1, 0.15, 0.2, 0.3):
        mix = np.where(np.nan_to_num(sh, nan=1.0) >= cut, p, alt)
        print(f"   switch at share {cut}: wtd {ov.wmiss(y, mix, w, ok):.1f}%  median {ov.pct(np.median(np.abs(y - mix)[ok])):.1f}%")
