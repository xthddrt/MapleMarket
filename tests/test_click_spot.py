"""room_crawler.click_spot: the first double-click on a sign and the retry land on different spots (owner, 2026-11-17,
ch31 FM3: a balloon at the top of the screen, coins (424, 25), board (464, 3) under the top bar, opened its neighbour
Coruscant's booth twice because both tries were on its coins).

    python tests/test_click_spot.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402

W, bar = 1366, rc.TOP_BAR_H
checks = [
    ("board in the clear: board first, coins again",
     (rc.click_spot((300, 45), (340, 23 + bar), W), rc.click_spot((300, 45), (340, 23 + bar), W, again=True)),
     ((340, 23 + bar), (300, 45))),
    ("ch31 FM3: board under the top bar: coins first, its column below the bar again",
     (rc.click_spot((424, 25), (464, 3), W), rc.click_spot((424, 25), (464, 3), W, again=True)),
     ((424, 25), (464, bar))),
    ("no board known: coins both times", (rc.click_spot((424, 25), None, W), rc.click_spot((424, 25), None, W, True)),
     ((424, 25), (424, 25))),
    ("board off the right edge: coins both times",
     (rc.click_spot((1340, 25), (1380, 3), W), rc.click_spot((1340, 25), (1380, 3), W, True)),
     ((1340, 25), (1340, 25))),
]

# a balloon's tail tip at the top edge (ch39 FM7, 2026-11-17: x 368-374 in row 0, narrowing): its middle
import numpy as np  # noqa: E402
sky = np.full((20, 60, 3), 230, np.uint8)
tip = sky.copy()
for row, (a, b) in enumerate([(28, 34), (29, 33), (30, 32)]):   # (the outline, dark, around a lighter inside)
    tip[row, a] = tip[row, b] = 0
    tip[row, a + 1:b] = 150
checks.append(("the tip's middle, found 2 px off the server's point; none seen: the point itself",
               (rc.tip_x(tip, 29), rc.tip_x(sky, 29)), (31, 29)))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
