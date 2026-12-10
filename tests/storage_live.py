"""Live: storage (storage.py) on this display, its runner stopped first: the Storage Keeper's window opened, the items
given stored or taken out, the window closed (owner, 2026-12-10: "see if you got all of that can replicate it").

    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py show
    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py put <item_id> [<item_id> ...]
    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py take <item_id> [<item_id> ...]
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import game_io as gio  # noqa: E402
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402
import storage  # noqa: E402


def log(m):
    print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)


what, ids = (sys.argv[1] if len(sys.argv) > 1 else "show"), [int(a) for a in sys.argv[2:]]
log(f"stored (logs/storage.json): {[(it['name'], it['units']) for it in storage.stored()]}")
if what == "show":
    sys.exit(0)
hwnd = sr.find_game_window()
if hwnd is None:
    raise SystemExit("no game window")
sr.GAME_HWND = hwnd
gio.activate(hwnd)
log(f"mesos {(packet_shop.mesos_now() or (0, None))[1]}")
try:
    storage.open_window(hwnd, log)
    for iid in ids:
        (storage.put if what == "put" else storage.take)(hwnd, iid, log=log)
except storage.Failed as e:
    log(f"FAILED: {e}")
    storage.close_window(hwnd, log)
    sys.exit(1)
storage.close_window(hwnd, log)
log(f"mesos {(packet_shop.mesos_now() or (0, None))[1]}; stored: {[(it['name'], it['units']) for it in storage.stored()]}")
