"""Live (scheduled task): the store search in its space test (store.SPACE_ONLY: each spot confirmed the game's way,
named and Enter, then the set-up store closed again at once: nothing listed or for sale), over and over, a place that
took a store skipped after, until TARGET openings were confirmed (owner, 2026-10-13: "keep trying. i want you to do
until you have 10 successful shop openings. and from that data fix and update our shop search and open logic"). Every
try goes to logs/store_spots.jsonl with its screenshot (store.save_try). Stops after 3 searches in a row with no
opening, or MAX_S. The account walks in the rooms: the shop-hosting account's search (owner's test)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login
import shop_reader as sr
import store

TARGET = int(os.environ.get("SPOTS_TARGET", "10"))
# (logs/spots_test.json {"rooms": [...], "target": n, "since": "YYYY-MM-DDTHH:MM"}: only those rooms searched, n openings
# in them counted from `since`; owner, 2026-10-13: "continue on room 1 to 6 until you find 2 more spots in those rooms")
try:
    _cfg = json.load(open(os.path.join(sr.ROOT if False else os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                       "logs", "spots_test.json"), encoding="utf-8"))
except (OSError, ValueError):
    _cfg = {}
ROOMS = tuple(_cfg.get("rooms") or ())
SINCE = _cfg.get("since") or "2026-10-13T07:16"
TARGET = int(_cfg.get("target") or TARGET)
MAX_S = 2 * 3600
store.SPACE_ONLY = True
if ROOMS:
    store.SWEEP_ROOMS = ROOMS
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 3600))   # (this session's earlier test counts)
taken = lambda: [r for r in store.spot_tries() if r["at"] >= SINCE and r["result"] == "taken"
                  and (not ROOMS or r["room"] in ROOMS)]
start, empty = time.time(), 0
while len(taken()) < TARGET and time.time() - start < MAX_S and empty < 3:
    if not login.ensure_in_game(hwnd):
        print("not in the game: stopping", flush=True)
        break
    skip = {(r["channel"], r["room"]) for r in taken()}
    n0 = len(taken())
    print(f"=== search {len(taken()) + 1} of {TARGET} (confirmed so far: {n0}; skipping {sorted(skip)})", flush=True)
    store.open_somewhere(hwnd, print, skip=skip)
    empty = empty + 1 if len(taken()) == n0 else 0
store.close_inventory(hwnd)
print(f"=== DONE: {len(taken())} openings confirmed: " + json.dumps([(r["channel"], r["room"], r["sign_x"], r["sign_y"])
                                                                for r in taken()]), flush=True)
