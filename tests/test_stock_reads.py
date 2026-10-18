"""A swap reads our whole inventory only when it may have changed (owner, 2026-10-18: "they both checked their entire
inventory twice. one after they got the swap command ... and another right before the swap"): at the meeting spot the
stock as posted is used unless a store closed or an order was bought on the way (money_swap._again); a chain's next
step starts from the read that ended our previous step of the same chain, if recent (money_swap._stock_now). Prints
each check and ends with "FAILURES: n"."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import money_swap as ms  # noqa: E402

checks = []
reads = []
ITEMS = [{"tab": "use", "slot": 0, "name": "Hat Accuracy Scroll: Greater", "item_id": 2040002, "units": 3}]


def fake_read(hwnd, log=print):
    reads.append(1)
    return [dict(it) for it in ITEMS], []


ms.read_stock = fake_read
quiet = lambda *a: None
posted = ([dict(it) for it in ITEMS], ["deco slot 2: ? (no tooltip)"])

reads.clear()
got = ms._again(None, posted, False, quiet)
checks.append(("at the spot, nothing moved since the stock was posted: not read again", (len(reads), got == posted), (0, True)))
got[0][0]["units"] = 99
checks.append(("... a copy (the caller's changes don't touch what was posted)", posted[0][0]["units"], 3))
reads.clear()
ms._again(None, posted, True, quiet)
checks.append(("a store closed or an order bought on the way: read again", len(reads), 1))

# a chain's next step: the read that ended our previous step of the SAME chain, at most STOCK_REUSE_S old
ms._last["stock_read"] = (time.time() - 10, [dict(it) for it in ITEMS], [], 67)
reads.clear()
checks.append(("chain 67's next step, 10 s after our step's closing read: that read", (ms._stock_now(None, quiet, 67)[0],
                                                                                        len(reads)), (ITEMS, 0)))
reads.clear()
ms._stock_now(None, quiet, 70)
checks.append(("... another chain's: read", len(reads), 1))
ms._last["stock_read"] = (time.time() - ms.STOCK_REUSE_S - 5, [dict(it) for it in ITEMS], [], 67)
reads.clear()
ms._stock_now(None, quiet, 67)
checks.append(("... older than STOCK_REUSE_S: read", len(reads), 1))
ms._last["stock_read"] = (time.time(), [dict(it) for it in ITEMS], [], 67)
reads.clear()
ms._stock_now(None, quiet, None)
checks.append(("a first step (no chain given): always read", len(reads), 1))

# the read kept by _stock_from_tabs carries its chain
import store  # noqa: E402
store.traded_names = lambda: {"Hat Accuracy Scroll: Greater": 2040002}
ms._stock_from_tabs({"use": [{"slot": 0, "count": 3, "name": "Hat Accuracy Scroll: Greater", "why": "title 1.00"}]}, 68)
checks.append(("a closing read is kept with its chain", (ms._last["stock_read"][3], ms._last["stock_read"][1][0]["units"]),
               (68, 3)))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print(f"FAILURES: {fails}")
