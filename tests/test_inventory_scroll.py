"""A listing past the tab's first page (owner, 2026-12-03: Brahma's Deco tab holds over 30 NX): store.show_slot scrolls
the tab so the slot's row is the page's last, checks the page against the game server's slots, and scrolls again from
the top if it doesn't match. And a stopped runner's keys: tools/stop_runner.py finds the runner's own display."""
import os
import subprocess
import time
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

import shop_reader as sr  # noqa: E402

checks = []
wheels = []
store.wheel_rows = lambda hwnd, anchor, n: wheels.append(n)
store.TAB_ROW[0] = 0
show = lambda slot: store.show_slot(None, (0, 0), slot)
checks.append(("slot 29 (first page): no wheel", (show(29), list(wheels)), (29, [])))
checks.append(("slot 31: one row down, the 2nd place on the page's last row", (show(31), list(wheels), store.TAB_ROW[0]),
               (26, [1], 1)))
checks.append(("slot 32 next: no wheel (its row shown)", (show(32), list(wheels)), (27, [1])))
checks.append(("slot 2 next: back up a row", (show(2), list(wheels), store.TAB_ROW[0]), (2, [1, -1], 0)))
checks.append(("slot 47: 4 rows down", (show(47), list(wheels)), (27, [1, -1, 4])))
checks.append(("a tab clicked opens at its top", (store.click_tab.__code__.co_names.count("TAB_ROW") > 0), True))
checks.append(("no screen look after a scroll (owner: the packet data says where items are)",
               "grab" in store.show_slot.__code__.co_names or hasattr(store, "page_is"), False))

# park: anywhere on the bottom bar below the cursor (owner, 2026-12-03)
moves = []
sr.client_rect = lambda hwnd: (100, 50, 1366, 768)
sr.move_mouse = lambda x, y: moves.append((x - 100, y - 50))
for cx in (0, 300, 600, 1300):
    sr.gio.cursor_pos = lambda cx=cx: (100 + cx, 300)
    for _ in range(50):
        store.park(None)
x0, x1, y0, y1 = store.PARK_BAR
checks.append(("park: every point on the bar from the name to the EXP gauge",
               all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in moves), True))
checks.append(("park: below the cursor, give or take 40 px (cursor at x 600)",
               all(560 <= x <= 640 for x, _ in moves[100:150]), True))
checks.append(("park: not one spot", len(set(moves)) > 50, True))
src = open(store.__file__, encoding="utf-8").read()
checks.append(("the client's put message's tab and slot checked", "(TAB_NO[e[\"tab\"]], e[\"slot\"] + 1)" in src, True))
checks.append(("a listing's tab change wheels the tab to its top (owner, 2026-12-06: \"Always scroll to top\")",
               "wheel_rows(hwnd, inv, -TAB_TOP_NOTCHES)" in src, True))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import stop_runner  # noqa: E402
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"], env=dict(os.environ, MM_DISPLAY=":8"))
time.sleep(0.5)   # (its own environment once it has started)
try:
    checks.append(("stop_runner: a runner's display from its own MM_DISPLAY", stop_runner._display_of(p.pid), ":8"))
finally:
    p.kill()

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
