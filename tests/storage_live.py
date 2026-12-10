"""Live: storage (storage.py) on this display, its runner stopped first: the Storage Keeper's window opened, the items
given stored or taken out, or the rules' step for now (storage_policy.tick), the window closed (owner, 2026-12-10: "see
if you got all of that can replicate it"; the rules for when).

    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py show
    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py put <item_id> [<item_id> ...]
    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py take <item_id> [<item_id> ...]
    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py policy [listing]
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import game_io as gio  # noqa: E402
import shop_reader as sr  # noqa: E402
import storage  # noqa: E402
import storage_policy  # noqa: E402


def log(m):
    print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)


what, rest = (sys.argv[1] if len(sys.argv) > 1 else "show"), sys.argv[2:]
d = storage.contents()
log(f"stored ({d['from']}, {storage.used(d)} of {d.get('slots') or '?'} slots): "
    f"{[(it['tab'], it['name'], it['units']) for it in storage.stored()]}")
inv = storage._inventory()
log(f"held by tab: {storage_policy.tab_counts(inv) if inv is not None else 'not known'}; "
    f"plan now (listing): {storage_policy.plan(True)[0]}, (not listing): {storage_policy.plan(False)[0]}")
if what == "show":
    sys.exit(0)
hwnd = sr.find_game_window()
if hwnd is None:
    raise SystemExit("no game window")
sr.GAME_HWND = hwnd
gio.activate(hwnd)
if what == "policy":
    log(f"done: {storage_policy.tick(hwnd, log, listing='listing' in rest)}")
    time.sleep(1.0)
    sys.exit(0)
ok = True
try:
    storage.open_window(hwnd, log)
    for i in (int(a) for a in rest):
        (storage.put if what == "put" else storage.take)(hwnd, i, log=log)
except storage.Failed as e:
    log(f"FAILED: {e}")
    ok = False
finally:
    storage.close_window(hwnd, log)
    storage.report(log)
    time.sleep(1.0)
d = storage.contents()
log(f"now stored ({d['from']}, {storage.used(d)} of {d.get('slots') or '?'} slots)")
sys.exit(0 if ok else 1)
