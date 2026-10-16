"""Live, read-only (owner, 2026-10-16: Brahma, the Mac's character, to become the 3rd money account; step 1): what the
money accounts' screens look like on the Mac. Never clicks an item, never moves the character:
  1. Brahma's name as the status bar draws it (binarised as store.NAME_TAGS), saved as a candidate name-tag picture,
     and checked against the name tag over the character;
  2. the ITEM INVENTORY: opened with I (and dragged to its usual spot), the match score of templates/inventory_title.png,
     each tab's occupied slots, counts and hovered names (store.read_tab), and how long tab_to_top's 15 wheel notches
     take on the Mac; then closed.
Output: captures/brahma_probe_<time>/ (frames, crops, the candidate picture) and the printed scores.

    .venv/bin/python tests/brahma_probe_mac_live.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np

import shop_reader as sr
import store

out = os.path.join(sr.CAPTURE_DIR, "brahma_probe_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
frame = sr.grab(hwnd)
cv2.imwrite(os.path.join(out, "frame.png"), frame)

# 1. the name in the status bar -> a candidate name-tag picture
y0, y1, x0, x1 = store.STATUS_BAR_NAME
bar = ((frame[y0:y1, x0:x1].min(axis=2) > 190).astype(np.uint8) * 255)
cv2.imwrite(os.path.join(out, "status_bar_name_crop.png"), frame[y0:y1, x0:x1])
cv2.imwrite(os.path.join(out, "status_bar_name_bin.png"), bar)
ys, xs = np.nonzero(bar)
if len(xs):
    tag = bar[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cv2.imwrite(os.path.join(out, "name_tag_Brahma_mac_candidate.png"), tag)
    print(f"status bar name: white letters {tag.shape[1]}x{tag.shape[0]} px at x {x0 + xs.min()}..{x0 + xs.max()}, "
          f"y {y0 + ys.min()}..{y0 + ys.max()} ({int((tag > 0).sum())} lit px; AMWF's tag 35x11, Thrifty's 32x11)")
    for n, t in store.NAME_TAGS.items():
        print(f"  vs name_tag_{n}.png: {float(cv2.matchTemplate(bar, t, cv2.TM_CCOEFF_NORMED).max()):.3f}")
    if tag.shape[0] <= frame.shape[0] and tag.shape[1] <= frame.shape[1]:
        world = ((frame[:700].min(axis=2) > 190).astype(np.uint8) * 255)
        r = cv2.matchTemplate(world, tag, cv2.TM_CCOEFF_NORMED)
        _, best, _, at = cv2.minMaxLoc(r)
        print(f"  the same letters over the character (above the status bar): best {best:.3f} at {at} "
              f"(store.name_tag needs >= 0.9)")
else:
    print("status bar name: no white letters found in", store.STATUS_BAR_NAME)

# 2. the inventory
res = cv2.matchTemplate(frame, store.INVENTORY_TITLE, cv2.TM_CCOEFF_NORMED)
print(f"\ninventory_title.png before opening: best {float(res.max()):.3f} (needs {store.TITLE_MIN_MATCH})")
t0 = time.time()
anchor = store.ensure_open(hwnd)
f2 = sr.grab(hwnd)
cv2.imwrite(os.path.join(out, "inventory_open.png"), f2)
best = float(cv2.matchTemplate(f2, store.INVENTORY_TITLE, cv2.TM_CCOEFF_NORMED).max())
print(f"inventory opened in {time.time() - t0:.1f} s: anchor {anchor}, title match {best:.3f}")
if anchor is None:
    print("THE INVENTORY TITLE ISN'T RECOGNISED ON THE MAC: see inventory_open.png")
    raise SystemExit(1)
def still_open(what):
    """The ITEM INVENTORY still where it was after `what` (else: stopped, the screen saved)."""
    f = sr.grab(hwnd)
    a = store.find_inventory(f)
    if a is None or abs(a[0] - anchor[0]) > 3 or abs(a[1] - anchor[1]) > 3:
        cv2.imwrite(os.path.join(out, f"lost_after_{what}.png"), f)
        print(f"STOPPED: the ITEM INVENTORY isn't open where it was after {what} (found at {a}); screen saved")
        raise SystemExit(2)


for tab in ("cash", "use", "deco"):   # (the Cash tab first: is there a store permit)
    store.click_tab(hwnd, anchor, tab)
    still_open(f"clicking the {tab} tab")
    t1 = time.time()
    store.tab_to_top(hwnd, anchor)
    scroll_s = time.time() - t1
    still_open(f"scrolling the {tab} tab to the top")
    store.park(hwnd)
    time.sleep(0.3)
    f3 = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, f"tab_{tab}.png"), f3)
    occ = [i for i in range(store.COLS * store.ROWS) if store.occupied(f3, anchor, i)]
    permit = [i for i in occ if store.is_permit(f3, anchor, i)] if tab == "cash" else []
    print(f"\n== {tab}: tab_to_top took {scroll_s:.1f} s; occupied slots {occ}" + (f"; store permit at {permit}" if tab == "cash" else ""))
    t2 = time.time()
    for i in occ:
        if i in permit:
            continue
        name, title, why = store.hover_name(hwnd, anchor, i, f3, out)
        print(f"   slot {i:2} x{store.slot_count(f3, anchor, i)}: {name!r} (title read {title!r}; {why})", flush=True)
    print(f"   hovering took {time.time() - t2:.1f} s")
print(f"\ninventory closed: {store.close_inventory(hwnd)}; total {time.time() - t0:.0f} s; output {out}")
