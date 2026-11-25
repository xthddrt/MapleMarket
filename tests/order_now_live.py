"""Live, on the money account (owner, 2026-10-14 22:50: "send for it right no no store open. 391 then 389 over ride it"):
the buy orders in orders_now.json (a list of order rows as the server has them, in the order to buy; deleted after use)
served now, the usual way (room_mover.serve_orders: the buy rule first, the rush, the fast buy, the result reported to
the server), whatever the two-shops rules say. A store of ours open or set up is closed first; none is opened after.

    task_args.txt: --script tests/order_now_live.py
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import channel
import orders
import room_mover as rm
import shop_reader as sr
import buyer  # noqa: E402
buyer.ORDERS_RUNNER = True   # (a buy-order runner: buyer.settings may be live)
import store
import store_watch

path = os.path.join(ROOT, "orders_now.json")
todo = json.load(open(path, encoding="utf-8"))
os.remove(path)
queue = []
for o in todo:   # (one trip per channel and room, in the order given)
    if queue and (queue[-1][0]["channel"], queue[-1][0]["room"]) == (o["channel"], o["room"]):
        queue[-1].append(o)
    else:
        queue.append([o])
print("buying now:", [[(o["id"], o["item_name"], o["price"]) for o in b] for b in queue], flush=True)
orders.claim = lambda: queue.pop(0) if queue else []

hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.3)
if store_watch.own_store_state() is not None:
    print("our store is open or set up: closing it first", flush=True)
    if not store.close_store(hwnd) or store_watch.own_store_state() is not None:
        raise SystemExit("our store didn't close: not going")
ch = channel.current_channel(hwnd)
if ch is None:
    raise SystemExit("couldn't read the channel")
sr.CHANNEL = ch
print("channel", ch, "; serving", flush=True)
print("done" if rm.serve_orders(hwnd) else "couldn't get back to the Entrance", flush=True)
