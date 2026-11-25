"""Live (owner, 2026-10-18: "im in channel 15 room 10 buy it"): buy one waiting buy order from where the character
stands, already in the order's channel and room (the owner walked it there). The order's shop looked for in the room as
seen now (room_crawler.crawl_room with the order as its target, buyer.py deciding as for any order), then the result
reported to the server (orders.report). The order is read from central/ops.db (deploy/fetch_central.py first).

    task_args.txt: --script tests\\buy_order_here_live.py <order id>
"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel
import orders
import room_crawler as rc
import room_mover as rm
import shop_reader as sr
import buyer  # noqa: E402
buyer.ORDERS_RUNNER = True   # (a buy-order runner: buyer.settings may be live)

oid = int(sys.argv[1])
import sqlite3
_db = sqlite3.connect(f"file:{os.path.join(sr.ROOT, 'central', 'ops.db')}?mode=ro", uri=True)   # (deploy/fetch_central.py)
_db.row_factory = sqlite3.Row
order = _db.execute("SELECT * FROM buy_orders WHERE id = ?", (oid,)).fetchone()
if order is None or order["status"] != "open":
    raise SystemExit(f"order {oid} isn't open in central/ops.db (fetch it again: deploy/fetch_central.py)")
order = dict(order)
print(f"order {oid}: {order['item_name']} x{order['units']} at {order['price']:,} ({order['seller']}, slot {order['slot']}), "
      f"channel {order['channel']} room {order['room']}", flush=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
ch = channel.current_channel(hwnd, print)
if ch != order["channel"]:
    raise SystemExit(f"we're in channel {ch}, not {order['channel']}")
sr.CHANNEL = ch
here = rm.where_am_i(hwnd, fresh=True)
if here != order["room"]:
    raise SystemExit(f"we're in {here!r}, not room {order['room']}")
since = datetime.now().astimezone().isoformat(timespec="seconds")
db = sr.open_db()
left = rc.fast_order_visit(hwnd, here, [order])
if left:
    print("  the fast way didn't get to it (we're not where a room is entered): looking at the room", flush=True)
    rc.crawl_room(hwnd, db, here, targets=left)
res = orders.outcomes([order], since)
print(f"  result: {res}", flush=True)
orders.report([order], res)
