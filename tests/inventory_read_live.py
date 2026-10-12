"""Live test (owner watching; read-only): open the ITEM INVENTORY if it isn't (I), and on its Use and Deco tabs hover
every occupied slot, saving each tooltip and its OCR'd title, and each slot's count (store.py's inventory reader).
Clicks only the tabs; never an item. Output: captures/inventory_probe_<time>/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import store
import shop_reader as sr

out = os.path.join(sr.CAPTURE_DIR, "inventory_probe_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
for tab in ("use", "deco"):
    slots = store.read_tab(hwnd, tab, save_dir=out)
    print(f"== {tab}: {len(slots)} items", flush=True)
    for s in slots:
        print(f"   slot {s['slot']:2} x{s['count']}: {s['name']!r} (title read {s['title_ocr']!r}, {s['why']})", flush=True)
