"""A claim with no result after CLAIM_SLOW_S goes to every other live account too, as a race (owner, 2026-12-05: "if they
don't see anythign ocnfirming in the room the shop is gone or the item listed is sold within 20 seconds any buyers go for
it so illusionist should go for it"; order 1418: Brahma, stuck, held a 480k scroll 210 s while Illusionists stood idle).
The server's claim and pending count against a temp database and a server on 127.0.0.1. No game.

    python tests/test_slow_claim.py      ends with FAILURES: n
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


# Brahma and Illusionists live; every order routed to Brahma first (the top buyer here: as 1418 went to it, 2026-12-05);
# a room of three, one of them high profit
beat(B, MB, 55_000_000, top=True, store_open=True)
beat(I, MI, 1_747_407, store_open=True)
o1, o2, o3 = order(70_000), order(35_000), order(480_000)
got = claim(B, MB)
checks.append(("Brahma claims the whole room", got, [o1, o2, o3]))
checks.append(("at once: nothing for Illusionists (pending, claim)", (pending(I), claim(I, MI)), (0, [])))
age_claim([o1, o2, o3], 15)
checks.append(("15 s after the claim: still Brahma's alone", (pending(I), claim(I, MI)), (0, [])))
age_claim([o1, o2, o3], 21)
checks.append(("21 s after it, no result: the room counts for Illusionists", pending(I), 3))
checks.append(("... and Brahma's own poll doesn't count its own claim", pending(B), 0))
checks.append(("Illusionists claims the whole room (a race)", claim(I, MI), [o1, o2, o3]))
checks.append(("... still Brahma's claim, Illusionists racing it", row(o3)[:3], ("claimed", MB, [MI])))
checks.append(("... and not again for Illusionists", (pending(I), claim(I, MI)), (0, [])))
cs.order_results({"results": [{"id": o3, "result": "bought 1 at 480000"}], "machine": MI})
cs.order_results({"results": [{"id": o3, "result": "not seen: the shop or the offer wasn't there"}], "machine": MB})
checks.append(("Illusionists bought it: credited to it, Brahma's later 'not seen' doesn't replace it",
               (row(o3)[0], row(o3)[1], row(o3)[3]), ("done", MI, "bought 1 at 480000")))

# a slow claim Illusionists can't afford: not its
db.execute("DELETE FROM buy_orders")
db.commit()
o4 = order(5_000_000)
claim(B, MB)
age_claim([o4], 30)
checks.append(("a slow claim Illusionists' mesos don't cover: not raced", (pending(I), claim(I, MI)), (0, [])))

# a claim with a result in time: never raced
db.execute("DELETE FROM buy_orders")
db.commit()
o5 = order(50_000)
claim(B, MB)
cs.order_results({"results": [{"id": o5, "result": "bought 1 at 50000"}], "machine": MB})
age_claim([o5], 60)
checks.append(("a claim done in time: nothing to race", (pending(I), claim(I, MI)), (0, [])))

# an old order (past max_age_s) claimed long ago: not chased
db.execute("DELETE FROM buy_orders")
db.commit()
o6 = order(50_000)
claim(B, MB)
db.execute("UPDATE buy_orders SET created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-400 seconds') WHERE id = ?", (o6,))
db.commit()
age_claim([o6], 300)
checks.append(("past max_age_s: not raced", (pending(I), claim(I, MI)), (0, [])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
srv.shutdown()
sys.exit(1 if bad else 0)
