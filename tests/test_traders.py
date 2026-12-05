"""Two or more buyer/seller accounts (traders.py, central_server.py /api/traders*; owner, 2026-12-01): the server's
routing of buy orders by the accounts' beats (one live account takes anything; two: the buyer, the latest purchase's,
while its mesos cover the whole order, else the other; the purchase switches them), the pending counts and claims that
follow it, an order handed on whole, the roles each account is told, and the runner side (traders.py: its beat, role,
whole-order split and hand-on) against a server on 127.0.0.1. Temp folder, no game. Prints each check and ends with
"FAILURES: n"."""
import json
import os
import sys
import tempfile
import threading
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_traders_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402

checks = []
cs.DB = cs.open_db()
db = cs.ops()
B, C = "Brahma", "Counterfeits"
MB, MC = "linux4", "linux-home-2-D"


def order(price, units=1, bundle=1, room=5, **kw):
    o = {"machine": "scraper1", "seen_at": "2026-12-01T20:00:00Z", "channel": 3, "room": room, "seller": f"s{price}",
         "slot": 0, "item_id": 1002000, "item_name": f"Item {price}", "price": price, "bundle_size": bundle, "units": units}
    o.update(kw)
    return cs.post_orders({"orders": [o]})["ids"][0]


def beat(account, machine, mesos, held=0, available=True, slots=18, top=False, holds=(), alt=False, store_open=False,
         setup=False, channel=None, backup=False):
    return cs.trader_beat({"account": account, "machine": machine, "mesos": mesos, "held": held, "available": available,
                           "in_game": True, "slots": slots, "store_open": store_open, "top": top, "holds": list(holds),
                           "alt": alt, "store_setup": setup, "channel": channel, "backup": backup})


def pending(account):
    """The pending count as the server's poll gives it (the HTTP endpoint, no hold)."""
    req = urllib.request.Request(f"{BASE}/api/orders/pending?account={account}&wait=0",
                                 headers={"Authorization": "Bearer t0ken"})
    return json.load(urllib.request.urlopen(req, timeout=10))["open"]


def claim(account, machine):
    return [o["id"] for o in cs.claim_orders({"machine": machine, "account": account})["orders"]]


def clear():
    db.execute("DELETE FROM buy_orders")
    db.execute("DELETE FROM traders")
    db.commit()


from http.server import ThreadingHTTPServer  # noqa: E402
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"

# --- no trader beats: as before, anyone's
o1 = order(100_000)
checks.append(("no buyer/seller beats: the order goes to the first claim, whoever (as the lone buyer always did)",
               claim(B, MB), [o1]))
clear()

# --- one live trader: buyer and seller at once, every order its
st = beat(C, MC, 50_000)
checks.append(("one live account: it is buyer and seller ('both'), no buyer named", (st["you"], st["buyer"]), ("both", None)))
o2 = order(400_000)
# (owner, 2026-12-02: "if it is not acted upon by any account it stays as a buy order outstanding. any time any account
#  either has the mesos or meets the criteria to puruse it they should"; was: it went to it, which closed it)
checks.append(("one live account: an order it can't afford (400k on 50k) waits open, not counted, not given",
               (pending(C), claim(C, MC), db.execute("SELECT status FROM buy_orders WHERE id = ?", (o2,)).fetchone()[0]),
               (0, [], "open")))
beat(C, MC, 500_000)
checks.append(("... its mesos up to 500k: its poll counts it, its claim gets it", (pending(C), claim(C, MC)), (1, [o2])))
clear()

# --- two live, none has bought yet: the one holding fewer items is the buyer
beat(B, MB, 5_000_000, held=10, slots=18)
st = beat(C, MC, 1_000_000, held=2, slots=12)
checks.append(("two live, no purchase yet: the one with fewer items held is the buyer (Counterfeits, 2 against 10)",
               (st["buyer"], st["roles"]), (C, {B: "seller", C: "buyer"})))
beat(C, MC, 1_000_000, held=25, slots=12)
st = beat(B, MB, 5_000_000, held=10, slots=18)
checks.append(("before any purchase the first buyer is kept, even when it then holds more (25 against 10): no flipping",
               st["buyer"], C))
beat(C, MC, 1_000_000, held=2, slots=12)
checks.append(("each account's store slots are on record (18 Brahma, 12 Counterfeits)",
               {t["account"]: t["slots"] for t in st["traders"]}, {B: 18, C: 12}))
o3 = order(500_000)
checks.append(("an order the buyer can afford (500k of 1M): it counts for the buyer's poll only",
               (pending(C), pending(B)), (1, 0)))
checks.append(("... the seller's claim gets nothing", claim(B, MB), []))
checks.append(("... the buyer's claim gets it", claim(C, MC), [o3]))
cs.order_results({"results": [{"id": o3, "result": "bought 1 at 500000"}], "machine": MC})
st = beat(C, MC, 500_000, held=3, slots=12)
checks.append(("the buyer bought it: still the buyer", st["buyer"], C))

# --- the buyer can't afford the whole order: it goes to the other, whose purchase makes it the buyer
o4 = order(300_000, units=2)   # (600k: more than Counterfeits' 500k)
checks.append(("an order of 2 x 300k (600k) with the buyer at 500k: whole to the seller, its poll counts it",
               (pending(C), pending(B)), (0, 1)))
checks.append(("... the buyer's claim gets nothing (never part of it: 'Whole order to seller')", claim(C, MC), []))
checks.append(("... the seller's claim gets it", claim(B, MB), [o4]))
cs.order_results({"results": [{"id": o4, "result": "bought 2 at 300000"}], "machine": MB})
st = cs.trader_state(db, B)
checks.append(("the seller bought it: the roles switch (Brahma the buyer, Counterfeits the seller)",
               (st["buyer"], st["roles"], st["you"]), (B, {B: "buyer", C: "seller"}, "buyer")))
o5 = order(200_000)
checks.append(("the next order goes to the new buyer", (pending(B), pending(C)), (1, 0)))
claim(B, MB)
cs.order_results({"results": [{"id": o5, "result": "not bought: the shop was gone"}], "machine": MB})
checks.append(("an order not bought doesn't change the buyer", cs.trader_state(db)["buyer"], B))

# --- nobody can afford it: the buyer still gets it (and reports it can't)
o6 = order(9_000_000)
checks.append(("an order neither can afford (9M): waits open, nobody's poll counts it, nobody's claim gets it",
               (pending(B), pending(C), claim(B, MB), claim(C, MC)), (0, 0, [], [])))
cs.order_results({"results": [{"id": o6, "result": "test: closed"}], "machine": MB})

# --- mesos not known yet: counted as enough (the runner checks them itself before the trip)
beat(B, MB, None, held=11)
o7 = order(8_000_000)
checks.append(("the buyer's mesos not known yet: the order is its (it checks before the trip)", claim(B, MB), [o7]))
beat(B, MB, 4_400_000, held=11)

# --- handed on: the runner found it short since its last beat
o8 = order(1_000_000)
checks.append(("an order the buyer can afford by its last beat: its", claim(B, MB), [o8]))
r = cs.order_results({"results": [{"id": o8, "result": "not bought: Brahma can't afford it", "pass": True,
                                   "to_account": C}], "machine": MB})
row = db.execute("SELECT status, for_account FROM buy_orders WHERE id = ?", (o8,)).fetchone()
checks.append(("handed on whole to Counterfeits: open again, for it only", tuple(row), ("open", C)))
checks.append(("... Counterfeits' poll counts it, Brahma's doesn't", (pending(C), pending(B)), (1, 0)))
checks.append(("... Counterfeits' claim gets it, whatever its mesos say", claim(C, MC), [o8]))

# --- an account out at its login limit (or gone): the other alone is buyer and seller
st = beat(C, MC, 500_000, available=False)
checks.append(("Counterfeits can't take orders (its login limit): Brahma alone, buyer and seller",
               (st["live"], cs.trader_state(db, B)["you"], st["you"]), ([B], "both", None)))
o9 = order(7_000_000)
checks.append(("... Brahma alone: an order it can't afford (7M on 4.4M) waits open", claim(B, MB), []))
beat(B, MB, 8_000_000, held=11)
checks.append(("... and is its once its mesos cover it (8M)", claim(B, MB), [o9]))
cs.order_results({"results": [{"id": o9, "result": "test: closed"}], "machine": MB})
beat(C, MC, 500_000)
db.execute("UPDATE traders SET at = '2026-01-01T00:00:00Z' WHERE account = ?", (B,))
db.commit()
st = cs.trader_state(db, C)
checks.append(("a trader whose last beat is over TRADER_LIVE_S old isn't live", (st["live"], st["you"]), ([C], "both")))
beat(B, MB, 4_400_000, held=11)

# --- the runner side (traders.py) against the server
import sync_client  # noqa: E402
cfgp = os.path.join(TMP, "cfg.json")
json.dump({"machine": MC, "server": BASE, "token": "t0ken"}, open(cfgp, "w"))
sync_client.CONFIG = cfgp
import traders  # noqa: E402
import orders  # noqa: E402
import buyer  # noqa: E402
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
cfg = {"machine": MC, "money_account": True, "trade_account": C, "store_slots": 12}
traders._cfg = lambda: dict(cfg)
orders._cfg = lambda: dict(cfg)
checks.append(("our own stores are never bought from: Counterfeits, Brahma and Illusionists, not another seller",
               (buyer.own_store("Counterfeits"), buyer.own_store(" counterfeits "), buyer.own_store("Brahma"),
                buyer.own_store("Illusionists"), buyer.own_store("Kjnt")), (True, True, True, True, False)))
checks.append(("the buyer's store (BUYER_STORE on): the buyer may list too; config buyer_store false: it may not",
               (lambda: (traders._state.update(state={"you": "buyer", "live": [B, C], "traders": []}, at=__import__("time").time()),
                         traders.may_list(), cfg.update(buyer_store=False), traders.may_list(), cfg.pop("buyer_store"),
                         traders.may_list(), traders._state.update(state=None, at=0.0))[1:6:2])(), (True, False, True)))
checks.append(("config: the account and its slots", (traders.account(), traders.slots()), (C, 12)))
checks.append(("a scraper is never a trader", (lambda: (cfg.update(scrape_only=True), traders.account(),
                                                        cfg.pop("scrape_only"))[1])(), None))
checks.append(("no store_slots: 18", (lambda: (cfg.pop("store_slots"), traders.slots(), cfg.update(store_slots=12))[1])(),
               18))
checks.append(("the poll names the trade account", orders._for_me(), f"&account={C}"))
buyer.LAST_MESOS[0] = 500_000
traders.STATUS.update(held=3, store_open=True)
ok = traders.beat(log=lambda *a: None)
checks.append(("its beat reaches the server: Brahma bought last, so Counterfeits is the seller and may list",
               (ok, traders.role(), traders.multi(), traders.may_list()), (True, "seller", True, True)))
row = db.execute("SELECT mesos, held, slots, store_open FROM traders WHERE account = ?", (C,)).fetchone()
checks.append(("... with its mesos, items, slots and store", tuple(row), (500_000, 3, 12, 1)))
go, cant = traders.split_whole([{"id": 1, "price": 300_000}, {"id": 2, "price": 150_000, "units": 2, "bundle_size": 1},
                                {"id": 3, "price": 100_000}], 500_000)
checks.append(("split_whole: whole orders while the mesos last (300k, then 300k doesn't fit, then 100k)",
               ([o["id"] for o in go], [o["id"] for o in cant]), ([1, 3], [2])))
same = [{"id": 11, "seller": "Bob", "slot": 2, "price": 300_000}, {"id": 12, "seller": "Bob", "slot": 2, "price": 400_000},
        {"id": 13, "seller": "Ann", "slot": 0, "price": 100_000}]
go, cant = traders.split_whole(same, 350_000)
checks.append(("split_whole: two orders for one listing (300k, 400k) with 350k: both go together, none handed on",
               ([o["id"] for o in go], [o["id"] for o in cant]), ([11, 12], [13])))
go, cant = traders.split_whole(same, 250_000)
checks.append(("... with 250k: that listing's two handed on together, the 100k one goes",
               ([o["id"] for o in go], [o["id"] for o in cant]), ([13], [11, 12])))
checks.append(("hand_to: Brahma can afford 4M, nobody 5M", (traders.hand_to(4_000_000), traders.hand_to(5_000_000)),
               (B, None)))
o10 = order(2_000_000, room=9)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MC, o10))
db.commit()
traders.release([{"id": o10, "item_name": "Item 2000000", "price": 2_000_000}], log=lambda *a: None)
row = db.execute("SELECT status, for_account, claimed_by, result FROM buy_orders WHERE id = ?", (o10,)).fetchone()
checks.append(("release: an order Counterfeits (500k) can't afford is open again for anyone",
               (row[:3], row[3].startswith("open again: Counterfeits can't afford it (2,000,000; 500,000 mesos)")),
               (("open", None, None), True)))
checks.append(("... Brahma (4.4M) counts and takes it, Counterfeits not", (pending(C), pending(B), claim(C, MC),
                                                                            claim(B, MB)), (0, 1, [], [o10])))
o11 = order(6_000_000, room=10)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MC, o11))
db.commit()
traders.release([{"id": o11, "item_name": "Item 6000000", "price": 6_000_000}], log=lambda *a: None)
checks.append(("release: one nobody can afford (6M) waits open, not done", (db.execute(
    "SELECT status FROM buy_orders WHERE id = ?", (o11,)).fetchone()[0], pending(B), pending(C)), ("open", 0, 0)))
cs.order_results({"results": [{"id": o11, "result": "test: closed"}], "machine": MB})
# Brahma goes away: Counterfeits alone
db.execute("UPDATE traders SET available = 0 WHERE account = ?", (B,))
db.commit()
traders.beat(log=lambda *a: None)
checks.append(("Brahma gone: Counterfeits is buyer and seller, not 'multi'", (traders.role(), traders.multi()),
               ("both", False)))
# order 788 (2026-12-01 23:29 CST): Counterfeits alone and short, Brahma back 20 s later: the order waits for Brahma
o12 = order(2_000_000, room=11)
checks.append(("Counterfeits alone (500k): a 2M order waits open, not given to it", (pending(C), claim(C, MC)), (0, [])))
beat(B, MB, 4_400_000, held=11)
checks.append(("... Brahma back (4.4M): its poll counts it, its claim gets it", (pending(B), claim(B, MB)), (1, [o12])))
db.execute("UPDATE traders SET available = 0 WHERE account = ?", (B,))
db.commit()
traders.beat(log=lambda *a: None)
# an older server (no /api/traders/beat): buyer and seller, as before
traders._state.update(state=None, at=0.0)
json.dump({"machine": MC, "server": "http://127.0.0.1:9", "token": "t0ken"}, open(cfgp, "w"))
checks.append(("no server answer: buyer and seller (the lone buyer's ways)",
               (traders.beat(log=lambda *a: None), traders.role(), traders.may_list()), (False, "both", True)))

# --- the top buyer (owner, 2026-12-01: "one is always the buyer if possible"; Counterfeits)
clear()
beat(B, MB, 5_000_000, held=3, slots=18)
st = beat(C, MC, 1_000_000, held=10, slots=12, top=True)
checks.append(("top buyer marked: before any purchase it is the buyer, though it holds more (10 against 3)",
               (st["mode"], st["top"], st["buyer"], st["roles"]), ("top", C, C, {B: "seller", C: "buyer"})))
t1 = order(600_000)
checks.append(("an order the top buyer can afford (600k of 1M): its", (pending(C), pending(B)), (1, 0)))
claim(C, MC)
cs.order_results({"results": [{"id": t1, "result": "bought 1 at 600000"}], "machine": MC})
beat(C, MC, 400_000, held=11, slots=12, top=True)
t2 = order(900_000)
checks.append(("one it can't (900k of 400k): whole to the other account", (pending(B), pending(C)), (1, 0)))
claim(B, MB)
cs.order_results({"results": [{"id": t2, "result": "bought 1 at 900000"}], "machine": MB})
st = cs.trader_state(db, C)
checks.append(("... whose purchase makes it the buyer: it stays buyer, the top buyer lists",
               (st["buyer"], st["roles"]), (B, {B: "buyer", C: "seller"})))
t3 = order(300_000)
checks.append(("the next order the top buyer can afford (300k of 400k): back to it, whoever bought last",
               (pending(C), pending(B)), (1, 0)))
claim(C, MC)
cs.order_results({"results": [{"id": t3, "result": "bought 1 at 300000"}], "machine": MC})
st = beat(C, MC, 100_000, held=12, slots=12, top=True)
checks.append(("... its purchase makes it the buyer again, the other lists", st["roles"], {B: "seller", C: "buyer"}))
t4 = order(9_000_000)
checks.append(("one neither can afford (9M): waits open, nobody's poll counts it", (pending(C), pending(B)), (0, 0)))
cs.order_results({"results": [{"id": t4, "result": "test: closed"}], "machine": MC})
st = beat(C, MC, 100_000, held=12, slots=12, top=False)
t5 = order(200_000)
checks.append(("no top buyer marked any more: the switch version (the buyer Counterfeits can't afford 200k: to Brahma)",
               (st["mode"], pending(B), pending(C)), ("switch", 1, 0)))
claim(B, MB)
beat(C, MC, 100_000, held=12, slots=12, top=True)
beat(B, MB, 4_000_000, held=3, available=False)
t6 = order(5_000_000)
checks.append(("the top buyer alone (Brahma out): buyer and seller; a 5M order on its 100k waits open, not its",
               (cs.trader_state(db, C)["you"], claim(C, MC)), ("both", [])))
cs.order_results({"results": [{"id": t6, "result": "test: closed"}], "machine": MC})
json.dump({"machine": MC, "server": BASE, "token": "t0ken"}, open(cfgp, "w"))
cfg["top_buyer"] = True
traders.beat(log=lambda *a: None)
checks.append(("the runner's beat carries its config's top_buyer",
               db.execute("SELECT top FROM traders WHERE account = ?", (C,)).fetchone()[0], 1))

# --- kinds held back (owner, 2026-12-01: "counterfeit account can get buy orders for everything except nx. but is still
#     priority. until i release that hold on nx buys")
import time  # noqa: E402
NX, SCROLL = 5000001, 2040001
cs._GROUPS.update(groups={NX: "NX", SCROLL: "stat scroll"}, at=time.time() + 10 ** 9)   # (the game data's groups)
clear()
beat(B, MB, 5_000_000, held=3)
st = beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"])
h1 = order(500_000, item_id=NX)
h2 = order(400_000, item_id=SCROLL, room=6)
checks.append(("Counterfeits top buyer holding NX back: an NX order it could afford goes to Brahma, a scroll to it",
               (pending(B), pending(C), claim(B, MB), claim(C, MC)), (1, 1, [h1], [h2])))
checks.append(("... its holds are on record", next(t["holds"] for t in st["traders"] if t["account"] == C), ["NX"]))
beat(B, MB, 5_000_000, held=3, available=False)
h3 = order(300_000, item_id=NX, room=7)
h4 = order(300_000, item_id=SCROLL, room=8)
checks.append(("Counterfeits alone: an NX order waits (not counted, not claimed), a scroll is its",
               (pending(C), claim(C, MC), db.execute("SELECT status FROM buy_orders WHERE id = ?", (h3,)).fetchone()[0]),
               (1, [h4], "open")))
h3b = order(320_000, item_id=NX, room=13)
db.execute("UPDATE buy_orders SET created_at = '2026-01-01T00:00:00Z' WHERE id = ?", (h3b,))
db.commit()
claim(C, MC)
row = db.execute("SELECT status, result FROM buy_orders WHERE id = ?", (h3b,)).fetchone()
checks.append(("... one nobody may take, past the claim's age limit, is closed by any claim (no backlog)",
               (row[0], row[1].startswith("skipped: no live account takes its kind")), ("done", True)))
beat(B, MB, 5_000_000, held=3)
checks.append(("Brahma back: the waiting NX order is its", claim(B, MB), [h3]))
beat(C, MC, 2_000_000, held=10, slots=12, top=True)
h5 = order(300_000, item_id=NX, room=9)
checks.append(("the hold released (no hold_kinds): NX goes to the top buyer again", (pending(C), pending(B)), (1, 0)))
claim(C, MC)
# the runner side: an NX order that reaches Counterfeits anyway (handed to it) goes on to Brahma, or is closed
json.dump({"machine": MC, "server": BASE, "token": "t0ken"}, open(cfgp, "w"))
cfg.update(hold_kinds=["NX"])
buyer._trade.update({NX: "NX", SCROLL: "stat scroll"})
traders.beat(log=lambda *a: None)
checks.append(("the runner: held() true for NX, false for a scroll; its beat carries the holds",
               (traders.held({"item_id": NX}), traders.held({"item_id": SCROLL}),
                db.execute("SELECT holds FROM traders WHERE account = ?", (C,)).fetchone()[0]), (True, False, '["NX"]')))
h6 = order(1_000_000, item_id=NX, room=11)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ?, for_account = ? WHERE id = ?", (MC, C, h6))
db.commit()
traders.hand_held([{"id": h6, "item_id": NX, "item_name": "NX hat", "price": 1_000_000}], log=lambda *a: None)
row = db.execute("SELECT status, for_account FROM buy_orders WHERE id = ?", (h6,)).fetchone()
checks.append(("hand_held: handed to Brahma (it takes NX and can afford it)", tuple(row), ("open", B)))
beat(B, MB, 5_000_000, held=3, available=False)
traders.beat(log=lambda *a: None)
h7 = order(1_000_000, item_id=NX, room=12)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ?, for_account = ? WHERE id = ?", (MC, C, h7))
db.commit()
traders.hand_held([{"id": h7, "item_id": NX, "item_name": "NX hat", "price": 1_000_000}], log=lambda *a: None)
row = db.execute("SELECT status, result FROM buy_orders WHERE id = ?", (h7,)).fetchone()
checks.append(("hand_held with no other account: done, not bought, saying why",
               (row[0], "holds NX buys back" in row[1]), ("done", True)))

# --- an order not got stays open within its hour (owner, 2026-12-02: "if a buy order was not acted on for whatever reason.
#     or acted on and not completed and is still active, then it just stays as an outstanding buy order which whichever
#     account can get it should go to get it within the 60 minutes its last seen")
checks.append(("still_open: failed, error, no box, can't afford, the login limit: open; bought, sold, not seen, too old, "
               "declined, our own store: done",
               [orders.still_open(r) for r in ("failed: couldn't get into room 16", "error: TimeoutError: x",
                                                "not bought: no confirmation box", "not bought: the money account can't afford it",
                                                "not bought: the login limit (16 h in any 24 h): 15.8 h", "bought 1 at 5",
                                                "not bought: sold before the click", "not bought: sold before we got there (x)",
                                                "not seen: the shop or the offer wasn't there when the money account looked",
                                                "skipped: seen 91 min before", "declined by the buy rule here",
                                                "not bought: our own money account's store")],
               [True] * 5 + [False] * 7))
clear()
beat(B, MB, 9_000_000)
r1 = order(100_000, room=13, seen_at="2026-12-02T10:00:00Z")
r1b = order(100_000, room=13, seen_at="2026-12-02T10:40:00-06:00")
checks.append(("the same offer seen again: the same order, its last sighting moved on (its hour from then)",
               (r1b, db.execute("SELECT seen_at FROM buy_orders WHERE id = ?", (r1,)).fetchone()[0]),
               (r1, "2026-12-02T10:40:00-06:00")))
for k in range(cs.MAX_TRIES):
    db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MB, r1))
    db.commit()
    cs.order_results({"results": [{"id": r1, "result": "open again: failed: couldn't get into room 13", "release": True}],
                      "machine": MB})
row = db.execute("SELECT status, result FROM buy_orders WHERE id = ?", (r1,)).fetchone()
checks.append((f"opened again {cs.MAX_TRIES - 1} times, then done at the {cs.MAX_TRIES}rd try",
               (row[0], row[1].endswith(f"({cs.MAX_TRIES} tries)")), ("done", True)))
r2 = order(100_000, room=14)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ?, claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', "
           "'-11 minutes') WHERE id = ?", (MC, r2))
db.commit()
beat(B, MB, 9_000_000)
row = db.execute("SELECT status, claimed_by, result FROM buy_orders WHERE id = ?", (r2,)).fetchone()
checks.append(("a claim with no result 11 min on (its runner stopped mid-trip): open again at the next beat",
               (row[0], row[1], row[2].startswith("open again: its trip never reported")), ("open", None, True)))
src = open(os.path.join(ROOT, "room_mover.py"), encoding="utf-8").read()
checks.append(("room_mover: a trip's misses that may still be up and the login limit's are opened again",
               ("again = [o for o in whole if orders.still_open(results.get(o[\"id\"]))]" in src,
                "traders.release(batch, log, {o[\"id\"]: f\"{traders.account()}: {why}\" for o in batch})" in src),
               (True, True)))

def drain():
    db.execute("DELETE FROM buy_orders")
    db.commit()


# --- the alternate priority (owner, 2026-12-03: "just alternate who is priority for each order")
clear()
beat(B, MB, 5_000_000, held=3, alt=True)
st = beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"])
checks.append(("alternate priority on (Brahma's config), over Counterfeits' top buyer: both buy and sell",
               (st["mode"], st["top"], st["buyer"], st["roles"]), ("alternate", None, None, {B: "both", C: "both"})))
a1, a2 = order(300_000, room=3), order(300_000, room=4)
first = {a1: [B, C][a1 % 2], a2: [B, C][a2 % 2]}
checks.append(("two orders in a row: one each, by the order's number",
               (pending(B), pending(C), claim(B, MB) + claim(C, MC)), (1, 1, [o for o in (a1, a2) if first[o] == B]
                                                                    + [o for o in (a1, a2) if first[o] == C])))
drain()
r1, r2, r3 = order(200_000, room=31), order(150_000, room=31), order(100_000, room=31)
checks.append(("three orders from one room (one shop): all to one account, one trip (by the room's earliest)",
               sorted((pending(B), pending(C))), [0, 3]))
drain()
a3 = order(3_000_000, room=5)
a3 = a3 if a3 % 2 else order(3_000_000, room=6)   # (an odd number: Counterfeits' turn, its 2M can't cover 3M)
checks.append(("Counterfeits' turn but too dear for it: Brahma's", (pending(C), claim(B, MB)[-1:]), (0, [a3])))
a4 = order(400_000, room=7, item_id=NX)
a4 = a4 if a4 % 2 else order(400_000, room=8, item_id=NX)
checks.append(("Counterfeits' turn for an NX order it holds back: Brahma's",
               (pending(C), a4 in claim(B, MB) + claim(B, MB)), (0, True)))
# (out of its store first, owner 2026-12-03: "they should buy all other buy orders that come until they are in a shop")
drain()
beat(B, MB, 5_000_000, held=3, alt=True, store_open=False)   # (Brahma on a trip: its store closed)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True)
f1, f2, f3 = order(100_000, room=21), order(100_000, room=22), order(100_000, room=23)
checks.append(("Brahma out of its store, Counterfeits' store open: every order comes to Brahma, none closes Counterfeits'",
               (pending(B), pending(C)), (3, 0)))
drain()
beat(B, MB, 5_000_000, held=3, alt=True, setup=True)   # (Brahma back, setting its store up)
f4, f5 = order(100_000, room=24), order(100_000, room=25)
checks.append(("Brahma setting its store up, Counterfeits idle in its store: Counterfeits' (setting up comes last)",
               (pending(B), pending(C)), (0, 2)))
drain()
beat(B, MB, 5_000_000, held=3, alt=True, store_open=True)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=False)
f6 = order(3_000_000, room=26)
checks.append(("Counterfeits out but can't afford it whole: Brahma's", (pending(C), pending(B)), (0, 1)))
drain()
# (a room with a 100k+ order: the account that gets there first, owner 2026-12-03; and a room never splits)
t1 = order(50_000, room=40, machine="scraper2")
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MB, t1))   # (Brahma on a trip)
db.commit()
beat(B, MB, 5_000_000, held=3, alt=True, store_open=False)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True)
g1 = order(300_000, room=41, expected_profit=150_000)
g2 = order(300_000, room=42, expected_profit=20_000)
checks.append(("Brahma on a trip, Counterfeits idle in its store: the 150k-profit room to Counterfeits; Brahma has its 20k one "
               "and, once Counterfeits claimed it, the 150k room to race at once (owner, 2026-12-05: \"if there is a 100k+ "
               "order just go directly for it\")",
               ([o["id"] for o in cs.claim_orders({"machine": MC, "account": C})["orders"]], pending(B)), ([g1], 2)))
drain()
beat(B, MB, 5_000_000, held=3, alt=True, store_open=True)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True)
r4, r5 = order(1_500_000, room=43), order(1_000_000, room=43)
checks.append(("a room of 2.5M (Counterfeits has 2M): all of it to Brahma, whoever's turn, never split",
               (pending(B), pending(C)), (2, 0)))
drain()
r6, r7 = order(300_000, room=44, item_id=NX), order(200_000, room=44, item_id=SCROLL)
checks.append(("a room with an NX order (Counterfeits holds NX back) and a scroll: both to Brahma", (pending(B), pending(C)),
               (2, 0)))
drain()
beat(B, MB, 5_000_000, held=3, alt=False, store_open=False)   # (the top buyer mode, Brahma out and free)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True)
h7, h8 = order(300_000, room=45, expected_profit=120_000), order(300_000, room=46, expected_profit=10_000)
checks.append(("top buyer mode: a 120k room to the free Brahma (first there), a 10k room to the top buyer",
               (pending(B), pending(C)), (1, 1)))
drain()
# (a 100k+ room, both alike: to the one already in its channel, whatever the order's number; owner 2026-12-04, faster buys)
for ch_b, ch_c, want in ((3, 9, (1, 0)), (9, 3, (0, 1))):
    beat(B, MB, 5_000_000, held=3, alt=False, store_open=True, channel=ch_b)
    beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True, channel=ch_c)
    order(300_000, room=47, expected_profit=150_000)   # (channel 3)
    checks.append((f"a 150k room in channel 3, both idle in their stores, {B if want[0] else C} in channel 3: theirs",
                   (pending(B), pending(C)), want))
    drain()
st = beat(B, MB, 5_000_000, held=3, alt=False)
checks.append(("alternate off again: the top buyer as before", (st["mode"], st["top"]), ("top", C)))
cfg["alternate_priority"] = True
traders.STATUS["store_setup"] = True
traders.beat(log=lambda *a: None)
traders.STATUS["store_setup"] = False
checks.append(("the runner's beat carries its config's alternate_priority and its store setup",
               db.execute("SELECT alt, setup FROM traders WHERE account = ?", (C,)).fetchone(), (1, 1)))
src = open(os.path.join(ROOT, "task_runner.py"), encoding="utf-8").read()
checks.append(("task_runner: out of the store told at the trip's close, the setup told around open_own",
               ('traders.STATUS["store_open"] = False' in src, 'traders.STATUS["store_setup"] = True' in src), (True, True)))

# --- the race and no store (owner, 2026-12-04: "brahma to just be at the fm room now not listed shop ... any order that
# comes brahma goes for it. and illusionist goes for it. so illusionist has to close shop to go for it")
clear()
beat(B, MB, 5_000_000, held=3, store_open=False)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=True)


def rpending(account, machine):
    req = urllib.request.Request(f"{BASE}/api/orders/pending?account={account}&wait=0&max_age_s=3600&race=1&machine={machine}",
                                 headers={"Authorization": "Bearer t0ken"})
    return json.load(urllib.request.urlopen(req, timeout=10))["open"]


def rclaim(account, machine):
    return [o["id"] for o in cs.claim_orders({"machine": machine, "account": account, "race": True,
                                              "max_age_s": 3600})["orders"]]


s1, n1 = order(300_000, room=50, item_id=SCROLL), order(300_000, room=51, item_id=NX)
checks.append(("race: every open order counts for each, but not a kind it holds back (Counterfeits: NX)",
               (rpending(B, MB), rpending(C, MC)), (2, 1)))
got_b = rclaim(B, MB)
checks.append(("race: both take the same order, Counterfeits' store open or not; the NX one only Brahma",
               (got_b, rclaim(C, MC), rpending(C, MC), rclaim(C, MC), rclaim(B, MB), rclaim(B, MB)), ([s1], [s1], 0, [], [n1], [])))
cs.order_results({"machine": MB, "results": [{"id": s1, "result": "bought 1 at 300000"}]})
cs.order_results({"machine": MC, "results": [{"id": s1, "result": "not bought: sold before the click"}]})
checks.append(("race: the one that bought it counts, the other's miss after it doesn't replace it",
               db.execute("SELECT result FROM buy_orders WHERE id = ?", (s1,)).fetchone()[0], "bought 1 at 300000"))
# ... won by the account that claimed second (order 1211, 2026-12-04: Illusionists claimed first, Brahma raced and bought
# it, and the Buyers tab said Illusionists bought it): credited to the buyer, the first claimer kept in raced_by, a
# verdict the other PC wrote for it dropped; the miss arriving before or after the purchase alike
import buyers   # noqa: E402
for miss_first in (False, True):
    s = order(300_000, room=52 + miss_first, item_id=SCROLL)
    took = (rclaim(C, MC), rclaim(B, MB))
    db.execute("INSERT OR REPLACE INTO order_verdicts (order_id, machine, verdict, at) VALUES (?, ?, 'gone', '2026-12-05T01:38:20Z')", (s, MC))
    db.commit()
    got = [{"machine": MB, "results": [{"id": s, "result": "bought 1 at 300000"}]},
           {"machine": MC, "results": [{"id": s, "result": "not seen: the shop or the offer wasn't there"}]}]
    for body in (got[::-1] if miss_first else got):
        cs.order_results(body)
    row = db.execute("SELECT claimed_by, raced_by, result FROM buy_orders WHERE id = ?", (s,)).fetchone()
    shown = next(o["account"] for o in buyers.view(db, 24, lambda i: None, lambda i: None)["orders"] if o["id"] == s)
    verdicts = db.execute("SELECT count(*) FROM order_verdicts WHERE order_id = ?", (s,)).fetchone()[0]
    checks.append((f"race won by the second to claim (the other's miss "
                   f"{'first' if miss_first else 'after'}): credited to the buyer, both still in raced_by, the other's verdict gone",
                   (took, row[0], sorted(json.loads(row[1])), row[2], shown, verdicts),
                   (([s], [s]), MB, sorted([MB, MC]), "bought 1 at 300000", B, 0)))
# ... the first claimer handed it back (it couldn't afford it) before the racer's purchase came in: still the buyer's
s = order(300_000, room=55, item_id=SCROLL)
took = (rclaim(C, MC), rclaim(B, MB))
cs.order_results({"machine": MC, "results": [{"id": s, "result": "not bought: can't afford it", "release": True}]})
mid = db.execute("SELECT status, claimed_by FROM buy_orders WHERE id = ?", (s,)).fetchone()
cs.order_results({"machine": MB, "results": [{"id": s, "result": "bought 1 at 300000"}]})
row = db.execute("SELECT status, claimed_by, claimed_at IS NOT NULL, result FROM buy_orders WHERE id = ?", (s,)).fetchone()
checks.append(("race: handed back by the first claimer, then bought by the racer: the buyer named",
               (took, mid, row), (([s], [s]), ("open", None), ("done", MB, 1, "bought 1 at 300000"))))
# ... won by the first to claim: as before, the racer kept in raced_by, the buyer's own verdict kept
s = order(300_000, room=54, item_id=SCROLL)
took = (rclaim(B, MB), rclaim(C, MC))
db.execute("INSERT OR REPLACE INTO order_verdicts (order_id, machine, verdict, at) VALUES (?, ?, 'bought', '2026-12-05T01:38:20Z')", (s, MB))
db.commit()
cs.order_results({"machine": MB, "results": [{"id": s, "result": "bought 1 at 300000"}]})
row = db.execute("SELECT claimed_by, raced_by FROM buy_orders WHERE id = ?", (s,)).fetchone()
checks.append(("race won by the first to claim: unchanged, its own verdict kept",
               (took, row[0], sorted(json.loads(row[1])), db.execute("SELECT verdict FROM order_verdicts WHERE order_id = ?",
                                                                     (s,)).fetchone()[0]),
               (([s], [s]), MB, sorted([MB, MC]), "bought")))
drain()
cfg.update(race_orders=True, no_store=True)
checks.append(("config race_orders: the runner's poll and claim race; no_store: never a store of ours",
               ("&race=1&machine=" in orders._for_me(), traders.races(), traders.may_list(), traders.no_store()),
               (True, True, False, True)))
cfg.pop("race_orders"), cfg.pop("no_store")
checks.append(("without them: as before", (traders.races(), traders.no_store()), (False, False)))
cfg["store_every"] = 2   # (owner, 2026-12-05: "every 2 buy orders you list shop")
got = []
for trips in range(5):
    traders.TRIPS[0] = trips
    got.append(traders.may_list())
checks.append(("config store_every 2: our store at the start and after every 2nd trip only", got,
               [True, False, True, False, True]))
cfg.pop("store_every")
traders.TRIPS[0] = 1
checks.append(("without it: a store after every trip", traders.may_list(), True))
traders.TRIPS[0] = 0

# --- the backup buyer (owner, 2026-12-04: "lets have it where there is no race, brahma only goes for items that is nx or
# above what illusionist can afford"): Brahma backup, in its store; Counterfeits (as Illusionists) top, no store, holds NX
clear()
beat(B, MB, 50_000_000, held=3, store_open=True, backup=True)
beat(C, MC, 2_000_000, held=10, slots=12, top=True, holds=["NX"], store_open=False)
b1 = order(300_000, room=60, item_id=SCROLL, expected_profit=20_000)        # cheap scroll: the other's
b2 = order(400_000, room=61, item_id=NX, expected_profit=150_000)           # NX: the other holds it back
b3 = order(3_000_000, room=62, item_id=SCROLL, expected_profit=500_000)     # over the other's 2M
b4 = order(500_000, room=63, item_id=SCROLL, expected_profit=250_000)       # 100k+, the other free: the other's
checks.append(("backup buyer: Brahma only an NX order and one over the other's mesos; the rest the other's",
               (pending(B), pending(C), sorted(claim(B, MB) + claim(B, MB) + claim(B, MB)), sorted(claim(C, MC) + claim(C, MC))),
               (2, 2, sorted([b2, b3]), sorted([b1, b4]))))
drain()
b5 = order(50_000, room=64, machine="scraper2")
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MC, b5))   # (the other on a trip)
db.commit()
b6 = order(500_000, room=65, item_id=SCROLL, expected_profit=250_000)
checks.append(("backup buyer: a 100k+ order while the other is on a trip still waits for the other, never Brahma",
               (pending(B), pending(C)), (0, 1)))
drain()
b7, b8 = order(1_500_000, room=66, item_id=SCROLL), order(1_000_000, room=66, item_id=SCROLL)
checks.append(("backup buyer: a room of 2.5M the other can't cover whole: all of it Brahma's", (pending(B), pending(C)), (2, 0)))
drain()
clear()
beat(B, MB, 50_000_000, held=3, store_open=True, backup=True)
b9 = order(300_000, room=67, item_id=SCROLL)
checks.append(("backup buyer alone live: it takes everything", (pending(B),), (1,)))
drain()
cfg["backup_buyer"] = True
traders.beat(log=lambda *a: None)
checks.append(("the runner's beat carries its config's backup_buyer",
               db.execute("SELECT backup FROM traders WHERE account = ?", (C,)).fetchone(), (1,)))
cfg.pop("backup_buyer")

# --- the next trip: the highest expected profit, not the oldest (owner, 2026-12-05: "the next one queued is always the one
#     with highest expected profit")
clear()
beat(C, MC, 50_000_000)
lo = order(1000, room=1, expected_profit=500.0)
hi = order(2000, room=2, expected_profit=90_000.0)
checks.append(("a live account's next trip: the higher expected profit first, then the older one",
               (claim(C, MC), claim(C, MC)), ([hi], [lo])))
clear()

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
