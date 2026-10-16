"""Brahma's shop heartbeat (owner, 2026-10-16: the 3 accounts coordinated through the server; a bridge until the Mac
runs the 3-account money runner, desk1's money_swap work, with Brahma in ACCOUNTS): while Brahma's store is open, its
heartbeat to the server every BEAT_S ({"account": "Brahma", "machine": "mac", "role": "shop", "mesos": its store's
mesos, "note": "store open: channel C room R"}: the server's money_accounts, so its worth, the shop lines and the other
stores' AVOID see Brahma), the store's mesos read every CASH_S (store_watch.read_cash: two agreeing reads, never
below the last). Read-only: nothing is clicked or typed. Ends when the store window is gone (closed).

    python tests/brahma_shop_heartbeat.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr
import store
import store_watch
import sync_client

BEAT_S, CASH_S = 30, 150
log = lambda m: print(time.strftime("%H:%M:%S ") + m, flush=True)
cfg = sync_client.load_config()
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
loc = store.store_location()
note = f"store open: channel {loc[0]} room {loc[1]}" if loc else "store open"
cash, cash_at, gone = None, 0.0, 0
while True:
    if time.time() - cash_at >= CASH_S:
        f = sr.grab(hwnd)
        a = sr.find_anchor(f)
        if a is None or not store.is_own_store(f, a):
            gone += 1
            if gone >= 3:
                log("our store window isn't up (3 looks): the store is closed: heartbeat ends")
                break
        else:
            gone = 0
            cash = store_watch.read_cash(hwnd, a, cash, log)
            cash_at = time.time()
            log(f"store mesos {cash if cash is not None else '?'}")
    try:
        sync_client.post(cfg, "/api/money/beat", {"account": "Brahma", "machine": cfg.get("machine"), "role": "shop",
                                                  "mesos": cash, "note": note}, timeout=15)
    except Exception as e:   # noqa: BLE001  (the server out of reach: next time)
        log(f"(heartbeat not sent: {type(e).__name__}: {e})")
    time.sleep(BEAT_S)
