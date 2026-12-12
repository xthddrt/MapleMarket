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

# wheel_to_top (owner, 2026-12-12: Counterfeits' Deco tab of 150+ NX left 23 rows down, the old 15-notch burst up left it 8
# down, and every NX pick missed; "the scrolling in put has to be humanized. fast but humanized"): flicks up, a glance
# at the scrollbar after each (here a scrollbar that can't tell 1-2 rows down from the top), till it's at the top
import random  # noqa: E402
_tab = {"row": 0}
_flicks = []
_saved = (sr.gio.wheel_up, store.tab_at_top, store.time.sleep, sr.gio.WINE)
sr.gio.wheel_up = lambda n=1: (_flicks.append(n), _tab.update(row=max(0, _tab["row"] - n)))
store.tab_at_top = lambda hwnd, anchor: _tab["row"] <= 2
store.time.sleep = lambda s: None
_top = []
for actual, believed in ((23, 23), (23, 0), (23, None), (70, None), (2, None), (0, 0), (0, None), (54, 20)):
    for _ in range(30):   # (the flicks' sizes vary)
        _tab["row"], _flicks[:] = actual, []
        store.TAB_ROW[0] = 9
        store.wheel_to_top(None, (0, 0), believed)
        _top.append((actual, believed, _tab["row"], store.TAB_ROW[0], list(_flicks)))
checks.append(("wheel_to_top: at the top from 23 rows down (known, believed 0, not known), 70, 2, 0 and 54 believed 20",
               {(a, b, r, t) for a, b, r, t, _ in _top}, {(a, b, 0, 0) for a, b, *_ in _top}))
checks.append(("... each flick a person's: 3 to 16 notches, or first the rows known and 4-7 more (23 known: one flick of 27-30)",
               (all(3 <= n <= 16 or (k == 0 and b is not None and b + 4 <= n <= b + 7) for a, b, *_, f in _top for k, n in enumerate(f)),
                {len(f) for a, b, *_, f in _top if (a, b) == (23, 23)}, {f[0] for a, b, *_, f in _top if (a, b) == (23, 23)} <= set(range(27, 31))),
               (True, {1}, True)))
checks.append(("... notches varied, not one count every time (23 rows, not known)",
               len({tuple(f) for a, b, *_, f in _top if (a, b) == (23, None)}) > 3, True))
checks.append(("... a 70-row tab: never past TOP_MAX_NOTCHES (80) and a nudge",
               max(sum(f) for a, b, *_, f in _top if a == 70) <= store.TOP_MAX_NOTCHES + store.TOP_NUDGE[1], True))
sr.gio.WINE = False   # (no glance off Wine: the rows known and a few more)
_tab["row"], _flicks[:] = 12, []
store.wheel_to_top(None, (0, 0), 12)
checks.append(("... off Wine: one flick, the rows known and 4-7 more", (len(_flicks), 16 <= _flicks[0] <= 19, _tab["row"]), (1, True, 0)))
sr.gio.wheel_up, store.tab_at_top, store.time.sleep, sr.gio.WINE = _saved

# a missed pick forgets where the tabs are scrolled: the next one clicks its tab and wheels it to the top (until 12-12 one
# slip spoiled every later pick: Counterfeits' 9 NX, 2 tries each)
_al = store._add_listing
for result in ((False, "the TO SELL box didn't open"), (False, store.STOPPED), (True, "listed")):
    store._add_listing = lambda hwnd, e, r=result: r
    store.LAST_TAB[0] = "deco"
    store.TAB_ROWS.clear()
    store.TAB_ROWS.update(deco=23)
    store.add_listing(None, {})
    _top.append((store.LAST_TAB[0], dict(store.TAB_ROWS)))
store._add_listing = _al
checks.append(("add_listing: a miss forgets the tab and the rows; a buy order's stop and a listing don't",
               _top[-3:], [(None, {}), ("deco", {"deco": 23}), ("deco", {"deco": 23})]))
store.LAST_TAB[0] = "deco"
store.TAB_ROW[0] = 23
_clicks = []
_sc = sr.click
sr.click = lambda *a, **k: _clicks.append(a)
store.click_tab(None, (0, 0), "equip")
sr.click = _sc
checks.append(("click_tab: the tab left keeps its rows, the clicked one is the last tab",
               (store.TAB_ROWS.get("deco"), store.LAST_TAB[0], store.TAB_ROW[0]), (23, "equip", 0)))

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
