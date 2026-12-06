"""Each uploaded row found again by its own key, not the origin table (owner, 2026-12-06: "isn't the data enough of time,
item, seller, pc, packet data enough to be one of one. if you upload the exact same data don't you just overwrite the
last one and its fine?"): central_server.own_keys fills the keys in from origin once and drops it; a row sent again is
overwritten, never stored twice. Temp folder.

    python tests/test_own_keys.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

checks = []
db = cs.open_db()
# a database from before: rows without their keys, and origin mapping them
db.executescript("""
    CREATE TABLE origin (machine TEXT NOT NULL, tbl TEXT NOT NULL, local_id INTEGER NOT NULL, central_id INTEGER NOT NULL,
                         PRIMARY KEY (machine, tbl, local_id));
    INSERT INTO crawls (id, started_at, channel, room) VALUES (10, '2026-12-06T01:00:00Z', 5, 3);
    INSERT INTO scans (id, scanned_at, channel, room, seller, crawl_id) VALUES (20, '2026-12-06T01:00:05Z', 5, 3, 'S', 10);
    INSERT INTO crawl_shops (crawl_id, x, y, outcome, scan_id) VALUES (10, 1, 2, 'logged', 20);
    INSERT INTO channel_log (id, at, event, channel) VALUES (30, '2026-12-06T01:00:00Z', 'read', 5);
    INSERT INTO origin VALUES ('pc', 'crawls', 7, 10), ('pc', 'scans', 8, 20), ('pc', 'channel_log', 9, 30),
                              ('pc', 'crawl_shops', 4, 1), ('pc', 'listings', 99, 1);
    UPDATE scans SET machine = NULL;
""")
cs.own_keys(db)
db.commit()
checks.append(("own_keys: each row's machine and own id filled in from origin, origin dropped",
               (db.execute("SELECT machine, local_id FROM crawls").fetchone(), db.execute("SELECT machine, local_id FROM scans").fetchone(),
                db.execute("SELECT machine, local_id FROM channel_log").fetchone(), db.execute("SELECT local_id FROM crawl_shops").fetchone(),
                db.execute("SELECT count(*) FROM sqlite_master WHERE name = 'origin'").fetchone()[0]),
               (("pc", 7), ("pc", 8), ("pc", 9), (4,), 0)))
cs.own_keys(db)
checks.append(("...run again (every start): nothing changes", db.execute("SELECT machine, local_id FROM scans").fetchone(), ("pc", 8)))

cs.DB = db
scan = {"id": 8, "scanned_at": "2026-12-06T01:00:05Z", "channel": 5, "room": 3, "seller": "S", "crawl_id": 7}
lst = [{"id": 1, "scan_id": 8, "position": 0, "item_name": "x", "item_id": 2040804, "quantity": 3, "bundle_size": 1, "price": 50, "sold": 0},
       {"id": 2, "scan_id": 8, "position": 1, "item_name": "y", "item_id": 2040805, "quantity": 1, "bundle_size": 1, "price": 70, "sold": 0}]
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": scan, "listings": lst}]})
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": scan, "listings": lst}]})
checks.append(("a scan sent twice (an upload timed out after the server kept it): one scan, its quotes once each",
               (db.execute("SELECT count(*) FROM scans").fetchone()[0], db.execute("SELECT count(*) FROM listings").fetchone()[0]), (1, 2)))
lst2 = [dict(lst[0], quantity=2)]
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": scan, "listings": lst2}]})
checks.append(("...sent again changed (slot 0 now 2 left, slot 1 gone): overwritten in place, the gone one deleted",
               db.execute("SELECT position, quantity FROM listings").fetchall(), [(0, 2)]))
cs.ingest({"machine": "other", "table": "scans", "rows": [{"scan": dict(scan, crawl_id=None), "listings": lst2}]})
checks.append(("another PC's scan with the same row id: its own row", db.execute("SELECT count(*) FROM scans").fetchone()[0], 2))
cs.ingest({"machine": "pc", "table": "crawl_shops", "rows": [{"rowid": 4, "crawl_id": 7, "x": 1, "y": 2, "outcome": "full", "scan_id": None}]})
checks.append(("a shop-per-room sent again: overwritten by its room visit and own id", db.execute(
    "SELECT count(*), max(outcome) FROM crawl_shops").fetchone(), (1, "full")))
cs.delete_rows({"machine": "pc", "table": "crawl_shops", "ids": [4]})
checks.append(("...deleted on the PC: deleted here (found by its machine's room visits)", db.execute("SELECT count(*) FROM crawl_shops").fetchone()[0], 0))
cs.delete_rows({"machine": "pc", "table": "scans", "ids": [8]})
checks.append(("a scan deleted on the PC: gone here with its quotes; the other PC's kept",
               (db.execute("SELECT machine FROM scans").fetchall(), db.execute("SELECT count(*) FROM listings").fetchone()[0]),
               ([("other",)], 1)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
