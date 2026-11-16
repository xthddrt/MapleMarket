"""Shops read by any PC aren't opened again by another (owner, 2026-11-15: "they all share the same database and save time
not rescraping previously scrapped data"): central_server.known_shops answers from every PC's readings, and
room_crawler.known_shops takes this PC's own and then the server's; without the server, this PC's own only.
Temp folder, no game, no network. Prints each case and ends with "FAILURES: n"."""
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_known_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import room_crawler as rc  # noqa: E402
import sync_client  # noqa: E402

checks = []
cs.DB = cs.open_db()
db = sqlite3.connect(os.environ["MARKET_DB"])
rows = [  # channel, seller_id, shop_id, source, complete, excluded, sign_x, hours ago, machine
    (8, 100, 5, "server", 1, None, 300, 2, "linux"),     # read 2 h ago by the :5 PC
    (8, 101, 7, "server", 1, None, 400, 30, "linux"),    # 30 h ago: too old
    (8, 102, 9, None, 1, None, 500, 1, "linux"),         # from the screen: no seller/shop number to trust
    (9, 103, 4, "server", 1, None, 600, 1, "linux"),     # another channel
    (8, 104, 3, "server", 0, None, 700, 1, "linux"),     # incomplete
]
for ch, seller, shop, src, complete, excl, x, ago, machine in rows:
    db.execute("INSERT INTO scans (scanned_at, channel, room, seller, source, seller_id, shop_id, complete, excluded, "
               "sign_x, sign_y, machine) VALUES (datetime('now', ?), ?, 1, 's', ?, ?, ?, ?, ?, ?, 50, ?)",
               (f"-{ago} hours", ch, src, seller, shop, complete, excl, x, machine))
db.commit()
got = cs.known_shops(db, 8, [(100, 5), (101, 7), (102, 9), (103, 4), (104, 3), (100, 6)], 24)
checks.append(("server: only a complete server reading in the channel, within the hours, same shop number",
               sorted(got), ["100"]))
checks.append(("... with its spot, time and machine", (got["100"][0], got["100"][1], got["100"][3]), (300, 50, "linux")))

# the PC side: its own database first (here empty), then the server
local = sqlite3.connect(":memory:")
local.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, channel, seller_id, shop_id, source, excluded, complete, "
              "sign_x, sign_y, scanned_at)")
local.execute("INSERT INTO scans VALUES (1, 8, 200, 1, 'server', NULL, 1, 10, 20, datetime('now', '-1 hours'))")
view = {100: {"shop_id": 5}, 200: {"shop_id": 1}, 300: {"shop_id": 2}}
asked = []
saved = (sync_client.configured, sync_client.load_config, sync_client.get)
try:
    sync_client.configured, sync_client.load_config = (lambda: True), (lambda: {})
    sync_client.get = lambda cfg, path, timeout=120: (asked.append(path),
                                                      {"known": cs.known_shops(db, 8, [(100, 5), (300, 2)], 24)})[1]
    out = rc.known_shops(local, 8, view, log=lambda *a: None)
    checks.append(("PC: its own reading (200) and another PC's (100); 300 unread by anyone", sorted(out), [100, 200]))
    checks.append(("... the server is asked only about the shops this PC hasn't read", asked,
                   ["/api/known_shops?channel=8&hours=24&shops=100:5,300:2"]))
    def down(*a, **k):
        raise OSError("down")
    sync_client.get = down
    checks.append(("the server out of reach: this PC's own readings only", sorted(rc.known_shops(local, 8, view,
                                                                                             log=lambda *a: None)), [200]))
finally:
    sync_client.configured, sync_client.load_config, sync_client.get = saved

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want}")
print("FAILURES:", bad)
