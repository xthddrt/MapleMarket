"""The signs after the 2026-12-09 game update, which draws every sign's coins 6 px further right (room_crawler's
coin-relative constants moved by 6): a yellow booth, whose coins the coin template misses (0.65), is found once, by its
counter, standing for its coins' point (with the old 8 px it stood 6 px left of them, didn't match its owner's place and
was opened twice: 27 times on :6, 13:53-14:38); a balloon whose coins are 92 px off the left edge shows nothing and isn't
clicked (8 clicks for nothing each visit to FM1 on 4 channels), one at 88 is.

    python tests/test_signs_20261209.py      ends with FAILURES: n
"""
import os
import sys

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import room_crawler as rc  # noqa: E402

frame = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "yellow_booth_20261209.png"))   # (:6, 14:40, its top-left 130, 0)
points = rc.find_shops(frame)
SHAPE = (768, 1366, 3)
checks = [
    ("a yellow booth: one shop, found by its counter", points, [(115, 118)]),
    ("... standing for its coins' point (77, 43), within a pixel", rc.STANDS_FOR.get((115, 118)), (77, 44)),
    ("a balloon 92 px off the left edge: nothing shows, not clicked", rc.edge_click((-92, 483), SHAPE, kind="balloon"), None),
    ("... one 88 px off: clicked at the edge, its board's height", rc.edge_click((-88, 486), SHAPE, kind="balloon"),
     (1, 469)),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
