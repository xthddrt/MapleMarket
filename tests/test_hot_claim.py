"""A room with an order worth HOT_PROFIT (200k) or more, once claimed, goes to every other live buyer that can afford it too, at
once, as a race; the first there buys (owner, 2026-12-05: "remove the 20 second race logic. if there is a 100k+ order just
go directly for it no delays from anyone involved if they are a buyer who can afford it"). Any other room: the claimer's
alone. The server's claim and pending count against a temp database and a server on 127.0.0.1. No game.

    python tests/test_hot_claim.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import threading
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_slow_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

checks = []
cs.DB = cs.open_db()
db = cs.ops()
B, I = "Brahma", "Illusionists"
MB, MI = "linux4", "linux-home-2-E"
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"


def order(price, room=3, profit=None):
    o = {"machine": "scraper1", "seen_at": "2026-12-05T16:16:08Z", "channel": 11, "room": room, "seller": "Dubolu",
         "slot": 0, "item_id": 1002000, "item_name": f"Item {price}", "price": price, "bundle_size": 1, "units": 1}
    i = cs.post_orders({"orders": [o]})["ids"][0]
    if profit is not None:
        db.execute("UPDATE buy_orders SET expected_profit = ? WHERE id = ?", (profit, i))
        db.commit()
    return i


def beat(account, machine, mesos, top=False, store_open=False):
    cs.trader_beat({"account": account, "machine": machine, "mesos": mesos, "held": 0, "available": True, "in_game": True,
                    "slots": 12, "store_open": store_open, "top": top, "holds": [], "alt": False, "store_setup": False,
                    "channel": None, "backup": False})


def claim(account, machine):
    return [o["id"] for o in cs.claim_orders({"machine": machine, "account": account, "max_age_s": 180})["orders"]]


def pending(account):
    req = urllib.request.Request(f"{BASE}/api/orders/pending?account={account}&max_age_s=180&wait=0",
                                 headers={"Authorization": "Bearer t0ken"})
    return json.load(urllib.request.urlopen(req, timeout=10))["open"]


def age_claim(ids, s):   # (their claim made s seconds ago)
    db.execute(f"UPDATE buy_orders SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-{s} seconds') WHERE id IN "
               f"({', '.join('?' * len(ids))})", ids)
    db.commit()


def row(i):
    r = db.execute("SELECT status, claimed_by, raced_by, result FROM buy_orders WHERE id = ?", (i,)).fetchone()
    return r[0], r[1], json.loads(r[2] or "[]"), r[3]


def reset():
    db.execute("DELETE FROM buy_orders")
    db.commit()


# Brahma (the top buyer) and Illusionists live, both in their stores; a room of three, one of them high profit
beat(B, MB, 55_000_000, top=True, store_open=True)
beat(I, MI, 1_747_407, store_open=True)
o1, o2, o3 = order(70_000, profit=20_000), order(35_000, profit=9_000), order(480_000, profit=229_000)
first, other = (B, MB), (I, MI)
got = claim(*first)
if not got:
    first, other = other, first
    got = claim(*first)
checks.append(("one account claims the whole room", got, [o1, o2, o3]))
checks.append(("at once, no wait: the room counts for the other buyer too", pending(other[0]), 3))
checks.append(("... and not for the claimer's own poll", pending(first[0]), 0))
checks.append(("the other claims the whole room at once (a race)", claim(*other), [o1, o2, o3]))
checks.append(("... still the first's claim, the other racing it", row(o3)[:3], ("claimed", first[1], [other[1]])))
checks.append(("... and not again for it", (pending(other[0]), claim(*other)), (0, [])))
cs.order_results({"results": [{"id": o3, "result": "bought 1 at 480000"}], "machine": other[1]})
cs.order_results({"results": [{"id": o3, "result": "not seen: the shop or the offer wasn't there"}], "machine": first[1]})
checks.append(("the racer bought it: credited to it, the claimer's later 'not seen' doesn't replace it",
               (row(o3)[0], row(o3)[1], row(o3)[3]), ("done", other[1], "bought 1 at 480000")))

# a room with no 200k+ order: the claimer's alone, however long
reset()
o4 = order(50_000, profit=40_000)
got = claim(B, MB) or claim(I, MI)
age_claim([o4], 60)
racer = I if row(o4)[1] == MB else B
checks.append(("a room under 200k claimed 60 s ago: never raced", (pending(racer), claim(racer, MI if racer == I else MB)),
               (0, [])))

# a high-profit room the other's mesos don't cover: not its
reset()
beat(B, MB, 55_000_000, top=True, store_open=False)
o5 = order(5_000_000, profit=900_000)
checks.append(("Brahma claims a 5M room", claim(B, MB), [o5]))
checks.append(("Illusionists' mesos don't cover it: not raced", (pending(I), claim(I, MI)), (0, [])))

# a high-profit room raced over a lower one routed to the racer
reset()
o6 = order(300_000, room=4, profit=250_000)
claim(B, MB)
o7 = order(20_000, room=5, profit=8_000)
db.execute("UPDATE buy_orders SET for_account = ? WHERE id = ?", (I, o7))
db.commit()
checks.append(("Illusionists: the 300k room raced before its own 20k order", claim(I, MI), [o6]))
checks.append(("... then its own", claim(I, MI), [o7]))

# a claim done: nothing to race; an old one (past max_age_s): not chased
reset()
o8 = order(400_000, profit=250_000)
claim(B, MB)
cs.order_results({"results": [{"id": o8, "result": "bought 1 at 400000"}], "machine": MB})
checks.append(("a high-profit claim done: nothing to race", (pending(I), claim(I, MI)), (0, [])))
reset()
o9 = order(400_000, profit=250_000)
claim(B, MB)
db.execute("UPDATE buy_orders SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-400 seconds') WHERE id = ?", (o9,))
db.commit()
checks.append(("past max_age_s: not raced", (pending(I), claim(I, MI)), (0, [])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
srv.shutdown()
sys.exit(1 if bad else 0)
