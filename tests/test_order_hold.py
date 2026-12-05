"""The buyer's order poll is held by the server and answered the moment an order comes (owner, 2026-11-25: "the fastest
shortest reaction possible"; was a poll every 0.5 s): GET /api/orders/pending?wait=S over HTTP, a real server thread.

    python tests/test_order_hold.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

cs.DB = cs.open_db()
cs.TOKEN = "t"
httpd = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{httpd.server_address[1]}/api/orders/pending?max_age_s=3600&wait="


def get(wait):
    t = time.time()
    r = json.loads(urllib.request.urlopen(urllib.request.Request(url + str(wait), headers={"Authorization": "Bearer t"}),
                                          timeout=30).read())
    return r["open"], time.time() - t


checks = []
n, took = get(0)
checks.append(("wait=0: answered at once, as before", (n, took < 1), (0, True)))
n, took = get(1)
checks.append(("none waiting: held the whole second, then 0", (n, 0.9 <= took < 3), (0, True)))
got = {}
th = threading.Thread(target=lambda: got.update(r=get(10)))
th.start()
time.sleep(0.5)
sent = time.time()
cs.post_orders({"orders": [{"machine": "pc", "channel": 5, "room": 2, "seller": "Bo", "slot": 1, "item_id": 4000001,
                            "item_name": "Item", "price": 90, "bundle_size": 1, "units": 1}]})
th.join(15)
n, took = got["r"]
checks.append(("an order comes while held: answered with it at once", (n, took < 2, time.time() - sent < 0.5),
               (1, True, True)))
n, took = get(10)
checks.append(("an order already waiting: answered at once", (n, took < 1), (1, True)))


# The orders the server holds as claimed by a machine (central_server.claimed_by; owner, 2026-12-04, orders 1252 and
# 1253: a claim written after its runner gave up on the answer): listed in the poll, and a held poll answers the moment
# one is claimed for it (a late claim seen within a second, not the hold's 20 s)
def get_for(machine, wait):
    t = time.time()
    r = json.loads(urllib.request.urlopen(urllib.request.Request(f"{url}{wait}&machine={machine}",
                                                                 headers={"Authorization": "Bearer t"}), timeout=30).read())
    return r, time.time() - t


first = cs.claim_orders({"machine": "pc9"})["orders"][0]["id"]
r, took = get_for("pc9", 0)
checks.append(("claimed by pc9: listed in its poll; not in another's", (r.get("claimed"), get_for("pc8", 0)[0].get("claimed")),
               ([first], [])))
got = {}
th = threading.Thread(target=lambda: got.update(r=get_for("pc9", 10)))
th.start()
time.sleep(0.5)
sent = time.time()
db = cs.ops()
db.execute("INSERT INTO buy_orders (created_at, machine, channel, room, seller, slot, item_id, item_name, price, "
           "bundle_size, units, status, claimed_by, claimed_at) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 'pc', 6, 3, "
           "'Cy', 2, 4000001, 'Item', 90, 1, 1, 'claimed', 'pc9', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))")
db.commit()
cs.orders_changed()
th.join(15)
r, took = got["r"]
checks.append(("a claim written for pc9 while its poll is held: answered at once, listing it",
               (len(r.get("claimed") or []), r.get("open"), took < 2, time.time() - sent < 0.5), (2, 0, True, True)))
r, took = get_for("pc9", 1)
checks.append(("... nothing new since: held the whole second as before", (len(r["claimed"]), 0.9 <= took < 3), (2, True)))
httpd.shutdown()

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
