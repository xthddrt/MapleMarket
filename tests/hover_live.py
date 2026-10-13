"""Live: read inventory tabs by their tooltips (store.read_tab: the hover points of store.HOVER_POINTS), nothing else
pressed but the inventory's tabs and the cursor; the store may stay open. logs/hover_test.json {"tabs": ["deco"]}.
The tooltips and misses are saved in captures/hover_<time>/ and captures/inventory_misses/."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import store

tabs = json.load(open(os.path.join(sr.ROOT, "logs", "hover_test.json"), encoding="utf-8"))["tabs"]
out = os.path.join(sr.CAPTURE_DIR, "hover_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
for tab in tabs:
    t0 = time.time()
    rows = store.read_tab(hwnd, tab, out)
    print(f"=== {tab}: {len(rows)} items ({time.time() - t0:.1f}s)", flush=True)
    for r in rows:
        print(f"   slot {r['slot']:2}: {r['name'] or 'UNKNOWN'} x{r['count']} ({r['why']})", flush=True)
store.close_inventory(hwnd)
store.park(hwnd)
