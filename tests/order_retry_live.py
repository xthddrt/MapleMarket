"""Live, on the money account (owner, 2026-10-12: "try to get it again now"): buy orders claimed earlier and not bought
(a missed buy, or a trip cut short) served once more, the usual way (room_mover.serve_orders: the buy rule first, the
rush, the fast buy, the result reported to the server). The orders as claimed, from logs/orders.jsonl; their ids in
retry_orders.txt (one line, space separated; deleted after use), since task_runner --script passes no arguments.

    task_args.txt: --script tests/order_retry_live.py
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

ids_file = os.path.join(ROOT, "retry_orders.txt")
ids = [int(x) for x in open(ids_file, encoding="utf-8").read().split()]
os.remove(ids_file)
claimed = {}
for line in open(orders.ORDER_LOG, encoding="utf-8"):
    try:
        r = json.loads(line)
    except ValueError:
        continue
    for o in r.get("claimed", []):
        claimed[o["id"]] = o
batches = {}
for i in ids:
    o = dict(claimed[i], seen_at=time.strftime("%Y-%m-%dT%H:%M:%S") + "-06:00")   # (fresh: not skipped as stale)
    batches.setdefault((o["channel"], o["room"]), []).append(o)
queue = list(batches.values())
print("retrying:", [[(o["id"], o["item_name"], o["price"]) for o in b] for b in queue], flush=True)
orders.claim = lambda: queue.pop(0) if queue else []

hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.3)
ch = channel.current_channel(hwnd)
if ch is None:
    raise SystemExit("couldn't read the channel")
sr.CHANNEL = ch
print("channel", ch, "; serving", flush=True)
print("done" if rm.serve_orders(hwnd) else "couldn't get back to the Entrance", flush=True)
