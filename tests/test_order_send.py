"""A scraping PC's buy order is sent again after any failed send but the server's own refusal (orders.send; owner,
2026-11-29: "buy orders are most important to get right. and sent fast and immediately and correct"), safely: the
server gives a resend of the same open offer the same order (central_server.post_orders). Offline: the server's
post_orders runs in a temp folder; the network, the waits and the thread are faked.

    python tests/test_order_send.py      ends with FAILURES: n
"""
import json
import os
import socket
import sys
import tempfile
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_order_send_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import orders  # noqa: E402
import sync_client  # noqa: E402

cs.DB = cs.open_db()
checks = []
ORDER = {"machine": "mini-5", "seen_at": "2026-11-29T21:11:33.385-06:00", "channel": 5, "room": 15, "seller": "Stugga",
         "title": "Random", "sign_x": 400, "sign_y": 300, "slot": 3, "item_id": 2040001, "item_name": "a scroll",
         "price": 5000, "bundle_size": 1, "units": 1, "buy_limit": 7000.0, "fair": 10000.0, "expected_profit": 4700.0}


class Now:   # (the send's thread run at once, here)
    def __init__(self, target, daemon=None):
        self.target = target

    def start(self):
        self.target()


saved = (orders.threading.Thread, orders.time.sleep, sync_client.post, sync_client.load_config, orders.ORDER_LOG,
         orders._warn)
orders.threading.Thread = Now
waits = []
orders.time.sleep = waits.append
sync_client.load_config = lambda: {"server": "http://test", "token": "t"}
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
orders._warn = lambda msg: None
calls = []


def server(*failures):
    """sync_client.post: the real post_orders behind it; each failure in turn, then answers. A failure "lost" is a
    send the server took whose answer never came back (a timeout after it arrived)."""
    queue = list(failures)

    def post(cfg, path, data, timeout=None, **kw):
        calls.append(timeout)
        f = queue.pop(0) if queue else None
        if f == "lost":
            cs.post_orders(json.loads(json.dumps(data)))
            raise socket.timeout("timed out")
        if f is not None:
            raise f
        return cs.post_orders(json.loads(json.dumps(data)))
    return post


def last_log():
    with open(orders.ORDER_LOG, encoding="utf-8") as f:
        return json.loads(f.read().splitlines()[-1])


def n_orders():
    return cs.ops().execute("SELECT count(*) FROM buy_orders").fetchone()[0]


try:
    sync_client.post = server()
    orders.send(dict(ORDER))
    first = last_log()
    checks.append(("sent at once: one try, its limit SEND_TIMEOUT_S, the order's id logged",
                   (list(calls), "sent" in first, len(first["ids"]), "tries" in first), ([orders.SEND_TIMEOUT_S], True, 1,
                                                                                     False)))
    # the answer lost after the server took it (a timeout), then a 500: sent again, and the same order, not a second
    calls.clear(), waits.clear()
    before = n_orders()
    sync_client.post = server("lost", urllib.error.HTTPError("u", 500, "Internal Server Error", {}, None))
    orders.send(dict(ORDER))
    got = last_log()
    checks.append(("a lost answer, then a 500: sent again (3 tries), the same order id, no second order",
                   (got.get("tries"), got.get("ids"), n_orders() - before, list(waits)), (3, first["ids"], 0, [2, 5])))
    # a connection reset (was: not tried again, the order lost until the shop was read again)
    calls.clear(), waits.clear()
    sync_client.post = server(urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer")))
    orders.send(dict(ORDER, seller="Ann", slot=5))
    got = last_log()
    checks.append(("a connection reset: sent again, and sent", ("sent" in got, got.get("tries")), (True, 2)))
    # the server's own refusal: not sent again (it would be refused again)
    calls.clear(), waits.clear()
    sync_client.post = server(urllib.error.HTTPError("u", 400, "Bad Request", {}, None))
    orders.send(dict(ORDER, seller="Cy"))
    got = last_log()
    checks.append(("a 400 (refused): one try, send_failed", ("send_failed" in got, got.get("tries"), list(waits)),
                   (True, 1, [])))
    # the server down the whole time: every wait tried, then send_failed
    calls.clear(), waits.clear()
    bad = urllib.error.HTTPError("u", 502, "Bad Gateway", {}, None)
    sync_client.post = server(*[bad] * 10)
    orders.send(dict(ORDER, seller="Dee"))
    got = last_log()
    checks.append(("down throughout: tried after each of SEND_RETRY_S, then send_failed",
                   ("send_failed" in got, got.get("tries"), list(waits)), (True, len(orders.SEND_RETRY_S) + 1,
                                                                     list(orders.SEND_RETRY_S))))
    checks.append(("_retryable: 408 and 429 yes, 403 no, a timeout yes",
                   (orders._retryable(urllib.error.HTTPError("u", 408, "", {}, None)),
                    orders._retryable(urllib.error.HTTPError("u", 429, "", {}, None)),
                    orders._retryable(urllib.error.HTTPError("u", 403, "", {}, None)),
                    orders._retryable(socket.timeout())), (True, True, False, True)))
finally:
    (orders.threading.Thread, orders.time.sleep, sync_client.post, sync_client.load_config, orders.ORDER_LOG,
     orders._warn) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
