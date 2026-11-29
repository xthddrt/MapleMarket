"""SOLD ITEMS after a full listing (owner, 2026-11-29: "always click the sold item green button at the top after each
full listing"): the panel's corner found beside the store; the button clicked only when the panel isn't shown (it
toggles: a second click would close it), inside the button. Offline (frames made from the template).

    python tests/test_sold_panel.py      ends with FAILURES: n
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []
A = (562, 213)
rng = np.random.default_rng(1)
closed = rng.integers(0, 255, (768, 1366, 3), dtype=np.uint8)
shown = closed.copy()
th, tw = store.SOLD_PANEL.shape[:2]
x, y = A[0] + store.SOLD_PANEL_AT[0], A[1] + store.SOLD_PANEL_AT[1]
shown[y:y + th, x:x + tw] = store.SOLD_PANEL
checks.append(("the panel beside the store: shown", store.sold_shown(shown, A), True))
checks.append(("no panel: not shown", store.sold_shown(closed, A), False))


waits = []


def run(frames):
    clicks, seq = [], list(frames)
    saved = (sr.grab, sr.find_anchor, sr.click, sr.move_mouse, sr.client_rect, store.time.sleep)
    sr.grab = lambda h: seq.pop(0) if len(seq) > 1 else seq[0]
    sr.find_anchor = lambda f: A
    sr.click = lambda h, x, y, jitter_x=0, jitter_y=0: clicks.append((x - A[0], y - A[1], jitter_x, jitter_y))
    sr.move_mouse = lambda x, y: clicks.append(("rest", x - 4 - A[0], y - 30 - A[1]))
    sr.client_rect = lambda h: (4, 30, 1366, 768)
    store.time.sleep = lambda s: waits.append(s)
    try:
        return store.show_sold(None, log=lambda *a: None), clicks
    finally:
        sr.grab, sr.find_anchor, sr.click, sr.move_mouse, sr.client_rect, store.time.sleep = saved


checks.append(("shown already: no click", run([shown]), (True, [])))
ok, clicks = run([closed, closed, shown])
checks.append(("not shown: one click on SOLD ITEMS, then shown", (ok, sum(c[0] != "rest" for c in clicks)), (True, 1)))
checks.append(("... a look of 0.7-1.3 s first", 0.7 <= waits[0] <= 1.3, True))
_, rx, ry = clicks[1]
checks.append(("... then the hand rests in the store's chat log (x 95..363, y 97..307), off the list and scroll bar",
               (clicks[1][0], 95 < rx < 363 and 97 < ry < 307), ("rest", True)))
bx, by, jx, jy = clicks[0]
checks.append(("... every point of its range inside the button (x 4..79, y 1..14)",
               (4 <= bx - jx and bx + jx <= 79 and 1 <= by - jy and by + jy <= 14), True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
