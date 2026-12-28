"""Buy orders between the accounts (orders.py; owner, 2026-10-11): the central server's queue (post, the same offer
not ordered twice, claim a whole room's orders for one trip, results, the pending count over HTTP, its poll held until
an order comes), and a scraping PC without the mesos turning a buy into an order (buyer.on_page). In a temp folder, no
game and no network beyond 127.0.0.1. Ends with "FAILURES: n"."""
import json, os, sys, tempfile, threading, time, urllib.request
from conclude import conclude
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


def post(**kw):
    """One order posted: [its id], [None] for a blocked seller's."""
    return cs.post_orders({"orders": [order(**kw)]})["ids"]


def claim(machine, **kw):
    return cs.claim_orders({"machine": machine, **kw})["orders"]


def results(ids, result):
    cs.order_results({"results": [{"id": i, "result": result} for i in ids]})


a = post()
b = post()
checks.append(("the same offer posted twice (two PCs): one order", (len(a), a == b), (1, True)))
c = post(seller="Ann", slot=5, sign_x=900)
d = post(channel=12, room=9, seller="Cy")
checks.append(("three different offers: three orders", len({a[0], c[0], d[0]}), 3))
# (a name read under a blocked account number is never ordered (owner, 2026-12-04))
import trade_items  # noqa: E402
import sqlite3  # noqa: E402
w = sqlite3.connect(cs.DB_PATH)
w.execute("INSERT INTO scans (scanned_at, channel, room, seller, seller_id) VALUES (?, 27, 10, 'Unpurrbanger', ?)",
          ("2026-12-04T17:02:35-06:00", trade_items.BLOCKED_SELLER_IDS[0]))
w.commit()
w.close()
n0 = cs.ops().execute("SELECT COUNT(*) FROM buy_orders").fetchone()[0]
e = post(channel=27, room=10, seller="Unpurrbanger", slot=1)
checks.append(("an offer from a blocked seller's shop: refused (no order, id None)",
               (e, cs.ops().execute("SELECT COUNT(*) FROM buy_orders").fetchone()[0] - n0), ([None], 0)))
got = claim("desk2")
checks.append(("claim: the oldest order and the other one in its channel and room (one trip)",
               sorted((o["channel"], o["room"], o["seller"]) for o in got), [(7, 3, "Ann"), (7, 3, "Bob")]))
checks.append(("claimed by the money account", {tuple(o) for o in cs.ops().execute(
    "SELECT status FROM buy_orders WHERE id IN (?, ?)", (a[0], c[0])).fetchall()}, {("claimed",)}))
e = post()
checks.append(("the same offer posted while its order is claimed: not ordered again", e, a))
cs.order_results({"results": [{"id": a[0], "result": "bought 1 at 5000"}, {"id": c[0], "result": "not seen"}]})
f = post()
checks.append(("the same offer right after its order BOUGHT it: a NEW order (owner 2026-10-15: never skipped)",
               f != a, True))
got2 = claim("desk2")
checks.append(("next claim: the channel 12 room 9 order", [(o["channel"], o["room"]) for o in got2], [(12, 9)]))
got3 = claim("desk2")
checks.append(("then the re-sent order (bought before), and nothing left", ([o["id"] for o in got3], claim("desk2")), (f, [])))
results(f, "bought 1 at 5000")   # (done: out of the later checks' way)
# (with one order a room, the next is the one with the highest expected profit (owner, 2026-12-05))
lo = post(channel=20, room=1, seller="Lo", expected_profit=1000.0)
hi = post(channel=21, room=2, seller="Hi", expected_profit=90000.0)
checks.append(("next trip: the highest expected profit first, not the oldest",
               [[o["id"] for o in claim("desk2")] for _ in range(2)], [hi, lo]))
results(hi + lo, "not seen")
# (a room's orders count together (owner, 2026-12-10, OWNER_DECISIONS 166))
one = post(channel=22, room=3, seller="One", expected_profit=120000.0)
many = [post(channel=23, room=4, seller="Many", slot=s, sign_x=100 * s, expected_profit=50000.0)[0] for s in (1, 2, 3)]
checks.append(("next trip: the room whose orders bring the most together (3 x 50,000 before 1 x 120,000)",
               [sorted(o["id"] for o in claim("desk2")) for _ in range(2)], [sorted(many), one]))
results(many + one, "not seen")
# an order that ended without a buy doesn't block the same offer seen again (owner, 2026-10-14): Ann's slot-5 order
# ended 'not seen' above
h = post(seller="Ann", slot=5, sign_x=900)
checks.append(("the same offer after its order ended WITHOUT a buy: a new order (gone for again)", h != c, True))
results(h, "failed: couldn't get into room 3")
h2 = post(seller="Ann", slot=5, sign_x=900)
checks.append(("...and after a failed one: a new order again", h2 not in (h, c), True))
results(h2, "not seen")
# two money accounts, neither the shop: both go for an order (a race); each takes it once; the bought result stays
results(d, "not seen")   # (every earlier order done)
g = post(channel=5, room=2, seller="Gus")
r1 = claim("desk2", race=True)
r2 = claim("desk1", race=True)
checks.append(("race: both money accounts get the same order", ([o["id"] for o in r1], [o["id"] for o in r2]), (g, g)))
checks.append(("race: each only once", (claim("desk2", race=True), claim("desk1", race=True)), ([], [])))
checks.append(("not racing: an order another account took isn't given out again", claim("desk3"), []))
results(g, "bought 1 at 5000")
results(g, "not bought: gone")
checks.append(("race: the one that bought it counts, the other's 'not bought' doesn't replace it",
               cs.ops().execute("SELECT status, result FROM buy_orders WHERE id = ?", (g[0],)).fetchone(),
               ("done", "bought 1 at 5000")))
h = post(channel=6, room=2, seller="Hal")
claim("desk2", race=True)
results(h, "not bought: gone")
checks.append(("race: done (not bought) before the other got to it: not taken again",
               claim("desk1", race=True), []))
try:
    post(channel=None)
    refused = False
except ValueError:
    refused = True
checks.append(("an order without its channel is refused", refused, True))

# GET /api/orders/pending over HTTP, with the token
cs.TOKEN = "t0ken"
post(channel=3, room=1, seller="Dee")
srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/api/orders/pending"


def pending(q="", **kw):
    """The pending count the server answers to the URL's query q."""
    req = urllib.request.Request(url + q, headers={"Authorization": "Bearer t0ken"})
    return json.loads(urllib.request.urlopen(req, **kw).read())["open"]


checks.append(("pending: one open order", pending(), 1))
try:
    urllib.request.urlopen(url)
    code = 200
except urllib.error.HTTPError as err:
    code = err.code
checks.append(("pending without the token: refused", code, 401))

# Racing (two buyers, no shop; owner, 2026-10-14, order 334): an order the other buyer claimed still counts for this
# one until it has raced for it too; without race=1 (one buyer) only open ones count
claim("desk2", race=True, max_age_s=600)
checks.append(("race: claimed by desk2, still pending for desk1 (not for desk2; not without race)",
               (pending("?max_age_s=600&race=1&machine=desk1"), pending("?max_age_s=600&race=1&machine=desk2"),
                pending("?max_age_s=600")), (1, 0, 0)))
got = claim("desk1", race=True, max_age_s=600)
checks.append(("race: desk1 claims it too, then it's no longer pending for desk1",
               (len(got), pending("?max_age_s=600&race=1&machine=desk1")), (1, 0)))


# The buyer's poll held by the server and answered the moment an order comes (owner, 2026-11-25): ?wait=S
def held(wait):
    t = time.time()
    return pending(f"?max_age_s=3600&wait={wait}", timeout=30), time.time() - t


n, took = held(0)
checks.append(("hold: wait=0: answered at once, as before", (n, took < 1), (0, True)))
n, took = held(1)
checks.append(("hold: none waiting: held the whole second, then 0", (n, 0.9 <= took < 3), (0, True)))
got = {}
th = threading.Thread(target=lambda: got.update(r=held(10)))
th.start()
time.sleep(0.5)
sent_at = time.time()
hw = post(channel=5, room=2, seller="Bo", slot=1, item_id=4000048, item_name="Item", price=90, seen_at=None)
th.join(15)
n, took = got["r"]
checks.append(("hold: an order comes while held: answered with it at once", (n, took < 2, time.time() - sent_at < 0.5),
               (1, True, True)))
n, took = held(10)
checks.append(("hold: an order already waiting: answered at once", (n, took < 1), (1, True)))
results(hw, "not seen")   # (done: out of the later checks' way)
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
row = {"item_id": 2040001, "kind": "stackable", "group": "Scroll", "fair": 100000.0, "buy_limit": 70000.0, "sell_at": 100000.0,
       "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "slot_units": 100, "n_sales": 50}
buyer.feed = lambda: {2040001: row}
buyer._feed["meta"] = {"snapshot_ms": 0, "buy_filter_net": 10_000, "buy_filter_slot_gain": 5_000, "buy_filter_roi": 0.25}
buyer.buys_live = lambda: False
sr.CHANNEL, sr.CURRENT_SIGN, sr.CURRENT_TITLE = 7, (400, 300), "cheap scrolls"
item = {"item_name": "Hat Accuracy Scroll: Intermediate", "item_id": 2040001, "price": 5000, "bundle_size": 1,
        "quantity": 1, "sold": 0, "name_checked": True, "price_checked": True, "item_id_checked": True, "position": 1}
buyer.on_page([item], 0, None, (0, 0), "Bob", 3)
want = {"channel": 7, "room": 3, "seller": "Bob", "title": "cheap scrolls", "sign_x": 400, "sign_y": 300, "slot": 2,
        "item_id": 2040001, "price": 5000, "units": 1}
checks.append(("a buy on a PC without the mesos: one order with where the shop is",
               [{k: o[k] for k in want} for o in sent], [want]))
import pricing  # noqa: E402
# (the bid: the lower of 0.80 x our list price and what leaves a scroll's 20,000 a unit after the fee, 0.97 x 99,999 -
#  20,000 = 76,999)
checks.append(("...its buy_limit the rule's bid that decided it (76,999), not the feed's 70,000 (order 319, 2026-11-28); "
               "its fair our list price",
               (round(sent[0]["buy_limit"]), round(pricing.bid("Scroll", row["fair"])), sent[0]["fair"]),
               (76_999, 76_999, 100_000.0)))
sent.clear()
buyer.on_page([dict(item, price=90_000)], 0, None, (0, 0), "Bob", 3)
checks.append(("an offer over the limit: no order", sent, []))

# Test orders (owner, 2026-10-11; tests/order_test_send.py): the money account buys one bundle of exactly that
# offer, under buyer.TEST_MAX_MESOS, live only, without the pricing rules; then the order is done
buyer.BUY_LOG = os.path.join(TMP, "buys.jsonl")
tries = []
buyer.buy_row = lambda hwnd, anchor, pos, bundles=1, price=None, left=None, expect=None: tries.append((pos, bundles, price)) or "bought"
buyer._stopped = lambda: None
reads = []
buyer.read_mesos = lambda frame, anchor: reads.append(1) or 102   # (no game: our mesos as read from the shop window)
sr.grab = lambda hwnd: None
cheap = dict(item, item_id=4000000, item_name="Snail Shell", price=40, bundle_size=1, quantity=40, position=3)
torder = order(machine="desk1-test", item_id=4000000, item_name="Snail Shell", price=40, bundle_size=1, units=1,
               slot=4, seller="Bob", buy_limit=None, fair=None, expected_profit=None)
torder["id"] = 99
checks.append(("a test order is a test order; a normal one isn't",
               (buyer.is_test_order(torder), buyer.is_test_order(order())), (True, False)))
buyer.buys_live = lambda: True
buyer.TEST_ORDERS[:] = [torder]
n = buyer.on_page([dict(cheap, price=61), cheap], 0, None, (0, 0), "Bob", 3)
checks.append(("test order, live: exactly that offer, one bundle, bought once (not the 61-meso one)",
               (n, list(tries), list(buyer.TEST_ORDERS)), (1, [(3, 1, 40)], [])))

# A page never reads our mesos: an offer seen is sent as an order or logged (owner, 2026-11-24); only the buyer's patrol
# buys it on the spot. Whoever buys knows them from the game server (buyer.mesos_from_server) or reads them at the buy.
buyer.mesos_from_server = lambda: False
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False
reads.clear()
for _ in range(3):
    buyer.on_page([dict(item, price=90_000)], 0, None, (0, 0), "Bob", 3)
saved_feed = buyer.feed
buyer.feed = lambda: None   # (a stale feed too)
buyer.on_page([dict(item, price=90_000)], 0, None, (0, 0), "Bob", 3)
buyer.feed = saved_feed
checks.append(("a page never reads our mesos, the feed fresh or stale: buys come from orders alone (2026-11-24)",
               (len(reads), buyer.LAST_MESOS[0], buyer.mesos_confirmed()), (0, None, False)))
recs = [json.loads(x) for x in open(buyer.BUY_LOG, encoding="utf-8")]
checks.append(("test order logged with its order id", [(r["test_order"], r["outcome"]) for r in recs], [(99, "bought")]))
orders_out = orders.outcomes([torder], "2000")
checks.append(("test order outcome reported from its own record", orders_out, {99: "bought 1 at 40"}))
# Another order's record is never this one's (2026-12-14: of 11 Snowball orders in one shop 3 were bought, and the 8 never
# tried were each reported "bought 4" from the others' records)
snow = [{"id": 5036 + k, "seller": "omny", "item_id": 2070008, "slot": 2 + k, "price": 23999} for k in range(5)]
with open(buyer.BUY_LOG, "a", encoding="utf-8") as f:
    for k in range(3):
        f.write(json.dumps({"at": "2026-12-14T05:39:3%d" % k, "seller": "omny", "item_id": 2070008, "slot": 2 + k,
                            "outcome": "bought", "units": 1, "price_each": 23999.0, "order_id": 5036 + k}) + "\n")
got = orders.outcomes(snow, "2026-12-14T05:39")
checks.append(("orders in one shop: each its own buy; the ones never tried aren't given the others' (not seen)",
               [got[5036 + k][:10] for k in range(5)],
               ["bought 1 a", "bought 1 a", "bought 1 a", "not seen: ", "not seen: "]))
tries.clear()
buyer.TEST_ORDERS[:] = [dict(torder, price=60)]
buyer.on_page([dict(cheap, price=60)], 0, None, (0, 0), "Bob", 3)
checks.append(("test order at 60 mesos (not under 51): not bought", list(tries), []))
buyer.buys_live = lambda: False
buyer.TEST_ORDERS[:] = [torder]
sent.clear()
buyer.on_page([cheap], 0, None, (0, 0), "Bob", 3)
checks.append(("test order with buying off: not bought, no order sent", (list(tries), list(sent)), ([], [])))
buyer.TEST_ORDERS[:] = [torder]
buyer.buys_live = lambda: True
buyer.on_page([dict(cheap, position=7)], 0, None, (0, 0), "Ann", 3)
checks.append(("test order: another seller and another slot is not that offer", (tries, len(buyer.TEST_ORDERS)), ([], 1)))
buyer.TEST_ORDERS.clear()
root = buyer.ROOT
buyer.ROOT = TMP
off = buyer.accepts_test_orders()
json.dump({"accept_test_orders": True}, open(os.path.join(TMP, "config.local.json"), "w"))
on = buyer.accepts_test_orders()
buyer.ROOT = root
checks.append(("test orders: off without the config key, on only with \"accept_test_orders\": true", (off, on), (False, True)))

# A pass with to_account (owner, 2026-10-15): the first pass hands the order to that account (open again, for it only);
# the partner passing it back doesn't bounce it again
h = post(channel=15, room=2, seller="Hal")[0]
claim("desk2", account="AMWF", max_age_s=3600)
cs.order_results({"machine": "desk2", "results": [{"id": h, "result": "not bought: AMWF can't afford it",
                                                    "pass": True, "to_account": "Thrifty"}]})
row1 = cs.ops().execute("SELECT status, for_account, claimed_by FROM buy_orders WHERE id = ?", (h,)).fetchone()
n_thrifty = claim("desk1", account="Thrifty", max_age_s=3600)
p2 = cs.order_results({"machine": "desk1", "results": [{"id": h, "result": "not bought: Thrifty can't afford it",
                                                         "pass": True, "to_account": "AMWF"}]})
row2 = cs.ops().execute("SELECT status, for_account FROM buy_orders WHERE id = ?", (h,)).fetchone()
checks.append(("pass to_account: handed to Thrifty (open, for it, unclaimed), its claim takes it; passed back: not "
               "bounced (claimed, both in passed_by)",
               (row1, [o["id"] for o in n_thrifty], p2["passed"][str(h)], row2[0]),
               (("open", "Thrifty", None), [h], ["desk2", "desk1"], "claimed")))

# partial buys: the remainder handed on with its units (whole bundles), on the same order
q = post(channel=16, room=3, seller="Quin", units=3)[0]
claim("desk2", account="AMWF", max_age_s=3600)
cs.order_results({"machine": "desk2", "results": [{"id": q, "result": "bought 2 at 5000; 1 more handed to Thrifty",
                                                    "pass": True, "to_account": "Thrifty", "units": 1}]})
checks.append(("partial buy: the order reopened for Thrifty with units 1",
               cs.ops().execute("SELECT status, for_account, units FROM buy_orders WHERE id = ?", (q,)).fetchone(),
               ("open", "Thrifty", 1)))

# our own buys are never a sale (owner, 2026-12-10): our_units finds our done orders behind a read's sold slot
_o = cs.ops()
_o.executemany("INSERT INTO buy_orders (created_at, channel, room, seller, item_id, price, bundle_size, units, status, "
               "result, done_at, serial) VALUES ('2026-12-10T10:00:00Z', 1, 1, ?, ?, ?, 1, 1, 'done', ?, ?, ?)",
               [("Kim", 1452006, 45000, "bought 1 at 45000", "2026-12-10T10:00:00Z", "8b5c11111a111111"),
                ("Kim", 4000000, 100, "bought 30 at 100", "2026-12-10T10:00:00Z", None),
                ("Kim", 4000000, 100, "not seen: the shop or the offer wasn't there", "2026-12-10T10:00:00Z", None)])
_o.commit()
_ev = lambda **k: {"seller": "kim", "item_id": 4000000, "unit_price": 100, "seen_at": "2026-12-10T05:00:00-06:00",   # noqa: E731
                   "serial": None, **k}
checks.append(("our_units: 30 Ore bought before the read (a done order 'bought 30'; one not bought doesn't count); a read "
               "before our buy, another price, 15 days later: 0; the Vaulter by its serial, not another copy",
               (cs.our_units(_ev()), cs.our_units(_ev(seen_at="2026-12-10T03:00:00-06:00")), cs.our_units(_ev(unit_price=99)),
                cs.our_units(_ev(seen_at="2026-12-25T10:00:00Z")),
                cs.our_units(_ev(item_id=1452006, unit_price=45000, serial="8b5c11111a111111")),
                cs.our_units(_ev(item_id=1452006, unit_price=45000, serial="1111111111111111"))),
               (30, 0, 0, 0, 1, 0)))

conclude(checks)
