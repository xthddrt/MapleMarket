"""An order whose result never reached the server is reported again as the money account starts (orders.
resend_unreported; audit 2026-11-29: order 257, bought 2026-11-28 04:24:54, its runner gone 30 s later, left "claimed"
for good). Offline: the order log and the buy log in a temp folder, the server faked.

    python tests/test_order_resend.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import orders  # noqa: E402
import sync_client  # noqa: E402

TMP = tempfile.mkdtemp()
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
buyer.BUY_LOG = os.path.join(TMP, "buys.jsonl")
posted = []
sync_client.load_config = lambda: {"machine": "linux4"}
sync_client.post = lambda cfg, path, body, **k: posted.append((path, body)) or {}
now = datetime.now(timezone.utc)
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731
o = lambda i, ago: {"id": i, "created_at": iso(now - timedelta(hours=ago)), "seller": "S", "item_id": 1050028,  # noqa: E731
                    "slot": 3, "item_name": "Chained Princess Coat"}
with open(orders.ORDER_LOG, "w", encoding="utf-8") as f:
    for line in ({"claimed": [o(257, 2), o(258, 2)]}, {"results": [{"id": 258, "result": "bought 1 at 9"}]},
                 {"claimed": [o(259, 1)]}, {"results": [{"id": 259, "result": "x"}], "sent": False},
                 {"claimed": [o(100, 24 * 30)]}):
        f.write(json.dumps(line) + "\n")
with open(buyer.BUY_LOG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"at": (now - timedelta(hours=2) + timedelta(minutes=1)).astimezone().isoformat(timespec="seconds"),
                        "seller": "S", "item_id": 1050028, "slot": 3, "order_id": 257, "outcome": "bought", "units": 1,
                        "price_each": 54000}) + "\n")
done = orders.resend_unreported(log=lambda m: None)
checks = [("claimed with no result (257) and one whose report failed (259) sent again; 258 (sent) and a month-old one not",
           sorted(done), [257, 259]),
          ("257's result from the buy log: bought", [b["results"][0]["result"] for p, b in posted if b["results"][0]["id"] == 257],
           ["bought 1 at 54000"]),
          ("... to the result endpoint", {p for p, b in posted}, {"/api/orders/result"})]
posted.clear()
checks.append(("the next start: nothing left to send", orders.resend_unreported(log=lambda m: None), []))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
