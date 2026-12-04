"""store.close_store when its CLOSE STORE click brings no box because the window moved since it was seen (2026-11-30
21:45 on :8: a held mouse button dragged our store's window up-left on the glide, the click missed and the buy order's
trip went with the store still standing): the window found again and CLOSE STORE clicked once more there. Offline.

    python tests/test_store_close_moved.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks, clicks = [], []
anchors, boxes = [], []
saved = (sr.grab, sr.find_anchor, sr.click, store.wait_for, store.is_own_store, store._closed_shot, store.ON_GONE[0], sr.gio.WINE)
_press_key = sr.press_key
try:
    sr.grab = lambda hwnd: None
    sr.find_anchor = lambda f, local_only=False: anchors.pop(0) if anchors else None
    sr.click = lambda hwnd, x, y, **k: clicks.append((x, y))
    store.wait_for = lambda hwnd, tpls, timeout=None: boxes.pop(0) if boxes else (None, None)
    store.is_own_store = lambda f, a: True
    store._closed_shot = lambda *a, **k: None
    store.ON_GONE[0] = None
    import store_policy
    store_policy.record_packet_sales = lambda log: None
    cx, cy = store.CLOSE_STORE_BTN

    # seen at (400, 150); dragged to (300, 100) before the click: no box; found there, clicked, box, OK, gone
    anchors[:] = [(400, 150), (300, 100), None]
    boxes[:] = [(None, None), (0, (500, 300))]
    sr.gio.WINE = False   # (OK clicked plainly)
    got = store.close_store(0)
    checks.append(("moved: CLOSE STORE clicked again where the window is now, then OK; closed",
                   (got, clicks[:2]), (True, [(400 + cx, 150 + cy), (300 + cx, 100 + cy)])))
    clicks.clear()
    anchors[:] = [(400, 150), None]   # (fine at once: one click, as before)
    boxes[:] = [(0, (500, 300))]
    checks.append(("not moved: one CLOSE STORE click, as before", (store.close_store(0), len(clicks)), (True, 2)))
    clicks.clear()
    anchors[:] = [(400, 150), (300, 100)]   # (no box either time: not closed, two tries only)
    boxes[:] = []
    checks.append(("no box after the second try either: not closed, two clicks only", (store.close_store(0), list(clicks)),
                   (False, [(400 + cx, 150 + cy), (300 + cx, 100 + cy)])))

    # a buy trip (owner, 2026-12-04: "faster store close", then "pressing enters anywhere"): Enter on the box, its OK
    # clicked when it is still up CLOSE_OK_AGAIN_S later; the sales logged after the close, not before it
    import trade
    order = []
    trade._click_rel = lambda *a, **k: order.append("lit OK")
    store_policy.record_packet_sales = lambda log: order.append("sales")
    sr.click = lambda hwnd, x, y, **k: (clicks.append((x, y)), order.append("click"))
    sr.press_key = lambda key: order.append(key)
    sr.gio.WINE, sr.RUSH, sr.FAST = True, True, False
    store.CLOSE_OK_AGAIN_S = 0.0
    store.find = lambda f, tpl: (1, 1)   # (the box still up after the first OK)
    clicks.clear()
    anchors[:] = [(400, 150), (400, 150), None]   # (still up once, then gone)
    boxes[:] = [(0, (500, 300))]
    got = store.close_store(0)
    checks.append(("buy trip: CLOSE STORE, Enter on the box, its OK clicked (the box stayed), then the sales; closed",
                   (got, list(order), [w for w, _ in store.CLOSE_TIMES]),
                   (True, ["click", "enter", "click", "sales"], ["box", "Enter", "OK clicked", "gone"])))
    order.clear()
    sr.RUSH = False   # (not a buy trip, on Linux: OK hovered until lit, as before)
    anchors[:] = [(400, 150), None]
    boxes[:] = [(0, (500, 300))]
    got = store.close_store(0)
    checks.append(("not a buy trip, Linux: OK hovered until lit as before; the sales after", (got, list(order)),
                   (True, ["click", "lit OK", "sales"])))
finally:
    (sr.grab, sr.find_anchor, sr.click, store.wait_for, store.is_own_store, store._closed_shot, store.ON_GONE[0], sr.gio.WINE) = saved
    sr.RUSH = False
    sr.press_key = _press_key

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
