r"""Live (task_args.txt: --script tests\store_close_live.py): close our store and record the stock (owner, 2026-10-12:
"record a hover of all items right after we close store", so the buy rule's stacks are right).

1. CLOSE STORE and its OK (store.close_store; the unsold items go back to the inventory);
2. the Deco and Use tabs read item by item (each tab scrolled to the top, one screenshot, then slot after slot);
3. the record to logs/inventory.json and the server (POST /api/inventory): the buyer's stacks start from it.
With no store open, steps 2-3 only (a record of the stock as it is)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import store
import sync_client

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
if sr.find_anchor(sr.grab(hwnd)) is not None:
    if not store.close_store(hwnd):
        raise SystemExit("STOPPED: the store didn't close")
    print("store closed", flush=True)
inventory = {tab: store.read_tab(hwnd, tab) for tab in store.STOCK_TABS}
store.close_inventory(hwnd)
feed = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
rec = store.record_inventory(inventory, "store closed", feed=feed)
for i in rec["items"]:
    print(f"   {i['where']:5} {i['name'] or '?':42} x{i['units']}" + ("" if i["item_id"] else "  (not identified)"), flush=True)
