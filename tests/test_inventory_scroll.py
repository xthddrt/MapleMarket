"""A listing past the tab's first page (owner, 2026-12-03: Brahma's Deco tab holds over 30 NX): store.show_slot scrolls
the tab so the slot's row is the page's last, checks the page against the game server's slots, and scrolls again from
the top if it doesn't match. And a stopped runner's keys: tools/stop_runner.py finds the runner's own display."""
import os
import subprocess
import time
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

checks = []
wheels, answers = [], []
store.wheel_rows = lambda hwnd, anchor, n: wheels.append(n)
store.page_is = lambda hwnd, anchor, tab, row: answers.pop(0) if answers else True
store.TAB_ROW[0] = 0
checks.append(("slot 29 (first page): no wheel", (store.show_slot(None, (0, 0), "deco", 29), list(wheels)), (29, [])))
checks.append(("slot 31: one row down, the 2nd place on the page's last row",
               (store.show_slot(None, (0, 0), "deco", 31), list(wheels), store.TAB_ROW[0]), (26, [1], 1)))
checks.append(("slot 32 next: no wheel (its row shown)", (store.show_slot(None, (0, 0), "deco", 32), list(wheels)), (27, [1])))
checks.append(("slot 2 next: back up a row", (store.show_slot(None, (0, 0), "deco", 2), list(wheels), store.TAB_ROW[0]),
               (2, [1, -1], 0)))
del wheels[:]
answers[:] = [False, True]
checks.append(("slot 47, the page not the server's: to the top, then down again",
               (store.show_slot(None, (0, 0), "deco", 47), list(wheels)), (27, [4, -16, 4])))
del wheels[:]
store.TAB_ROW[0] = 0
answers[:] = [False, False]
checks.append(("... still not: None (skipped)", store.show_slot(None, (0, 0), "deco", 40), None))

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
