"""fair_simple's raw fair: the champion, 0.5 S + 0.5 A for every item (owner, 2026-12-01), S each sale once, an EW median
with a half-life in sales of max(5, a tenth of the item's last 24 h's sales); A counted in full within S / 5 .. S x 5 and
ignored outside (owner, 2026-12-01: ".2x to 5x for the fully allowed range"), in fair_simple and in the live lean model
(research/lean/fairmodel.py) alike.
Needs numpy/pandas/scipy (the research venv).

    /home/bob/venvs/research/bin/python tests/test_fair_mix.py      ends with FAILURES: n
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "fairprice"))
import fair_simple as FS  # noqa: E402

checks = [("the constants", (FS.ASK_W_GROUP, FS.ASK_W, FS.N_SALES, FS.ASK_Q, FS.HALF_LIFE_MIN, FS.HALF_LIFE_SHARE, FS.ALPHA),
           ({}, 0.5, 20, 0.10, 5.0, 0.1, 1.0))]
# 3 sales at 10,000 (log 4) and 3 live asks at 7,943 (log 3.9, inside the band), all before t = 1
st = {"ts": np.array([0.1, 0.2, 0.3]), "lp": np.full(3, 4.0), "u": np.ones(3),
      "qt": np.array([0.9, 0.9, 0.9]), "qlp": np.full(3, 3.9), "qvu": np.full(3, np.inf), "qlin": np.array([0, 1, 2])}
m = FS.FairModel({}, None)
got = tuple(round(float(m._fair(st, np.array([1.0]), w)[0]), 6) for w in (0.8, 0.5, None))
checks.append(("raw fair: A's weight 0.8, 0.5, and every item's 0.5 (0.5 x 4 + 0.5 x 3.9)", got, (3.92, 3.95, 3.95)))
# the asks 10x under or 12x over the sales (Gloves Accuracy Scroll: Intermediate, 2026-11-26: its only listings at
# 1.3-1.7M, sales ~120k): ignored, the fair is S; 4x over or under (Soft Chocolate Fondue Scepter's book, ~2x): counted in
# full, 0.5 S + 0.5 A; the live model the same
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "lean"))
import fairmodel  # noqa: E402
for a, want in ((3.0, 4.0), (5.08, 4.0), (4.1, 4.05), (4.6, 4.3), (3.4, 3.7)):
    got_fs = round(float(m._fair(dict(st, qlp=np.full(3, a)), np.array([1.0]))[0]), 6)
    got_live = round(float(fairmodel.raw_fair(st["ts"], st["lp"], st["qt"], np.full(3, a), st["qvu"], st["qlin"], np.array([1.0]), "x")[0]), 6)
    checks.append((f"raw fair with the asks at log {a}: fair_simple, the live model", (got_fs, got_live), (want, want)))
no_asks = {"qt": np.array([]), "qlp": np.array([]), "qvu": np.array([]), "qlin": np.array([], int)}
S_of = lambda ts, lp, u: round(float(m._fair(dict(no_asks, ts=np.array(ts), lp=np.array(lp, float), u=np.array(u, float)),
                                            np.array([max(ts) + 0.01]))[0] - FS.THIN_BOOK), 6)
# ten sales at 1,000 then one seller's 95 units at 100,000 (Overall Armor DEF Scroll: Greater, 2026-11-18): each sale once
checks.append(("S: one sale of 95 units among 11 doesn't take it", S_of([0.1 * i for i in range(11)], [3] * 10 + [5], [1] * 10 + [95]), 3.0))
# 20 older sales at 1,000, then 6 newer at 10,000: the newer ones weigh more (H = 5); a plain median would say 1,000
checks.append(("S: the newer sales lead", S_of([0.01 * i for i in range(26)], [3] * 20 + [4] * 6, [1] * 26), 4.0))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
