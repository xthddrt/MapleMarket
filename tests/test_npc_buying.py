"""Buying to sell to an NPC (owner, 2026-11-25: "the orders should just be normal orders. and you should trigger a buy
trigger if its a good enough order ... have all those items classified as npc sell. so anytime before a shop is open
you go to npc to sell them if theres atleast 25k of liquidation value or more ... some sort of discount factor based
on total fair price (in this case npc price)"). Offline: the NPC S-curve (buyer.npc_share / npc_buy), the scraper's
order (buyer.on_page -> npc_offer), the buyer's check of it (order_units), the items we sell to an NPC
(store.npc_sell / plan) and the trip before a store at 25,000+ (npc_trip.sell_held).

    python tests/test_npc_buying.py      ends with FAILURES: n
"""
import os
import time
import sys
import tempfile

TMP = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import npc_trip  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []
NPC = {4010005: 100, 2000005: 2500, 2040502: 1, 5000000: 0, 1050028: 19800, 1040067: 7000}   # (game_items' npc_price)
buyer.npc_price = lambda iid: NPC.get(iid, 0)
TRADED = {2040502, 5000000}
buyer.traded = lambda iid: iid in TRADED
import trade_items  # noqa: E402
trade_items.NOT_TRADED.clear()   # (this test's own traded items, TRADED; the not-traded list: tests/test_not_traded.py)

# the rule: at least 25% under the NPC price, and the lot brings 10,000 or more there over its cost (owner, 2026-12-07:
# "lets set NPC trip to 10k as well"; 15,000 from 2026-12-03, 10,000 from 2026-11-26): more edge for a smaller lot
share = {v: round(buyer.npc_share(v), 2) for v in (5000, 10000, 15000, 20000, 30000, 40000, 100000)}
checks.append(("npc_share by the offer's total NPC value", share,
               {5000: 0.0, 10000: 0.0, 15000: 0.33, 20000: 0.5, 30000: 0.67, 40000: 0.75, 100000: 0.75}))
checks.append(("npc_buy: 600 ores (60,000 at the NPC) at 75 each, 15,000 more: a buy; at 76: not", (
    buyer.npc_buy(4010005, 75, 600), buyer.npc_buy(4010005, 76, 600)), (True, False)))
checks.append(("... 250 ores at 60 each, exactly 10,000 more: a buy; at 61 (9,750): not", (
    buyer.npc_buy(4010005, 60, 250), buyer.npc_buy(4010005, 61, 250)), (True, False)))
checks.append(("... 400 ores at 75 (10,000 more: not from 2026-12-03 to 12-07): a buy", buyer.npc_buy(4010005, 75, 400), True))
checks.append(("... 1,000 ores at 76 (24,000 more, but only 24% under): not", buyer.npc_buy(4010005, 76, 1000), False))
checks.append(("... 100 ores at 66 (3,400 more: a buy until 2026-11-26): not", buyer.npc_buy(4010005, 66, 100), False))
checks.append(("... 20 ores (2,000) at 10 each: not (too little to be worth a trip)", buyer.npc_buy(4010005, 10, 20), False))
checks.append(("... a scroll (NPC 1) or NX (none): never", (buyer.npc_buy(2040502, 0.1, 999), buyer.npc_buy(5000000, 1, 9)),
               (False, False)))

# the scraper: a normal order, sent at once from its page check
sent = []
orders.sends_orders = lambda: True
orders.send = lambda o: sent.append(o)
buyer.sync_client.load_config = lambda: {"machine": "pc6"}
buyer.feed = lambda: {}
buyer.verified = lambda it: True
sr.CURRENT_SIGN, sr.CURRENT_TITLE, sr.CHANNEL = (100, 200), "ores", 7
page = [{"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 300, "position": 2},
        {"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 150, "position": 3}]
buyer.on_page(page, 0, None, None, "Di", 6)
checks.append(("on_page: 300 ores at 50 (15,000 more at the NPC): an order, slot 3, limit 67 (30,000 there needs 1/3 under); 150 at 50 (7,500 more): none",
               [(o["item_id"], o["slot"], o["units"], o["expected_profit"], round(o["buy_limit"]), o.get("purpose")) for o in sent],
               [(4010005, 3, 300, 15000, 67, "npc")]))

# the buyer: the same rule on the order
o = {"item_id": 4010005, "price": 50, "bundle_size": 1, "units": 300}
checks.append(("order_units: the order still a buy: all its units", buyer.order_units(o),
               (300, "a buy to sell to an NPC")))
checks.append(("... one of 150 units (7,500 more): declined", buyer.order_units(dict(o, units=150))[0], 0))
checks.append(("... at 80 each: declined", buyer.order_units(dict(o, price=80))[0], 0))

# the store: only what was bought to sell to an NPC goes there (owner, 2026-11-29: "make it such that only those ever
# bought for npc sell can ever be sold to npc. and nothing else"), by the buys' purpose in logs/buys.jsonl
import store_policy  # noqa: E402
store_policy.BUY_LOG = os.path.join(TMP, "buys.jsonl")
with open(store_policy.BUY_LOG, "w", encoding="utf-8") as f:
    f.write('{"outcome": "bought", "item_id": 4010005, "purpose": "npc"}\n'          # (an ore, bought for the NPC)
            '{"outcome": "bought", "item_id": 2000005, "purpose": "npc"}\n'          # (a Power Elixir, the same)
            '{"outcome": "bought", "item_id": 1050028, "purpose": "npc", "serial": "aaaaaaaaaa000000"}\n'
            '{"outcome": "bought", "item_id": 1462007}\n'                            # (equipment bought to list)
            '{"outcome": "bought", "item_id": 1051025, "purpose": "npc"}\n{"outcome": "bought", "item_id": 1051025}\n'
            '{"outcome": "skipped", "item_id": 4010006, "purpose": "npc"}\n'        # (an order not bought)
            # (logged before orders carried their purpose: an order at the item's NPC price on an item we don't trade)
            '{"outcome": "bought", "item_id": 4020008, "order_id": 469, "fair": 500.0}\n'
            '{"outcome": "bought", "item_id": 4020007, "order_id": 470, "fair": 3119.0}\n')
checks.append(("npc_sell: an ore and a Power Elixir bought for the NPC: yes",
               (store.npc_sell("etc", 4010005), store.npc_sell("use", 2000005)), (True, True)))
checks.append(("... an ore we hold but never bought for the NPC (a drop, or its order not bought): no",
               (store.npc_sell("etc", 4010001), store.npc_sell("etc", 4010006)), (False, False)))
buyer.npc_price = (lambda real: lambda i: {4020008: 500, 4020007: 500}.get(i) or real(i))(buyer.npc_price)
store._BOUGHT_FOR["mtime"] = None
checks.append(("... bought on an NPC trigger before orders said so (its order's fair the NPC price): yes; one at a market "
               "fair: no", (store.npc_sell("etc", 4020008), store.npc_sell("etc", 4020007)), (True, False)))
checks.append(("... a stat scroll, NX (cash tab): no", (store.npc_sell("use", 2040502), store.npc_sell("cash", 5000000)),
               (False, False)))
checks.append(("... the equipment copy bought for the NPC (its serial): yes; another copy of that item: no",
               (store.npc_sell("equip", 1050028, {"serial": "aaaaaaaaaa000000"}),
                store.npc_sell("equip", 1050028, {"serial": "bbbbbbbbbb000000"})), (True, False)))
checks.append(("... equipment bought to list: never, whatever the table says", store.npc_sell("equip", 1462007, {"is": "odd"}),
               False))
checks.append(("... an item bought both ways, known by its id only: not (one bought to list is never sold to an NPC)",
               store.npc_sell("equip", 1051025, {}), False))
buyer.equip_table = lambda: None
checks.append(("... no equipment table: the copy bought for the NPC still is, nothing else",
               (store.npc_sell("equip", 1050028, {"serial": "aaaaaaaaaa000000"}), store.npc_sell("equip", 1040067, {})),
               (True, False)))
import sync_client  # noqa: E402
sync_client.load_config = lambda: {"npc_only": ["3cb6049d40d06903"]}
checks.append(("... a copy whose serial config.local.json's npc_only holds (the owner's one-off): no price to list, "
               "sold to an NPC", (store.equip_fair(1040067, {"serial": "3cb6049d40d06903"}),
                                  store.npc_sell("equip", 1040067, {"serial": "3cb6049d40d06903"})), (None, True)))
checks.append(("... another copy of the item: not", store.npc_only({"serial": "1111111111aaaaaa"}), False))
import npc_trip  # noqa: E402
_tab = store.server_tab
store.server_tab = lambda tab: [{"item_id": 1040067, "copy": {"serial": "3cb6049d40d06903"}}] if tab == "equip" else []
npc_trip._FORCED_AT[0] = 0.0
held_now = npc_trip.owner_held()
npc_trip._FORCED_AT[0] = time.time()
held_again = npc_trip.owner_held()
store.server_tab = lambda tab: [{"item_id": 1040067, "copy": {"serial": "1111111111aaaaaa"}}] if tab == "equip" else []
npc_trip._FORCED_AT[0] = 0.0
checks.append(("an npc_only copy held forces an NPC trip (whatever it brings), not again within 30 min, none without one",
               (held_now, held_again, npc_trip.owner_held()), (True, False, False)))
store.server_tab = _tab
# the buyer keeps an order's purpose and serial with its buy (what the store reads back)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "buyer.py"), encoding="utf-8").read()
checks.append(("buy_order_now logs the order's purpose and serial",
               '"purpose": order.get("purpose"), "serial": order.get("serial")}' in src, True))

# the store's slots: an NPC buy with a market price is listed only in a slot nothing else needs (owner, 2026-11-29: "if it
# ever gets listed then list it. but it is the bottom of the barrel priority vs nx and scrolls then equipments + stars")
sync_client.get = lambda cfg, path, timeout=0: {"items": []}   # (the trip's feed: none here unless a test says so)
store.partner_held_ids = lambda: set()
ore = {"slot": 0, "name": "Black Crystal Ore", "count": 45, "item_id": 4020008}
import trade_items  # noqa: E402
# (18 stat scrolls we buy: one on the not-traded list goes to an NPC, trade_items.not_traded)
bought = [i for i in range(2040000, 2050000) if not trade_items.not_traded(i)][:18]
scrolls = [{"slot": i + 1, "name": f"Scroll {i}", "count": 1, "item_id": bought[i]} for i in range(18)]
feed = {4020008: {"fair": 3119.0}, **{bought[i]: {"fair": 50_000.0 + i} for i in range(18)}}
store_policy._buys = lambda: []
got, notes = store.plan({"etc": [ore], "use": scrolls[:3]}, feed, [])
checks.append(("an NPC buy with a market price and slots to spare: listed (after the scrolls)",
               [e["name"] for e in got][-1:] + [e["npc"] for e in got if e["item_id"] == 4020008], ["Black Crystal Ore", True]))
got, notes = store.plan({"etc": [ore], "use": scrolls}, feed, [])
checks.append(("... 18 scrolls take every slot: not listed, sold to the NPC",
               (4020008 in [e["item_id"] for e in got], any("bought to sell to an NPC: only in slots" in n for n in notes)),
               (False, True)))
store.server_tab = lambda tab: {"etc": [dict(ore, count=60)], "use": scrolls[:3]}.get(tab, [])
sync_client.get = lambda cfg, path, timeout=0: {"items": [dict(r, item_id=i) for i, r in feed.items()]}
trips = []
checks.append(("the NPC trip: an NPC buy the store will list stays (no trip)",
               (npc_trip.sell_held(None, log=lambda m: None), trips), (0, [])))
sync_client.get = lambda cfg, path, timeout=0: {"items": []}

# the trip before a store: from 25,000 at the NPC
trips = []
inv = lambda n: (lambda tab: {"etc": [{"slot": 0, "name": "Orihalcon Ore", "count": n, "item_id": 4010005}]}.get(tab, []))
npc_trip.trip = lambda hwnd, items, log: trips.append(items) or 24900
npc_trip.SALES_LOG = os.path.join(TMP, "npc_sales.jsonl")
store.server_tab = inv(249)
checks.append(("249 ores (24,900 at the NPC): no trip", (npc_trip.sell_held(None, log=lambda m: None), list(trips)),
               (0, [])))
store.server_tab = inv(250)
checks.append(("250 ores (25,000): the trip, every unit", (npc_trip.sell_held(None, log=lambda m: None), trips),
               (24900, [[("etc", "Orihalcon Ore", 250, 100)]])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
