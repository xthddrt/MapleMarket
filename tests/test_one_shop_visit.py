"""One shop, one visit (owner, 2026-12-07: "if its in one shop you always complete buying in that one shop"): orders made
for a shop after the buyer's claim are claimed while it's in that shop (central_server.claim_orders' "shop": that shop's
orders only, by the same rules) and bought before it leaves (room_crawler.more_here, from buy_in_shop); what the visit
doesn't take goes to orders.LATER for the next trip. The case: Illusionists in TwilySpark's shop at 00:35, 6 of 12
listings claimed, the other 6's orders made a second later; it walked out and back in for them. Offline: a temp server
database, the game stubbed. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_oneshop_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402

checks = []
cs.DB = cs.open_db()


def order(slot, **kw):
    o = {"machine": "mini-10", "seen_at": "2026-12-07T00:35:14-06:00", "channel": 32, "room": 5, "seller": "TwilySpark",
         "title": "cheap", "sign_x": 441, "sign_y": 483, "slot": slot, "item_id": 1087000 + slot,
         "item_name": f"item {slot}", "price": 10000, "bundle_size": 1, "units": 1, "buy_limit": 70000.0, "fair": 78000.0,
         "expected_profit": 63719.0}
    o.update(kw)
    return o


ids = lambda got: sorted(o["id"] for o in got)   # noqa: E731
first = cs.post_orders({"orders": [order(s) for s in range(1, 7)]})["ids"]
got = cs.claim_orders({"machine": "linux-home-2-E"})["orders"]
checks.append(("the trip's claim: the 6 orders made so far", ids(got), sorted(first)))
late = cs.post_orders({"orders": [order(s) for s in range(7, 13)]})["ids"]
other_shop = cs.post_orders({"orders": [order(3, seller="Someone", sign_x=700)]})["ids"]
far = cs.post_orders({"orders": [order(1, channel=10, room=3, seller="Rich", expected_profit=900000.0)]})["ids"]
shop = {"channel": 32, "room": 5, "seller": "twilyspark"}   # (the seller's name in any case)
got = cs.claim_orders({"machine": "linux-home-2-E", "shop": shop})["orders"]
checks.append(("in the shop: only its 6 late orders, not the same room's other shop, not the richer order elsewhere",
               ids(got), sorted(late)))
checks.append(("... none left there", cs.claim_orders({"machine": "linux-home-2-E", "shop": shop})["orders"], []))
got = cs.claim_orders({"machine": "linux-home-2-E"})["orders"]
checks.append(("a claim with no shop: the most profitable room first, as before", ids(got), sorted(far)))
got = cs.claim_orders({"machine": "linux-home-2-E"})["orders"]
checks.append(("... then the other shop's", ids(got), sorted(other_shop)))
raced = cs.post_orders({"orders": [order(s, seller="Racer", room=6) for s in (1, 2)]})["ids"]
cs.post_orders({"orders": [order(4, seller="Elsewhere", room=6)]})
got = cs.claim_orders({"machine": "linux-home-2-D", "race": True, "shop": {"channel": 32, "room": 6, "seller": "Racer"}})
checks.append(("racing: that shop's orders only", ids(got["orders"]), sorted(raced)))

# ---- the buyer: room_crawler.fast_order_visit with the game stubbed (as tests/test_order_retry.py) ----
import buyer  # noqa: E402
import orders  # noqa: E402
import packet_shop  # noqa: E402
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402
import traders  # noqa: E402

saved = [(m, n, getattr(m, n)) for m, names in (
    (sr, ("grab", "find_anchor", "row_images", "row_is_sold", "read_quantity", "click", "park_cursor", "parked_screen")),
    (rc, ("wait_for_shop", "leave_shop", "close_character_info", "on_minimap_bar", "dismiss_popup")),
    (buyer, ("row_matches", "buy_order_now", "clear_box", "is_test_order", "order_units", "mesos_from_server",
             "mesos_confirmed", "after_buy_pause")),
    (packet_shop, ("start", "order_slot")), (orders, ("claim", "pending")), (traders, ("split_whole",)))
    for n in names]
sr.grab = lambda hwnd: "frame"
sr.find_anchor = lambda f: (10, 10)
sr.row_images = lambda f, a: ["row"] * 6
sr.row_is_sold = lambda row: False
sr.read_quantity = lambda row: 1
opens = []
sr.click = lambda *a, **k: opens.append(1)
sr.park_cursor = lambda *a, **k: None
sr.parked_screen = lambda hwnd, a: ("frame", a, True)
rc.wait_for_shop = lambda hwnd, open_=True, timeout=3.0: (10, 10)
rc.leave_shop = lambda hwnd: True
rc.close_character_info = rc.dismiss_popup = lambda hwnd: None
rc.on_minimap_bar = lambda x, y: False
buyer.row_matches = lambda row, expect: True
buyer.clear_box = lambda hwnd: False
buyer.is_test_order = lambda o: o.get("machine", "").endswith("-test")
buyer.order_units = lambda o: (0, "not worth it") if o.get("declined") else (None, "go")
buyer.mesos_from_server = buyer.mesos_confirmed = lambda: True
buyer.after_buy_pause = lambda *a, **k: None
packet_shop.start = lambda log: None
packet_shop.order_slot = lambda since, o, newest=False: (o["slot"] - 1, 1)
bought = []
buyer.buy_order_now = lambda hwnd, anchor, o, r, q, room, listed=False, after=None: bought.append(o["id"]) or "bought"
claims, queue, open_ = [], [], [True]
orders.pending = lambda: open_[0]
orders.claim = lambda shop=None: claims.append(shop) or (queue.pop(0) if queue else [])


def o(i, slot, **kw):
    return {**dict(id=i, slot=slot, channel=32, room=5, seller="TwilySpark", sign_x=441, sign_y=483, item_name=f"i{i}",
                   price=10000, bundle_size=1, units=1, expected_profit=63719, machine="mini-10"), **kw}


batch = [o(1822, 1), o(1823, 2), o(1824, 3)]
late = [o(1828, 4), o(1829, 5, expected_profit=99609)]
elsewhere, declined, test = o(1830, 1, seller="Someone"), o(1831, 6, declined=True), o(1832, 6, machine="x-test")
queue[:] = [late + [elsewhere, declined, test]]
orders.LATER.clear()
traders.split_whole = lambda b, m: (b, [])
left = rc.fast_order_visit(None, 5, batch)
checks.append(("the late orders bought in the same visit, the richer first; the shop opened once", (list(bought), len(opens), left),
               ([1822, 1823, 1824, 1829, 1828], 1, [])))
checks.append(("asked for that shop's orders", claims[0], {"channel": 32, "room": 5, "seller": "TwilySpark"}))
checks.append(("the trip's batch has them (reported with it)", [x["id"] for x in batch], [1822, 1823, 1824, 1828, 1829]))
checks.append(("another shop's, a declined one and a test order: the next trip's", [[x["id"] for x in b] for b in
               orders.LATER], [[1830, 1831, 1832]]))
checks.append(("asked again after those, until none came", len(claims), 2))

bought.clear(), claims.clear(), orders.LATER.clear()
open_[0] = False
batch = [o(1822, 1)]
rc.fast_order_visit(None, 5, batch)
checks.append(("nothing open by the poll: no claim at all", (list(bought), list(claims)), ([1822], [])))

bought.clear(), claims.clear()
open_[0] = True
queue[:] = [[o(2000 + k, 2)] for k in range(10)]   # (a shop whose orders keep coming)
rc.fast_order_visit(None, 5, [o(1822, 1)])
checks.append((f"at most TOP_UPS ({rc.TOP_UPS}) claims in one visit", len(claims), rc.TOP_UPS))

bought.clear(), claims.clear(), orders.LATER.clear()
queue[:] = [[o(3000, 2), o(3001, 3, price=10 ** 9)]]
traders.split_whole = lambda b, m: ([x for x in b if x["price"] < m], [x for x in b if x["price"] >= m])
buyer.LAST_MESOS[0] = 7_000_000
rc.fast_order_visit(None, 5, [o(1822, 1)])
checks.append(("one our mesos don't cover: not bought here, the next trip's (handed on there)",
               (list(bought), [[x["id"] for x in b] for b in orders.LATER]), ([1822, 3000], [[3001]])))
orders.LATER.clear()

# in an upstairs room without the jump (the order's shop below the top row), the sign point missed, no "-low" view
# here: the jump now, then the shop placed by the server's list in the raised view (owner, 2026-12-07)
import room_mover  # noqa: E402
keep = (rc.shop_answer, rc.order_click, rc.view_offset, sr.press_key, room_mover.JUMP_SETTLE_S)
answers, keys, placed_in = [None, (10, 10)], [], []
rc.shop_answer = lambda hwnd, t0, timeout=None: answers.pop(0)
rc.order_click = lambda hwnd, room, o: placed_in.append(room_mover.JUMPED.get(room)) or (450, 200, 3, 0)
rc.view_offset = lambda room: None if not room_mover.JUMPED.get(room, True) else (-591, 975)
sr.press_key, room_mover.JUMP_SETTLE_S = keys.append, 0.0
bought.clear(), claims.clear()
open_[0] = False
room_mover.JUMPED[8] = False
rc.fast_order_visit(None, 8, [o(4000, 1, room=8, sign_y=205)])
checks.append(("upstairs, no jump, the sign point missed: jumped, placed in the raised view, bought",
               (keys, placed_in, list(bought), room_mover.JUMPED[8]), (["shift"], [True], [4000], True)))
rc.shop_answer, rc.order_click, rc.view_offset, sr.press_key, room_mover.JUMP_SETTLE_S = keep

src = open(os.path.join(ROOT, "room_mover.py"), encoding="utf-8").read()
checks.append(("_serve_orders takes orders.LATER before a new claim",
               "queue.append(orders.LATER.pop(0))" in src and "trip=batch" in src, True))

for m, n, v in saved:
    setattr(m, n, v)
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
