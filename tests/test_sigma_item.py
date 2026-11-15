"""fair_simple sigma: the item's own sales, both sides (owner, 2026-11-15: "std should be by item only. and it should
look at both sides"). Needs numpy/pandas/scipy (the research venv).

    /home/bob/venvs/research/bin/python tests/test_sigma_item.py      ends with FAILURES: n
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "fairprice"))
import fair_simple as FS  # noqa: E402

checks = []
rng = np.random.default_rng(1)
z = rng.normal(0, 0.05, 20_000)
checks.append(("a normal spread of sd 0.05 around fair: sigma 0.05", abs(FS.item_sigma(z) - 0.05) < 0.002, True))
checks.append(("the same spread with fair 10% under every sale (all sales above fair): still 0.05, not ~0 or below",
               (abs(FS.item_sigma(z - 0.2) - 0.05) < 0.002, bool(np.percentile(z - 0.2, 84) < 0)), (True, True)))
checks.append(("both sides: a long tail of cheap sales widens it", FS.item_sigma(np.r_[z, np.full(8000, 0.3)]) > 0.06, True))
checks.append(("the item's own from MIN_ITEM_SALES (= buy_rule.MIN_SALES) sales", FS.MIN_ITEM_SALES, 10))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
