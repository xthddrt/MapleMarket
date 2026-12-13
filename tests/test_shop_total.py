"""A shop worth the trip (buy_rule.SHOP_MIN; owner, 2026-12-10 ~17:30 CST, OWNER_DECISIONS 165): "if the entire store's
combine potential trades expected profit is >=100k, then you buy it as well ... profit needed to be considered is half of
what usually you need for 1 trip per unit. so say there is 10 nx items that have expected profit of 13k, then that is
130k of edge in a shop you go. or if its stackable and each per unit is 25k or higher and theres 5 then there is 125k then
you go"; "npc lots separate"; "if some are gone you still buy what you agreed to go buy. an in order from most expected
profit"; "the half-minimum offers has to satisfy the s-curve too"; the total 50,000 since 2026-12-12 ("shop total you can
make it 50k min", OWNER_DECISIONS 200). Offline: buyer.on_page on made-up shops as a dry run
(orders captured, nothing sent), buyer.order_units on such orders, traders.split_whole's order. Prints each check and
ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy_rule as BR  # noqa: E402
import buyer  # noqa: E402
import orders  # noqa: E402
import shop_reader as sr  # noqa: E402
import traders  # noqa: E402

checks = []
RING, SCROLL, ORE = 1112215, 2040001, 4010005   # Kitty Chat Ring (NX), Hat Accuracy Scroll: Intermediate, Orihalcon Ore
FEED = {RING: {"item_id": RING, "kind": "NX piece", "group": "NX", "fair": 40_000.0, "buy_limit": 30_000.0,
               "sell_at": 40_000.0, "sigma_log10": 0.1, "stock_cap": None, "n_sales": 50, "s_n": 20.0},
        SCROLL: {"item_id": SCROLL, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "buy_limit": 80_000.0,
                 "sell_at": 100_000.0, "sigma_log10": 0.1, "stock_cap": None, "n_sales": 50, "s_n": 20.0}}
BIG = 1112216   # (an NX piece at fair 200,000: its bid under the price of a 10,000+ unit, below)
FEED[BIG] = dict(FEED[RING], item_id=BIG, fair=200_000.0, sell_at=200_000.0)

sent = []
orders.send, orders.sends_orders = sent.append, (lambda: True)
buyer.sync_client.load_config = lambda: {"machine": "test-shop"}
buyer._row_ref = lambda *a: None
buyer.nx_ready = lambda *a, **k: (True, None)   # (the NX tooltip: tradable)
buyer.settings = lambda: (False, False)
sr.CURRENT_SIGN, sr.CURRENT_TITLE, sr.CHANNEL, sr.CURRENT_SELLER_ID = (10, 20), "sale", 7, 4242


def offer(iid, price, qty=1, name="Item"):
    return {"item_name": name, "item_id": iid, "price": price, "bundle_size": 1, "quantity": qty, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True}


def shop(pages, seller="Seller", room=4, fresh=True):
    """[(slot, units, purpose)] of the orders sent for a shop read in pages (each [offers], its first slot the running
    count), and the would-buy log's [(slot, skipped)]."""
    del sent[:]
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG = log
    if fresh:
        buyer._held = {}
    buyer.feed = lambda: FEED
    buyer._feed["meta"] = {"snapshot_ms": 0}
    first = 0
    for page in pages:
        for i, it in enumerate(page):
            it["position"] = i
        buyer.on_page(page, first, None, (0, 0), seller, room)
        first += len(page)
    recs = [json.loads(line) for line in open(log, encoding="utf-8")]
    os.remove(log)
    return ([(o["slot"], o["units"], o.get("purpose")) for o in sent if not o.get("no_order")],
            [(r["slot"], r["skipped"]) for r in recs])


p13 = 25_800   # (an NX piece at fair 40,000 bought here brings ~13,000 at our list: over half its 15,000, under the whole)
one13 = BR.list_profit(40_000, p13)
checks.append(("an NX unit at 25,800 on fair 40,000 brings ~13k: under MIN_PROFIT_NX alone, over SHOP_SHARE of it, and under "
               "its S-curve bid", (BR.SHOP_MIN, BR.SHOP_SHARE, BR.min_profit(nx=True, share=BR.SHOP_SHARE) <= one13 < BR.MIN_PROFIT_NX,
                                   BR.is_buy(dict(BR.SAVED), False, 40_000, p13, 4e6)), (50_000, 0.5, True, True)))

# the owner's first example: 10 NX items of ~13k each, 130k: the shop is worth the trip, every one an order
got, log = shop([[offer(RING, p13) for _ in range(10)]])
checks.append(("10 NX pieces of ~13k each (~130k): 10 orders, purpose \"shop\"", got, [(k, 1, "shop") for k in range(1, 11)]))
checks.append(("... the orders say the shop's total", [o.get("purpose") for o in sent].count("shop"), 10))
# 3 of them: ~39k, under 50,000: no order, each logged why
got, log = shop([[offer(RING, p13) for _ in range(3)]])
checks.append(("3 of them (~39k): no order; each logged with the shop's total",
               (got, [s for _, s in log]), ([], [f"the shop's offers bring {3 * one13:,.0f} together, under 50,000 "
                                                 "(buy_rule.SHOP_MIN)"] * 3)))
# the owner's second example: a stackable lot of 5, each unit 25k+ (~27k): ~135k, its units all count
p27 = 71_000
got, _ = shop([[offer(SCROLL, p27, 5)]])
checks.append(("a scroll lot of 5 at 71,000 on fair 100,000 (~26k a unit, ~130k): one order for all 5, purpose \"shop\"",
               (BR.list_profit(100_000, p27) < BR.MIN_PROFIT, got), (True, [(1, 5, "shop")])))
got, _ = shop([[offer(SCROLL, p27, 1)]])
checks.append(("... a lot of 1 (~26k): none", got, []))
# an offer over its kind's whole minimum counts toward the shop as well, and goes as an ordinary order
got, _ = shop([[offer(RING, 13_000)] + [offer(RING, p13) for _ in range(6)]])
checks.append(("an NX piece at 13,000 (~26k, its minimum met) and 6 of ~13k (~78k): 104k, all 7 ordered; the first an "
               "ordinary order", got, [(1, 1, None)] + [(k, 1, "shop") for k in range(2, 8)]))
# under SHOP_SHARE a unit: not counted
p12 = 31_400   # (~7,400 a unit, under 7,500: half NX's 15,000; still under the bid, 31,476)
got, _ = shop([[offer(RING, p12) for _ in range(15)]])
checks.append(("15 NX pieces of ~7.4k each (~111k, but each under half its minimum): none",
               (BR.list_profit(40_000, p12) < BR.MIN_PROFIT_NX * BR.SHOP_SHARE, got), (True, [])))
# the S-curve first: an offer over its bid never counts, whatever it brings (owner: "has to satisfy the s-curve too")
lim = BR.limit_price(dict(BR.SAVED), False, 200_000, 4e6)
pover = int(BR.list_profit(200_000, 0) - 10_000)   # (~10,000 a unit: over half NX's minimum, under the whole)
checks.append(("an NX piece at fair 200,000 at ~10k a unit: over its bid", (pover > lim, BR.min_profit(nx=True, share=BR.SHOP_SHARE)
               <= BR.list_profit(200_000, pover) < BR.MIN_PROFIT_NX), (True, True)))
got, _ = shop([[offer(BIG, pover) for _ in range(12)]])
checks.append(("... 12 of them over the bid (~12 x 10k): none", got, []))
# NPC lots apart: an NPC buy is its own order and adds nothing to the shop's total
got, _ = shop([[offer(RING, p13) for _ in range(3)] + [offer(ORE, 50, 1000, "Orihalcon Ore")]])
checks.append(("3 NX pieces of ~13k (~39k) and an NPC lot of 1,000 ores at 50 (NPC 100: 50,000 more there): the NPC order "
               "only, the NX pieces none", (buyer.npc_price(ORE), got), (100, [(4, 1000, "npc")])))
# a shop read on the screen a page at a time: the total runs on across its pages; a new shop starts again
got, log = shop([[offer(RING, p13) for _ in range(2)], [offer(RING, p13) for _ in range(2)]])
checks.append(("a shop read in two pages, 2 then 2 of ~13k (~52k): all 4 ordered once the second page brings it to 50k",
               got, [(k, 1, "shop") for k in range(1, 5)]))
checks.append(("... the first page's 2 logged as short then, the 4 as ordered", ([s for _, s in log].count(None),
                                                                              len(log) - [s for _, s in log].count(None)),
               (4, 2)))
del sent[:]
shop([[offer(RING, p13) for _ in range(3)]], seller="First")
got, _ = shop([[offer(RING, p13) for _ in range(3)]], seller="Second", fresh=False)
checks.append(("3 in one seller's shop, 3 in the next one's: none (each shop its own)", got, []))

# the money account's own check: a "shop" order at SHOP_SHARE of the minimum; the shop's total not asked again
_feed = buyer.feed
buyer.feed = lambda: FEED
o = {"item_id": RING, "item_name": "Kitty Chat Ring", "price": p13, "bundle_size": 1, "units": 1}
checks.append(("order_units: a \"shop\" NX order of ~13k: taken; the same order without the purpose: declined; one of "
               "~9.4k with it: declined",
               (buyer.order_units(dict(o, purpose="shop")), buyer.order_units(o)[0], buyer.order_units(dict(o, purpose="shop",
                                                                                                         price=p12))[0]),
               ((1, "the rule buys it"), 0, 0)))
checks.append(("... a \"shop\" scroll lot of 5 at ~26k a unit: all 5",
               buyer.order_units({"item_id": SCROLL, "item_name": "Scroll", "price": p27, "bundle_size": 1, "units": 5,
                                  "purpose": "shop"}), (5, "the rule buys it")))
buyer.feed = _feed
_is_equip, _live = buyer.is_equip, buyer.EQUIP_LIVE
buyer.is_equip, buyer.EQUIP_LIVE = (lambda i: i == 1302000), True
try:
    eo = {"item_id": 1302000, "item_name": "Sword", "price": 145_000, "bundle_size": 1, "units": 1, "fair": 200_000.0}
    checks.append(("... an equipment copy of ~49k (over 30,000, under 60,000): a \"shop\" order goes on; without: declined",
                   (buyer.order_units(dict(eo, purpose="shop"))[0], buyer.order_units(eo)[0]), (None, 0)))
finally:
    buyer.is_equip, buyer.EQUIP_LIVE = _is_equip, _live

# our mesos short of the whole batch: the most profitable listing goes first (owner: "in order from most expected profit")
a = {"id": 1, "seller": "S", "slot": 1, "price": 100_000, "bundle_size": 1, "units": 1, "expected_profit": 13_000}
b = {"id": 2, "seller": "S", "slot": 2, "price": 100_000, "bundle_size": 1, "units": 1, "expected_profit": 60_000}
go, cant = traders.split_whole([a, b], 150_000)
checks.append(("split_whole: mesos for one of two: the 60k order, not the batch's first", ([o["id"] for o in go],
                                                                                         [o["id"] for o in cant]),
               ([2], [1])))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" | got {got!r} want {want!r}"))
print(f"FAILURES: {bad}")
