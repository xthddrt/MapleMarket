"""Every store set-up click's range (its point ± its jitter) stays inside its button, as measured on :8's screen on
2026-11-28 (owner: "randomize a little the points they click ... but still stay within the buttons"). No game."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

M = 2   # px kept inside every edge


def inside(point, jitter, box):
    (x, y), (jx, jy), (x0, y0, x1, y1) = point, jitter, box
    return x0 + M <= x - jx and x + jx <= x1 - M and y0 + M <= y - jy and y + jy <= y1 - M


checks = [
    ("TO SELL OK", inside(store.TO_SELL_OK, store.TO_SELL_BTN_JITTER, (127, 116, 169, 129))),
    ("TO SELL CANCEL", inside(store.TO_SELL_CANCEL, store.TO_SELL_BTN_JITTER, (177, 116, 219, 128))),
    ("the count field, right of its digits", inside((store.TO_SELL_COUNT[0] + store.FIELD_CLICK_DX, store.TO_SELL_COUNT[1]),
                                                    store.FIELD_JITTER, (store.TO_SELL_COUNT[0] + 22, 27, 219, 41))),
    ("the price field, right of its digits", inside((store.TO_SELL_PRICE[0] + store.FIELD_CLICK_DX, store.TO_SELL_PRICE[1]),
                                                    store.FIELD_JITTER, (store.TO_SELL_PRICE[0] + 22, 47, 219, 61))),
    ("OPEN STORE", inside(store.OPEN_STORE_BTN, store.STORE_BTN_JITTER, (4, 32, 79, 45))),
    ("CLOSE STORE", inside(store.CLOSE_STORE_BTN, store.STORE_BTN_JITTER, (4, 52, 79, 65))),
] + [(f"the {tab} tab", inside(p, store.TAB_JITTER, (p[0] - 16, 20, p[0] + 16, 39))) for tab, p in store.TABS.items()]
bad = 0
for name, ok in checks:
    bad += not ok
    print("ok  " if ok else "FAIL", name)
print("FAILURES:", bad)
