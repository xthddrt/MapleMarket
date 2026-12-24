"""Two or more buyer/seller accounts (traders.py, central_server.py /api/traders*; owner, 2026-12-05, "lets do this"): one
buyer chosen by the server, the rest sellers; a room goes whole to the buyer if it can take it, else the seller with the
most room; a room with a 250k+ order to every account that can take it; an account that can't take an order after all
isn't offered it again; the buyer swapped when it's full (25 in a tab) or can't afford what a seller can. The server's
routing, pending counts and claims, and the runner side (its beat, role, store rule, whole-order split, release)
against a server on 127.0.0.1. Temp folder, no game. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_traders_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
cs.BLOCKED_FIRST = ()   # (the clock's own checks, on displays some of which are blocked by now: tests/test_blocked_displays.py)
from datetime import datetime, timedelta, timezone  # noqa: E402
UTC = timezone.utc
ago = lambda h: datetime.now(UTC) - timedelta(hours=h)   # noqa: E731
from http.server import ThreadingHTTPServer  # noqa: E402

checks = []
cs.DB = cs.open_db()
db = cs.ops()
B, I = "Brahma", "Illusionists"
MB, MI = "linux4", "linux-home-2-E"
MACHINE = {B: MB, I: MI}
cs.TOKEN = "t0ken"
cs.DUAL_SELLERS = False   # (the one-buyer rules first; dual sellers where they are checked)
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def order(price, room=5, profit=20_000, units=1, bundle=1, **kw):
    o = {"machine": "scraper1", "seen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "channel": 3, "room": room,
         "seller": f"s{price}",
         "slot": 0, "item_id": 1002000, "item_name": f"Item {price}", "price": price, "bundle_size": bundle, "units": units}
    o.update(kw)
    i = cs.post_orders({"orders": [o]})["ids"][0]
    db.execute("UPDATE buy_orders SET expected_profit = ? WHERE id = ?", (profit, i))
    db.commit()
    return i


def beat(account, mesos, fullest=0, available=True, store_open=False, tabs=None, stock=None, slots=18, role_set=None, setup=False):
    """A beat; its slots used by tab: `tabs`, else `fullest` in Use and none in the others. stock: the store rows its
    stock would fill (None: a runner from before 2026-12-06)."""
    tabs = tabs or {"equip": 0, "use": fullest, "etc": 0}
    return cs.trader_beat({"account": account, "machine": MACHINE[account], "mesos": mesos, "held": sum(tabs.values()),
                           "tabs": tabs, "available": available, "in_game": True, "slots": slots,
                           "store_open": store_open, "store_setup": setup, "channel": None, "stock": stock,
                           "role_set": role_set})


SCROLL, EQUIP, NX = 2040804, 1302000, 1002999   # (made-up ids: a Use item, an Equip one, an NX one (Deco))
cs._group_of = lambda i: {SCROLL: "stat scroll", EQUIP: "equipment", NX: "NX"}.get(i)


def pending(account):
    req = urllib.request.Request(f"{BASE}/api/orders/pending?account={account}&max_age_s=180&wait=0",
                                 headers={"Authorization": "Bearer t0ken"})
    return json.load(urllib.request.urlopen(req, timeout=10))["open"]


def claim(account):
    return [o["id"] for o in cs.claim_orders({"machine": MACHINE[account], "account": account, "max_age_s": 180})["orders"]]


def orders_off():
    db.execute("DELETE FROM buy_orders")
    db.commit()


def clear():
    db.execute("DELETE FROM buy_orders")
    db.execute("DELETE FROM traders")
    db.commit()


def buyer():
    return cs.trader_state(db)["buyer"]


def _json_tabs(row):
    import json
    return json.loads(row["tabs"])


# --- nobody beating, then one account: as the lone buyer always was
o = order(100_000)
checks.append(("no beats: the order goes to the first claim, whoever", claim(B), [o]))
clear()
st = beat(I, 50_000)
o1, o2 = order(40_000), order(400_000, room=6)
checks.append(("one live account: buyer and seller ('both'), no buyer named; an order over its mesos waits",
               (st["you"], st["buyer"], st["mode"], pending(I), claim(I)), ("both", None, None, 1, [o1])))
clear()

# --- two live: the server makes one the buyer (the one with the most room), the other a seller
beat(B, 60_000_000, fullest=12, store_open=True)
st = beat(I, 2_000_000, fullest=3)
checks.append(("two live, none made yet: the one with the most room is the buyer, the other a seller",
               (st["buyer"], st["roles"], st["you"], st["mode"]), (I, {B: "seller", I: "buyer"}, "buyer", "auto")))
checks.append(("... the swap kept with its time and why (the Buyers tab)",
               (st["swap"]["to"], bool(st["swap"]["at"]), st["swap"]["why"]),
               (I, True, "first pick: Illusionists has the most room (3 slots in its fullest tab)")))

# rule 1: a room whole to the buyer while it can take it
a1, a2 = order(300_000), order(500_000)
checks.append(("a room the buyer's mesos cover: all of it the buyer's, none the seller's", (pending(I), pending(B), claim(B)),
               (2, 0, [])))
checks.append(("... claimed whole by the buyer; it stays the buyer", (claim(I), buyer()), ([a1, a2], I)))
orders_off()

# the mesos swap: a room the buyer can't afford goes to a seller with room, which is the buyer from then
b1, b2 = order(1_500_000, room=7), order(900_000, room=7)
checks.append(("a room over the buyer's mesos: whole to the seller, never split", (pending(I), pending(B)), (0, 2)))
checks.append(("... and the seller that takes it is the buyer from then (it has room)", (claim(B), buyer()), ([b1, b2], B)))
checks.append(("... why: the buyer couldn't afford it", cs.trader_state(db)["swap"]["why"],
               "Illusionists couldn't afford an order of 2,400,000 (2,000,000 mesos); Brahma took it"))
orders_off()
checks.append(("the roles told on the next beats", (beat(B, 57_000_000, fullest=12)["you"], beat(I, 2_000_000, fullest=3)["you"]),
               ("buyer", "seller")))
c1 = order(100_000)
checks.append(("no swapping back: an order both can afford is the new buyer's", (pending(B), pending(I)), (1, 0)))
orders_off()

# the full swap: only at 29 since storage (owner, 2026-12-09 23:25: "lets do server swap only at 29. because we can do
# storage now if we need to"; was 25, the seller at 20 or under)
beat(I, 2_000_000, fullest=21)
beat(B, 57_000_000, fullest=28)
checks.append(("the buyer at 28 in its fullest tab (25-28 swapped before storage): still the buyer", buyer(), B))
beat(I, 2_000_000, fullest=29)
beat(B, 57_000_000, fullest=29)
checks.append(("the buyer at 29, the seller at 29 too: no swap", buyer(), B))
st = beat(I, 2_000_000, fullest=21)
beat(B, 57_000_000, fullest=29)
checks.append(("the buyer at 29, the seller at 21 (over the old 20, under 29): the seller is the buyer now", buyer(), I))
checks.append(("... why: the buyer was full", cs.trader_state(db)["swap"]["why"],
               "Brahma was full (29 slots in a tab); Illusionists had room (21)"))
d1 = order(100_000)
checks.append(("... and an order both can afford is its", (pending(I), pending(B)), (1, 0)))
orders_off()
d2 = order(5_000_000)
checks.append(("an order over the new buyer's mesos: the full seller takes it, but stays the seller",
               (pending(B), claim(B), buyer()), (1, [d2], I)))
orders_off()
# a full tab: no order for that tab, the others still (owner, 2026-12-05: "only if its the orders for that tab")
beat(B, 57_000_000, tabs={"equip": 4, "use": 30, "etc": 2})
d3 = order(5_000_000, item_id=SCROLL)
checks.append(("its Use tab full (30): no scroll order for it", (pending(B), claim(B)), (0, [])))
orders_off()
d4, d5, d6 = order(5_000_000, item_id=EQUIP), order(4_000_000, room=6, item_id=NX), order(3_000_000, room=7)
checks.append(("... an equipment order, an NX one (Deco: no limit) and one of no known kind are still its",
               (pending(B), claim(B), claim(B), claim(B)), (3, [d4], [d5], [d6])))
orders_off()
d7, d8 = order(5_000_000, room=8, item_id=EQUIP), order(4_000_000, room=8, item_id=SCROLL)
checks.append(("a room with a scroll and an equipment order: not whole (no Use slot); the equipment one alone",
               (pending(B), claim(B)), (1, [d7])))
orders_off()

# rule 2: a room with a 250k+ order goes to every account that can take it
beat(B, 57_000_000, fullest=10)
beat(I, 2_000_000, fullest=20)
e1, e2 = order(300_000, room=8, profit=250_000), order(100_000, room=8)
checks.append(("a room with a 250k-profit order: both accounts', at once", (pending(I), pending(B)), (2, 2)))
checks.append(("... both claim it (a race); no swap for it", (claim(I), claim(B), buyer()), ([e1, e2], [e1, e2], I)))
orders_off()
e3 = order(300_000, room=9, profit=199_000)
checks.append(("a 199k-profit order: the buyer's alone", (pending(I), pending(B)), (1, 0)))
orders_off()
e4 = order(3_000_000, room=9, profit=400_000)
checks.append(("a hot order only one can afford: its alone", (pending(I), pending(B)), (0, 1)))
orders_off()

# a hot room raced (owner, 2026-12-05: "if there is a 100k+ order just go directly for it no delays"): the claim stays the
# first's, the racer noted and not offered it again; the racer's buy credited, the claimer's later miss doesn't replace it
row_of = lambda i: (lambda r: (r[0], r[1], json.loads(r[2] or "[]"), r[3]))(  # noqa: E731
    db.execute("SELECT status, claimed_by, raced_by, result FROM buy_orders WHERE id = ?", (i,)).fetchone())
r1, r2 = order(70_000, room=11), order(480_000, room=11, profit=279_000)
checks.append(("a hot room claimed by the buyer: the other's to race at once, not the claimer's own poll",
               (claim(I), pending(B), pending(I)), ([r1, r2], 2, 0)))
checks.append(("... the racer claims the whole room; still the buyer's claim, the racer noted; not again for it",
               (claim(B), row_of(r2)[:3], pending(B), claim(B)), ([r1, r2], ("claimed", MI, [MB]), 0, [])))
cs.order_results({"results": [{"id": r2, "result": "bought 1 at 480000"}], "machine": MB})
cs.order_results({"results": [{"id": r2, "result": "not seen: the shop or the offer wasn't there"}], "machine": MI})
checks.append(("... the racer bought it: credited to it, the claimer's later 'not seen' doesn't replace it",
               (row_of(r2)[0], row_of(r2)[1], row_of(r2)[3]), ("done", MB, "bought 1 at 480000")))
orders_off()
r3 = order(300_000, room=12, profit=250_000)
claim(I)
r4 = order(20_000, room=13)
db.execute("UPDATE buy_orders SET for_account = ? WHERE id = ?", (B, r4))
db.commit()
checks.append(("a hot room raced before the racer's own lower order, then its own", (claim(B), claim(B)), ([r3], [r4])))
orders_off()
r5 = order(400_000, room=14, profit=250_000)
claim(I)
cs.order_results({"results": [{"id": r5, "result": "bought 1 at 400000"}], "machine": MI})
checks.append(("a hot claim done: nothing to race", (pending(B), claim(B)), (0, [])))
orders_off()
r6 = order(400_000, room=15, profit=250_000)
claim(I)
db.execute("UPDATE buy_orders SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-400 seconds') WHERE id = ?", (r6,))
db.commit()
checks.append(("a hot claim past max_age_s: not raced", (pending(B), claim(B)), (0, [])))
orders_off()

# rule 3: an account that can't take an order after all isn't offered it again
f1 = order(300_000)
checks.append(("an order the buyer claims", claim(I), [f1]))
cs.order_results({"results": [{"id": f1, "result": "open again: Illusionists can't afford it", "release": True}],
                  "machine": MI})
checks.append(("it hands it back (release): open for the seller, not offered to it again",
               (pending(I), claim(I), pending(B), claim(B)), (0, [], 1, [f1])))
orders_off()
# an order's shop owner's account number (from the shop's header packet): stored, handed back on a claim, so the buyer
# finds the shop by packets (owner, 2026-12-06)
g1 = order(300_000, seller_id=987654)
got = cs.claim_orders({"machine": MACHINE[I], "account": I, "max_age_s": 180})["orders"]
checks.append(("an order with its shop owner's account number: handed to the buyer with it",
               [(o["id"], o.get("seller_id")) for o in got], [(g1, 987654)]))
orders_off()
# an order its claimer's own trip didn't get to (a restart, an error: retry): open again for every account, its claimer
# too (owner, 2026-12-06: "after the restart the buyer should be going for it"); after MAX_RETRIES, as a release
f3 = order(300_000)
checks.append(("an order the buyer claims, then its trip is cut short", claim(I), [f3]))
retry = lambda: cs.order_results({"results": [{"id": f3, "result": "open again: the runner stopped before its trip",
                                               "release": True, "retry": True}], "machine": MI})
retry()
checks.append(("retry: open again, the buyer offered it again and claims it", (pending(I), claim(I)), (1, [f3])))
retry()
claim(I)
retry()
claim(I)
checks.append(("... a third retry: still the buyer's", (db.execute("SELECT retries FROM buy_orders WHERE id = ?", (f3,)).fetchone()[0],
                                                       pending(I) or bool(db.execute("SELECT 1 FROM buy_orders WHERE id = ? AND claimed_by = ?", (f3, MI)).fetchone())),
               (3, True)))
retry()
checks.append(("... past MAX_RETRIES a retry is a release: not offered to the buyer again, the seller's",
               (pending(I), pending(B)), (0, 1)))
orders_off()
f2 = order(300_000)
claim(I)
db.execute("UPDATE buy_orders SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-700 seconds') WHERE id = ?", (f2,))
db.commit()
beat(B, 57_000_000, fullest=10)   # (a beat opens stale claims again)
checks.append(("its trip never reports (10 min): open again for the seller, not for it", (pending(I), pending(B)), (0, 1)))
orders_off()

# a room no one account can take whole: each order alone
beat(I, 2_000_000, fullest=20)
g1, g2 = order(1_500_000, room=10), order(60_000_000, room=10)
checks.append(("a room nobody's mesos cover whole: each order alone, to an account that can take it",
               (pending(I), pending(B), claim(I)), (1, 0, [g1])))
orders_off()

# an account that takes no orders (seller only, or out at its login limit) isn't live: the other is buyer and seller
st = beat(I, 2_000_000, fullest=20, available=False)
st = beat(B, 57_000_000, fullest=10)
checks.append(("the other account takes no orders: this one is 'both'", (st["you"], st["live"], st["buyer"]), ("both", [B], None)))
clear()

# --- the runner's side (traders.py) against the same server
cfgp = os.path.join(TMP, "config.local.json")
json.dump({"machine": MI, "server": BASE, "token": "t0ken", "interval_s": 60}, open(cfgp, "w"))
import sync_client  # noqa: E402
sync_client.CONFIG = cfgp
import traders  # noqa: E402
import orders  # noqa: E402
import money_swap  # noqa: E402
import buyer as buyer_mod  # noqa: E402
import store  # noqa: E402
import store_policy  # noqa: E402
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
cfg = {"machine": MI, "money_account": True, "trade_account": I, "store_slots": 12}
traders._cfg = lambda: dict(cfg)
orders._cfg = lambda: dict(cfg)
checks.append(("config: the account and its slots; a scraper is never a trader",
               (traders.account(), traders.slots(), (lambda: (cfg.update(scrape_only=True), traders.account(),
                                                               cfg.pop("scrape_only"))[1])()), (I, 12, None)))
checks.append(("the poll names the trade account, no race", orders._for_me(), f"&account={I}"))

# its fullest tab for the beat: inventory slots and the open store's rows by their tab
tabs = {"deco": [1] * 9, "use": [1] * 14, "setup": [], "etc": [1] * 2, "cash": [1], "equip": [1] * 4}
store.server_tab = lambda tab: tabs[tab]
store_policy.OPEN_ROWS = os.path.join(TMP, "open_rows.json")
json.dump({"rows": [{"item_id": 2040804, "sold": False}, {"item_id": 2040805, "sold": True}, {"item_id": 1002000},
                    {"item_id": 5000000}]}, open(store_policy.OPEN_ROWS, "w"))
traders.STATUS.update(store_open=False)
traders.note_held()
closed = (traders.STATUS["held"], dict(traders.STATUS["tabs"]))
traders.STATUS.update(store_open=True)
traders.note_held()
checks.append(("slots used by tab (Equip, Use, Etc); the open store's unsold rows counted in their tabs",
               (closed, (traders.STATUS["held"], traders.STATUS["tabs"])),
               ((30, {"equip": 4, "use": 14, "etc": 2}), (34, {"equip": 5, "use": 15, "etc": 2}))))

buyer_mod.LAST_MESOS[0] = 2_000_000
traders.STATUS.update(store_open=False, tabs={"equip": 0, "use": 3, "etc": 0}, held=3)
beat(B, 60_000_000, fullest=12, store_open=True)
ok = traders.beat(log=lambda *a: None)
checks.append(("its beat reaches the server with its fullest tab: it has the most room, so it is the buyer: no store",
               (ok, traders.role(), traders.multi(), traders.no_store(), traders.may_list(),
                db.execute("SELECT fullest FROM traders WHERE account = ?", (I,)).fetchone()[0]),
               (True, "buyer", True, True, False, 3)))
# dual sellers (owner, 2026-12-10: "so a dual seller logic"): the buyer keeps a store too
cs.DUAL_SELLERS = True
traders.beat(log=lambda *a: None)
checks.append(("dual sellers: still the buyer, but a store of its own (may list)",
               (traders.role(), traders.no_store(), traders.may_list()), ("buyer", False, True)))
cs.DUAL_SELLERS = False
traders.beat(log=lambda *a: None)
traders.STATUS.update(tabs={"equip": 0, "use": 29, "etc": 0})
traders.beat(log=lambda *a: None)
checks.append(("full at 29: the server makes Brahma the buyer; this one is a seller and may list",
               (traders.role(), traders.no_store(), traders.may_list()), ("seller", False, True)))
db.execute("DELETE FROM traders WHERE account = ?", (B,))
db.commit()
traders.beat(log=lambda *a: None)
checks.append(("Brahma gone: buyer and seller, a store of ours", (traders.role(), traders.multi(), traders.may_list()),
               ("both", False, True)))
traders._state.update(state=None, at=0.0)
checks.append(("nothing known from the server: buyer and seller", (traders.role(), traders.may_list()), ("both", True)))

# buyer only (owner, 2026-12-10: "keep brahma as just a buyer only"): the buyer alone too, never a store
cfg["role"] = "buyer_only"
cs.DUAL_SELLERS = True   # (buyer_only keeps no store with dual sellers too)
traders.beat(log=lambda *a: None)
cs.DUAL_SELLERS = False
alone = (traders.state() or {}).get("you")
checks.append(("role buyer_only: the only live account (the server says both), still the buyer: no store, takes orders",
               (alone, traders.role(), traders.no_store(), traders.may_list(), traders.sell_only()),
               ("both", "buyer", True, False, False)))
traders._state.update(state=None, at=0.0)
checks.append(("... and with nothing known from the server", (traders.role(), traders.may_list()), ("buyer", False)))
cfg.pop("role")
checks.append(("role removed: buyer and seller again", traders.role(), "both"))
# the beat tells the server its PC's role (owner, 2026-12-11: "why don't you automatically coordinate what the pc sets
# and what the server knows"), read as it's sent: a config change counts at the next beat
role_row = lambda: db.execute("SELECT role_set FROM traders WHERE account = ?", (I,)).fetchone()[0]   # noqa: E731
cfg["role"] = "buyer_only"
traders.beat(log=lambda *a: None)
sent = role_row()
cfg["role"] = "seller_only"
as_seller = traders.role_set()
cfg.pop("role")
cfg["shop_sell_only"] = True
old_key = traders.role_set()
cfg.pop("shop_sell_only")
traders.beat(log=lambda *a: None)
checks.append(("the beat carries its PC's role: buyer_only on the server; seller_only (the old shop_sell_only too); "
               "removed: none on the server", (sent, as_seller, old_key, traders.role_set(), role_row()),
               ("buyer_only", "seller_only", "seller_only", None, None)))
traders._state.update(state=None, at=0.0)

# shop sell only mode: config role "seller_only" (or the old shop_sell_only): its beat says it takes no orders
cfg["role"] = "seller_only"
traders.beat(log=lambda *a: None)
row = db.execute("SELECT available, note FROM traders WHERE account = ?", (I,)).fetchone()
checks.append(("role seller_only: sell only mode, its beat not available", (traders.sell_only(), row[0], (row[1] or "")[:19]),
               (True, 0, "shop sell only mode")))
cfg.pop("role")
cfg["shop_sell_only"] = True
checks.append(("the old shop_sell_only key still means it", traders.sell_only(), True))
cfg.pop("shop_sell_only")
checks.append(("neither: not sell only", traders.sell_only(), False))
# ... its end: config "shop_sell_only_until" an ISO time (local with no zone, or UTC "Z") or epoch seconds; over from that
# second; the note names it; anything else no end (owner, 2026-12-02: "leave it in shop for 30 minutes to sell")
cfg["shop_sell_only"] = True
checks.append(("shop_sell_only, no end: never over; its note", (traders.sell_only_until(), traders.sell_only_over(),
                                                                traders.sell_only_note()), (None, False, "shop sell only mode")))
cfg["shop_sell_only_until"] = "2026-12-02T11:15"
checks.append(("...until a local time with no zone: that time here", traders.sell_only_until(), datetime(2026, 12, 2, 11, 15).timestamp()))
cfg["shop_sell_only_until"] = "2026-12-02T17:15:00Z"
checks.append(("...until a UTC time ('Z')", traders.sell_only_until(), 1796231700.0))
cfg["shop_sell_only_until"] = 1796231700
checks.append(("...until epoch seconds; over from that second, not before; its note names the end",
               (traders.sell_only_until(), traders.sell_only_over(1796231699.9), traders.sell_only_over(1796231700), traders.sell_only_note()),
               (1796231700.0, False, True, "shop sell only mode until " + time.strftime("%Y-%m-%d %H:%M", time.localtime(1796231700)))))
traders.STATUS.update(available=True)
traders.beat(log=lambda *a: None)
row = db.execute("SELECT available, note FROM traders WHERE account = ?", (I,)).fetchone()
checks.append(("...its beat: not available, the note with its end; the runner's own STATUS left as it was",
               (row[0], row[1], traders.STATUS["available"]), (0, traders.sell_only_note(), True)))
cfg["shop_sell_only"] = False
checks.append(("...the mode off: never over, even past its end", traders.sell_only_over(1796231700 + 3600), False))
traders.beat(log=lambda *a: None)
checks.append(("...and its beat available again, no note",
               tuple(db.execute("SELECT available, note FROM traders WHERE account = ?", (I,)).fetchone()), (1, None)))
cfg["shop_sell_only"] = True
for bad_until in ("soon", True, ""):
    cfg["shop_sell_only_until"] = bad_until
    checks.append((f"...until {bad_until!r}: not a time, no end", (traders.sell_only_until(), traders.sell_only_over()), (None, False)))
cfg["shop_sell_only_until"] = "soon"
checks.append(("...and its note says so", "isn't a time" in traders.sell_only_note(), True))
# no order for it: pending false, claim takes nothing, no claim sent
_serves_saved, _post_saved, sent_claims = money_swap.serves_orders, sync_client.post, []
money_swap.serves_orders = lambda: True
sync_client.post = lambda *a, **k: sent_claims.append(a[1]) or _post_saved(*a, **k)
orders._state["open"] = 3
cfg["shop_sell_only"] = False
checks.append(("mode off, 3 orders waiting: pending", orders.pending(), True))
cfg["shop_sell_only"] = True
checks.append(("mode on: not pending, nothing claimed, no claim sent to the server", (orders.pending(), orders.claim(), sent_claims),
               (False, [], [])))
money_swap.serves_orders, sync_client.post = _serves_saved, _post_saved
orders._state["open"] = 0
cfg.pop("shop_sell_only"), cfg.pop("shop_sell_only_until")

# the whole-order split and the release
go, cant = traders.split_whole([{"id": 1, "price": 300_000}, {"id": 2, "price": 150_000, "units": 2, "bundle_size": 1},
                                {"id": 3, "price": 100_000}], 450_000)
checks.append(("split_whole: orders our mesos cover whole, in turn; the rest whole for another account",
               ([o["id"] for o in go], [o["id"] for o in cant]), ([1, 3], [2])))
traders.STATUS.update(tabs={"equip": 0, "use": 3, "etc": 0})
traders.beat(log=lambda *a: None)
beat(B, 60_000_000, fullest=25)   # (Brahma full: this account, with room, is the buyer)
traders.beat(log=lambda *a: None)
h1 = order(1_000_000)
checks.append(("this account is the buyer and claims an order", (traders.role(), claim(I)), ("buyer", [h1])))
traders.release([{"id": h1, "item_name": "Item 1000000", "price": 1_000_000}], log=lambda *a: None)
checks.append(("release: the order open again, for the other account only", (pending(I), pending(B)), (0, 1)))

# the short-stock swap (owner, 2026-12-06: "add a swap logic where illusionist didn't even have enough items to fill out
# their entire shop. that should also be a swap trigger")
orders_off()
cs._make_buyer(db, B, "test"); db.commit()
beat(B, 57_000_000, fullest=10, stock=30)
beat(I, 2_000_000, fullest=5, store_open=True, stock=6)
checks.append(("the seller's stock fills 6 of 18, the buyer's 18: within SHORT_GAP_S of the last swap, no swap", buyer(), B))
gap, cs.SHORT_GAP_S = cs.SHORT_GAP_S, 0
beat(I, 2_000_000, fullest=5, store_open=True, stock=6)
checks.append(("... after it: the seller is the buyer now", buyer(), I))
checks.append(("... why", cs.trader_state(db)["swap"]["why"],
               "Illusionists's stock filled 6 of its 18 store slots; Brahma's fills 18"))
beat(B, 57_000_000, fullest=10, stock=30)
beat(I, 2_000_000, fullest=5, stock=6)
checks.append(("... no swap back: the new seller's stock fills its store", buyer(), I))
cs._make_buyer(db, B, "test"); db.commit()
beat(B, 57_000_000, fullest=10, stock=4)
beat(I, 2_000_000, fullest=5, store_open=True, stock=6)
checks.append(("the seller short (6) but the buyer's fills fewer (4): no swap", buyer(), B))
beat(I, 2_000_000, fullest=21, store_open=True, stock=6)
beat(B, 57_000_000, fullest=10, stock=30)
checks.append(("the seller short but no room to buy (21 in a tab, over ROOM_AT): no swap", buyer(), B))
beat(I, 2_000_000, fullest=5, store_open=True, stock=None)
beat(B, 57_000_000, fullest=10, stock=30)
checks.append(("the seller's stock not known (a runner before it): no swap", buyer(), B))
beat(I, 2_000_000, fullest=5, store_open=True, stock=12, slots=12)
beat(B, 57_000_000, fullest=10, stock=30)
checks.append(("a 12-slot store filled by 12: not short, no swap", buyer(), B))
cs.DUAL_SELLERS = True   # (dual sellers: both stores list, so no short-stock swap)
cs._make_buyer(db, B, "test"); db.commit()
beat(B, 57_000_000, fullest=10, stock=30)
beat(I, 2_000_000, fullest=5, store_open=True, stock=6)
checks.append(("dual sellers: the seller short (6), the buyer's fills 18: no swap; the state says dual",
               (buyer(), cs.trader_state(db)["dual"]), (B, True)))
# taking turns (owner, 2026-12-10: "lets have it they alternate who goes for buy order if they can alternate. instead of
# just one priority buyer"): the room goes to the one whose last trip is older, whoever the buyer is
orders_off()
db.execute("UPDATE traders SET trip_at = NULL"); db.commit()
beat(B, 57_000_000, fullest=10)
beat(I, 2_000_000, fullest=5)
o1 = order(100_000, room=11)
st = cs.trader_state(db)
checks.append(("turns: no trips yet: the one with the most room goes first (Illusionists), though Brahma is the buyer",
               (st["turns"], buyer(), st["next_turn"], pending(I), pending(B), claim(I)), (True, B, I, 1, 0, [o1])))
time.sleep(0.01)
o2 = order(100_000, room=12)
checks.append(("... Illusionists went last: Brahma's turn", (cs.trader_state(db)["next_turn"], pending(I), claim(B)), (B, 0, [o2])))
time.sleep(0.01)
o3 = order(3_000_000, room=13)
checks.append(("... Illusionists' turn, but its mesos (2M) don't cover it: Brahma goes again", (pending(I), claim(B)), (0, [o3])))
time.sleep(0.01)
o4 = order(100_000, room=14)
checks.append(("... and Illusionists keeps its turn for the next room", (cs.trader_state(db)["next_turn"], pending(B), claim(I)),
               (I, 0, [o4])))
order(900_000, room=15, profit=cs.HOT_PROFIT)
checks.append(("... a HOT_PROFIT room: both go for it, turns or not", (pending(I), pending(B)), (1, 1)))
orders_off()
# (owner, 2026-12-10: "Room total too"): a room whose orders together make HOT_PROFIT is raced, none of them alone does;
# under it together: by turns
for s in (1, 2, 3):
    order(100_000, room=19, profit=100_000, slot=s, seller=f"h{s}")
checks.append(("... a room of 3 x 100,000 (300,000 together): both go for it",
               (pending(I), pending(B)), (3, 3)))
orders_off()
for s in (1, 2):
    order(100_000, room=20, profit=100_000, slot=s, seller=f"h{s}")
checks.append(("... a room of 2 x 100,000 (200,000 together): one goes, by turns",
               sorted((pending(I), pending(B))), [0, 2]))
orders_off()
cs.TAKE_TURNS = False
order(100_000, room=16)
checks.append(("turns off: the buyer first again", (cs.trader_state(db)["next_turn"], pending(I), pending(B)), (None, 0, 1)))
cs.TAKE_TURNS = True
orders_off()
# (owner, 2026-12-10, OWNER_DECISIONS 165: a shop is worth the trip by its offers together): the next trip is the room
# whose open orders bring the most together, not the room of the best single order
trips = db.execute("SELECT account, trip_at FROM traders").fetchall()   # (put back after: the turns below go by them)
r17 = order(100_000, room=17, profit=120_000)
r18 = [order(100_000, room=18, profit=50_000, slot=s, seller=f"m{s}") for s in (1, 2, 3)]
first = sorted(claim(cs.trader_state(db)["next_turn"]))
checks.append(("the next trip: the room whose orders bring the most together (3 x 50,000 before 1 x 120,000), then the other",
               (first, claim(cs.trader_state(db)["next_turn"])), (sorted(r18), [r17])))
orders_off()
db.executemany("UPDATE traders SET trip_at = ? WHERE account = ?", [(t, a) for a, t in trips]); db.commit()
# three live (owner, 2026-12-10: "i actually don't mind having 3 seller logic. where all 3 are sellers and there is one
# that is priority buyer that alternates. lets keep it that way"): all three dual sellers, the rooms by turns
MACHINE["Counterfeits"] = "linux-home-2-D"
beat("Counterfeits", 5_000_000, fullest=3)
beat(B, 57_000_000, fullest=10)
beat(I, 2_000_000, fullest=5)
o5 = order(100_000, room=17)
st = cs.trader_state(db)
checks.append(("three live: all three dual sellers taking turns; Counterfeits (no trip yet) goes first",
               (st["dual"], st["turns"], st["next_turn"], pending(B), pending(I), pending("Counterfeits"),
                claim("Counterfeits")), (True, True, "Counterfeits", 0, 0, 1, [o5])))
time.sleep(0.01)
o6 = order(100_000, room=18)
checks.append(("... then Brahma, its last trip the oldest of the three",
               (cs.trader_state(db)["next_turn"], pending(I), pending("Counterfeits"), claim(B)), (B, 0, 0, [o6])))
time.sleep(0.01)
o7 = order(100_000, room=19)
checks.append(("... then Illusionists", (cs.trader_state(db)["next_turn"], pending(B), pending("Counterfeits"), claim(I)),
               (I, 0, 0, [o7])))
orders_off()
db.execute("DELETE FROM traders WHERE account = 'Counterfeits'"); db.commit()
del MACHINE["Counterfeits"]
checks.append(("... two live again: dual sellers taking turns", (cs.trader_state(db)["dual"], cs.trader_state(db)["turns"]),
               (True, True)))
orders_off()
# the PC's own role (owner, 2026-12-11: "i thought when there is a buyer only and buyer seller that all order directly
# just go to the buyer and only the orders thats 250k profit or higher do all accounts go for regardless"): a buyer_only
# account gets every room it can take, turns or not; a HOT_PROFIT room: both; no swap moves the buyer off it
db.execute("UPDATE traders SET trip_at = NULL"); db.commit()
beat(B, 57_000_000, fullest=10)
beat(I, 2_000_000, fullest=5, role_set="buyer_only")
o1 = order(100_000, room=11)
st = cs.trader_state(db)
checks.append(("PC role: Illusionists buyer_only: the buyer (made it, why), the room its alone",
               (st["buyer"], st["swap"]["why"], st["next_turn"], pending(B), claim(I)),
               (I, "Illusionists's PC set it buyer only", I, 0, [o1])))
time.sleep(0.01)
o2 = order(100_000, room=12)
checks.append(("... its trip done: the next room is its again, not Brahma's turn", (pending(B), claim(I)), (0, [o2])))
o3 = order(3_000_000, room=13)
checks.append(("... a room its mesos (2M) don't cover: Brahma's, and no swap", (pending(I), claim(B), buyer()), (0, [o3], I)))
order(900_000, room=15, profit=cs.HOT_PROFIT)
checks.append(("... a HOT_PROFIT room: both go for it", (pending(I), pending(B)), (1, 1)))
orders_off()
beat(I, 2_000_000, fullest=29, role_set="buyer_only")
beat(B, 57_000_000, fullest=3)
checks.append(("... Illusionists full (29), Brahma has room: no swap, its PC decides", buyer(), I))
beat(I, 2_000_000, fullest=5)
time.sleep(0.01)
o4 = order(100_000, room=16)
c4 = claim(I)
time.sleep(0.01)
o5 = order(100_000, room=17)
checks.append(("... the role removed on its PC: by turns again (Brahma went last: Illusionists, then Brahma)",
               (c4, pending(I), claim(B)), ([o4], 0, [o5])))
orders_off()
cs._make_buyer(db, B, "test"); db.commit()   # (as before this part: Brahma the buyer)
cs.DUAL_SELLERS = False
time.sleep(0.01)   # (the swap below in the same millisecond would tie with this one, and a tie is Brahma's: failed 1 run in ~15)
# (owner, 2026-12-09: "swap at 29 no matter what if other account has less than 29")
beat(I, 2_000_000, fullest=28)
beat(B, 57_000_000, fullest=29)
checks.append(("the buyer at 29, the seller at 28 (over ROOM_AT): the seller is the buyer now",
               (buyer(), cs.trader_state(db)["swap"]["why"]), (I, "Brahma was full (29 slots in a tab); Illusionists had room (28)")))
checks.append(("each trader's tabs go to the runners (store.top_tab)",
               _json_tabs(next(r for r in cs.trader_state(db)["traders"] if r["account"] == I)), {"equip": 0, "use": 28, "etc": 0}))
cs.SHORT_GAP_S = gap
# the runner's side: the store rows its stock would fill (traders._stock)
import buyer as _buyer_mod, json as _json, store as _store, store_policy as _sp, traders as _tr  # noqa: E401,E402
_saved = (_buyer_mod.feed, _store.plan, _sp._buys, _sp.OPEN_ROWS, dict(_tr.STATUS))
_buyer_mod.feed, _sp._buys = (lambda: {1: {}}), (lambda: [])
_store.plan = lambda inventory, feed, buys, **kw: ([{"item_id": 1}] * 3, [])
_tr.STATUS["store_open"] = False
checks.append(("runner: no store open, the plan lists 3: stock 3", _tr._stock({}), 3))
_sp.OPEN_ROWS = os.path.join(tempfile.mkdtemp(), "open_rows.json")
_json.dump({"rows": [{"item_id": 1, "sold": False}] * 4 + [{"item_id": 2, "sold": True}]}, open(_sp.OPEN_ROWS, "w"))
_tr.STATUS["store_open"] = True
checks.append(("... its store open with 4 unsold rows (1 sold): stock 7", _tr._stock({}), 7))
_buyer_mod.feed = lambda: None
checks.append(("... no fresh pricing feed: not known (None)", _tr._stock({}), None))
_buyer_mod.feed, _store.plan, _sp._buys, _sp.OPEN_ROWS = _saved[:4]
_tr.STATUS.clear(); _tr.STATUS.update(_saved[4])

# --- the shifts (owner, 2026-12-07): two scraper sets, 12 h each from 8 PM Regina; three buyer/seller accounts, 7 h each
#     since 2026-12-20 (OWNER_DECISIONS 304: "1hour alone per account per shift"), one in every 4 h, alone and buying only
#     the hour before each login; at each login the new one the buyer, the one staying a seller that takes orders too at
#     once ("remove that when a new trader signs in, the existing one turns seller only")
checks.append(("the shifts not switched on (no shifts_on file): no shift, no wind-down, every display left as it is",
               (cs.trade_shift(I), cs.trade_hours(I), cs.trade_turn(), cs.shift_plan(["linux"])["displays"]["linux"]["run"]),
               (None, [], None, None)))
open(cs.SCRAPER_SHIFTS_ON, "w").close()
plan = cs.shift_plan(["linux-D", "linux2", "linux-home-2-E"], datetime(2026, 12, 7, 9, tzinfo=UTC))["displays"]
checks.append(("scrapers alone switched on (scraper_shifts_on): the sets swap by the clock, the accounts left as they are",
               [(d["kind"], d["run"]) for d in plan.values()], [("scraper", True), ("scraper", False), (None, None)]))
os.remove(cs.SCRAPER_SHIFTS_ON)
open(cs.SHIFTS_ON, "w").close()
Z = cs.SHIFT_ZERO = datetime(2026, 12, 7, 2, tzinfo=UTC)   # (8 PM in Regina)
at = lambda h: Z + timedelta(hours=h)   # noqa: E731
C = "Counterfeits"
checks.append(("scraper sets: 1 from 8 PM Regina, 2 from 8 AM, the next day 1 again",
               [cs.scraper_shift(at(h)) for h in (0, 11.99, 12, 24)],
               [(1, at(12)), (1, at(12)), (2, at(24)), (1, at(36))]))
checks.append(("set 1 16 displays (HOME-2 :12 home-2-E added 12-10), set 2 16 (HOME-2 :13 home-2-F added 12-11), none in "
               "both; HOME-1: D F G / B C E",
               (len(cs.SCRAPER_SETS[0]), len(cs.SCRAPER_SETS[1]), cs.SCRAPER_SETS[0] & cs.SCRAPER_SETS[1],
                [cs.scraper_set(m) for m in ("linux", "linux2", "linux-F", "linux-D", "linux9", "linux-G", "linux-home-2-E",
                                             "linux-home-2-J", "linux-home-2-K")]),
               (16, 16, set(), [2, 2, 1, 1, 2, 1, None, 1, 2])))
checks.append(("every half hour of 3 days: two accounts in, one the last hour before each login (the 4th of every 4 hours), "
               "and that one alone by its shift",
               ({h / 2 % 4: sum(cs.trade_shift(a, at(h / 2))["on"] for a in cs.TRADE_SHIFTS) for h in range(144)},
                {sum(cs.trade_shift(a, at(h / 2))["alone"] for a in cs.TRADE_SHIFTS) == (h / 2 % 4 >= 3) for h in range(144)}),
               ({0: 2, 0.5: 2, 1: 2, 1.5: 2, 2: 2, 2.5: 2, 3: 1, 3.5: 1}, {True})))
checks.append(("Illusionists: in 7 h from 8 PM Regina (new its first 4 h, alone its 4th hour, then the one staying as Brahma "
               "comes in), off at its logout at 3 AM, out 5 h, in again at 8 AM",
               [(lambda t: (t["on"], t["new"], t["alone"], t["stage"], t["until"]))(cs.trade_shift(I, at(h)))
                for h in (1, 3, 3.9, 4, 6.9, 7, 11.9, 12)],
               [(True, True, False, None, at(7)), (True, True, True, None, at(7)), (True, True, True, None, at(7)),
                (True, False, False, None, at(7)), (True, False, False, None, at(7)), (False, False, False, "off", at(12)),
                (False, False, False, "off", at(12)), (True, True, False, None, at(19))]))
checks.append(("a swap every 4 h: who is in from 8 PM, midnight, 4 AM, 8 AM, noon and 4 PM Regina, and who of them is new",
               [[(a[0], cs.trade_shift(a, at(h))["new"]) for a in cs.TRADE_SHIFTS if cs.trade_shift(a, at(h))["on"]]
                for h in (0, 4, 8, 12, 16, 20)],
               [[("I", True), ("C", False)], [("I", False), ("B", True)], [("B", False), ("C", True)]] * 2))
checks.append(("... and the hour before each login the new one of the last alone: 11 PM, 3 AM and 7 AM Regina",
               [[a[0] for a in cs.TRADE_SHIFTS if cs.trade_shift(a, at(h))["on"]] for h in (3.5, 7.5, 11.5)], [["I"], ["B"], ["C"]]))
checks.append(("each account in 14 of any 24 hours, every half hour of 3 days looked at (16 on the 8 h shifts before)",
               {sum(cs.trade_shift(a, at(h / 2 + k / 2))["on"] for k in range(48)) / 2 for a in cs.TRADE_SHIFTS for h in range(96)}, {14.0}))
checks.append(("the same hours every day: each one's two shifts, from the one it is in or its next; not a shift account: none",
               (cs.trade_hours(I, at(1)), cs.trade_hours(B, at(1)), cs.trade_hours(C, at(25)), cs.trade_hours("Thrifty"),
                cs.trade_shift("Thrifty")),
               ([(at(0), at(7)), (at(12), at(19))], [(at(4), at(11)), (at(16), at(23))], [(at(20), at(27)), (at(32), at(39))], [], None)))
checks.append(("the next login and the next logout (an hour before it; in a lone hour, the one alone after the login)",
               [tuple(cs.trade_turn(at(h)).values()) for h in (1, 3.5, 4, 9)],
               [(at(4), B, C, at(3)), (at(4), B, I, at(7)), (at(8), C, I, at(7)), (at(12), I, B, at(11))]))
plan = cs.shift_plan(["linux-D", "linux2", "linux-home-2-E", "linux-home-2-D", "new-pc"], at(6))
checks.append(("the plan for a PC's displays: its scraper set on, the other off, the accounts by their shifts, an unknown one left",
               ([plan["set"], plan["set_until"]] + [(d["kind"], d["run"], d.get("until")) for d in plan["displays"].values()]),
               [1, "2026-12-07T14:00:00Z", ("scraper", True, "2026-12-07T14:00:00Z"), ("scraper", False, "2026-12-07T14:00:00Z"),
                ("buyer", True, "2026-12-07T09:00:00Z"), ("buyer", False, "2026-12-07T10:00:00Z"), (None, None, None)]))
# the Minis' 16 h shifts (owner, 2026-12-12: "3 waylands ... two running at any one point in time ... 16 hours each with
# 8h overlap between any 2"): slot j 16 h from 8 PM Regina + 8 h * j; a Mini only once named in mini_rotation_on
M = cs.MINI_ROTATIONS["mini-8"]
checks.append(("mini-8 not switched on (no mini_rotation_on): its displays keep their 12 h sets, the new one none",
               [(d["kind"], d.get("rotation"), d.get("set")) for d in cs.shift_plan(list(M), at(7))["displays"].values()],
               [("scraper", None, 1), ("scraper", None, 2), (None, None, None)]))
with open(cs.MINI_ROTATION_ON, "w") as f:
    f.write("# the Minis on their 16 h shifts\nmini-8\n")
checks.append(("switched on: every half hour of 3 days exactly two of mini-8's three displays in",
               {sum(cs.rotation_shift(m, at(h / 2))["on"] for m in M) for h in range(144)}, {2}))
checks.append(("mini-8.1 8 PM to noon Regina, mini-8.2 4 AM to 8 PM, mini-8.3 noon to 4 AM: 16 h in, 8 h out",
               [[cs.rotation_shift(m, at(h))["on"] for m in M] for h in (0, 7.9, 8, 15.9, 16, 23.9, 24)],
               [[True, False, True], [True, False, True], [True, True, False], [True, True, False], [False, True, True],
                [False, True, True], [True, False, True]]))
checks.append(("... until: one in, its end; one out, its next start",
               (cs.rotation_shift(M[0], at(1))["until"], cs.rotation_shift(M[2], at(9))["until"],
                cs.rotation_shift(M[1], at(1))["until"], cs.rotation_shift("linux-D", at(1))), (at(16), at(16), at(8), None)))
plan = cs.shift_plan(list(M) + ["linux-D"], at(9))["displays"]
checks.append(("the plan: a Mini's displays by their 16 h shifts (before their 12 h sets), another PC's by its set",
               [(d["kind"], d.get("rotation"), d.get("slot"), d["run"], d["until"]) for d in plan.values()],
               [("scraper", "mini-8", 0, True, "2026-12-07T18:00:00Z"), ("scraper", "mini-8", 1, True, "2026-12-08T02:00:00Z"),
                ("scraper", "mini-8", 2, False, "2026-12-07T18:00:00Z"), ("scraper", None, None, True, "2026-12-07T14:00:00Z")]))
with open(cs.MINI_ROTATION_ON, "a") as f:
    f.write("mini-10\n")
plan10 = lambda h: [(d["kind"], d.get("slot"), d["run"]) for d in cs.shift_plan(["mini-10-10", "mini-10-6"], at(h))["displays"].values()]
checks.append(("mini-10's third slot is :9, mini-10.2 (owner, 2026-12-13 13:45 CST: \"the mini-10 that is not in a set should be "
               "in set 3\"; :7 there until 2026-12-17, then :9, then :11 from 2026-12-20, a new account, off 2026-12-22, defunct): its two left keep their 16 h shifts",
               (plan10(9), plan10(17), cs.mini_slot("mini-10-11")),
               ([("scraper", 0, True), ("scraper", 1, True)], [("scraper", 0, False), ("scraper", 1, True)], None)))
checks.append(("mini-10's retired :5 (its machine \"mini-10\", the bobfamily168 account) off the PCs tab",
               "mini-10" in cs.PCS_RETIRED, True))
checks.append(("mini-10's deleted :7 (machine mini-10-7) and :9 (mini-10-9, blocked by Nexon 2026-12-19) off the PCs tab, its "
               "name mini-10.2 :11's (mini-10-11, a new account, 2026-12-20) until it went defunct 2026-12-22",
               ("mini-10-7" in cs.PCS_RETIRED, "mini-10-9" in cs.PCS_RETIRED, cs.PC_NAMES.get("mini-10-11"), "mini-10-7" in cs.PC_NAMES,
                "mini-10-9" in cs.PC_NAMES), (True, True, None, False, False)))
checks.append(("mini-10's deleted :8 (machine mini-10-8, blocked by Nexon 2026-12-17) off the PCs tab, its name mini-10.3 and "
               "(its slot went to :5, mini-10-5, then :10, mini-10-10)",
               ("mini-10-8" in cs.PCS_RETIRED, "mini-10-8" in cs.PC_NAMES, any("mini-10-8" in s for s in cs.SCRAPER_SETS)),
               (True, False, False)))
checks.append(("mini-10's deleted :5 (machine mini-10-5, an account that didn't work) off the PCs tab; mini-10.3 and slot 0 "
               "(set 1) now :10's (mini-10-10, a new account, 2026-12-20)",
               ("mini-10-5" in cs.PCS_RETIRED, cs.PC_NAMES.get("mini-10-10"), "mini-10-5" in cs.PC_NAMES,
                cs.MINI_ROTATIONS["mini-10"][0], cs.mini_slot("mini-10-10"), any("mini-10-10" in s for s in cs.SCRAPER_SETS[:1]),
                any("mini-10-5" in s for s in cs.SCRAPER_SETS)), (True, "mini-10.3", False, "mini-10-10", 0, True, False)))
os.remove(cs.SHIFTS_ON)
checks.append(("... the scrapers' shifts switched off (no shifts_on or scraper_shifts_on): no 16 h shifts either",
               (cs.rotation_shift(M[0], at(9)), cs.shift_plan([M[0]], at(9))["displays"][M[0]]["run"]), (None, None)))
open(cs.SHIFTS_ON, "w").close()
os.remove(cs.MINI_ROTATION_ON)
checks.append(("a display's Mini from its PCs-tab name; a buyer/seller, WORK, a HOME PC: none",
               [cs.mini_of(n) for n in ("mini-1", "mini-1.2", "mini-10.1", "mini-6.1-buyer", "work-1.1", "home-1-B", None)],
               ["mini-1", "mini-1", "mini-10", None, None, None, None]))
GONE = ("mini-1-9", "mini-1-11", "mini-2-14", "mini-2-15", "mini-5-13", "mini-3-8", "mini-7-7", "mini-10-11")
checks.append(("mini-1.1, mini-1.2, mini-2.5, mini-2.6, mini-5.6, mini-3.3, mini-7.2 and mini-10.2 off the PCs tab (defunct, owner 2026-12-22): retired, no name, "
               "no Mini slot; mini-1-8 and mini-1-7 retired before them",
               ([m in cs.PCS_RETIRED for m in GONE], [m in cs.PC_NAMES for m in GONE], [cs.mini_slot(m) for m in GONE[2:]],
                "mini-1-8" in cs.PCS_RETIRED, "mini-1-7" in cs.PCS_RETIRED), ([True] * 8, [False] * 8, [None] * 6, True, True)))
checks.append(("work-1.2 back the same day on a new account (owner, 2026-12-22: \"add it to PC tab\"): named, not retired, work-1's slot 2",
               (cs.PC_NAMES.get("richard-linux-7"), "richard-linux-7" in cs.PCS_RETIRED, cs.mini_slot("richard-linux-7")),
               ("work-1.2", False, 2)))
checks.append(("mini-2's new display :17 (machine mini-2-17, a new account, 2026-12-24): mini-2.7 on the PCs tab, slot 1 (4 AM to 8 PM)",
               (cs.PC_NAMES.get("mini-2-17"), "mini-2-17" in cs.PCS_RETIRED, cs.mini_slot("mini-2-17"), cs.mini_of("mini-2.7")),
               ("mini-2.7", False, 1, "mini-2")))
checks.append(("home-1's new :7 (machine linux-D, a new account, 2026-12-24): home-1-D, set 1; mini-2.7 (mini-2-17) set 2",
               (cs.PC_NAMES.get("linux-D"), cs.scraper_set("linux-D"), cs.scraper_set("mini-2-17"), cs.scraper_set("linux-B-7"), cs.mini_slot("linux-D")),
               ("home-1-D", 1, 2, None, 0)))
req = urllib.request.Request(f"{BASE}/api/shift?machines=linux,linux-D", headers={"Authorization": "Bearer t0ken"})
checks.append(("/api/shift answers a PC's timer, and the PCs tab sees it follow",
               (sorted(json.load(urllib.request.urlopen(req, timeout=10))["displays"]), sorted(cs.SHIFT_ASKED)),
               (["linux", "linux-D"], ["linux", "linux-D"])))
# the swap drill, on the live rules: Brahma came in 30 min ago, Illusionists stays (its second 4 h)
clear()
cs.DUAL_SELLERS = True   # (as live: the shifts turn it off)
cs.SHIFT_ZERO = ago(4.5)
beat(I, 60_000_000, fullest=3)
st = beat(B, 60_000_000, fullest=10)
checks.append(("the one that came in is the buyer, though it has less room; the one staying is told no sell only",
               (st["buyer"], st["swap"]["why"].startswith("Brahma's 7 h shift began"), cs.trader_state(db, I)["sell_only"]),
               (B, True, None)))
checks.append(("... with the shifts on, one buyer with no store (no dual sellers), the other a seller",
               (cs.trader_state(db, B)["dual"], cs.trader_state(db, B)["you"], cs.trader_state(db, I)["you"]), (False, "buyer", "seller")))
# no hour of only selling any more (owner, 2026-12-20: "remove that when a new trader signs in, the existing one turns
# seller only"; OWNER_DECISIONS 304; from 2026-12-15 to then the one staying only sold for an hour)
o = order(400_000)
hot = order(900_000, room=7, profit=cs.HOT_PROFIT)
dear = order(70_000_000, room=9)
checks.append(("half an hour after the turn the one staying is a seller that takes orders: the hot room raced to both, the "
               "other to the buyer, none only selling",
               (pending(I), pending(B), cs.trader_state(db, B)["sells_only"]), (1, 2, [])))
beat(B, 60_000_000, fullest=cs.FULL_AT)
beat(I, 60_000_000, fullest=3)
checks.append(("... and the swaps go on from the turn: the new one full, the one staying with room is the buyer",
               (buyer(), cs.trader_state(db, I)["you"], cs.trader_state(db, B)["you"]), (I, "buyer", "seller")))
db.execute("UPDATE traders SET chosen_at = NULL")
db.commit()
beat(B, 60_000_000, fullest=10)
db.execute("UPDATE traders SET at = '2026-01-01T00:00:00Z' WHERE account = ?", (B,))   # (the new one gone: no beat)
db.commit()
checks.append(("... the new one not up (the swap didn't come off): the one staying buys and sells",
               (beat(I, 80_000_000, fullest=3)["you"], pending(I), cs.trader_state(db, I)["sells_only"]), ("both", 3, [])))
beat(B, 60_000_000, fullest=10)
beat(I, 60_000_000, fullest=3, role_set="buyer_only")
checks.append(("... its PC's own role goes before it: buyer only by its config, it takes orders", pending(I) > 0, True))
beat(I, 60_000_000, fullest=3)
# the one staying already in shop sell only mode by its PC: not among the live, the new one the buyer all the same
beat(I, 60_000_000, fullest=3, available=False, role_set="seller_only")
st = beat(B, 60_000_000, fullest=10)
checks.append(("the one staying in shop sell only mode by its PC: the new one, alone among the live, is the buyer (no store), "
               "every order its own", (st["live"], st["you"], st["dual"], pending(B)), ([B], "buyer", False, 2)))
_was = dict(traders._state)
traders._state.update(state=st, at=time.time())
checks.append(("... its runner: no store of ours, it waits for orders", (traders.role(), traders.no_store(), traders.may_list()),
               ("buyer", True, False)))
traders._state.update(_was)
cs.SHIFT_ZERO = ago(6)
checks.append(("... past the hour too, while the other only sells", beat(B, 60_000_000, fullest=10)["you"], "buyer"))
cs.SHIFT_ZERO = ago(7.9)
checks.append(("... its first 4 hours: the next turn's account is the new one then; Illusionists logged off at 7, Brahma alone",
               (cs.trade_shift(B)["new"], cs.trade_shift(B)["alone"], cs.trade_shift(C)["on"], cs._stage(I)), (True, True, False, "off")))
db.execute("UPDATE traders SET at = '2026-01-01T00:00:00Z' WHERE account = ?", (I,))
db.commit()
o = order(400_000)
hot = order(900_000, room=7, profit=cs.HOT_PROFIT)
st = beat(B, 60_000_000, fullest=10)
checks.append(("its lone hour (owner, 2026-12-20: \"1hour alone per account per shift\"): buy only, no store, every order its own",
               (st["live"], st["you"], pending(B)), ([B], "buyer", 2)))
_was = dict(traders._state)
traders._state.update(state=st, at=time.time())
checks.append(("... its runner: no store of ours, it waits for orders", (traders.role(), traders.no_store(), traders.may_list()),
               ("buyer", True, False)))
traders._state.update(_was)
db.execute("UPDATE traders SET chosen_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE account = ?", (I,))   # (the seller alone)
db.commit()
checks.append(("... the one alone the seller till then (a swap made the other the buyer): buy only all the same",
               beat(B, 60_000_000, fullest=10)["you"], "buyer"))
orders_off()
cs.SHIFT_ZERO = ago(8.05)   # (Counterfeits' login 3 minutes ago, its runner not up yet)
checks.append(("... past the hour, the next one's login not come off: nobody else up, buyer and seller as before",
               (cs.trade_shift(B)["alone"], beat(B, 60_000_000, fullest=10)["you"]), (False, "both")))
orders_off()
cs.SHIFT_ZERO = ago(5.5)   # (Brahma in for an hour and a half)
db.execute("UPDATE traders SET chosen_at = NULL")
db.commit()
beat(I, 60_000_000, fullest=3)
beat(B, 60_000_000, fullest=10)
beat(I, 60_000_000, fullest=3)
o = order(400_000)
hot = order(900_000, room=7, profit=cs.HOT_PROFIT)
checks.append(("after the hour the one staying is a seller that takes orders too: a hot order raced to both, the other to "
               "the buyer", (buyer(), pending(I), pending(B), cs.trader_state(db, I)["sells_only"]), (B, 1, 2, [])))
# seller only while its shop is full, looked at again at each relist (owner, 2026-12-24: "seller only, only if they have 18+
# items to list or more. so a full shop ... they will re-assess if they should stay seller only when they are assessing a
# relist. if they don't they they turn into seller buyer"; from the new one's login only; OWNER_DECISIONS 320). Brahma the buyer, Illusionists the seller
only = lambda: cs.trader_state(db)["sells_only"]   # noqa: E731
sell = lambda **k: beat(I, 60_000_000, fullest=3, **k)   # noqa: E731


def later(s):
    """The look at Illusionists' last set-up began s seconds earlier."""
    db.execute("UPDATE traders SET assess_at = assess_at - ? WHERE account = ?", (s, I))
    db.commit()


db.execute("UPDATE traders SET full_shop = NULL, assess_at = NULL")   # (Illusionists was the buyer in a check above: as at a login)
db.commit()
sell(stock=25)
checks.append(("as the new one comes in, before its first store: 25 to list, seller only: no order for it, the hot room neither",
               (only(), pending(I), pending(B)), ([I], 0, 2)))
sell(stock=17)
checks.append(("... 17 to list, one short of a full shop: seller and buyer, the hot room raced to both", (only(), pending(I), pending(B)), ([], 1, 2)))
sell(stock=None)
checks.append(("... its stock not known: seller and buyer", only(), []))
sell(stock=17, setup=True)
sell(stock=18, store_open=True)
checks.append(("its store set up with exactly 18 to list: seller only", (only(), pending(I)), ([I], 0)))
later(cs.ASSESS_S + 600)
sell(stock=9, store_open=True)
checks.append(("half of it sold: still seller only, it looks again only at a relist", (only(), pending(I)), ([I], 0)))
gap, cs.SHORT_GAP_S = cs.SHORT_GAP_S, 0
sell(stock=9, store_open=True)
beat(B, 60_000_000, fullest=10, stock=30)
checks.append(("... nor does the short-stock swap make it the buyer before then", buyer(), B))
cs.SHORT_GAP_S = gap
sell(stock=9, store_open=True, setup=True)   # (a quick relist: its runner never says the store closed)
checks.append(("a relist going on: as it was until it is up", only(), [I]))
sell(stock=9, store_open=True)
checks.append(("... up, its stock perhaps counted before it (every 60 s): not told yet", only(), [I]))
sell(stock=20, store_open=True)
later(cs.ASSESS_S + 5)
sell(stock=12, store_open=True)
checks.append(("... counted anew, 20 (taken out of storage): seller only for this store too", only(), [I]))
sell(stock=12, setup=True)
sell(stock=12, store_open=True)
later(cs.ASSESS_S + 5)
st = sell(stock=12, store_open=True)
checks.append(("the next relist with 12: seller and buyer from then, the hot room raced to both", (st["sells_only"], st["you"], pending(I), pending(B)), ([], "seller", 1, 2)))
sell(stock=19, store_open=True)
checks.append(("... 19 again by its buys: not before a relist", only(), []))
sell(stock=19, setup=True)
sell(stock=19, store_open=True)
checks.append(("... nor at a relist: once it buys too it does until the next login (owner: \"its not in every single shop list\")",
               (only(), pending(I)), ([], 1)))


def login_again():
    """As Brahma's login just came: Illusionists staying, nothing looked at yet."""
    db.execute("UPDATE traders SET full_shop = NULL, assess_at = NULL")
    db.commit()
    sell(stock=19, setup=True)
    sell(stock=19, store_open=True)


login_again()
beat(B, 60_000_000, fullest=10, stock=30)
checks.append(("the buyer itself is never seller only, however much it holds", (only(), pending(B)), ([I], 2)))
sell(stock=19, store_open=True, role_set="buyer_only")
checks.append(("the one staying the buyer by its PC's config: the one that came in is a seller that buys too, full shop or not", only(), []))
login_again()
beat(B, 60_000_000, fullest=cs.FULL_AT, stock=30)
checks.append(("the buyer's tab full: the swap stands, the seller only one is the buyer and takes orders; the one that came in, the "
               "seller now, buys too", (buyer(), pending(I), only()), (I, 2, [])))
sell(stock=19)
cs._make_buyer(db, B, "test"); db.commit()
beat(B, 60_000_000, fullest=10, stock=30)
sell(stock=19, setup=True)
sell(stock=19, store_open=True)
checks.append(("... swapped back, a full shop: it buys too, until the next login", (buyer(), only(), pending(I)), (B, [], 1)))
zero, cs.SHIFT_ZERO = cs.SHIFT_ZERO, ago(1)   # (Illusionists the one that came in, an hour ago)
sell(stock=19, store_open=True)
checks.append(("its next shift, as the one that comes in: nothing kept of the last one",
               db.execute("SELECT full_shop, assess_at FROM traders WHERE account = ?", (I,)).fetchone(), (None, None)))
cs.SHIFT_ZERO = zero
db.execute("UPDATE traders SET at = '2026-01-01T00:00:00Z', live_at = NULL WHERE account = ?", (I,))
db.commit()
st = beat(B, 60_000_000, fullest=10, stock=30)
checks.append(("alone: never seller only, it buys and sells", (st["you"], st["sells_only"], pending(B)), ("both", [], 2)))
os.remove(cs.SHIFTS_ON)
cs._make_buyer(db, B, "test"); db.commit()
sell(stock=30)
beat(B, 60_000_000, fullest=10, stock=30)
checks.append(("dual sellers (the shifts off): both take orders as before", (cs.trader_state(db)["dual"], only()), (True, [])))
open(cs.SHIFTS_ON, "w").close()
clear()
db.execute("DELETE FROM traders")
db.commit()
beat(I, 60_000_000, fullest=3)
beat(B, 60_000_000, fullest=10)
beat(I, 60_000_000, fullest=3)
orders_off()
# the other one gone for a few minutes (a restart, an NPC trip by hand): the buyer stays the buyer for BUYER_HOLD_S (owner,
# 2026-12-15: "i see brahma listing a shop??? thats not what we agreed to", "Yes, fix it")


def gone(account, s):
    """account's last beat s seconds ago."""
    db.execute("UPDATE traders SET at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?), live_at = CASE WHEN live_at IS NOT NULL THEN "
               "strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) END WHERE account = ?", (f"-{s} seconds",) * 2 + (account,))
    db.commit()


gone(I, 210)
o = order(400_000)
st = beat(B, 60_000_000, fullest=10)
checks.append(("the seller gone 3.5 minutes: the buyer, alone among the live, is still the buyer (no store), the order its own",
               (st["live"], st["you"], st["dual"], pending(B)), ([B], "buyer", False, 1)))
orders_off()
gone(I, cs.BUYER_HOLD_S - 20)
checks.append(("... until 10 minutes", beat(B, 60_000_000, fullest=10)["you"], "buyer"))
gone(I, cs.BUYER_HOLD_S + 20)
checks.append(("... gone longer: buyer and seller", beat(B, 60_000_000, fullest=10)["you"], "both"))
beat(I, 60_000_000, fullest=3, available=False)
checks.append(("... up but out (its beat can't take orders, e.g. logged out for the login limit): the 10 minutes count from its "
               "last beat that could", beat(B, 60_000_000, fullest=10)["you"], "both"))
beat(I, 60_000_000, fullest=3)
gone(B, 210)
checks.append(("the buyer gone instead: the seller buys and sells at once", beat(I, 60_000_000, fullest=3)["you"], "both"))
beat(B, 60_000_000, fullest=10)
beat(I, 60_000_000, fullest=3, available=False, role_set="seller_only")
gone(I, 210)
checks.append(("the one only selling by its PC gone 3.5 minutes (Illusionists, 2026-12-15 05:20 to 05:24): still the buyer",
               beat(B, 60_000_000, fullest=10)["you"], "buyer"))
gone(I, cs.BUYER_HOLD_S + 20)
checks.append(("... gone longer than 10: buyer and seller", beat(B, 60_000_000, fullest=10)["you"], "both"))
_zero, cs.SHIFT_ZERO = cs.SHIFT_ZERO, ago(0.05)   # (a turn 3 minutes ago: one of the two is past its logout)
_off = next(a for a in (B, I, C) if not cs.trade_shift(a)["on"])
_on = next(a for a in (B, I) if a != _off)
beat(_off, 60_000_000, fullest=3)
gone(_off, 120)
db.execute("UPDATE traders SET chosen_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE account = ?", (_on,))
db.commit()
checks.append(("one gone because its shift is over: nobody to wait for, buyer and seller (the others not up)",
               (cs._stage(_off), [a for a in (B, I) if a != _off and cs._stays_buyer([dict(zip(("account", "chosen_at"), (a, "9")))],
                [r for r in cs.trader_state(db)["traders"] if r["account"] in (a, _off)])]), ("off", [])))
cs.SHIFT_ZERO = _zero
db.execute("DELETE FROM traders WHERE account = ?", (C,))
db.execute("UPDATE traders SET chosen_at = NULL")
db.commit()
beat(I, 60_000_000, fullest=3)
beat(B, 60_000_000, fullest=10)
beat(I, 60_000_000, fullest=3)
time.sleep(0.01)
beat(B, 60_000_000, fullest=cs.FULL_AT)
beat(I, 60_000_000, fullest=3)
checks.append(("... the swap rules go on after (owner: \"whatever swap in between is needed\"): the new one full, the one "
               "staying with room the buyer, and it stands", (buyer(), (beat(B, 60_000_000, fullest=cs.FULL_AT), buyer())[1]), (I, I)))
cs.SHIFT_ZERO = ago(8.5)   # (Illusionists past its logout, its runner still up)
st = beat(I, 60_000_000, fullest=3)
order(400_000)
checks.append(("its logout: told to turn off now (its logout time, 7 h after its login), no order for it",
               (abs(st["sell_only"]["until"] - (cs.SHIFT_ZERO + timedelta(hours=7)).timestamp()) < 1, pending(I)), (True, 0)))
traders._state.update(state=None, at=0.0)
traders.beat(log=lambda *a: None)   # (the runner, this account: Illusionists)
until = traders.sell_only_until()
checks.append(("the runner: off by the server's word, at once", (traders.sell_only(), traders.sell_only_over()), (True, True)))
os.remove(cs.SHIFTS_ON)   # (switched off again)
traders.beat(log=lambda *a: None)
checks.append(("switched off (the file removed): the runner is told nothing, takes orders again; dual sellers again",
               (traders.sell_only(), cs.trader_state(db)["dual"]), (False, True)))
cs.DUAL_SELLERS = False
orders_off()

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
srv.shutdown()
sys.exit(1 if bad else 0)
