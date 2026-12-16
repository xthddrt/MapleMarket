"""Buying to sell to an NPC (owner, 2026-11-25: "the orders should just be normal orders. and you should trigger a buy
trigger if its a good enough order ... have all those items classified as npc sell. so anytime before a shop is open
you go to npc to sell them if theres atleast 25k of liquidation value or more ... some sort of discount factor based
on total fair price (in this case npc price)"). Offline: the NPC S-curve (buyer.npc_share / npc_buy), the scraper's
order (buyer.on_page -> npc_offer), the buyer's check of it (order_units), the items we sell to an NPC
(store.npc_sell / plan) and the NPC trip at any amount (npc_trip.sell_held; 25,000+ until 2026-12-16).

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

# the rule: at least 25% under the NPC price, and the lot brings NPC_MIN_PROFIT or more there over its cost, the whole
# lot's: 15,000 (owner, 2026-12-12: "reduce npc lot min to 15k"; OWNER_DECISIONS 200); 25,000 from 2026-12-10 ~17:00
# ("Lots bought to sell to NPC set it to 25k minimum"; OWNER_DECISIONS 163); 50,000
# that afternoon ("a temporary thing min 50k profit to go on buy trip ... for all trades"); 15,000 from 2026-12-10
# ("increase minimum profit needed from 10k to 15k for all buy order across everything"), 10,000 from 2026-12-07, 15,000
# from 2026-12-03, 10,000 from 2026-11-26): more edge for a smaller lot
# 10,000 since 2026-12-13 (owner: "npc lot you can reduce profit needed to 10k as well"; OWNER_DECISIONS 201)
checks.append(("NPC_MIN_PROFIT: 10,000, a whole lot's", buyer.NPC_MIN_PROFIT, 10_000))
share = {v: round(buyer.npc_share(v), 2) for v in (5000, 20000, 50000, 60000, 100000, 200000, 400000)}
checks.append(("npc_share by the offer's total NPC value", share,
               {5000: 0.0, 20000: 0.5, 50000: 0.75, 60000: 0.75, 100000: 0.75, 200000: 0.75, 400000: 0.75}))
checks.append(("npc_buy: 4,000 ores (400,000 at the NPC) at 75 each: a buy; at 76 (over 25% under): not", (
    buyer.npc_buy(4010005, 75, 4000), buyer.npc_buy(4010005, 76, 4000)), (True, False)))
checks.append(("... 250 ores at 60 each, exactly 10,000 more: a buy; at 61 (9,750): not", (
    buyer.npc_buy(4010005, 60, 250), buyer.npc_buy(4010005, 61, 250)), (True, False)))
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
page = [{"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 1000, "position": 2},
        {"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 500, "position": 3},
        {"item_id": 4010005, "item_name": "Orihalcon Ore", "price": 50, "bundle_size": 1, "quantity": 250, "position": 4}]
buyer.on_page(page, 0, None, None, "Di", 6)
checks.append(("on_page: 1,000 ores at 50 (50,000 more at the NPC): an order, slot 3, limit 75 (100,000 there: 25% under); "
               "500 at 50 (25,000 more): an order, limit 75; 250 at 50 (12,500 more): an order, limit 60 (25,000 there needs 40% "
               "under for 10,000)",
               [(o["item_id"], o["slot"], o["units"], o["expected_profit"], round(o["buy_limit"]), o.get("purpose")) for o in sent],
               [(4010005, 3, 1000, 50000, 75, "npc"), (4010005, 4, 500, 25000, 75, "npc"), (4010005, 5, 250, 12500, 60, "npc")]))

# the buyer: the same rule on the order
o = {"item_id": 4010005, "price": 50, "bundle_size": 1, "units": 1000}
checks.append(("order_units: the order still a buy: all its units", buyer.order_units(o),
               (1000, "a buy to sell to an NPC")))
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
# only NPC buys ever go to an NPC (owner, 2026-12-10, decision 177: "lets turn this sell to NPC off now ... it was a 1 off.
# don't have it anywhere near live code except selling what was designated as npc buys"): equipment worth 60,000 or
# less (decision 169), the owner's npc_only serials and the one-off sell-all trip are gone
sync_client.load_config = lambda: {"npc_only": ["3cb6049d40d06903"]}
_ep = store._equip_price
store._equip_price = lambda iid, copy, ours=(): {"fair": 30_000.0, "fair_formula": 30_000.0} if copy.get("k") else None
cheap = {"slot": 0, "name": "Cheap Hat", "count": 1, "item_id": 1040067, "copy": {"k": 1}}
checks.append(("equipment worth 30,000, a serial in config's npc_only: not to an NPC (npc_sell, npc_bound)",
               (store.npc_sell("equip", 1040067, {"k": 1}), store.npc_sell("equip", 1040067, {"serial": "3cb6049d40d06903"}),
                store.npc_bound({"equip": [cheap]})), (False, False, [])))
checks.append(("... the rules themselves gone from live code",
               [hasattr(store, n) for n in ("cheap_equip", "NPC_EQUIP_MAX", "npc_only")]
               + [hasattr(npc_trip, n) for n in ("sell_all_due", "SELL_ALL_FROM", "owner_held")], [False] * 6))
store._equip_price = _ep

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

# the trip: whatever it brings at the NPC (OWNER_DECISIONS 254; from 25,000 until 2026-12-16)
trips = []
inv = lambda n: (lambda tab: {"etc": [{"slot": 0, "name": "Orihalcon Ore", "count": n, "item_id": 4010005}]}.get(tab, []))
npc_trip.trip = lambda hwnd, items, log: trips.append(items) or 100 * len(trips)
npc_trip.SALES_LOG = os.path.join(TMP, "npc_sales.jsonl")
store.server_tab = inv(1)
checks.append(("1 ore (100 at the NPC): the trip, no minimum", (npc_trip.sell_held(None, log=lambda m: None), list(trips)),
               (100, [[("etc", "Orihalcon Ore", 1, 100, 0)]])))
trips.clear()
store.server_tab = inv(250)
checks.append(("250 ores (25,000): the trip, every unit", (npc_trip.sell_held(None, log=lambda m: None), list(trips)),
               (100, [[("etc", "Orihalcon Ore", 250, 100, 0)]])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
