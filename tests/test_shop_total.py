"""The shop-total rule is REMOVED (owner, 2026-12-13: "lets remove the shop total buy trigger rule"; OWNER_DECISIONS
201; its code, buy_rule.SHOP_MIN and SHOP_SHARE and the order purpose "shop", deleted 2026-12-14, OWNER_DECISIONS 218):
no offer under its kind's whole minimum a unit (pricing.KINDS's min_profit) is bought for its shop's total, and a
"shop" order from a PC on older code is an order like any other: the whole minimum too. It was decision 165
(2026-12-10): offers at half the minimum a unit bought when the shop's together came to 50,000. Offline:
buyer.on_page on made-up shops as a dry run (orders captured, nothing sent), buyer.order_units on such orders,
traders.split_whole's order. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pricing  # noqa: E402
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


def shop(pages, seller="Seller", room=4):
    """[(slot, units, purpose)] of the orders sent for a shop read in pages (each [offers], its first slot the running
    count), and the would-buy log's [(slot, skipped)]."""
    del sent[:]
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG = log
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


p9, p13 = 29_800, 25_800   # (NX pieces at fair 40,000: ~9,000 a unit at our list, under 10,000; ~13,000, over it)
one9, one13 = pricing.profit(40_000, p9), pricing.profit(40_000, p13)
MIN_NX, MIN_SCROLL = pricing.KINDS["NX"]["min_profit"], pricing.KINDS["Scroll"]["min_profit"]   # (10,000 and 20,000 a unit)
checks.append(("an NX unit at 29,800 on fair 40,000 brings ~9k, under an NX piece's 10,000, though under 0.80 x its list "
               "price: no buy for its profit; one at 25,800 ~13k, over it: a buy",
               (one9 < MIN_NX <= one13, p9 <= pricing.KINDS["NX"]["cap"] * 40_000,
                "under the 10,000 a unit of NX needs" in pricing.why_not("NX", 40_000, p9), pricing.why_not("NX", 40_000, p13)),
               (True, True, True, None)))
got, _ = shop([[offer(RING, p9) for _ in range(10)]])
checks.append(("10 NX pieces of ~9k each (~90k together): no order", got, []))
got, _ = shop([[offer(RING, p13) for _ in range(3)]])
checks.append(("3 NX pieces of ~13k each: 3 ordinary orders, none a \"shop\" one", got, [(k, 1, None) for k in range(1, 4)]))
p18 = 79_000   # (a scroll at fair 100,000: ~18,000 a unit, under 20,000; under its bid, 80,000)
got, _ = shop([[offer(SCROLL, p18, 5)]])
checks.append(("a scroll lot of 5 at 79,000 on fair 100,000 (~18k a unit, ~90k): none",
               (pricing.profit(100_000, p18) < MIN_SCROLL, got), (True, [])))
got, _ = shop([[offer(RING, p9) for _ in range(3)] + [offer(ORE, 50, 1000, "Orihalcon Ore")]])
checks.append(("3 NX pieces of ~9k and an NPC lot of 1,000 ores at 50 (NPC 100: 50,000 more there): the NPC order only",
               (buyer.npc_price(ORE), got), (100, [(4, 1000, "npc")])))

# the money account's own check: a "shop" order (a PC on older code) needs the whole minimum like any
_feed = buyer.feed
buyer.feed = lambda: FEED
o = {"item_id": RING, "item_name": "Kitty Chat Ring", "price": p9, "bundle_size": 1, "units": 1}
checks.append(("order_units: a \"shop\" NX order of ~9k: declined, as without the purpose; one of ~13k: taken either way",
               (buyer.order_units(dict(o, purpose="shop"))[0], buyer.order_units(o)[0],
                buyer.order_units(dict(o, price=p13, purpose="shop"))[0], buyer.order_units(dict(o, price=p13))[0]),
               (0, 0, 1, 1)))
buyer.feed = _feed
_is_equip = buyer.is_equip
buyer.is_equip = lambda i: i == 1302000
try:
    eo = {"item_id": 1302000, "item_name": "Sword", "price": 160_000, "bundle_size": 1, "units": 1, "fair": 200_000.0}
    checks.append(("... an equipment copy of ~34k (under equipment's 80,000, and over 0.75 x its list price): declined, a "
                   "\"shop\" order or not",
                   (buyer.order_units(dict(eo, purpose="shop"))[0], buyer.order_units(eo)[0]), (0, 0)))
finally:
    buyer.is_equip = _is_equip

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
