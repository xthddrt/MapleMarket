"""Live: the NPC trip (npc_trip.py) on this display, its runner stopped first. Every unit held of each item id given is
sold; with none, just the route, the shop opened and closed (owner, 2026-11-25: "actually test the code for making the
npc sell trip with this wayland to make sure it works before implementing it").

    MM_DISPLAY=:6 linux/own_display.sh .venv/bin/python tests/npc_trip_live.py [item_id ...]
"""
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import game_io as gio  # noqa: E402
import npc_trip  # noqa: E402
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402

hwnd = sr.find_game_window()
if hwnd is None:
    raise SystemExit("no game window")
sr.GAME_HWND = hwnd
gio.activate(hwnd)
want = {int(a) for a in sys.argv[1:]}
db = sqlite3.connect(f"file:{os.path.join(ROOT, 'market.db')}?mode=ro", uri=True)
inv = packet_shop.inventory_now() or {}
items = []
for tab in ("equip", "use", "setup", "etc"):
    for pos, (iid, units) in sorted((inv.get(tab) or {}).items()):
        if iid in want:
            name, price = db.execute("SELECT name, npc_price FROM game_items WHERE item_id = ?", (iid,)).fetchone()
            items.append((tab, name, units, price or 0))
print(f"{time.strftime('%H:%M:%S')} mesos {(packet_shop.mesos_now() or (0, None))[1]}; to sell: {items or 'nothing'}")
try:
    npc_trip.trip(hwnd, items, log=lambda m: print(f"{time.strftime('%H:%M:%S')} {m}", flush=True))
except npc_trip.Failed as e:
    print(f"{time.strftime('%H:%M:%S')} FAILED: {e}")
    sys.exit(1)
