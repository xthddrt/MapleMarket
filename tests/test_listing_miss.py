"""store._miss_moved: what a failed listing did to the tab shown (owner, 2026-10-16: after one TO SELL box that didn't
open, every tab was read again and the store opening looked stuck). Unchanged -> no re-read; only the item moved to an
empty slot (it was on the cursor) -> its new slot; anything else -> that tab read again. Offline, made-up frames.

    python tests/test_listing_miss.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import store

INV = (100, 100)
checks = []


def frame(filled):
    f = np.zeros((768, 1366, 3), np.uint8)
    for i in range(store.COLS * store.ROWS):
        x, y = store.slot_xy(INV, i)
        f[y:y + store.SLOT_SIZE, x:x + store.SLOT_SIZE] = store.EMPTY_BGR if i not in filled else (30, 140, 200)
    return f


def check(name, got, want):
    checks.append((name, got, want))


before = frame({0, 1, 2, 7})
check("the same slots filled: nothing moved", store._miss_moved(before, frame({0, 1, 2, 7}), INV, 2), False)
check("the item's slot emptied, one empty slot filled: moved there",
      store._miss_moved(before, frame({0, 1, 7, 23}), INV, 2), {"slot": 23})
check("another slot emptied: not known (the tab read again)", store._miss_moved(before, frame({0, 2, 7, 23}), INV, 2), True)
check("a slot emptied, none filled: not known", store._miss_moved(before, frame({0, 1, 7}), INV, 2), True)
check("no frame: not known", store._miss_moved(None, before, INV, 2), True)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
