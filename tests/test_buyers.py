"""The Buyers tab (owner, 2026-12-02): buyers.py's own checks (flips matched to the oldest unit bought, holdings, the
result-text verdicts), buyer_report.py's (input seconds joined into stretches, no-trip verdicts), a report taken in and an
order judged into the tab's view on a scratch ops database, and the input log of game_io/linux.py kept to buyer
accounts. No game, no server. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buyers  # noqa: E402
import buyer_report  # noqa: E402

checks = []
for name, fn in (("buyers.selfcheck", buyers.selfcheck), ("buyer_report.selfcheck", buyer_report.selfcheck)):
    try:
        fn()
        checks.append((name, True, True))
    except AssertionError as e:
        checks.append((name, repr(e), True))

db = sqlite3.connect(os.path.join(tempfile.mkdtemp(), "ops.db"))
db.executescript("""
    CREATE TABLE buy_orders (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, machine TEXT, seen_at TEXT, channel INTEGER,
        room INTEGER, seller TEXT, title TEXT, slot INTEGER, item_id INTEGER, item_name TEXT, price INTEGER,
        bundle_size INTEGER, units INTEGER, buy_limit REAL, fair REAL, expected_profit REAL, status TEXT, claimed_by TEXT,
        claimed_at TEXT, result TEXT, done_at TEXT, serial TEXT, lows TEXT);
    CREATE TABLE traders (account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, mesos INTEGER, available INTEGER,
        in_game INTEGER, slots INTEGER, store_open INTEGER, held INTEGER, note TEXT);
    CREATE TABLE inventory (id INTEGER PRIMARY KEY, machine TEXT, taken_at TEXT, reason TEXT, mesos INTEGER, items TEXT,
        received_at TEXT);
""")
db.executescript(buyers.SCHEMA)
db.execute("INSERT INTO traders VALUES ('Brahma', 'pc1', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 5000, 1, 1, 18, 1, 0, NULL)")
db.execute("INSERT INTO buy_orders (id, created_at, seen_at, channel, room, seller, item_id, item_name, price, bundle_size, "
           "units, fair, expected_profit, status, claimed_by, claimed_at, result, done_at) VALUES (1, strftime('%Y-%m-%dT%H:"
           "%M:%SZ', 'now', '-1 hours'), NULL, 3, 4, 'S', 7, 'Scroll', 100, 1, 1, 500, 380, 'done', 'pc1', NULL, "
           "'not bought: sold before the click', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hours'))")
checks.append(("todo: the order without a verdict", [o["id"] for o in buyers.todo(db, "pc1", 24)["orders"]], [1]))
buyers.report(db, {"machine": "pc1", "account": "Brahma", "verdicts": [
    {"id": 1, "verdict": "sold_inside", "detail": "sold 2.0 s after we came in", "others": ["x"], "sold_after_s": 2.0}],
    "online": [[0, 4e9]], "active": [], "buys": [], "sales": []})
checks.append(("todo: judged, so left out", buyers.todo(db, "pc1", 24)["orders"], []))
v = buyers.view(db, 12, lambda i: None, lambda i: "stat scroll")
checks.append(("view: the verdict, the account and the loss by reason",
               (v["orders"][0]["verdict"], v["orders"][0]["account"], v["missed"], v["accounts"][0]["online_h"],
                v["accounts"][0]["status"]),
               ("sold_inside", "Brahma", {"sold_inside": [1, 380]}, 12.0, "in its store")))

src = open(os.path.join(ROOT, "game_io", "linux.py"), encoding="utf-8").read()
checks.append(("game_io/linux.py: inputs noted for buyer accounts only",
               'INPUTS = [0, bool(_CFG.get("trade_account")) and not _CFG.get("scrape_only")]' in src and
               "    if INPUTS[1]:\n        _note_input()" in src, True))

# a missed order's screenshots (buyer.miss_shot; owner, 2026-12-02: "when we are getting new error or missing trades we are
# taking screenshot for investigation"): the opening frame and the screen now, once an order, as failure shots
import time  # noqa: E402
import numpy as np  # noqa: E402
import buyer  # noqa: E402
import shop_reader as sr  # noqa: E402
shots = tempfile.mkdtemp()
grab, cpath = sr.grab, sr.capture_path
sr.grab = lambda hwnd: np.zeros((4, 4, 3), np.uint8)
sr.capture_path = lambda kind, what=None, **k: os.path.join(shots, f"{kind}_{what}.png")
try:
    buyer.miss_shot(1, 801, "not bought: sold before the click", (np.ones((4, 4, 3), np.uint8),))
    buyer.miss_shot(1, 801, "again")
    for _ in range(50):
        if len(os.listdir(shots)) >= 2:
            break
        time.sleep(0.05)
    time.sleep(0.2)
    checks.append(("miss_shot: the opening frame and the screen now, once an order, named for the order",
                   sorted(os.listdir(shots)), ["failed_order801_1_not bought: sold before the click.png",
                                               "failed_order801_2_not bought: sold before the click.png"]))
finally:
    sr.grab, sr.capture_path = grab, cpath
src = open(os.path.join(ROOT, "buyer.py"), encoding="utf-8").read()
checks.append(("buy_order_now: a miss is shot with its opening frame",
               'miss_shot(hwnd, order["id"], rec["outcome"], (trace.first if trace else None,))' in src, True))
src = open(os.path.join(ROOT, "room_mover.py"), encoding="utf-8").read()
checks.append(("_serve_orders: every order not bought is shot as its trip ends",
               'buyer.miss_shot(hwnd, o["id"], results.get(o["id"]) or "no result")' in src, True))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f" | got {got!r} want {want!r}"))
print(f"FAILURES: {fails}")
