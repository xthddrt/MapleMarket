"""A sign cut off at the left edge (owner, 2026-11-15, FM4: "the clicker was just a little too right"): its sliver is
x 0-3, so its double-click lands at x 1, both presses (the cursor's usual 3-px margin from the window's edge moved it
to x 3-5). Offline: the window and the cursor are faked.

    python tests/test_edge_click.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402

checks, presses = [], []
cur = {"at": (500, 500)}
saved = (sr.client_rect, sr.gio.cursor_pos, sr.gio.set_cursor_pos, sr.press, sr.time.sleep, sr.GAME_HWND, sr.random.random)
sr.client_rect = lambda h: (1000, 200, 1366, 768)
sr.gio.cursor_pos = lambda: cur["at"]
sr.gio.set_cursor_pos = lambda x, y: cur.__setitem__("at", (x, y))
sr.press = lambda: presses.append(cur["at"])
sr.time.sleep = lambda s: None
sr.GAME_HWND = 1
sr.random.random = lambda: 0.0   # (the second press always drifts)
try:
    sr.click(1, 1, 485, double=True, jitter_x=0, margin=1)
    checks.append(("the edge sign's double-click: both presses at x 1", [x - 1000 for x, _ in presses], [1, 1]))
    presses.clear()
    sr.click(1, 1, 485, double=True, jitter_x=0)
    checks.append(("any other click keeps the 3-px margin", [x - 1000 for x, _ in presses][0], 3))
finally:
    (sr.client_rect, sr.gio.cursor_pos, sr.gio.set_cursor_pos, sr.press, sr.time.sleep, sr.GAME_HWND,
     sr.random.random) = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
