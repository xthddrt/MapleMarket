"""buyer.order_units: a buy-rule decline on our pricing feed where the order's own fair differs (the sending PC had a
newer feed) pulls the feed and checks the order once more (order 1521, 2026-12-05: Brahma's feed 17 min old declined a
Bandage Strip the scraper's newer feed bought). Offline: the check and the pull are faked.

    python tests/test_feed_recheck.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402

checks = []
DECLINE = (0, "declined by the buy rule here (the feed or M changed since it was sent?): margin 33,259 at 120,000")
saved = (buyer._order_units, buyer._pull_feed, buyer.sync_client.configured, dict(buyer._feed))
pulls = []
try:
    buyer.sync_client.configured = lambda: True
    buyer._feed["items"] = {1017015: {"fair": 162_912}}

    def pull():
        pulls.append(1)
        buyer._feed["items"] = {1017015: {"fair": 167_841}}

    buyer._pull_feed = pull
    buyer._order_units = lambda o: (1, "the rule buys it") if buyer._feed["items"][1017015]["fair"] > 165_000 else DECLINE
    order = {"item_id": 1017015, "price": 120_000, "bundle_size": 1, "fair": 167_841}
    checks.append(("declined on our older feed, the order's fair differs: pulled once, checked again, bought",
                   (buyer.order_units(order), len(pulls)), ((1, "the rule buys it"), 1)))
    pulls.clear()
    buyer._feed["items"] = {1017015: {"fair": 162_912}}
    checks.append(("the order's fair the same as ours: declined, no pull",
                   (buyer.order_units(dict(order, fair=162_912))[0], len(pulls)), (0, 0)))
    checks.append(("an order with no fair (older code): declined, no pull",
                   (buyer.order_units({k: v for k, v in order.items() if k != "fair"})[0], len(pulls)), (0, 0)))
    buyer._order_units = lambda o: (0, "a piece with fair 1,000, under 40,000: not worth a trip")
    checks.append(("another reason to decline: no pull", (buyer.order_units(order)[0], len(pulls)), (0, 0)))
    buyer._order_units = lambda o: DECLINE
    buyer._pull_feed = lambda: pulls.append(1)   # (the pull failed: the feed held stays)
    checks.append(("the pull fails: still declined, once", (buyer.order_units(order)[0], len(pulls)), (0, 1)))
finally:
    buyer._order_units, buyer._pull_feed, buyer.sync_client.configured = saved[:3]
    buyer._feed.clear()
    buyer._feed.update(saved[3])

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
