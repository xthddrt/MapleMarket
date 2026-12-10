"""Orders our own trip didn't get to go back to every account, this one too, never closed unseen (owner, 2026-12-06:
"orders are never just dropped randomly. they should always have someone that went for them before dropped ... after
the restart the buyer should be going for it"; order 1650 was claimed 3 s before a restart and closed "not seen" at
the next start). The runner side: orders.resend_unreported at a start (also a result that never reached the server,
order 257), room_mover._serve_orders when its trip ends in an error or couldn't get there. Fakes, no game, no server. Ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import orders  # noqa: E402

TMP = tempfile.mkdtemp(prefix="mm_retry_")
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
buyer.BUY_LOG = os.path.join(TMP, "buys.jsonl")
sent = []
orders.report = lambda batch, results, retry=False, **kw: sent.append(
    [(o["id"], results[o["id"]], retry, kw.get("release", False)) for o in batch]) or {}
checks = []
now = datetime.now(timezone.utc)
ORDER = {"id": 1650, "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "seller": "DeWarS", "item_id": 1072111, "slot": 4,
         "item_name": "Black Yellow-Lined Shoes", "price": 9999, "channel": 24, "room": 8}

# ---- a start: the order claimed, no result sent, nothing in the buy log (the runner stopped before its trip)
with open(orders.ORDER_LOG, "w") as f:
    f.write(json.dumps({"claimed": [ORDER]}) + "\n")
open(buyer.BUY_LOG, "w").close()
orders.resend_unreported(log=lambda *a: None)
checks.append(("claimed, never gone for, a restart: sent as a retry (open again, this account too)",
               [(i, r.startswith("open again: the runner stopped before its trip"), retry) for i, r, retry, _ in sent[-1]],
               [(1650, True, True)]))
# ---- the same, but the buy log says it was bought before the stop: reported bought, no retry
sent.clear()
with open(buyer.BUY_LOG, "w") as f:
    f.write(json.dumps({"at": now.astimezone().isoformat(timespec="seconds"), "order_id": 1650, "outcome": "bought",
                        "units": 1, "price_each": 9999}) + "\n")
orders.resend_unreported(log=lambda *a: None)
checks.append(("... bought before the stop: reported bought, no retry",
               [(r.startswith("bought 1"), retry) for _, r, retry, _ in sent[-1]], [(True, False)]))
# ---- a retry is also sent as a release (a server from before retry still opens it, for the other account)
body = {}
import sync_client  # noqa: E402
orders_mod = __import__("importlib").reload(orders)   # (the real report, its post faked)
orders_mod.ORDER_LOG = os.path.join(TMP, "orders2.jsonl")
sync_client.post = lambda cfg, path, b, **kw: body.update(b) or {}
sync_client.load_config = lambda: {}
orders_mod.report([ORDER], {1650: "open again: x"}, retry=True)
checks.append(("orders.report(retry=True) posts retry and release", (body["results"][0].get("retry"), body["results"][0].get("release")),
               (True, True)))

# ---- an order whose result never reached the server (audit 2026-11-29: order 257, bought 2026-11-28 04:24:54, its runner
# gone 30 s later, left "claimed" for good; was tests/test_order_resend.py): its result sent again at the start
posted = []
sync_client.post = lambda cfg, path, b, **kw: posted.append((path, b)) or {}
orders_mod.ORDER_LOG, buyer.BUY_LOG = os.path.join(TMP, "orders3.jsonl"), os.path.join(TMP, "buys3.jsonl")
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731
o = lambda i, ago: {"id": i, "created_at": iso(now - timedelta(hours=ago)), "seller": "S", "item_id": 1050028,  # noqa: E731
                    "slot": 3, "item_name": "Chained Princess Coat"}
with open(orders_mod.ORDER_LOG, "w", encoding="utf-8") as f:
    for line in ({"claimed": [o(257, 2), o(258, 2)]}, {"results": [{"id": 258, "result": "bought 1 at 9"}]},
                 {"claimed": [o(259, 1)]}, {"results": [{"id": 259, "result": "x"}], "sent": False},
                 {"claimed": [o(100, 24 * 30)]}):
        f.write(json.dumps(line) + "\n")
with open(buyer.BUY_LOG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"at": (now - timedelta(hours=2) + timedelta(minutes=1)).astimezone().isoformat(timespec="seconds"),
                        "seller": "S", "item_id": 1050028, "slot": 3, "order_id": 257, "outcome": "bought", "units": 1,
                        "price_each": 54000}) + "\n")
done = orders_mod.resend_unreported(log=lambda m: None)
checks.append(("claimed with no result (257) and one whose report failed (259) sent again; 258 (sent) and a month-old one not",
               sorted(done), [257, 259]))
checks.append(("257's result from the buy log: bought",
               [b["results"][0]["result"] for p, b in posted if b["results"][0]["id"] == 257], ["bought 1 at 54000"]))
checks.append(("... to the result endpoint", {p for p, b in posted}, {"/api/orders/result"}))
posted.clear()
checks.append(("the next start: nothing left to send", orders_mod.resend_unreported(log=lambda m: None), []))
orders_mod.ORDER_LOG = os.path.join(TMP, "orders2.jsonl")

# ---- room_mover._serve_orders: the trip ends in an error, or can't get there
import room_mover  # noqa: E402
import shop_reader as sr  # noqa: E402
import traders  # noqa: E402
import money_swap  # noqa: E402
import online  # noqa: E402
orders = orders_mod
buyer.BUY_LOG = os.path.join(TMP, "buys_none.jsonl")
sr.open_db = lambda: None
money_swap.dual = lambda: False
online.available = lambda *a, **k: 10 ** 9
traders.account = lambda: "Illusionists"
traders.multi = lambda: False
buyer.is_test_order = lambda o: False
buyer.order_units = lambda o: (1, "the rule buys it")
buyer.mesos_from_server = lambda: False
buyer.LAST_MESOS[0] = None
buyer.top_speed = lambda batch: False
buyer.miss_shot = lambda *a, **k: None
room_mover.LOGGED_OUT[0] = False
import channel  # noqa: E402
channel.STATE["channel"] = None
room_mover.back_to_entrance = lambda *a, **k: True
sent2 = []
orders.report = lambda batch, results, retry=False, **kw: sent2.append(
    [(o["id"], results[o["id"]], retry) for o in batch]) or {}


def serve(trip):
    queue = [[dict(ORDER)]]
    orders.claim = lambda: queue.pop(0) if queue else []
    room_mover.order_trip = trip
    sent2.clear()
    try:
        room_mover._serve_orders(1, log=lambda *a: None)
        return None
    except Exception as e:   # noqa: BLE001
        return type(e).__name__


def boom(*a, **k):
    raise RuntimeError("the game window went away")


raised = serve(boom)
checks.append(("the trip ends in an error: the order sent as a retry, the error raised on",
               (raised, [(i, r.startswith("open again: the trip ended early (RuntimeError)"), retry) for i, r, retry in sent2[-1]]),
               ("RuntimeError", [(1650, True, True)])))
raised = serve(lambda hwnd, batch, log, db: {1650: "failed: couldn't get into room 8"})
checks.append(("the trip couldn't get into the room: sent as a retry",
               (raised, [(i, r.startswith("open again: failed: couldn't get into room 8"), retry) for i, r, retry in sent2[-1]]),
               (None, [(1650, True, True)])))
raised = serve(lambda hwnd, batch, log, db: {1650: "not seen: the shop or the offer wasn't there when the money account looked"})
checks.append(("the trip looked and the shop wasn't there: reported done as before, no retry",
               [(r.startswith("not seen"), retry) for _, r, retry in sent2[-1]], [(True, False)]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
