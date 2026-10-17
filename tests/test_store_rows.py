"""The store's sales tracker (store.record_store_rows, owner 2026-10-17): what it writes and sends, that it never
raises, and that the latest-stock lookups (central_server) skip its records. No game, no network.
Prints each case and ends with "FAILURES: n"."""
import json
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import store  # noqa: E402
import buyer  # noqa: E402
import sync_client  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


TMP = tempfile.mkdtemp(prefix="store_rows_")
store.STORE_ROWS_LOG = os.path.join(TMP, "store_rows.jsonl")
store.store_location = lambda: (14, 10)
store.item_id_of_row = lambda name, price=None, feed=None, held=None: {"Cape LUK Scroll: Interm...": 2041021,
                                                                     "Angel Halo": 1002001}.get(name)
buyer.feed = lambda: {2041021: {"fair": 240_000}, 1002001: {"fair": 160_000}}
sync_client.load_config = lambda *a, **k: {"machine": "desk1"}
sent = []
sync_client.post = lambda cfg, path, rec, timeout=30: sent.append((path, rec))
rows = [{"item_name": "Cape LUK Scroll: Interm...", "quantity": 2, "price": 221_999, "sold": False, "bundle_size": 1},
        {"item_name": "Angel Halo", "quantity": 0, "price": 149_999, "sold": True, "bundle_size": 1},
        {"item_name": "Unknown thing", "quantity": 1, "price": 5_000, "sold": False, "bundle_size": 1}]
store.record_store_rows(rows, "hourly check", log=lambda *a: None)
rec = json.loads(open(store.STORE_ROWS_LOG, encoding="utf-8").read().splitlines()[-1])
check("written: reason 'store rows (...)', the store's place, each row", (rec["reason"], rec["where"], len(rec["items"])),
      ("store rows (hourly check)", [14, 10], 3))
check("a row: item id, units left, sold flag, price, the feed's fair",
      [(i["item_id"], i["units"], i["sold"], i["price"], i["fair"]) for i in rec["items"]],
      [(2041021, 2, False, 221_999, 240_000), (1002001, 0, True, 149_999, 160_000), (None, 1, False, 5_000, None)])
check("sent to the server as a stock record", (sent[-1][0], sent[-1][1]["reason"]), ("/api/inventory", "store rows (hourly check)"))
sync_client.post = lambda *a, **k: (_ for _ in ()).throw(OSError("down"))
said = []
store.record_store_rows(rows, "opened", log=said.append)
check("server down: still written locally, said once, no exception",
      (len(open(store.STORE_ROWS_LOG, encoding="utf-8").read().splitlines()), any("not sent" in s for s in said)), (2, True))
buyer.feed = lambda: (_ for _ in ()).throw(RuntimeError("no feed"))
said.clear()
store.record_store_rows(rows, "opened", log=said.append)
check("anything failing: no exception, said", any("not recorded" in s for s in said), True)

# the server's latest-stock lookups skip 'store rows' records (the same WHERE clause as central_server)
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE inventory (id INTEGER PRIMARY KEY, machine TEXT, taken_at TEXT, reason TEXT, mesos INT, items TEXT)")
db.execute("INSERT INTO inventory (machine, reason, items) VALUES ('desk1', 'store opening (before listing)', '[\"bag\"]')")
db.execute("INSERT INTO inventory (machine, reason, items) VALUES ('desk1', 'store rows (hourly check)', '[\"rows\"]')")
src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read()
check("central_server: all three latest-stock lookups carry the skip",
      src.count("(reason IS NULL OR reason NOT LIKE 'store rows%')"), 3)
got = db.execute("SELECT items FROM inventory WHERE machine = 'desk1' AND (reason IS NULL OR reason NOT LIKE 'store rows%') "
                 "ORDER BY id DESC LIMIT 1").fetchone()[0]
check("the latest stock is the last full record, not the store rows", got, '["bag"]')

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + f"{name}: {got!r}" + ("" if ok else f" (want {want!r})"))
print(f"FAILURES: {fails}")
