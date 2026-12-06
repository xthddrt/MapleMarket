"""The item's current price handed with the order (owner, 2026-12-06: "why can't a buyer just fetch the price of the
items it has buy order for"; "if the server is very lagged out just use the most recent price you have"): the server's
claim answer carries its orders' items' rows of the published feed (central_server.with_prices), and the buyer takes
them into its own copy (buyer.take_prices), so the order's check and the shop's use the price of now. Order 1521,
2026-12-05: declined by 227 mesos on a copy 17 min old. Temp folder, no game, no network.

    python tests/test_price_with_order.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import time

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402
import buyer  # noqa: E402

cs.DB = cs.open_db()
checks = []
BANDAGE, OTHER = 1017015, 2040804
NOW_MS = int(time.time() * 1000)


def publish(fair, snapshot_ms):
    os.makedirs(os.path.join(cs.ROOT, "feed_web"), exist_ok=True)
    p = os.path.join(cs.ROOT, "feed_web", "items.json")
    json.dump({"meta": {"snapshot_ms": snapshot_ms}, "items": [{"item_id": BANDAGE, "name": "Bandage Strip", "fair": fair,
                                                                "kind": "NX"},
                                                               {"item_id": OTHER, "name": "a scroll", "fair": 10}]}, open(p, "w"))
    os.utime(p, (time.time() + len(str(fair)) + fair / 1e6,) * 2)   # (a new mtime each publish: the cache reads it again)


publish(167_841, NOW_MS)
cs.post_orders({"orders": [{"machine": "mini-8-6", "seen_at": "2026-12-05T17:37:13-06:00", "channel": 16, "room": 4,
                            "seller": "Pawberry", "item_id": BANDAGE, "item_name": "Bandage Strip", "price": 120_000,
                            "bundle_size": 1, "units": 1, "fair": 167_841, "expected_profit": 38_109}]})
r = cs.claim_orders({"machine": "linux4"})
checks.append(("the claim's answer: the order, with its item's row of the published feed and its snapshot",
               ([o["item_id"] for o in r["orders"]], sorted(r.get("feed") or {}), (r.get("feed") or {}).get(str(BANDAGE), {}).get("fair"),
                r.get("feed_snapshot_ms")), ([BANDAGE], [str(BANDAGE)], 167_841, NOW_MS)))
checks.append(("... only the orders' items (not the whole feed)", str(OTHER) in (r.get("feed") or {}), False))
checks.append(("no orders: no prices", "feed" in cs.claim_orders({"machine": "linux4"}), False))
os.remove(os.path.join(cs.ROOT, "feed_web", "items.json"))
cs._FEED_CACHE["mtime"] = None
checks.append(("no published feed: the answer as it was", cs.with_prices({"orders": [{"item_id": BANDAGE}]}),
               {"orders": [{"item_id": BANDAGE}]}))

# the buyer: the rows taken into its copy
saved = dict(buyer._feed)
try:
    buyer._feed.update(items={BANDAGE: {"fair": 162_912, "kind": "NX"}, OTHER: {"fair": 9}},
                       meta={"snapshot_ms": NOW_MS - 17 * 60_000})
    n = buyer.take_prices({str(BANDAGE): {"fair": 167_841, "kind": "NX"}}, NOW_MS)
    checks.append(("the buyer's copy 17 min older: the order's item taken at the server's price, the rest kept",
                   (n, buyer._feed["items"][BANDAGE]["fair"], buyer._feed["items"][OTHER]["fair"]), (1, 167_841, 9)))
    buyer._feed["meta"] = {"snapshot_ms": NOW_MS + 60_000}
    buyer.take_prices({str(BANDAGE): {"fair": 150_000, "kind": "NX"}}, NOW_MS)
    checks.append(("rows older than our copy: not taken", buyer._feed["items"][BANDAGE]["fair"], 167_841))
    checks.append(("the server lagged, no rows sent: our copy stands", (buyer.take_prices({}, None),
                                                                         buyer._feed["items"][BANDAGE]["fair"]), (0, 167_841)))
    buyer._feed.update(items={}, meta=None)
    checks.append(("no copy of ours yet: not taken (feed() pulls one)", (buyer.take_prices({str(BANDAGE): {"fair": 1}}, NOW_MS),
                                                                         buyer._feed["items"]), (0, {})))
    # the runner's claim takes them (orders.claim)
    import orders
    buyer._feed.update(items={BANDAGE: {"fair": 162_912}}, meta={"snapshot_ms": NOW_MS - 60_000})
    saved_o = (orders._serves, orders.sync_client.post, orders.sync_client.load_config)
    orders._serves = lambda: True
    orders.sync_client.load_config = lambda: {"machine": "linux4"}
    orders.sync_client.post = lambda cfg, path, body, timeout=None: {"orders": [], "feed": {str(BANDAGE): {"fair": 167_841}},
                                                                     "feed_snapshot_ms": NOW_MS}
    try:
        checks.append(("orders.claim: the answer's prices taken into the buyer's copy",
                       (orders.claim(), buyer._feed["items"][BANDAGE]["fair"]), ([], 167_841)))
    finally:
        orders._serves, orders.sync_client.post, orders.sync_client.load_config = saved_o
finally:
    buyer._feed.clear()
    buyer._feed.update(saved)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
