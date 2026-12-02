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


def beat(account, machine, mesos, held=0, available=True, slots=18, top=False, holds=()):
    return cs.trader_beat({"account": account, "machine": machine, "mesos": mesos, "held": held, "available": available,
                           "in_game": True, "slots": slots, "store_open": False, "top": top, "holds": list(holds)})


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
checks.append(("one live account: an order it can't afford still goes to it (it reports it can't afford it)",
               claim(C, MC), [o2]))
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
checks.append(("an order neither can afford (9M): to the buyer, which reports it", (pending(B), pending(C)), (1, 0)))
claim(B, MB)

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
checks.append(("... every order to whoever claims (Brahma), affordable or not", claim(B, MB), [o9]))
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
checks.append(("our own stores are never bought from: Counterfeits and Brahma, not another seller",
               (buyer.own_store("Counterfeits"), buyer.own_store(" counterfeits "), buyer.own_store("Brahma"),
                buyer.own_store("Kjnt")), (True, True, True, False)))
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
o10row = dict(zip(("id", "item_name", "price"), (o10, "Item 2000000", 2_000_000)))
handed = traders.hand_on([o10row], log=lambda *a: None)
row = db.execute("SELECT status, for_account FROM buy_orders WHERE id = ?", (o10,)).fetchone()
checks.append(("hand_on: an order Counterfeits can't afford goes whole to Brahma", ([o["id"] for o in handed], tuple(row)),
               ([o10], ("open", B))))
o11 = order(6_000_000, room=10)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = ? WHERE id = ?", (MC, o11))
db.commit()
traders.hand_on([{"id": o11, "item_name": "Item 6000000", "price": 6_000_000}], log=lambda *a: None)
row = db.execute("SELECT status, result FROM buy_orders WHERE id = ?", (o11,)).fetchone()
checks.append(("hand_on: one nobody can afford is done, not bought", (row[0], row[1].startswith("not bought: no account")),
               ("done", True)))
# Brahma goes away: Counterfeits alone
db.execute("UPDATE traders SET available = 0 WHERE account = ?", (B,))
db.commit()
traders.beat(log=lambda *a: None)
checks.append(("Brahma gone: Counterfeits is buyer and seller, not 'multi'", (traders.role(), traders.multi()),
               ("both", False)))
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
checks.append(("one neither can afford: to the buyer, which reports it", (pending(C), pending(B)), (1, 0)))
claim(C, MC)
st = beat(C, MC, 100_000, held=12, slots=12, top=False)
t5 = order(200_000)
checks.append(("no top buyer marked any more: the switch version (the buyer Counterfeits can't afford 200k: to Brahma)",
               (st["mode"], pending(B), pending(C)), ("switch", 1, 0)))
claim(B, MB)
beat(C, MC, 100_000, held=12, slots=12, top=True)
beat(B, MB, 4_000_000, held=3, available=False)
t6 = order(5_000_000)
checks.append(("the top buyer alone (Brahma out): buyer and seller, every order its", (cs.trader_state(db, C)["you"],
               claim(C, MC)), ("both", [t6])))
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

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
