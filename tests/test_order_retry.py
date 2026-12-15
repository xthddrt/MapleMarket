"""A failed buy doesn't end a buy-order visit (owner, 2026-10-15: "if a order failed ... we should still rescan the item
list in the shop. assess if there are any of that item quantity left or fully sold out. if any left buy it. then check
in the shop if theres any other items we have buy orders from then buy it ... only after all that we close shop"):
room_crawler.fast_order_visit retries a failed buy once after clearing any box (Esc), skips a sold-out row, sends the
orders to the careful way when the shop window closed, and buys the shop's other orders. Offline: the game stubbed."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


saved = {n: getattr(sr, n) for n in ("grab", "find_anchor", "row_images", "row_is_sold", "read_quantity", "click",
                                      "park_cursor", "parked_screen")}
saved_rc = {n: getattr(rc, n) for n in ("wait_for_shop", "leave_shop", "close_character_info", "on_minimap_bar",
                                         "dismiss_popup")}
saved_b = {n: getattr(buyer, n) for n in ("row_matches", "buy_order_now", "clear_box", "is_test_order")}
state = {"shop_open": True, "sold": set()}
sr.grab = lambda hwnd: "frame"
sr.find_anchor = lambda f: (10, 10) if state["shop_open"] else None
sr.row_images = lambda f, a: ["row"] * 6
sr.row_is_sold = lambda row: False
sr.read_quantity = lambda row: 2
sr.click = lambda *a, **k: None
sr.park_cursor = lambda *a, **k: None
sr.parked_screen = lambda hwnd, a: ("frame", a, True)
rc.wait_for_shop = lambda hwnd, open_=True, timeout=3.0: (10, 10)
rc.leave_shop = lambda hwnd: True
rc.close_character_info = lambda hwnd: None
rc.on_minimap_bar = lambda x, y: False
buyer.row_matches = lambda row, expect: True
buyer.is_test_order = lambda o: False
clears = []
buyer.clear_box = lambda hwnd: clears.append(1) or True
script, bought = {}, []


def buy(hwnd, anchor, o, r, q, room, listed=False, after=None):
    outs = script[o["id"]]
    out = outs.pop(0) if outs else "bought"
    if out == "CLOSE":
        state["shop_open"] = False
        out = "message: The room could not be found."
    if out == "bought":
        bought.append(o["id"])
    return out


buyer.buy_order_now = buy
base = dict(sign_x=100, sign_y=200, seller="duckbill", bundle_size=1, units=2)
batch = [dict(base, id=442, slot=1, item_name="Polearm Attack Scroll: Greater", price=20000),
         dict(base, id=443, slot=2, item_name="Cape STR Scroll: Lesser", price=10000),
         dict(base, id=444, slot=3, item_name="Bow Attack Scroll: Greater", price=30000)]
script.update({442: ["message: The room could not be found."], 443: ["cancelled: the total read (20000) isn't 1 x 10000"],
               444: ["bought"]})
left = rc.fast_order_visit(None, 11, batch)
check("the 442/443 case: each failed buy tried again and bought; the third bought too; nothing left over",
      (sorted(bought), left), ([442, 443, 444], []))

bought.clear()
script.update({442: ["sold before the click"], 443: ["bought"], 444: ["bought"]})
left = rc.fast_order_visit(None, 11, batch)
check("sold before the click: not tried again; the shop's other orders still bought", (sorted(bought), left),
      ([443, 444], []))

bought.clear()
state["shop_open"] = True
script.update({442: ["CLOSE"], 443: ["bought"], 444: ["bought"]})
left = rc.fast_order_visit(None, 11, batch)
check("the message closed the shop window: that order and the rest to the careful way", [o["id"] for o in left],
      [442, 443, 444])
check("retry_worth: game message yes; sold before the click / skip / mesos no",
      [rc.retry_worth(x) for x in ("message: The room could not be found.", "a message box is already open: not clicked",
                                   "sold before the click", "not bought: test order", "bought")],
      [True, True, False, False, False])

# The server's list decides (owner, 2026-11-26: "if packets fully agree then you should buy"; order 155: slot 7, on the
# list's second page, its cut name read as another, and the glasses were left in the shop): bought unread once the
# wheel is seen to turn the page; a notch that didn't move the list leaves the row to its reading.
import numpy as np  # noqa: E402
import packet_shop  # noqa: E402
saved_p = {n: getattr(packet_shop, n) for n in ("order_slot", "start")}
saved["scroll_list_down"] = sr.scroll_list_down
page, seen = [0], []
sr.row_images = lambda f, a: [np.full((38, 20, 3), 60 * page[0], np.uint8)] * 6
packet_shop.start = lambda log: None
packet_shop.order_slot = lambda since, o, newest=False: (6, 1)   # (slot 7, 1 left)
buyer.row_matches = lambda row, expect: False
buyer.buy_order_now = lambda hwnd, anchor, o, r, q, room, listed=False, after=None: seen.append((o["id"], r, listed)) or "bought"
glasses = [dict(base, id=155, slot=7, item_name="Orange Hard-Rimmed Glasses", price=70000, units=1)]
state["shop_open"] = True
sr.scroll_list_down = lambda hwnd, a, n: page.__setitem__(0, page[0] + n)
left = rc.fast_order_visit(None, 5, glasses)
check("order 155: the server's list puts it on page 2, the row misread: bought there (row 0), unread",
      (list(seen), left), ([(155, 0, True)], []))
page[0], seen[:] = 0, []
sr.scroll_list_down = lambda hwnd, a, n: None   # (the notch not taken)
left = rc.fast_order_visit(None, 5, glasses)
check("...the wheel not seen to move the list: not bought unread; to the careful way", (seen, [o["id"] for o in left]),
      ([], [155]))
# A row the server's newest list has sold (owner, 2026-12-15, asked for the fix that skips them: "Yes, HOME-2 builds it"):
# its order ended at once, nothing moved, turned or read for it, its picture only after the buying
saved_b.update({n: getattr(buyer, n) for n in ("order_gone", "miss_shot")})
did = []   # (everything done in the shop, in order)
sr.scroll_list_down = lambda hwnd, a, n: did.append("wheel") or page.__setitem__(0, page[0] + n)
saved["scroll_list_up"] = sr.scroll_list_up
sr.scroll_list_up = lambda hwnd, a: did.append("wheel") or page.__setitem__(0, page[0] - 1)
sr.park_cursor = lambda *a, **k: did.append("park")
buyer.order_gone = lambda o, why: did.append(("gone", o["id"], why.split(" (")[0]))
buyer.miss_shot = lambda hwnd, i, why, frames=(): did.append(("shot", i))
page[0], seen[:] = 0, []
packet_shop.order_slot = lambda since, o, newest=False: (6, 0) if newest else (6, 1)   # (sold since the shop opened)
left = rc.fast_order_visit(None, 5, glasses)
check("sold since the shop opened by the newest list: ended, no page turned, nothing parked or read",
      (list(seen), list(did), left), ([], [("gone", 155, "sold before the click"), ("shot", 155)], []))
check("...its result reads as sold before us on the Buyers tab", __import__("buyers").from_result(
    {"status": "done", "result": "not bought: sold before the click (by the server's list of its shop)"}), "sold_before")
did.clear()
packet_shop.order_slot = lambda since, o, newest=False: None if newest else (6, 0)   # (sold as it opened, no list since)
left = rc.fast_order_visit(None, 5, glasses)
check("sold as the shop opened, no list since: the same", (list(seen), list(did), left),
      ([], [("gone", 155, "sold before the click"), ("shot", 155)], []))
did.clear()
packet_shop.order_slot = lambda since, o, newest=False: (6, 0 if "wheel" in did else 1)
left = rc.fast_order_visit(None, 5, glasses)
check("sold while the page turned: ended there, the row not read", (list(seen), list(did), left),
      ([], ["park", "wheel", ("gone", 155, "sold before the click"), ("shot", 155)], []))

# order 5414's shop (2026-12-15 09:04:38): nine orders, slots 9-11 sold as it opened and slot 8 0.04 s later; the buyer
# went to look at slots 8 and 10 between its second and its third buy
profit = {3: 136_499, 4: 31_000, 5: 30_000, 6: 29_000, 7: 60_000, 8: 31_867, 9: 28_000, 10: 31_867, 11: 28_000}
nine = [dict(base, id=5400 + k, slot=k, item_name=f"slot {k}", price=50000, units=1, expected_profit=p)
        for k, p in profit.items()]
gone_at_open, sold_now = {9, 10, 11}, {8, 9, 10, 11}
packet_shop.order_slot = lambda since, o, newest=False: (o["slot"] - 1, int(o["slot"] not in (sold_now if newest else gone_at_open)))
buyer.buy_order_now = (lambda hwnd, anchor, o, r, q, room, listed=False, after=None:
                       did.append(("buy", o["slot"], r, listed)) or sold_now.add(o["slot"]) or "bought")
page[0] = 0
did.clear()
left = rc.fast_order_visit(None, 5, nine)
check("order 5414's shop: the five unsold bought by the list, best first, two page turns, no look at the sold four",
      ([d for d in did if d in ("park", "wheel") or d[0] == "buy"], left),
      ([("buy", 3, 2, True), "wheel", ("buy", 7, 0, True), "wheel", ("buy", 4, 3, True), ("buy", 5, 4, True),
        ("buy", 6, 5, True)], []))
check("...the sold four ended once each, their pictures after the last buy",
      (sorted(d[1] for d in did if d[0] == "gone"), sorted(d[1] for d in did[-4:] if d[0] == "shot")),
      ([5408, 5409, 5410, 5411], [5408, 5409, 5410, 5411]))
sold_now = {3, 8, 9, 10, 11}   # (the best one sold too: the first unsold one on page 2)
page[0] = 0
did.clear()
rc.fast_order_visit(None, 5, nine)
check("...the best one sold too: straight to the best unsold", [d for d in did if d in ("park", "wheel") or d[0] == "buy"][:3],
      ["park", "wheel", ("buy", 7, 0, True)])
sr.park_cursor = lambda *a, **k: None
sr.scroll_list_down = lambda hwnd, a, n: page.__setitem__(0, page[0] + n)
buyer.miss_shot = saved_b["miss_shot"]
buyer.buy_order_now = lambda hwnd, anchor, o, r, q, room, listed=False, after=None: seen.append((o["id"], r, listed)) or "bought"
# No server list: the screen's reading as before
page[0], seen[:] = 0, []
packet_shop.order_slot = lambda since, o, newest=False: None
buyer.row_matches = lambda row, expect: True
rc.fast_order_visit(None, 5, [dict(glasses[0], slot=1)])
check("no server data: the row's own reading decides, as before", list(seen), [(155, 0, False)])
buyer.row_matches = lambda row, expect: False
page[0] = 0
packet_shop.order_slot = lambda since, o, newest=False: (6, 1)
# The server's list of the order's own shop has no such offer: gone, ended so, no screen; another seller's shop opened:
# the order's shop looked for in the room as before
saved_p.update({n: getattr(packet_shop, n) for n in ("opened_seller",)})
gone = []
buyer.order_gone = lambda o, why: gone.append((o["id"], why.split(" (")[0]))
packet_shop.order_slot = lambda since, o, newest=False: False
seen[:] = []
for shop_of, want in (("duckbill", ([], [(155, "sold before we got there")], [])), ("someone", ([], [], [155]))):
    gone[:] = []
    packet_shop.opened_seller = lambda since, s=shop_of: s
    left = rc.fast_order_visit(None, 5, glasses)
    check(f"the server's list has no such offer, the shop {shop_of!r}'s: "
          + ("ended as gone, nothing read" if shop_of == "duckbill" else "to the careful way"),
          (list(seen), list(gone), [o["id"] for o in left]), want)

# Anyone else in the shop, or not known (owner, 2026-12-01: "if there is another player in the shop you go for the highest
# profit item first"): the order expected to make the most first, back up a page for the next if need be; alone: by
# the list's order, as before
saved_p["FEED"] = packet_shop.FEED
slots = {301: 1, 302: 7}   # (page 1 row 1; page 2 row 1)
packet_shop.order_slot = lambda since, o, newest=False: (slots[o["id"]], 1)
packet_shop.opened_seller = lambda since: "duckbill"
buyer.row_matches = lambda row, expect: True
sr.scroll_list_down = lambda hwnd, a, n: page.__setitem__(0, page[0] + n)
sr.scroll_list_up = lambda hwnd, a: page.__setitem__(0, page[0] - 1)
order_seen = []   # (its own list: the checks above hold seen itself)
buyer.buy_order_now = lambda hwnd, anchor, o, r, q, room, listed=False, after=None: order_seen.append((o["id"], r, listed)) or "bought"
two = [dict(base, id=301, slot=2, item_name="A", price=1000, units=1, expected_profit=50_000),
       dict(base, id=302, slot=8, item_name="B", price=2000, units=1, expected_profit=600_000)]


class Feed:
    def __init__(self, alone):
        self.alone = alone

    def alone_in_shop(self):
        return self.alone

    def fresh(self):   # (no recording to wait on for the shop's answer: the screen's, stubbed)
        return False


# (owner, 2026-12-04: "we should go for the best deal first always": alone too, since order 1125)
for feed in (Feed(False), None, Feed(True)):
    packet_shop.FEED = feed
    page[0], order_seen[:] = 0, []
    left = rc.fast_order_visit(None, 5, two)
    who = "alone" if feed and feed.alone else "someone else in" if feed else "not known"
    check(f"two orders, {who}: the 600k one first, then back up a page",
          (list(order_seen), left, page[0]), ([(302, 1, True), (301, 1, True)], [], 0))
# (owner, 2026-12-01: "the mouse goes to the scroll bar even when the item to buy is on the first page ... just directly
#  buy"): the first buy on page 1 by the server's list: the cursor not parked on the scrollbar first; on page 2: parked
parks = []
sr.park_cursor = lambda *a, **k: parks.append(1)
packet_shop.FEED = Feed(True)
for only, want in ((two[:1], 0), (two[1:], 1)):
    page[0], parks[:] = 0, []
    rc.fast_order_visit(None, 5, only)
    check(f"the first buy on page {1 + slots[only[0]['id']] // 6}: " + ("straight to its row" if not want else "parked first"),
          len(parks), want)

# The careful way (crawl_room for what the fast buy couldn't reach), packets first too: in the shop it opened, the
# orders the server's list has are bought by slot (buy_in_shop), one gone from it ended so; what the list can't tell,
# and another shop's orders, stay for the screen's reading
saved_rc["buy_in_shop"] = rc.buy_in_shop
mine = dict(base, id=201, slot=9, seller="duckbill", item_name="A", price=1)
gone_o = dict(base, id=202, slot=3, seller="duckbill", item_name="B", price=2)
unknown = dict(base, id=203, slot=4, seller="duckbill", item_name="C", price=3)
other = dict(base, id=204, slot=1, seller="someone", item_name="D", price=4)
answers = {201: (8, 1), 202: False, 203: None, 204: False}
packet_shop.order_slot = lambda since, o, newest=False: answers[o["id"]]
packet_shop.opened_seller = lambda since: "duckbill"
handed = []
rc.buy_in_shop = lambda hwnd, a, here, t0, room, by_server=None: handed.append([o["id"] for o in here]) or []
buyer.ORDERS[:] = [mine, gone_o, unknown, other]
got = rc.orders_by_server(None, (10, 10), 0.0, 5)
check("careful way: the shop's seller told; its listed and gone orders by the server's list, the rest left to the screen",
      (got, list(handed), [o["id"] for o in buyer.ORDERS]), ("duckbill", [[201, 202]], [203, 204]))
handed[:] = []
packet_shop.opened_seller = lambda since: None
answers.update({201: None, 202: None})
buyer.ORDERS[:] = [mine, gone_o, unknown]
check("careful way, no server data: nothing bought by it, every order to the screen",
      (rc.orders_by_server(None, (10, 10), 0.0, 5), handed, [o["id"] for o in buyer.ORDERS]), (None, [], [201, 202, 203]))
buyer.ORDERS.clear()

for n, v in saved_p.items():
    setattr(packet_shop, n, v)

for n, v in saved.items():
    setattr(sr, n, v)
for n, v in saved_rc.items():
    setattr(rc, n, v)
for n, v in saved_b.items():
    setattr(buyer, n, v)
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
