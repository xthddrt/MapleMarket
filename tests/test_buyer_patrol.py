"""The buyer's patrol (owner, 2026-12-07: "choose 1.5min to 2min as time where if theres atleast 2 (maybe 3? what do you
think) shops an account goes patrol it ... the buyer account who normally doesn't do anything in FM goes do it";
OWNER_DECISIONS 99): the server hands the buyer of two live accounts a channel with 3+ shops first seen being set up 1.5
to 2 min ago (central_server.buyer_patrol, buyer_patrol_pick; the scrapers' setup_shops table), the buyer's runner
walks its rooms reading every shop (buyer_patrol.run: room_mover.sweep), what's worth buying goes out as orders
(orders.PATROL) and a buy order for it ends the walk (room_mover.ORDER_ENDS_SWEEP). Then 2026-12-13 (OWNER_DECISIONS
203): the server's switch (BUYER_PATROL_ON, its number the least shops a stop needs), the window half the scrapers'
measured revisit +-15 s (measure_revisit, buyer_patrol_window), what the rule takes bought on the spot and its order sent
after the fact (buyer.spot_buy, orders.log_bought, post_orders "bought"). Temp folder, no game, no network.
Run: python tests/test_buyer_patrol.py"""
import os
import sys
import sqlite3
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_buyer_patrol_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import buyer_patrol   # noqa: E402
import orders   # noqa: E402
import room_crawler   # noqa: E402
import room_mover   # noqa: E402
import sync_client   # noqa: E402

checks = []
cs.DB = cs.open_db()
pick = cs.buyer_patrol_pick

# ---- the pick: 3+ shops first seen 1.5 to 2 min ago in one channel
checks.append(("two shops in the window aren't a stop", pick([(5, 3, 100), (5, 8, 110), (5, 9, 30)]), None))
checks.append(("three are: their rooms, and a room with a younger shop too (room 9, 30 s), not one past 2 min (room 1)",
               pick([(5, 3, 100), (5, 8, 110), (5, 8, 95), (5, 9, 30), (5, 1, 150)]), (5, [3, 8, 9])))
checks.append(("shops past 2 min or under 1.5 min don't count toward the three",
               pick([(5, 3, 100), (5, 8, 110), (5, 8, 130), (5, 9, 80)]), None))
checks.append(("of two stops, the most shops per second of the trip: 4 in one room a channel change away beat 3 in "
               "three rooms here (4 / 14.5 s vs 3 / 19.5 s)",
               pick([(5, 1, 100), (5, 2, 100), (5, 3, 100), (7, 4, 100), (7, 4, 100), (7, 4, 100), (7, 4, 100)], here=5),
               (7, [4])))

# ---- 2026-12-13: the window and the least shops given (half the revisit +-15 s; 1+ by the switch's number)
rows = [(5, 3, 70), (6, 8, 100), (6, 9, 30), (7, 2, 80), (7, 4, 90)]
checks.append(("65-95 s, 1+: one shop of 70 s is a stop; 100 s is past the window",
               pick([(5, 3, 70), (6, 8, 100)], window=(65, 95), least=1), (5, [3])))
checks.append(("65-95 s, 2+: only the channel with two in the window", pick(rows, window=(65, 95), least=2), (7, [2, 4])))
checks.append(("65-95 s, 3+: none", pick(rows, window=(65, 95), least=3), None))

# ---- the revisit: the median gap between two scrapers' visits of a room, the traders' visits left out
cdb = sqlite3.connect(":memory:")
cdb.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, machine, channel, room, started_at)")
t0 = 1_800_000_000
for k in range(12):   # (60 rooms, each every 160 s by the scrapers; a trader in each room 20 s after each visit)
    for room in range(60):
        at = t0 + k * 160 + room
        cdb.execute("INSERT INTO crawls (machine, channel, room, started_at) VALUES (?, ?, ?, ?)",
                    (f"scraper{room % 3}", 1 + room // 20, room % 20 + 1, time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at))))
        cdb.execute("INSERT INTO crawls (machine, channel, room, started_at) VALUES ('pc-trader', ?, ?, ?)",
                    (1 + room // 20, room % 20 + 1, time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at + 20))))
checks.append(("the revisit: 160 s, the traders' visits left out", cs.measure_revisit(cdb, {"pc-trader"}), 160.0))
checks.append(("...with them in it would be wrong (shorter)", cs.measure_revisit(cdb) < 160, True))
checks.append(("too few visits: None", cs.measure_revisit(sqlite3.connect(":memory:").execute(
    "CREATE TABLE crawls (id INTEGER PRIMARY KEY, machine, channel, room, started_at)").connection), None))
cs.REVISIT.update(s=160.0, at=time.time())
checks.append(("the window at a 160 s revisit: 65-95 s", cs.buyer_patrol_window(), (65.0, 95.0)))

# ---- the switch: no file, off; a file, on, its number the least shops (none: 1)
checks.append(("no buyer_patrol_on: off", cs.buyer_patrol_min(), None))
for text, want in (("", 1), ("2\n", 2), ("0", 1)):
    with open(cs.BUYER_PATROL_ON, "w") as f:
        f.write(text)
    checks.append((f"buyer_patrol_on holding {text.strip()!r}: {want}+ shops", cs.buyer_patrol_min(), want))
os.remove(cs.BUYER_PATROL_ON)

# ---- the endpoint: the buyer of two live accounts only; one look per shop; never a channel a scraper is in
db = cs.ops()
for acct, m in (("Brahma", "pc-b"), ("Illusionists", "pc-i")):
    cs.trader_beat({"account": acct, "machine": m, "mesos": 50_000_000, "available": True, "in_game": True, "slots": 18})
db.execute("UPDATE traders SET chosen_at = CASE account WHEN 'Brahma' THEN '2026-12-08T01:00:00.000Z' "
           "ELSE '2026-12-08T00:00:00.000Z' END")
db.execute("DELETE FROM setup_shops")
db.commit()
cs.put_room_spots({"machine": "scraper1", "rooms": [{"channel": 12, "room": 4, "free": 1, "shops": 9, "setup": [[1, 11], [2, 12]]},
                                                    {"channel": 12, "room": 17, "setup": [[3, 13]]},
                                                    {"channel": 20, "room": 6, "free": 1, "shops": 9, "setup": [[4, 14], [5, 15], [6, 16]]}]})
db.execute("UPDATE setup_shops SET first_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-100 seconds')")
db.commit()
cs.put_room_spots({"machine": "scraper1", "rooms": [{"channel": 12, "room": 9, "free": 1, "shops": 9, "setup": [[7, 17]]}]})
db.execute("INSERT INTO channel_claims (machine, channel, claimed_at, first_at) VALUES ('scraper2', 20, "
           "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))")
db.commit()
ask = lambda acct, here=None: cs.buyer_patrol({"machine": "pc", "account": acct, "here": here})
checks.append(("the switch off: nothing, and it says so", ask("Brahma"), {"channel": None, "why": "off (no buyer_patrol_on on the server)"}))
with open(cs.BUYER_PATROL_ON, "w") as f:
    f.write("3")   # (3+, and a 220 s revisit: 95-125 s, the shops below at 100 s)
cs.REVISIT.update(s=220.0, at=time.time())
checks.append(("the seller asks: nothing", ask("Illusionists").get("channel"), None))
r = ask("Brahma")
checks.append(("the buyer: channel 12 (3 due), with room 9's young shop; channel 20 has a scraper in it now",
               (r["channel"], r["rooms"], r["shops"]), (12, [4, 9, 17], 4)))
looked = dict(db.execute("SELECT owner_id, looked_at IS NOT NULL FROM setup_shops WHERE channel = 12"))
checks.append(("its shops have had their look", looked, {1: 1, 2: 1, 3: 1, 7: 1}))
checks.append(("...and the window it went by", r["window"], [95, 125]))
checks.append(("asked again: nothing left due", ask("Brahma").get("channel"), None))
db.execute("DELETE FROM channel_claims")
db.commit()
checks.append(("channel 20's scraper gone: channel 20 now", ask("Brahma", here=12)["channel"], 20))
db.execute("UPDATE traders SET at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-5 minutes') WHERE account = 'Illusionists'")
db.execute("UPDATE setup_shops SET looked_at = NULL")
db.commit()
checks.append(("one live account (buyer and seller, its store up): nothing", ask("Brahma").get("channel"), None))
db.execute("UPDATE traders SET at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE account = 'Illusionists'")
db.execute("DELETE FROM setup_shops")
db.commit()
cs.put_room_spots({"machine": "scraper1", "rooms": [{"channel": 30, "room": 2, "free": 1, "shops": 9, "setup": [[8, 18]]}]})
db.execute("UPDATE setup_shops SET first_seen = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-80 seconds')")
db.commit()
cs.REVISIT.update(s=160.0, at=time.time())
checks.append(("3+: one shop isn't a stop", ask("Brahma").get("channel"), None))
with open(cs.BUYER_PATROL_ON, "w") as f:
    f.write("1")
checks.append(("1+ (the owner's start): one shop of 80 s is", (ask("Brahma")["channel"], ask("Brahma").get("channel")), (30, None)))
try:
    ask("")
    checks.append(("no account: refused", False, True))
except ValueError:
    checks.append(("no account: refused", True, True))

# ---- the runner: orders while patrolling, the ask, the walk
saved_cfg = orders._cfg
orders._cfg = lambda: {"money_account": True, "buy_live": True}
checks.append(("a money account sends no orders ...", orders.sends_orders(), False))
orders.PATROL[0] = True
checks.append(("... except on its patrol", orders.sends_orders(), True))
orders.PATROL[0] = False
orders._cfg = saved_cfg

checks.append(("the route's order", buyer_patrol.route_rooms()[:6], [17, 18, 19, 20, 16, 15]))

sent = []
saved = sync_client.load_config, sync_client.post
import traders   # noqa: E402
saved_account = traders.account
traders.account = lambda: "Brahma"
sync_client.load_config = lambda: {"machine": "pc-b", "server": "http://127.0.0.1:9", "token": "t"}
try:
    sync_client.post = lambda cfg, path, data, **kw: sent.append((path, data)) or {"channel": 12, "rooms": [4, 17], "shops": 3}
    got = buyer_patrol.ask(5, log=lambda *a: None)
    checks.append(("the ask: its account, machine and channel; the stop back",
                   (sent[0], got), (("/api/patrol/buyer", {"machine": "pc-b", "account": "Brahma", "here": 5}),
                                    {"channel": 12, "rooms": [4, 17], "shops": 3, "window": None})))
    sync_client.post = lambda cfg, path, data, **kw: {"channel": None, "why": "none due"}
    checks.append(("none due: None", buyer_patrol.ask(5, log=lambda *a: None), None))
    asked, said = [], []
    sync_client.post = lambda cfg, path, data, **kw: asked.append(path) or {"channel": None, "why": "off (no buyer_patrol_on)"}
    first = buyer_patrol.ask(5, log=said.append)
    buyer_patrol.ask(5, log=said.append)
    checks.append(("the switch off: None, said once, and not asked again for a minute", (first, len(asked), list(said)),
                   (None, 1, ["      the buyer's patrol: off on the server"])))
    buyer_patrol._state["off_until"] = 0.0
    sync_client.post = lambda cfg, path, data, **kw: {"channel": 12, "rooms": [4], "shops": 1, "window": [65, 95]}
    checks.append(("on again: the stop, with its window", buyer_patrol.ask(5, log=said.append)["window"], [65, 95]))
    checks.append(("...and said", said[-1], "      the buyer's patrol: on"))

    def down(*a, **k):
        raise OSError("refused")
    sync_client.post = down
    said = []
    buyer_patrol.ask(5, log=said.append)
    buyer_patrol.ask(5, log=said.append)
    checks.append(("a server out of reach: None, said once", len(said), 1))
finally:
    sync_client.load_config, sync_client.post = saved
    traders.account = saved_account

import channel   # noqa: E402
import shop_reader as sr   # noqa: E402
seen = {}
saved_rm = (room_mover.back_to_entrance, room_mover.change_channel_persistently, room_mover.sweep, sr.open_db)
room_mover.back_to_entrance = lambda hwnd, log=print: True
changed = []


def change(hwnd, ch, log=print, **kw):
    changed.append(ch)
    channel.STATE["channel"] = ch
    return True


def sweep(hwnd, rooms, crawl=None, log=print):
    seen.update(rooms=rooms, patrol=orders.PATROL[0], ends=room_mover.ORDER_ENDS_SWEEP[0], crawl=crawl is not None)
    return []


room_mover.change_channel_persistently, room_mover.sweep = change, sweep
sr.open_db = lambda: None
room_crawler.INTERRUPT = None
channel.STATE["channel"] = 3
try:
    ok = buyer_patrol.run(None, {"channel": 12, "rooms": [4, 17, 9], "shops": 3}, log=lambda *a: None)
    checks.append(("the walk: to channel 12, its rooms in the route's order, orders sent and an order ending it while on",
                   (ok, changed, seen), (True, [12], {"rooms": [17, 9, 4], "patrol": True, "ends": True, "crawl": True})))
    checks.append(("... and both off after, the crawl's order check as it was",
                   (orders.PATROL[0], room_mover.ORDER_ENDS_SWEEP[0], room_crawler.INTERRUPT), (False, False, None)))
    room_mover.change_channel_persistently = lambda *a, **k: False
    channel.STATE["channel"] = 3
    checks.append(("a channel it can't get into: given up", buyer_patrol.run(None, {"channel": 12, "rooms": [4]},
                                                                           log=lambda *a: None), False))
finally:
    room_mover.back_to_entrance, room_mover.change_channel_persistently, room_mover.sweep, sr.open_db = saved_rm

# ---- the buy on the spot (owner, 2026-12-13: "BUY on the SPOT. but add it as a buy order so server logs it after the
#      fact"): the shop's offers bought at once the order's way in an open shop (room_crawler.buy_in_shop: by the server's
#      list, its page turned to), then each order sent: done when bought; not bought: an order like a scraper's; gone by
#      the server's list: nothing
import buyer   # noqa: E402
calls = []
saved_b = (room_crawler.buy_in_shop, buyer.buy_order_now, buyer._row_ref, buyer.clear_box, orders.log_bought, orders.send,
           sync_client.load_config, sr.CURRENT_SIGN, sr.CHANNEL, sr.CURRENT_TITLE, sr.CURRENT_SELLER_ID, sync_client.post)
sync_client.load_config = lambda: {"machine": "pc-b"}
asked_lows = []
LOWS_NOW = {"lows": {}}   # (the server's lowest other offers: none known unless a check sets some)
sync_client.post = lambda cfg, path, body, timeout=None: asked_lows.append((path, body, timeout)) or LOWS_NOW
sr.CURRENT_SIGN, sr.CHANNEL, sr.CURRENT_TITLE, sr.CURRENT_SELLER_ID = (300, 400), 12, "cheap", 4242
buyer._row_ref = lambda hwnd, anchor, position: "img"
buyer.clear_box = lambda hwnd: None
orders.log_bought = lambda o, result: calls.append(("logged", o["item_id"], o["units"], result)) or 991
orders.send = lambda o: calls.append(("sent", o["item_id"], o.get("bought")))
row = {"fair": 10_000, "kind": "stackable"}   # (the feed row as on_page hands it on: its fair our list price)
cand = lambda slot, item, position: ({"slot": slot, "expected_profit": 9_000, "buy_limit": 8_000}, {   # (rec: the bid)
    "item_id": item, "item_name": f"item {item}", "price": 10_000, "bundle_size": 2, "position": position, "quantity": 4},
    row, 4, 5000.0)
cands = [cand(3, 2040000, 2), cand(12, 2040001, 11), cand(14, 2040005, 13)]   # (none on the not-traded list)


def fake_shop(outcomes, left_ids=()):
    """buy_in_shop as the shop goes: outcomes {item id: [each try's outcome]} (none: gone by the server's list)."""
    def go(hwnd, anchor, batch, t0, room, by_server=None, more=None, after=None):
        calls.append(("shop", [(o["id"], o["slot"], o["seller"], o["seller_id"]) for o in batch], t0, room))
        for o in batch:
            for out in outcomes.get(o["item_id"], []):
                r = {"outcome": out, "units": 4, "price_each": 5000.0, "order_id": o["id"]}
                calls.append(("buy record's order", o["item_id"], after(r)))
        return [o for o in batch if o["item_id"] in left_ids]
    return go


try:
    _o = buyer.order_of(*cands[0], 7, "Zain", None)
    checks.append(("the order of an offer the rule takes: its buy_limit the bid in the page's record, its fair the row's "
                   "(our list price)", (_o["buy_limit"], _o["fair"], _o["units"], _o["slot"], _o["seller_id"]),
                   (8_000, 10_000, 4, 3, 4242)))
    room_crawler.SHOP_SINCE[0] = 1234.5
    room_crawler.buy_in_shop = fake_shop({2040000: ["bought"], 2040001: ["not bought: the row isn't the offer", "bought"]})
    got = buyer.spot_buy(cands, 0, 7, "Zain", None, None)
    checks.append(("the shop's offers in one pass from the list's first page, from the shop's click; each bought one's "
                   "order logged after, its id in the buy record; one gone by the server's list: nothing sent",
                   (list(calls), [x[1] for x in got]),
                   ([("shop", [(-1, 3, "Zain", 4242), (-2, 12, "Zain", 4242), (-3, 14, "Zain", 4242)], 1234.5, 7),
                     ("logged", 2040000, 4, "bought 4 at 5000"), ("buy record's order", 2040000, 991),
                     ("buy record's order", 2040001, None), ("logged", 2040001, 4, "bought 4 at 5000"),
                     ("buy record's order", 2040001, 991)],
                    ["bought", "bought", "not bought: gone by the server's list"])))
    calls.clear()
    room_crawler.buy_in_shop = fake_shop({2040000: ["not bought: sold"]}, left_ids={2040001})
    got = buyer.spot_buy(cands[:2], 0, 7, "Zain", None, None)
    checks.append(("not bought, or not reached (the window gone): sent as orders for the server to route",
                   ([c for c in calls if c[0] == "sent"], [x[1] for x in got]),
                   ([("sent", 2040000, None), ("sent", 2040001, None)],
                    ["not bought: sold (sent as an order)", "not reached (sent as an order)"])))
    # (owner, 2026-12-13, order 4884 bought on the spot over the low line: "Yes, add the check")
    calls.clear()
    asked_lows.clear()
    LOWS_NOW["lows"] = {"2040000": {"30": None, "60": [5_500.0, 3]}, "2040001": {"30": [6_000.0, 2], "60": [6_000.0, 4]}}
    room_crawler.buy_in_shop = fake_shop({2040000: ["bought"], 2040001: ["bought"]})
    got = buyer.spot_buy(cands[:2], 0, 7, "Zain", None, None)
    checks.append(("the low line asked first (the shop's seller left out): 5,000 each over 0.875 x 5,500 isn't bought, "
                   "its order sent for the server to refuse; 5,000 under 0.875 x 6,000 bought",
                   (list(asked_lows), [c for c in calls if c[0] in ("shop", "sent")], [x[1] for x in got]),
                   ([("/api/lows", {"keys": ["2040000", "2040001"], "exclude": 4242}, buyer.SPOT_LOWS_TIMEOUT_S)],
                    [("shop", [(-2, 12, "Zain", 4242)], 1234.5, 7), ("sent", 2040000, None)],
                    ["over the low line: not bought (sent as an order, for the server to refuse)", "bought"])))
    calls.clear()
    asked_lows.clear()
    sr.CURRENT_SELLER_ID = None
    got = buyer.spot_buy(cands[:1], 0, 7, "Zain", None, None)
    checks.append(("...no seller account number: not asked (the shop's own listing could be its lowest), bought as before",
                   (list(asked_lows), [x[1] for x in got]), ([], ["bought"])))
    sr.CURRENT_SELLER_ID = 4242

    def lows_down(*a, **k):
        raise OSError("refused")
    sync_client.post = lows_down
    calls.clear()
    got = buyer.spot_buy(cands[:1], 0, 7, "Zain", None, None)
    checks.append(("...the server out of reach: bought as before", [x[1] for x in got], ["bought"]))
    LOWS_NOW["lows"] = {}
    sync_client.post = lambda cfg, path, body, timeout=None: asked_lows.append((path, body, timeout)) or LOWS_NOW
    calls.clear()
    buyer.buy_order_now = lambda hwnd, anchor, o, r, q, room, listed=False, after=None: calls.append(
        ("row", o["slot"], r)) or after({"outcome": "bought", "units": 4, "price_each": 5000.0, "order_id": o["id"]}) and "bought"
    got = buyer.spot_buy([cand(13, 2040007, 3)], 10, 7, "Zain", None, None)
    checks.append(("a later page read from the screen: its row shown, bought there", (list(calls), [x[1] for x in got]),
                   ([("row", 13, 3), ("logged", 2040007, 4, "bought 4 at 5000")], ["bought"])))
finally:
    (room_crawler.buy_in_shop, buyer.buy_order_now, buyer._row_ref, buyer.clear_box, orders.log_bought, orders.send,
     sync_client.load_config, sr.CURRENT_SIGN, sr.CHANNEL, sr.CURRENT_TITLE, sr.CURRENT_SELLER_ID, sync_client.post) = saved_b

# ...buy_order_now's own hook: a skip calls it too, before the record is logged (buying off on this PC)
saved_bo = (buyer.settings, buyer.BUY_LOG, buyer._new_trace)
buyer.settings = lambda: (False, False)
buyer.BUY_LOG = os.path.join(TMP, "buys.jsonl")
buyer._new_trace = lambda *a, **k: None
try:
    hooked = []
    out = buyer.buy_order_now(None, None, {"id": None, "seller": "Zain", "slot": 5, "item_id": 2040000, "item_name": "Scroll",
                                           "price": 10_000, "bundle_size": 2, "units": 4, "fair": 10_000},
                              3, 4, 7, after=lambda r: hooked.append(r.get("skipped")) or 555)
    import json   # noqa: E402
    logged = [json.loads(x) for x in open(buyer.BUY_LOG)]
    checks.append(("buy_order_now: skipped (buying off), the hook called, its id in the record",
                   (out, hooked, logged[-1]["order_id"]),
                   ("not bought: buying is off on this PC (buy_live)", ["buying is off on this PC (buy_live)"], 555)))
finally:
    buyer.settings, buyer.BUY_LOG, buyer._new_trace = saved_bo

# ...orders.log_bought: posted with its result, the id back; the server down: sent in the background, None
saved_lb = (sync_client.post, sync_client.load_config, orders.send, orders._log)
posted, bg = [], []
sync_client.load_config = lambda: {"machine": "pc-b"}
orders._log = lambda rec: None
orders.send = lambda o: bg.append(o.get("bought"))
try:
    sync_client.post = lambda cfg, path, body, timeout=None: posted.append((path, body["orders"][0]["bought"], timeout)) or {"ids": [77]}
    checks.append(("log_bought: the order with its result, the id back", (orders.log_bought({"item_id": 1}, "bought 1 at 5"), posted),
                   (77, [("/api/orders", "bought 1 at 5", orders.LOG_BOUGHT_TIMEOUT_S)])))

    def down2(*a, **k):
        raise OSError("refused")
    sync_client.post = down2
    checks.append(("...the server down: None, sent in the background", (orders.log_bought({"item_id": 1}, "bought 1 at 5"), bg),
                   (None, ["bought 1 at 5"])))
finally:
    sync_client.post, sync_client.load_config, orders.send, orders._log = saved_lb

# ...the server: kept done, the buyer's, claimed from when it was seen; never matched to an open order of the offer
o = {"machine": "pc-b", "seen_at": "2026-12-13T17:40:00.123-06:00", "channel": 12, "room": 7, "seller": "Zain", "slot": 5,
     "item_id": 2040000, "item_name": "Scroll", "price": 10_000, "bundle_size": 2, "units": 4, "fair": 10_000,
     "expected_profit": 9_000, "seller_id": 4242}
first = cs.post_orders({"orders": [o]})["ids"][0]
spot = cs.post_orders({"orders": [dict(o, bought="bought 4 at 5000")]})["ids"][0]
got = db.execute("SELECT status, result, claimed_by, claimed_at, done_at IS NOT NULL FROM buy_orders WHERE id = ?",
                 (spot,)).fetchone()
checks.append(("post_orders 'bought': a new order (not the open one of the same offer), done, the buyer's, claimed at "
               "its sighting in UTC", (spot != first, got),
               (True, ("done", "bought 4 at 5000", "pc-b", "2026-12-13T23:40:00Z", 1))))
checks.append(("...the open one left as it was", db.execute("SELECT status FROM buy_orders WHERE id = ?", (first,)).fetchone(),
               ("open",)))

# ---- the sweep: a buy order waiting ends it before the next room when the patrol walks it
saved_sw = (sr.release_keys, room_mover.back_to_entrance, orders.is_money, orders.start_polling, orders.pending,
            orders.noticed_note, room_crawler.login.restart_on_drift, room_crawler.login.check_connected,
            room_mover.enter_room)
entered = []
sr.release_keys = lambda: None
room_mover.back_to_entrance = lambda hwnd, log=print: True
orders.is_money, orders.start_polling, orders.pending, orders.noticed_note = (lambda: True, lambda: None, lambda: True,
                                                                              lambda: "")
room_crawler.login.restart_on_drift = lambda log, look=False: None
room_crawler.login.check_connected = lambda: None
room_mover.enter_room = lambda hwnd, room, log=print, **kw: entered.append(room) or False
try:
    room_mover.ORDER_ENDS_SWEEP[0] = True
    got = room_mover.sweep(None, [17, 9], crawl=lambda room, **kw: None, log=lambda *a: None)
    checks.append(("an order waiting: the sweep ends at once, no room entered", (got, entered), ([], [])))
finally:
    room_mover.ORDER_ENDS_SWEEP[0] = False
    (sr.release_keys, room_mover.back_to_entrance, orders.is_money, orders.start_polling, orders.pending,
     orders.noticed_note, room_crawler.login.restart_on_drift, room_crawler.login.check_connected,
     room_mover.enter_room) = saved_sw
    room_crawler.INTERRUPT = None

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
