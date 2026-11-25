"""Buying to sell to an NPC (owner, 2026-11-25: "lets do worth 2k+ and every item 25%+ under NPC ... i want as simple
decisions as possible"). Offline: the scraper's room rule (buyer.npc_offer / send_npc_room), the buyer's check of an
NPC order (order_units), NPC orders claimed after the others (central_server), each item where it pays more
(store.to_npc / plan) and the trip before the store at 20,000+ (npc_trip.sell_held).

    python tests/test_npc_buying.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import central_server as cs  # noqa: E402
import npc_trip  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []
NPC = {4010005: 100, 2000005: 2500, 2040502: 1, 5000000: 0, 1050028: 19800}   # (game_items' npc_price)
buyer.npc_price = lambda iid: NPC.get(iid, 0)

# the scraper: offers noted at 75% of the NPC price or less, sent at the room's end when they bring 2,000+
sent = []
orders.sends_orders = lambda: True
orders.send = lambda o: sent.append(o)
buyer.sync_client.load_config = lambda: {"machine": "pc6"}
sr.CURRENT_SIGN, sr.CURRENT_TITLE, sr.CHANNEL = (100, 200), "ores", 7
offer = lambda iid, price, qty=1: {"item_id": iid, "item_name": f"item {iid}", "price": price, "bundle_size": 1,
                                   "quantity": qty}
for it in (offer(4010005, 75, 20), offer(4010005, 76, 50), offer(2000005, 1875, 1)):   # (75 ok, 76 not, 1,875 = 75%)
    buyer.npc_offer(it, it["price"], 1, 3, "Bo")
buyer.send_npc_room(log=lambda m: None)
checks.append(("a room bringing 500 + 625 = 1,125 at the NPC: not sent", sent, []))
for it in (offer(4010005, 50, 30), offer(2000005, 1000, 1)):   # (1,500 + 1,500)
    buyer.npc_offer(it, it["price"], 1, 4, "Al")
buyer.send_npc_room(log=lambda m: None)
checks.append(("a room bringing 3,000: both sent as NPC orders", [(o["item_id"], o["units"], o["purpose"],
                                                                    o["expected_profit"]) for o in sent],
               [(4010005, 30, "npc", 1500), (2000005, 1, "npc", 1500)]))
sent.clear()
buyer.npc_offer(offer(2040502, 0.5), 0.5, 1, 5, "Cy")   # (a scroll: NPC price 1)
buyer.npc_offer(offer(5000000, 1), 1, 1, 5, "Cy")       # (NX: none)
checks.append(("a scroll (NPC 1) and NX (no NPC price): never noted", buyer.NPC_ROOM["orders"], []))

# the same through the scraper's page check (buyer.on_page): an ore we don't trade, at half its NPC price
buyer.feed = lambda: {}
buyer.verified = lambda it: True
buyer.NPC_ROOM.update(at=None, orders=[])
page = [{"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 40, "position": 2}]
buyer.on_page(page, 0, None, None, "Di", 6)
checks.append(("on_page: an ore at 50 (NPC 100) noted for the room, slot 3, 40 units",
               [(o["item_id"], o["slot"], o["units"], o["expected_profit"]) for o in buyer.NPC_ROOM["orders"]],
               [(4010005, 3, 40, 2000)]))
buyer.NPC_ROOM.update(at=None, orders=[])

# the buyer: an NPC order still 25%+ under, else declined
o = {"purpose": "npc", "item_id": 4010005, "price": 75, "bundle_size": 1, "units": 40}
checks.append(("order_units: an NPC order at 75%: all its units", buyer.order_units(o), (40, "for the NPC")))
checks.append(("... at 80% (the NPC price misread, or changed): declined",
               buyer.order_units(dict(o, price=80))[0], 0))

# the server: an NPC order waits for the others
cs.DB = cs.open_db()
order = lambda **k: dict({"machine": "pc6", "channel": 1, "room": 1, "seller": "x", "slot": 1, "item_id": 4010005,
                          "item_name": "ore", "price": 50, "bundle_size": 1, "units": 10}, **k)
cs.post_orders({"orders": [order(purpose="npc", channel=9, room=9)]})
cs.post_orders({"orders": [order(item_id=2043101, item_name="scroll", price=5000, seller="y")]})
got = cs.claim_orders({"machine": "linux4"})["orders"]
checks.append(("claim: the usual order first, though the NPC one is older", [r["purpose"] for r in got], [None]))
got = cs.claim_orders({"machine": "linux4"})["orders"]
checks.append(("... then the NPC order", [r["purpose"] for r in got], ["npc"]))

# the store: each item where it pays more
checks.append(("to_npc: ore NPC 100 vs the store's 95 less 3%: the NPC", store.to_npc(4010005, 95), True))
checks.append(("... Power Elixir NPC 2,500 vs the store's 2,999 less 3% (2,909): the store",
               store.to_npc(2000005, 2999), False))
checks.append(("... nothing the store can price, an NPC price: the NPC", store.to_npc(1050028, None), True))
checks.append(("... a scroll (NPC 1): never", store.to_npc(2040502, None), False))

# the trip before the store: from 20,000 at the NPC
trips = []
store.server_tab = lambda tab: {"etc": [{"slot": 0, "name": "Orihalcon Ore", "count": 199, "item_id": 4010005}]}.get(
    tab, [])
npc_trip.sync_client = buyer.sync_client
buyer.sync_client.get = lambda cfg, path, timeout=0: {"items": [{"item_id": 4010005, "fair": 95}]}
npc_trip.trip = lambda hwnd, items, log: trips.append(items) or 19900
checks.append(("199 ores (19,900 at the NPC): no trip", (npc_trip.sell_held(None, log=lambda m: None), list(trips)),
               (0, [])))
store.server_tab = lambda tab: {"etc": [{"slot": 0, "name": "Orihalcon Ore", "count": 200, "item_id": 4010005}]}.get(
    tab, [])
npc_trip.SALES_LOG = os.path.join(TMP, "npc_sales.jsonl")
checks.append(("200 ores (20,000): the trip, every unit", (npc_trip.sell_held(None, log=lambda m: None), trips),
               (19900, [[("etc", "Orihalcon Ore", 200, 100)]])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
