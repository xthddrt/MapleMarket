"""A runner restarted with our store open: one look (OPEN STORE greyed) and nothing else, its list not scrolled through
and read on screen (owner, 2026-12-05: "everytime you are in a shop and the buyer seller or just seller logic restarts,
why do you always scroll up and down ... shouldn't you already have all that data from the packets"). Runs
tests/store_open_live.py with the screen faked. No game.

    python tests/test_open_store_no_read.py      ends with FAILURES: n
"""
import contextlib
import io
import os
import runpy
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store_open_live.py")
time.sleep = lambda s: None
sr.find_game_window = lambda: 1
sr.bring_to_front = lambda hwnd: None
FRAME = np.zeros((768, 1366, 3), np.uint8)   # (a blank screen: the window's first page reads as empty rows)
sr.grab = lambda hwnd: FRAME
sr.find_anchor = lambda frame: (400, 180)
store.is_own_store = lambda frame, anchor: True
checks = []


def run(opened_looks, server_list):
    """The script run: (what it printed, how often the store's list was read on screen, opened)."""
    looks, reads = list(opened_looks), []
    store.store_opened = lambda frame, anchor: looks.pop(0)
    store.store_all_rows = lambda hwnd: reads.append(1) or ([{"item_name": "x"}] * 18, (400, 180))
    packet_shop.store_list = lambda since: server_list
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        got = runpy.run_path(SCRIPT, run_name="__main__")
    return out.getvalue(), len(reads), got.get("opened")


said, reads, opened = run([True], [(2040000, 1, 1000)] * 18)
checks.append(("open at the first look: its list not read on screen, opened", (reads, opened), (0, True)))
checks.append(("... the count from the game server's list", "STORE ALREADY OPEN: 18 listed (the game server's list)" in said,
               True))
said, reads, opened = run([True], None)
checks.append(("no server list: still not read, said so", (reads, "STORE ALREADY OPEN: its list not read" in said),
               (0, True)))
said, reads, opened = run([False, True], None)
checks.append(("the first look not sure, the read's look open: read once (as before), opened",
               (reads, opened, "STORE ALREADY OPEN: 18 listed;" in said), (1, True, True)))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
