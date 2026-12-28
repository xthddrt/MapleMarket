"""A buy order served by the game's own messages (owner, 2026-11-24): packet_shop.order_slot finds the order's offer in
the server's list of the shop opened, packet_shop.bought_since tells our buy from the client's buy request and the item
into our inventory; both answer None without a recording (the screen then decides).
Run: python tests/test_packet_buy.py"""
import json
import os
import struct
import sys
import tempfile
import time
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402

checks = []
order = {"seller": "Seller", "slot": 5, "item_id": 4000001, "price": 50, "bundle_size": 1}
ps.FEED = None
ITEM = order["item_id"]
checks.append(("no recording: the screen decides", (ps.order_slot(time.time(), order), ps.bought_since(time.time(), ITEM)),
               (None, None)))

folder = tempfile.mkdtemp()
path = os.path.join(folder, "proxy-test.jsonl")
NUM = packet_numbers.for_time(time.time_ns())


def write(direction, name, body=b"", t=None):
    side = "client" if direction == "client_to_server" else "server"
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "message", "direction": direction, "conn": 1, "time_ns": t or time.time_ns(),
                             "opcode": hex(NUM[side][name]), "body_hex": body.hex()}) + "\n")


open(path, "w").close()
feed = ps.FEED = ps.Feed(folder)
t0 = time.time()
checks.append(("a recording, no buy yet", ps.bought_since(t0, ITEM), None))
write("client_to_server", "shop_buy", b"\xa3\x73" + struct.pack("<IBHqI", 3, 4, 1, 50, 7))
checks.append(("the buy request alone isn't a buy", ps.bought_since(t0, ITEM), None))
write("server_to_client", "inventory_operation", bytes(9))
checks.append(("... nor with the minute's empty inventory message", ps.bought_since(t0, ITEM), None))
write("server_to_client", "inventory_operation", bytes(12) + struct.pack("<I", ITEM) + bytes(38))
checks.append(("request, then the item into our inventory: bought", ps.bought_since(t0, ITEM),
               {"slot": 4, "quantity": 1, "price": 50}))
checks.append(("... not another item", ps.bought_since(t0, ITEM + 1), None))
# our own store (:8, 2026-11-25): an item put in is the same client message with u32 2, never a buy; its slot emptied
write("client_to_server", "shop_buy", b"\xa3\x73" + struct.pack("<IBHHHq", 2, 2, 3, 1, 1, 28_999))
feed.poll()
checks.append(("an item put into our own store isn't a buy", len(feed.buys), 1))


def change(*fields):
    """An inventory message of one change: its type, tab and slot (a move's also: the slot it goes to)."""
    return b"\x72\x00\x01\x00" + struct.pack("<iBBBH" + "h" * (len(fields) - 3), 1, 0, *fields)


inv = {"use": {3: [2040001, 1], 4: [2040002, 5]}, "setup": {}, "etc": {}, "cash": {}, "other": 0}
checks.append(("its slot emptied in the inventory (change type 3)",
               (ps.apply_inventory_ops(inv, change(3, 2, 3)), inv["use"]),
               (True, {4: [2040002, 5]})))
# a move within a tab (change type 2; :8 2026-11-28 08:47, Equip slot 2 -> 6: the item put back after a missed store drop),
# the message as recorded; and one onto a taken slot: the two swap
inv = {"equip": {2: [1060063, 1]}, "use": {3: [2040001, 1], 4: [2040002, 5]}, "setup": {}, "etc": {}, "cash": {}, "other": 0}
checks.append(("an item moved within its tab: known still (was: the inventory lost until the next login)",
               (ps.apply_inventory_ops(inv, bytes.fromhex("720001000100000000020102000600")), inv["equip"]),
               (True, {6: [1060063, 1]})))
checks.append(("... onto a taken slot: the two swap",
               (ps.apply_inventory_ops(inv, change(2, 2, 3, 4)), inv["use"]),
               (True, {4: [2040001, 1], 3: [2040002, 5]})))
checks.append(("... to a worn place: not followed", ps.apply_inventory_ops(inv, change(2, 1, 6, -5)), False))
checks.append(("no item list from the server since: our store's list isn't known this way", ps.store_list(time.time()), None))
# equipment (owner, 2026-11-25: bought, so listed): a piece into the Equip tab keeps its record (its stats price it)
_real_item = ps._item
ps._item = lambda b, off, strict=True: ({"item_id": 1302000, "qty": None, "stats": {"x": 7}}, off + 3)
try:
    inv = {"equip": {}, "use": {}, "setup": {}, "etc": {}, "cash": {}, "other": 0}
    ok = ps.apply_inventory_ops(inv, change(0, 1, 2) + bytes(3))
    checks.append(("a piece bought: in the Equip tab at its position, its record kept",
                   (ok, dict(inv["equip"])), (True, {2: [1302000, 1, {"item_id": 1302000, "qty": None, "stats": {"x": 7}}]})))
    ok = ps.apply_inventory_ops(inv, change(3, 1, 2))
    checks.append(("... and gone from it when listed or sold", (ok, inv["equip"]), (True, {})))
    # the Deco tab (NX items) is the inventory's kind 6: an NX bought and listed keeps the inventory known
    inv["deco"] = {}
    ok = ps.apply_inventory_ops(inv, change(0, 6, 2) + bytes(3))
    got = dict(inv["deco"])
    ok2 = ps.apply_inventory_ops(inv, change(3, 6, 2))
    checks.append(("an NX into the Deco tab (kind 6), then listed: known throughout",
                   (ok, got, ok2, inv["deco"]), (True, {2: [1302000, 1]}, True, {})))
finally:
    ps._item = _real_item
worn, piece = {5: {"item_id": 1040002}}, {2: {"item_id": 1302000}}
lists = [worn, {}, {}, piece, {}, {}, {}, {}, {}, {}, {}, {}, {}]
checks.append(("the Equip tab's list found by a piece we were sent (the 4th here), never what's worn; none: not known",
               (ps.learn_equip_list(lists, {2: [1302000, 1]}), ps.learn_equip_list(lists, {5: [1040002, 1]}),
                ps.learn_equip_list(lists, {})), (3, None, None)))
checks.append(("... not for a later double-click", ps.bought_since(time.time() + 1, ITEM), None))

# order_slot: the list's slots as parse_items gives them (the bodies themselves: tests/test_packet_shop*.py)
REST = dict.fromkeys(("qty", "stats", "slots_left", "upgrades", "serial", "expires_at", "tag", "pet_name", "pet_level"),
                     None)
slots = [dict(REST, kind=2, item_id=4000000, price=9, per=1, bundles=3)] * 4 + [
    dict(REST, kind=2, item_id=4000001, price=50, per=1, bundles=0),
    dict(REST, kind=2, item_id=4000001, price=50, per=1, bundles=20)]
saved = ps.parse_header, ps.parse_items, ps.item_name
ps.parse_items, ps.item_name = (lambda b: slots), (lambda i: "Item")
try:
    for seller, want, what in (("Seller", (5, 20), "the order's slot sold: the same offer on the next slot"),
                               ("Other", False, "another seller's shop: not here")):
        ps.parse_header = lambda b, s=seller: {"seller": s}
        feed.opens[:] = [(time.time_ns(), b"", b"")]
        checks.append((what, ps.order_slot(t0, order), want))
        checks.append((f"... opened_seller tells whose shop it was ({seller})", ps.opened_seller(t0), seller))
    ps.parse_header = lambda b: {"seller": "Seller"}
    slots[5] = dict(slots[5], bundles=0)
    checks.append(("every such slot sold: the order's own slot, 0 left", ps.order_slot(t0, order), (4, 0)))
    checks.append(("another price: not here", ps.order_slot(t0, dict(order, price=49)), False))
    slots[:] = [dict(REST, kind=1, item_id=1302010, price=50, per=1, bundles=1, stats={}, slots_left=0)] * 4 + [
        dict(REST, kind=1, item_id=4000001, price=50, per=1, bundles=0, stats={}, slots_left=0),
        dict(REST, kind=1, item_id=4000001, price=50, per=1, bundles=1, stats={}, slots_left=0)]
    feed.opens[:] = [(time.time_ns(), b"", b"")]
    checks.append(("equipment: the order's copy sold, another copy of it at that price in the next slot: not that one",
                   ps.order_slot(t0, order), (4, 0)))
    # (the order's copy by its serial: owner, 2026-11-29)
    slots[4] = dict(slots[4], bundles=1, serial="aaaaaaaaaa000000")
    feed.opens[:] = [(time.time_ns(), b"", b"")]
    checks.append(("equipment with the order's serial in its slot: that copy",
                   ps.order_slot(t0, dict(order, serial="aaaaaaaaaa000000")), (4, 1)))
    feed.opens[:] = [(time.time_ns(), b"", b"")]
    checks.append(("... another copy put in its slot at its price (another serial): not here",
                   ps.order_slot(t0, dict(order, serial="bbbbbbbbbb000000")), False))
    feed.opens[:] = [(time.time_ns(), b"", b"")]
    checks.append(("... an order without a serial (older code): its slot, as before", ps.order_slot(t0, order), (4, 1)))
    feed.opens[:] = []
    checks.append(("no shop opened since the click: the screen decides", ps.order_slot(time.time(), order), None))
finally:
    ps.parse_header, ps.parse_items, ps.item_name = saved
    ps.FEED = None

# our mesos, as the server tells them: in the character's data (a login or channel change) and in an own stat change
def field(mesos, text=b""):
    b = bytearray(1200)
    off = 273 + (2 + len(text) if text else 0)
    b[272] = 1 if text else 0
    if text:
        b[273:275], b[275:275 + len(text)] = struct.pack("<H", len(text)), text
    b[off + 60:off + 68], b[off + 68:off + 76] = ps.NO_DATE, struct.pack("<q", mesos)
    return bytes(b)


stat = b"\x7e\x00" + bytes([0, 0, 1]) + struct.pack("<Iq", 0x40000, 51_234) + b"\x00\x00"
checks += [("mesos in the character's data, no text before", ps.field_mesos(field(51_234)), 51_234),
           ("... with a text before", ps.field_mesos(field(51_234, b"Adds")), 51_234),
           ("... a room's set field has none", ps.field_mesos(bytes(103)), None),
           ("... bytes that don't fit: not known", ps.field_mesos(bytes(1200)), None),
           ("mesos in an own stat change", ps.stat_mesos(stat), 51_234),
           ("... another stat's change: none", ps.stat_mesos(b"\x7e\x00" + bytes([0, 0, 1, 0, 0, 0, 0, 1, 2, 0])), None)]
open(path, "w").close()
feed = ps.FEED = ps.Feed(folder)
write("server_to_client", "set_field", field(51_234))
write("server_to_client", "own_stat_changed", stat[:9] + struct.pack("<q", 51_200) + b"\x00\x00")
checks.append(("the latest the server told: the stat change after the load", (ps.mesos_now() or (0, None))[1], 51_200))
ps.FEED = None

# our own store's sales, from its SOLD ITEMS list (:8's first sale, 2026-11-25: 5 scrolls at 1,999, fee 299)
import store_policy  # noqa: E402
sale = lambda buyer, item, n, paid: (struct.pack("<H", len(buyer)) + buyer + struct.pack("<HIHqq", 1, item, n, paid, paid * 3 // 100))
sold = lambda *rows: b"\x78\x05" + struct.pack("<IqqH", 1, 0, 0, len(rows)) + b"".join(rows)
first, second = sale(b"Bo", 2040002, 5, 9995), sale(b"Al", 2040001, 1, 28999)
checks.append(("the sold list read", ps.parse_sold(sold(first)),
               [{"buyer": "Bo", "slot": 1, "item_id": 2040002, "units": 5, "paid": 9995, "fee": 299}]))
store_policy.STORE_SALES = os.path.join(folder, "store_sales.jsonl")
store_policy.BUYER_PROFILES = os.path.join(folder, "buyer_profiles.jsonl")
saved_sold, added, tick = ps.store_sold, [], iter(range(1, 99))
later = lambda: time.time_ns() + next(tick) * 10 ** 9   # (a store's session is known by its first sale's second)
try:
    for body in (sold(), sold(first), sold(first), sold(first, second), sold(second)):   # (the last: a new store's list)
        ps.store_sold = lambda b=body: (later(), ps.parse_sold(b))
        added.append([(r["row"], r["buyer"], r["net"]) for r in store_policy.record_packet_sales(log=lambda m: None)])
    # the log's last line cut short by a crash (a full disk): that sale written again on a line of its own, once
    with open(store_policy.STORE_SALES, "rb+") as fh:
        whole = fh.read()
        fh.truncate(len(whole) - 20)
    ps.store_sold = lambda: (later(), ps.parse_sold(sold(second)))
    cut = [[(r["row"], r["buyer"]) for r in store_policy.record_packet_sales(log=lambda m: None)] for _ in range(3)]
    with open(store_policy.STORE_SALES, "rb") as fh:
        lines = fh.read().split(b"\n")
    # ... an earlier line of the open store's lost: that one alone again, in its session
    ps.store_sold = lambda: (later(), ps.parse_sold(sold(second, first)))
    store_policy.record_packet_sales(log=lambda m: None)
    rows = store_policy._jsonl(store_policy.STORE_SALES)
    with open(store_policy.STORE_SALES, "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows[:-2]) + "{broken\n" + json.dumps(rows[-1]) + "\n")
    mid = [[(r["row"], r["buyer"], r["session"] == rows[-1]["session"]) for r in store_policy.record_packet_sales(log=lambda m: None)]
           for _ in range(2)]
finally:
    ps.store_sold = saved_sold
checks.append(("sales logged once each, a new store's list from its first row",
               added, [[], [(0, "Bo", 9696)], [], [(1, "Al", 28130)], [(0, "Al", 28130)]]))
checks.append(("the sales log's last line cut short: that sale logged again once, on its own line",
               (cut, len(lines), lines[-1]), ([[(0, "Al")], [], []], 5, b"")))
checks.append(("... a broken line before the last: that sale alone, in the same session, once", mid, [[(0, "Al", True)], []]))

# one money account: an order it can't afford gets no trip, by the server's own number (room_mover.serve_orders)
import buyer  # noqa: E402
import money_swap  # noqa: E402
import orders  # noqa: E402
import room_mover  # noqa: E402
O = {"id": 9, "machine": "pc", "seen_at": "2026-11-25T00:00:00-06:00", "channel": 5, "room": 2, "seller": "Bo", "slot": 1,
     "item_id": ITEM, "item_name": "Item", "price": 400, "bundle_size": 1, "units": 1, "sign_x": 1, "sign_y": 2}
claims, reported, trips = [[O], [dict(O, id=10, price=90)], []], [], []
saved = (orders.claim, orders.report, buyer.order_units, money_swap.dual, ps.mesos_now, room_mover.order_trip,
         room_mover.back_to_entrance, buyer.LAST_MESOS[0], buyer._MESOS_OK[0])
orders.claim = lambda: claims.pop(0) if claims else []
orders.report = lambda batch, results, **k: reported.append(dict(results)) or {}
buyer.order_units = lambda o: (None, "")
money_swap.dual = lambda: False
ps.mesos_now = lambda: (time.time_ns(), 100)
room_mover.order_trip = lambda hwnd, batch, log, db: trips.append([o["id"] for o in batch]) or {o["id"]: "bought" for o in batch}
backs, logins = [], []
room_mover.back_to_entrance = lambda hwnd, log=print: backs.append(1) or True
try:
    room_mover.serve_orders(None, log=lambda *a: None)
    # logged out while it holds nothing (owner, 2026-11-25): an order it can't afford costs no login; one it can logs in,
    # into the order's channel
    room_mover.LOGGED_OUT[0] = True
    room_mover.LOG_IN[0] = lambda ch: logins.append(ch) or room_mover.LOGGED_OUT.__setitem__(0, False)
    claims[:] = [[dict(O, id=11)], []]
    room_mover.serve_orders(None, log=lambda *a: None)
    out_still = (list(logins), len(trips), len(backs), room_mover.LOGGED_OUT[0])
    claims[:] = [[dict(O, id=12, price=90, channel=23)], []]
    room_mover.serve_orders(None, log=lambda *a: None)
    back_in = (list(logins), trips[-1], len(backs), room_mover.LOGGED_OUT[0])
    del trips[1:], reported[2:]
finally:
    room_mover.LOGGED_OUT[0], room_mover.LOG_IN[0] = False, None
    (orders.claim, orders.report, buyer.order_units, money_swap.dual, ps.mesos_now, room_mover.order_trip,
     room_mover.back_to_entrance, buyer.LAST_MESOS[0], buyer._MESOS_OK[0]) = saved
checks.append(("logged out: an order we can't afford: no login, no trip, no walk back; one we can: a login into its "
               "channel, then the trip", (out_still, back_in), (([], 1, 1, True), ([23], [12], 2, False))))
checks.append(("100 mesos by the server: no trip for a 400 order, a trip for a 90 one", (trips, reported),
               ([[10]], [{9: "not bought: the money account can't afford it"}, {10: "bought"}])))

conclude(checks)
