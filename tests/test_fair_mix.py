"""fair_simple's raw fair: (1 - w) S + w A, w by group (owner, 2026-11-15: "NX 80% A, scrolls 50%"; other items 0.6).
Needs numpy/pandas/scipy (the research venv).

    /home/bob/venvs/research/bin/python tests/test_fair_mix.py      ends with FAILURES: n
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "fairprice"))
import fair_simple as FS  # noqa: E402

checks = [("the weights", (FS.ASK_W_GROUP, FS.ASK_W, FS.N_SALES, FS.ASK_Q), ({"stat scroll": 0.5, "NX": 0.8}, 0.6, 20, 0.10))]
# 3 sales at 10,000 (log 4) and 3 live asks at 1,000 (log 3), all before t = 1
st = {"ts": np.array([0.1, 0.2, 0.3]), "lp": np.full(3, 4.0), "u": np.ones(3),
      "qt": np.array([0.9, 0.9, 0.9]), "qlp": np.full(3, 3.0), "qvu": np.full(3, np.inf), "qlin": np.array([0, 1, 2])}
m = FS.FairModel({}, None)
got = tuple(round(float(m._fair(st, np.array([1.0]), w)[0]), 6) for w in (0.8, 0.5, None))
checks.append(("raw fair: NX 0.2 x 4 + 0.8 x 3, a scroll 0.5 / 0.5, another item 0.4 / 0.6", got, (3.2, 3.5, 3.4)))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
