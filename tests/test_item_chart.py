"""tools/item_chart.py's offer bars: one per copy (or seller) and price while it is seen again within GAP_S; no server.

    python tests/test_item_chart.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools import item_chart as ic  # noqa: E402

H = 3600
got = ic.runs([(0, 100, "a", False), (20 * H, 100, "a", False), (21 * H, 90, "a", False), (21 * H, 100, "b", True),
               (70 * H, 100, "a", False)])
checks = [("a copy seen again within 30 h is one bar; a new price or another copy is its own; seen after 30 h: a new bar",
           [(r["first"] // H, r["last"] // H, r["price"], r["ours"], r["reads"]) for r in got],
           [(0, 20, 100, False, 2), (21, 21, 90, False, 1), (21, 21, 100, True, 1), (70, 70, 100, False, 1)]),
          ("a variant's name from its key", ic.variant_name('[[["ACC", 3], ["INT", 12]], 0]'), "INT 12, ACC 3, 0 slots left")]
fails = 0
for name, g, want in checks:
    fails += g != want
    print(("ok   " if g == want else "FAIL ") + name + ("" if g == want else f": got {g!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
