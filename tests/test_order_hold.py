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
httpd.shutdown()

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
