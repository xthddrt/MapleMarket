"""Live: in an open shop window, hover the rows whose name contains logs/hover_item.txt's text (default "Safety Charm")
on the page shown, save each tooltip (box and the whole screen) to captures/hover_item_<time>/ and print its OCR text.
Nothing is clicked (owner, 2026-10-13: "hover over safety charm tool tip and you will see")."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import shop_reader as sr

want = "Safety Charm"
p = os.path.join(sr.ROOT, "logs", "hover_item.txt")
if os.path.exists(p):
    want = open(p, encoding="utf-8").read().strip() or want
out = os.path.join(sr.CAPTURE_DIR, "hover_item_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
left, top, _, _ = sr.client_rect(hwnd)
sr.move_mouse(left + 340, top + 748)   # (the cursor parked off the list: the reference shot has no tooltip)
time.sleep(0.6)
ref = sr.grab(hwnd)
a = sr.find_anchor(ref)
if a is None:
    raise SystemExit("no shop window open")
rows = sr.row_images(ref, a)
names = [(i, (sr.exact_lines(r)[0] or "")) for i, r in enumerate(rows)]
print("rows:", names, flush=True)
hits = [i for i, n in names if want.lower() in n.lower()]
if not hits:
    raise SystemExit(f"no row named like {want!r} on this page")
for i in hits:
    for dy in (10, 24):
        cx, cy = a[0] + sr.TEXT_X0 + 60, a[1] + sr.ROW_TOP + i * sr.ROW_H + dy
        sr.move_mouse(left + cx, top + cy)
        time.sleep(1.0)
        f = sr.grab(hwnd)
        cv2.imwrite(os.path.join(out, f"row{i}_dy{dy}_screen.png"), f)
        got = sr.read_tooltip(f, cx, cy, ref)
        if got is None:
            print(f"row {i} (dy {dy}): no tooltip box found", flush=True)
            continue
        box = got[1]
        cv2.imwrite(os.path.join(out, f"row{i}_dy{dy}_box.png"), box)
        print(f"row {i} (dy {dy}): tooltip OCR: {sr.ocr_text(box)!r}", flush=True)
        break
sr.move_mouse(left + 340, top + 748)
print("saved in", out, flush=True)
