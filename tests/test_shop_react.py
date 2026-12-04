"""A buy trip's reaction to a shop opening starts at the server's item list, while the window draws (owner, 2026-12-04:
"buy from shops packet list"): room_crawler.shop_answer reacts, then waits for the window; buy_in_shop doesn't react
again for that visit. Off a buy trip, nothing changes. Offline.

    python tests/test_shop_react.py      ends with FAILURES: n
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop  # noqa: E402
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks, calls = [], []


class Feed:
    visits_seen = True

    def fresh(self):
        return True

    def visit_since(self, since, wait_s):
        return True

    def opened_since(self, since, wait_s):
        return True


saved = (packet_shop.FEED, rc.wait_for_shop, sr.react, sr.RUSH, sr.FAST)
try:
    packet_shop.FEED = Feed()
    rc.wait_for_shop = lambda hwnd, open_=True, timeout=3.0, **k: calls.append("window") or (100, 100)
    sr.react = lambda: calls.append("react")
    sr.RUSH, sr.FAST = True, False
    t0 = time.time()
    rc.REACTED_AT[0] = 0.0
    got = rc.shop_answer(None, t0)
    checks.append(("buy trip, the server says opened: react first, then the window; the visit marked reacted",
                   (got, list(calls), rc.REACTED_AT[0] >= t0), ((100, 100), ["react", "window"], True)))
    calls.clear()
    sr.RUSH = False
    rc.REACTED_AT[0] = 0.0
    got = rc.shop_answer(None, time.time())
    checks.append(("not a buy trip: the window waited for, no reaction there", (got, list(calls), rc.REACTED_AT[0]),
                   ((100, 100), ["window"], 0.0)))
    src = open(rc.__file__, encoding="utf-8").read()
    checks.append(("buy_in_shop reacts only when shop_answer hasn't for this visit",
                   "if REACTED_AT[0] < t0:   # (made already from the server's list" in src, True))
finally:
    packet_shop.FEED, rc.wait_for_shop, sr.react, sr.RUSH, sr.FAST = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
