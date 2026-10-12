"""Live test (owner, 2026-10-11 night): a buy signal from this PC makes the money account buy for real.

Run on a scraping PC (not the money account), in the game, in a Free Market room entered the usual way (the
character standing where the mover leaves it; it isn't moved):

    .venv\\Scripts\\python tests/order_test_send.py

It reads the room's shops one by one, as a crawl does (nothing is bought here; the shops read are saved as usual),
until it finds an
offer read exactly whose bundle costs under buyer.TEST_MAX_MESOS (100) mesos, then sends a TEST buy order for one
bundle of it (machine "<this PC>-test": buyer.TEST_TAG) with where the shop is (channel, room, sign point, title,
seller, slot), and leaves the shop. The money account (config "money_account" and "buy_live" true, its scraper
running) claims it within seconds, goes to the channel and room, opens that shop and buys exactly that one bundle
(buyer.TEST_ORDERS: the row re-read and the total checked; the pricing rules not applied), then reports and goes
back to its scraping. This script then watches the server's queue until the order is claimed and done.

Logs: here, logs/orders.jsonl ("sent" with the order id); on the money account, its crawl log ("=== buy order trip",
"TEST ORDER <id> ...", "order <id>: bought ..."), logs/orders.jsonl and logs/buys.jsonl ("test_order": <id>).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer
import channel
import login
import orders
import room_crawler as rc
import room_mover as rm
import shop_reader as sr
import sync_client

cfg = sync_client.load_config()
if cfg.get("money_account"):
    raise SystemExit("this PC is the money account: run the test from a scraping PC")
found = {}


def hook(page, first_slot, hwnd, anchor, seller, room):
    """Instead of the buy check: the first cheap offer read exactly becomes a test order."""
    if found:
        return 0
    for it in page:
        if it.get("sold") or not buyer.verified(it) or not it.get("price") or not it.get("bundle_size"):
            continue
        if it["price"] >= buyer.TEST_MAX_MESOS:
            continue
        sign = sr.CURRENT_SIGN or (None, None)
        order = {"machine": f"{cfg.get('machine')}{buyer.TEST_TAG}", "seen_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                 "channel": sr.CHANNEL, "room": room, "seller": seller, "title": sr.CURRENT_TITLE,
                 "sign_x": sign[0], "sign_y": sign[1], "slot": first_slot + it["position"] + 1,
                 "item_id": it["item_id"], "item_name": it["item_name"], "price": it["price"],
                 "bundle_size": it["bundle_size"], "units": it["bundle_size"], "buy_limit": None, "fair": None,
                 "expected_profit": None}
        r = sync_client.post(cfg, "/api/orders", {"orders": [order]})
        orders._log({"sent": order, "ids": r.get("ids")})
        found.update(order, id=(r.get("ids") or [None])[0])
        print(f"TEST ORDER sent (id {found['id']}): {it['item_name']} x{it['bundle_size']} at {it['price']:,} mesos, "
              f"seller {seller!r}, slot {order['slot']}, channel {sr.CHANNEL} room {room}, sign {sign}, "
              f"title {sr.CURRENT_TITLE!r}", flush=True)
        return 0
    return 0


hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game")
want = int(sys.argv[sys.argv.index("--room") + 1]) if "--room" in sys.argv else 1   # (default room 1; task_runner --script passes no arguments)
where = rm.where_am_i(hwnd, fresh=True)
ch = channel.current_channel(hwnd)
if ch is None:
    raise SystemExit("couldn't read the channel")
sr.CHANNEL = ch
entered = False
if where == "entrance" and want is not None:   # (--room N: in the Entrance, go into room N the mover's way)
    if not rm.enter_room(hwnd, want):
        raise SystemExit(f"couldn't get into room {want}")
    where, entered = want, True
if not isinstance(where, int):
    raise SystemExit(f"not in a Free Market room (the map reads {where!r}): enter one first, or --room N from the "
                     "Entrance")
room = where
rm.set_location(room)
print(f"channel {ch}, room {room}: looking for an offer under {buyer.TEST_MAX_MESOS} mesos", flush=True)

buyer.on_page = hook                       # (crawl_room installs buyer.on_page as the page hook)
rc.INTERRUPT = lambda: bool(found)         # stop between two shops once the order is sent
db = sr.open_db()
try:
    rc.crawl_room(hwnd, db, room)
finally:
    rc.INTERRUPT = None
    rc.leave_shop(hwnd)
    rc.park_for_room_shot(hwnd)
    if entered:
        rm.leave_room(hwnd)   # (back to the Entrance, as it started)
if not found:
    raise SystemExit(f"no offer under {buyer.TEST_MAX_MESOS} mesos read exactly in this room: try another room")

print("waiting for the money account (the server's queue; Ctrl+C stops watching, the order stays)", flush=True)
t0, last = time.time(), None
while time.time() - t0 < 45 * 60:
    try:
        p = sync_client.get(cfg, "/api/orders/pending", timeout=10)
    except Exception as e:
        p = {"error": f"{type(e).__name__}: {e}"}
    if p != last:
        print(f"  {time.strftime('%H:%M:%S')} queue: {p}", flush=True)
        last = p
    if p.get("open") == 0:
        print("the order was claimed by the money account: watch its crawl log for the result "
              f"(\"order {found['id']}: ...\")", flush=True)
        break
    time.sleep(5)
