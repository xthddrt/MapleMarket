"""Buy orders between the accounts (orders.py; owner, 2026-10-11): the central server's queue (post, the same offer
not ordered twice, claim a whole room's orders for one trip, results, the pending count over HTTP), and a scraping
PC without the mesos turning a buy into an order (buyer.on_page). In a temp folder, no game and no network beyond
127.0.0.1. Prints each case and ends with "FAILURES: n"."""
import json, os, sys, tempfile, threading, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_orders_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402

checks = []
cs.DB = cs.open_db()


def order(**kw):
    o = {"machine": "desk1", "seen_at": "2026-10-11T20:00:00-06:00", "channel": 7, "room": 3, "seller": "Bob",
         "title": "cheap scrolls", "sign_x": 400, "sign_y": 300, "slot": 2, "item_id": 2040001,
         "item_name": "Hat Accuracy Scroll: Intermediate", "price": 5000, "bundle_size": 1, "units": 1,
         "buy_limit": 7000.0, "fair": 10000.0, "expected_profit": 4700.0}
    o.update(kw)
    return o


a = cs.post_orders({"orders": [order()]})["ids"]
b = cs.post_orders({"orders": [order()]})["ids"]
checks.append(("the same offer posted twice (two PCs): one order", (len(a), a == b), (1, True)))
c = cs.post_orders({"orders": [order(seller="Ann", slot=5, sign_x=900)]})["ids"]
d = cs.post_orders({"orders": [order(channel=12, room=9, seller="Cy")]})["ids"]
checks.append(("three different offers: three orders", len({a[0], c[0], d[0]}), 3))
got = cs.claim_orders({"machine": "desk2"})["orders"]
checks.append(("claim: the oldest order and the other one in its channel and room (one trip)",
               sorted((o["channel"], o["room"], o["seller"]) for o in got), [(7, 3, "Ann"), (7, 3, "Bob")]))
checks.append(("claimed by the money account", {tuple(o) for o in cs.DB.execute(
    "SELECT status FROM buy_orders WHERE id IN (?, ?)", (a[0], c[0])).fetchall()}, {("claimed",)}))
e = cs.post_orders({"orders": [order()]})["ids"]
checks.append(("the same offer posted while its order is claimed: not ordered again", e, a))
cs.order_results({"results": [{"id": a[0], "result": "bought 1 at 5000"}, {"id": c[0], "result": "not seen"}]})
f = cs.post_orders({"orders": [order()]})["ids"]
checks.append(("the same offer right after its order was done: not ordered again (within 30 min)", f, a))
got2 = cs.claim_orders({"machine": "desk2"})["orders"]
checks.append(("next claim: the channel 12 room 9 order", [(o["channel"], o["room"]) for o in got2], [(12, 9)]))
checks.append(("then nothing left", cs.claim_orders({"machine": "desk2"})["orders"], []))
try:
    cs.post_orders({"orders": [order(channel=None)]})
    refused = False
except ValueError:
    refused = True
checks.append(("an order without its channel is refused", refused, True))

# GET /api/orders/pending over HTTP, with the token
cs.TOKEN = "t0ken"
cs.post_orders({"orders": [order(channel=3, room=1, seller="Dee")]})
srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler) if hasattr(cs, "ThreadingHTTPServer") else None
if srv is None:
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/api/orders/pending"
r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer t0ken"})).read())
checks.append(("pending: one open order", r["open"], 1))
try:
    urllib.request.urlopen(url)
    code = 200
except urllib.error.HTTPError as err:
    code = err.code
checks.append(("pending without the token: refused", code, 401))
srv.shutdown()

# A scraping PC without the mesos: a buy becomes an order (buyer.on_page, dry run)
import buyer          # noqa: E402
import orders         # noqa: E402
import shop_reader as sr   # noqa: E402
sent = []
orders.send = lambda o: sent.append(o)
orders.sends_orders = lambda: True
buyer.traded = lambda item_id: True
buyer.DRY_LOG = os.path.join(TMP, "would_buy.jsonl")
row = {"item_id": 2040001, "kind": "stackable", "fair": 10000.0, "buy_limit": 7000.0, "sell_at": 10000.0,
       "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "slot_units": 100, "n_sales": 50}
buyer.feed = lambda: {2040001: row}
buyer._feed["meta"] = {"snapshot_ms": 0, "buy_filter_net": 10_000, "buy_filter_slot_gain": 5_000, "buy_filter_roi": 0.25}
buyer.settings = lambda: (False, False)
sr.CHANNEL, sr.CURRENT_SIGN, sr.CURRENT_TITLE = 7, (400, 300), "cheap scrolls"
item = {"item_name": "Hat Accuracy Scroll: Intermediate", "item_id": 2040001, "price": 5000, "bundle_size": 1,
        "quantity": 1, "sold": 0, "name_checked": True, "price_checked": True, "item_id_checked": True, "position": 1}
buyer.on_page([item], 0, None, (0, 0), "Bob", 3)
want = {"channel": 7, "room": 3, "seller": "Bob", "title": "cheap scrolls", "sign_x": 400, "sign_y": 300, "slot": 2,
        "item_id": 2040001, "price": 5000, "units": 1}
checks.append(("a buy on a PC without the mesos: one order with where the shop is",
               [{k: o[k] for k in want} for o in sent], [want]))
sent.clear()
buyer.on_page([dict(item, price=9000)], 0, None, (0, 0), "Bob", 3)
checks.append(("an offer over the limit: no order", sent, []))

bad = 0
for name, got_, want_ in checks:
    ok = got_ == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want_}")
print("FAILURES:", bad)
