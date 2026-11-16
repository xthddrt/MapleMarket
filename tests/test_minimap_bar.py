"""room_crawler.on_minimap_bar: where a click would land on the minimap: the collapsed one's title bar at the top left,
or, pinned (config "minimap_pinned"), its open panel at the bottom right (owner, 2026-11-15: ch5 FM1's top-left shop at
(195, 15) was skipped as under the title bar while the minimap was pinned at the bottom right).

    python tests/test_minimap_bar.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402

checks = []
saved = rc.PINNED
try:
    rc.PINNED = True
    checks.append(("pinned: ChaseBank's sign at (195, 15) is clickable; the panel at (1250, 650) isn't; (1230, 500) is",
                   (rc.on_minimap_bar(195, 15), rc.on_minimap_bar(1250, 650), rc.on_minimap_bar(1230, 500)),
                   (False, True, False)))
    rc.PINNED = False
    checks.append(("collapsed: the title bar at the top left isn't clickable; (195, 30) and the bottom right are",
                   (rc.on_minimap_bar(195, 15), rc.on_minimap_bar(195, 30), rc.on_minimap_bar(1250, 650)),
                   (True, False, False)))
finally:
    rc.PINNED = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
