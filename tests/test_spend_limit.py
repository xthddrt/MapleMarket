"""The spend limit (owner, 2026-12-08: "you are allowed to spend max 25mil across any 24 hour time window"; OWNER_DECISIONS
108): every account's buys together never take more than buy_rule.SPEND_LIMIT in any SPEND_WINDOW_H hours. Kept where the
accounts take their orders (central_server.claim_orders, spend_state): an order that can't fit is closed unbought with the
reason (as it comes in, or the moment a buy leaves no room for it), one that doesn't fit only while a trip is on waits
open, a room's orders go together only as far as they fit. The star crash's five Steely at 16,999,999 in one shop: one is
bought. The server's own functions against a temp database and a server on 127.0.0.1. No game.

    python tests/test_spend_limit.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_spend_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buy_rule          # noqa: E402
import buyers            # noqa: E402
import central_server as cs   # noqa: E402

from http.server import ThreadingHTTPServer  # noqa: E402

checks = []
check = lambda name, got, want: checks.append((name, got, want))
cs.DB = cs.open_db()
db = cs.ops()
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def pending(account):
    req = urllib.request.Request(f"{BASE}/api/orders/pending?account={account}&max_age_s=180&wait=0",
                                 headers={"Authorization": "Bearer t0ken"})
    return json.load(urllib.request.urlopen(req, timeout=10))["open"]
A, MA = "Brahma", "linux-home-2-H"
STEELY = 2070005
M = 1_000_000


def order(price, room=3, slot=0, units=1, bundle=1, profit=None, item_id=1002000, seller="Dubolu"):
    o = {"machine": "scraper1", "seen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "channel": 11, "room": room, "seller": seller,
         "slot": slot, "item_id": item_id, "item_name": f"Item {price}", "price": price, "bundle_size": bundle,
         "units": units}
    i = cs.post_orders({"orders": [o]})["ids"][0]
    if profit is not None:
        db.execute("UPDATE buy_orders SET expected_profit = ? WHERE id = ?", (profit, i))
        db.commit()
    return i


def beat(account=A, machine=MA, mesos=500 * M):
    cs.trader_beat({"account": account, "machine": machine, "mesos": mesos, "held": 0, "available": True, "in_game": True,
                    "slots": 12, "store_open": False, "top": False, "holds": [], "alt": False, "store_setup": False,
                    "channel": None, "backup": False})


def claim(account=A, machine=MA):
    return [o["id"] for o in cs.claim_orders({"machine": machine, "account": account, "max_age_s": 180})["orders"]]


def done(i, result, machine=MA):
    cs.order_results({"results": [{"id": i, "result": result}], "machine": machine})


def row(i):
    return db.execute("SELECT status, result FROM buy_orders WHERE id = ?", (i,)).fetchone()


def bought(price, hours_ago=1.0, units=1, bundle=1, machine=MA, result=None):
    """An order bought `hours_ago` (done then)."""
    i = order(price, room=20, slot=int(db.execute("SELECT COUNT(*) FROM buy_orders").fetchone()[0]) % 18, units=units,
              bundle=bundle)
    db.execute("UPDATE buy_orders SET status = 'done', claimed_by = ?, result = ?, done_at = strftime('%Y-%m-%dT%H:%M:%SZ', "
               "'now', ?) WHERE id = ?", (machine, result or f"bought {units} at {price / bundle:g}",
                                         f"-{int(hours_ago * 3600)} seconds", i))
    db.commit()
    return i


def reset():
    db.execute("DELETE FROM buy_orders")
    db.commit()


beat()
check("the limit is the owner's: 25,000,000 in any 24 hours", (buy_rule.SPEND_LIMIT, buy_rule.SPEND_WINDOW_H), (25 * M, 24))

# nothing bought: all of it left; an order under it goes, one over it is closed unbought with the reason
st = cs.spend_state(db)
check("nothing bought: 25M left", (st["spent"], st["reserved"], st["left"], st["left_spent"]), (0, 0, 25 * M, 25 * M))
big, small = order(26 * M, room=3), order(2 * M, room=4)
check("an order of 26M can never fit: closed unbought as it comes in, the reason in its result",
      (row(big)[0], "skipped: the spend limit (25,000,000 mesos in any 24 h" in row(big)[1], "this order costs 26,000,000" in row(big)[1]),
      ("done", True, True))
check("the 2M one in another room goes", claim(), [small])
check("the Buyers tab reads the closed one as never gone for", buyers.from_result({"status": "done", "result": row(big)[1]}), "not_tried")
check("the order on its trip counts while it's on: 2M reserved, 23M left", (cs.spend_state(db)["reserved"], cs.spend_state(db)["left"]), (2 * M, 23 * M))
done(small, "bought 1 at 2e+06")
st = cs.spend_state(db)
check("bought: 2M spent, nothing reserved, 23M left", (st["spent"], st["reserved"], st["left"]), (2 * M, 0, 23 * M))

# THE STAR CRASH: 8M bought earlier in the day, then one shop with five Steely at 16,999,999 (85M): one is bought
reset()
bought(5 * M, hours_ago=6)
bought(3 * M, hours_ago=2)
five = [order(16_999_999, room=18, slot=s, item_id=STEELY, seller="SpookyJelly", profit=4_100_000) for s in range(5)]
got = claim()
check("five Steely at 16,999,999 with 8M bought that day (17M left): ONE handed out, the oldest; the other four wait open",
      (got, [row(i)[0] for i in five]), ([five[0]], ["claimed", "open", "open", "open", "open"]))
check("a second claim while the trip is on hands out none of them (1 meso left)", (claim(), cs.spend_state(db)["left"]), ([], 1))
done(five[0], "bought 1 at 1.7e+07")
st = cs.spend_state(db)
check("bought: the order's own price counts, not the result's rounded one: 24,999,999 spent, 1 left",
      (st["spent"], st["left"]), (24_999_999, 1))
check("the moment it's bought the other four are closed unbought with the reason (68M not spent); a claim gets none",
      ([row(i)[0] for i in five[1:]], all("skipped: the spend limit" in row(i)[1] and "24,999,999 bought in the last 24 h" in row(i)[1] for i in five[1:]), claim()),
      (["done"] * 4, True, []))
cheap = order(1, room=5)
late = order(50_000, room=6)
check("with 1 meso left, an order of 50,000 is closed and one of 1 meso still goes",
      (claim(), row(late)[0]), ([cheap], "done"))

# the first one sold before we got there: its mesos are free again, the next Steely goes
reset()
bought(8 * M, hours_ago=3)
five = [order(16_999_999, room=18, slot=s, item_id=STEELY, seller="SpookyJelly") for s in range(5)]
first = claim()
done(first[0], "not bought: sold before the click")
second = claim()
check("the first Steely sold before the click: nothing spent on it, the next one is handed out",
      (first, second, cs.spend_state(db)["spent"]), ([five[0]], [five[1]], 8 * M))

# a room's orders together: the highest expected profit first, as far as they fit
reset()
bought(15 * M, hours_ago=5)
a = order(6 * M, room=7, slot=0, profit=100_000)
b = order(6 * M, room=7, slot=1, profit=900_000)
c = order(3 * M, room=7, slot=2, profit=500_000)
got = claim()
check("10M left, a room with 6M (profit 100k), 6M (900k) and 3M (500k): the 900k and the 500k go, the 100k one waits",
      (sorted(got), row(a)[0]), (sorted([b, c]), "open"))

# the window: buys older than 24 hours are out of it; every account's count
reset()
bought(20 * M, hours_ago=24.5)
bought(9 * M, hours_ago=23.5, machine="linux-home-2-D")
bought(6 * M, hours_ago=1, machine="linux-home-2-E")
st = cs.spend_state(db)
check("20M bought 24.5 h ago is out of the window; 9M (another account, 23.5 h ago) and 6M (a third) count: 15M spent, 10M left",
      (st["spent"], st["left"]), (15 * M, 10 * M))
o12, o10 = order(12 * M, room=8), order(10 * M, room=9)
check("an order of 12M is closed, one of exactly 10M goes", (claim(), row(o12)[0]), ([o10], "done"))

# what a done order took: the units bought at the order's price each (a stack: the price is the bundle's)
reset()
bought(400_000, hours_ago=1, units=50, bundle=10, result="bought 30 at 40000")   # (30 of its 50 units: 3 bundles)
bought(248_000, hours_ago=2, units=29, result="bought 29 at 248000")
i = bought(1 * M, hours_ago=3)
db.execute("UPDATE buy_orders SET result = 'not bought: sold before the click' WHERE id = ?", (i,))
db.commit()
check("a part-bought stack counts what was bought (30 x 40,000), a lot of 29 its 29, an order not bought nothing",
      cs.spend_state(db)["spent"], 30 * 40_000 + 29 * 248_000)
check("_bought_cost: units x the order's price each; without a price, the result's own",
      (cs._bought_cost(16_999_999, 1, "bought 1 at 1.7e+07"), cs._bought_cost(None, None, "bought 2 at 1.5e+06"),
       cs._bought_cost(5, 1, "not bought: sold before the click"), cs._bought_cost(5, 1, None)),
      (16_999_999, 3_000_000, 0.0, 0.0))

# another account's trip now on is counted; a trip cut short doesn't hold the limit past SPEND_RESERVE_S
reset()
other = order(17 * M, room=10)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = 'linux-home-2-D', claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
           "WHERE id = ?", (other,))
db.commit()
mine = order(10 * M, room=11)
got1 = claim()
check("another account is on a trip for 17M: our 10M order isn't handed out, and stays open (that trip may fail)",
      (got1, row(mine)[0], cs.spend_state(db)["left"]), ([], "open", 8 * M))
done(other, "not bought: sold before the click", machine="linux-home-2-D")
check("that trip failed: the 10M order goes", claim(), [mine])
reset()
stuck = order(17 * M, room=10)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = 'linux-home-2-D', claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) "
           "WHERE id = ?", (f"-{cs.SPEND_RESERVE_S + 60} seconds", stuck))
db.commit()
check("an order claimed longer ago than SPEND_RESERVE_S isn't reserved any more", cs.spend_state(db)["reserved"], 0)

# the traders' count of waiting orders (GET /api/orders/pending) is the claim's: one waiting on a trip isn't counted
reset()
other = order(17 * M, room=10)
db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = 'linux-home-2-D', claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
           "WHERE id = ?", (other,))
db.commit()
mine, tiny = order(10 * M, room=11), order(1 * M, room=12)
check("17M on another account's trip, a 10M and a 1M order open: the poll counts one (the 1M)", pending(A), 1)
done(other, "not bought: sold before the click", machine="linux-home-2-D")
check("the trip failed: the poll counts both", pending(A), 2)

# a second live account: the orders routed to it are held to the same limit, whoever bought before
reset()
beat("Counterfeits", "linux-home-2-D", mesos=400 * M)
bought(20 * M, hours_ago=4, machine="linux-home-2-D")
x6, x4 = order(6 * M, room=14), order(4 * M, room=15)
both = sorted(claim() + claim("Counterfeits", "linux-home-2-D") + claim() + claim("Counterfeits", "linux-home-2-D"))
check("two live accounts, 20M bought by one: of a 6M and a 4M order only the 4M is handed out, to either; the 6M is closed",
      (both, row(x6)[0]), ([x4], "done"))

# the race claim and a claim with no live account keep it too
reset()
bought(20 * M, hours_ago=4)
r4, r3 = order(4 * M, room=16, slot=0, profit=10), order(3 * M, room=16, slot=1, profit=20)
got = [o["id"] for o in cs.claim_orders({"machine": MA, "account": A, "race": True, "max_age_s": 180})["orders"]]
check("a race claim with 5M left, a room with 4M and 3M: one of them (the higher profit), not both", got, [r3])
reset()
db.execute("DELETE FROM traders")
db.commit()
bought(20 * M, hours_ago=4)
n4, n3 = order(4 * M, room=17, slot=0, profit=10), order(3 * M, room=17, slot=1, profit=20)
got = [o["id"] for o in cs.claim_orders({"machine": "desk1", "max_age_s": 180})["orders"]]
check("a claim with no live account (the old single buyer): the same", got, [n3])
beat()

# an old order nobody could take isn't closed for the limit, and is never handed out while it doesn't fit
# (the open orders nobody could take within their hour stay in the table as they are: the limit rewrites none of them)
reset()
old = order(5 * M, room=12)
db.execute("UPDATE buy_orders SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) WHERE id = ?",
           (f"-{cs.SPEND_CLOSE_S + 60} seconds", old))
db.commit()
bought(24 * M, hours_ago=2)
check("an order older than SPEND_CLOSE_S that doesn't fit: left open as before, not handed out", (claim(), row(old)[0]), ([], "open"))

# the state goes to the PCs and the Buyers tab; with no limit everything goes
st = cs.trader_state(db, A)["spend"]
check("trader_state carries it (the PCs' beats, the Buyers tab's line)", (st["limit"], st["window_h"], st["spent"], st["left"]),
      (25 * M, 24, 24 * M, 1 * M))
reset()
buy_rule.SPEND_LIMIT = None
bought(100 * M, hours_ago=1)
free = order(60 * M, room=13)
check("no limit (SPEND_LIMIT None): no state, and an order of 60M goes after 100M bought", (cs.spend_state(db), claim()), (None, [free]))
buy_rule.SPEND_LIMIT = 25 * M

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
