"""Records that serve only the live processes kept LIVE_KEEP_H (owner, 2026-12-06: "lets make records that only server live
processes saved for just 24 hours"): central_server.trim_live deletes room visits with their shops found, PC and
channel log lines older than that; quotes, sales and their shop reads stay; a PC's last log line stays; the hourly
refresh's change log isn't told; a shop read sent again that points at a trimmed room visit is taken without it.

    python tests/test_live_trim.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import time

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402
import sales  # noqa: E402

cs.DB = db = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
checks = []
iso = lambda h: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - h * 3600))  # noqa: E731
cs.ingest({"machine": "pc", "table": "crawls", "rows": [
    {"id": 1, "started_at": iso(30), "finished_at": iso(30), "channel": 5, "room": 3},
    {"id": 2, "started_at": iso(2), "finished_at": iso(2), "channel": 5, "room": 3}]})
cs.ingest({"machine": "pc", "table": "crawl_shops", "rows": [
    {"rowid": 1, "crawl_id": 1, "x": 1, "y": 1, "outcome": "logged"}, {"rowid": 2, "crawl_id": 2, "x": 1, "y": 1, "outcome": "logged"}]})
old_scan = {"id": 1, "scanned_at": iso(30), "channel": 5, "room": 3, "seller": "S", "crawl_id": 1, "seller_id": 7, "shop_id": 9}
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": old_scan, "listings": [
    {"id": 1, "scan_id": 1, "position": 0, "item_name": "x", "item_id": 2040804, "quantity": 3, "bundle_size": 1, "price": 50, "sold": 0}]}]})
db.execute("INSERT INTO pc_log (machine, at, line) VALUES ('pc', ?, 'old'), ('pc', ?, 'new'), ('resting', ?, 'its last line')",
           (iso(30), iso(1), iso(40)))
db.execute("INSERT INTO channel_log (at, event, channel, machine, local_id) VALUES (?, 'read', 5, 'pc', 1), (?, 'read', 5, 'pc', 2)",
           (iso(30), iso(1)))
db.commit()
fp = db.execute("SELECT count(*) FROM fp_changes").fetchone()[0]
gone = cs.trim_live()
count = lambda t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: E731
checks.append(("24 h: the 30-hour-old room visit and its shop found deleted, the 2-hour-old one kept",
               (count("crawls"), count("crawl_shops"), gone["room visits"], gone["shops found"]), (1, 1, 1, 1)))
checks.append(("...the quote and the shop read it belongs to kept (kept for good)", (count("scans"), count("listings")), (1, 1)))
checks.append(("...PC log: the old line gone, the new one kept, a resting PC's last line kept (the PCs tab lists it)",
               sorted(db.execute("SELECT machine, line FROM pc_log").fetchall()), [("pc", "new"), ("resting", "its last line")]))
checks.append(("...channel log: the old line gone", count("channel_log"), 1))
checks.append(("...the hourly refresh's change log not told; its triggers back",
               (count("fp_changes") == fp, {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
                >= {"fp_crawls_ins", "fp_crawls_del", "fp_scans_ins"}), (True, True)))
checks.append(("...how far the PC's room visits were trimmed, noted", db.execute("SELECT machine, tbl, upto FROM trimmed").fetchall(),
               [("pc", "crawls", 1)]))
try:
    cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": dict(old_scan, seller="s"), "listings": [
        {"id": 1, "scan_id": 1, "position": 0, "item_name": "x", "item_id": 2040804, "quantity": 2, "bundle_size": 1, "price": 50, "sold": 0}]}]})
    refused = None
except ValueError as e:
    refused = str(e)
checks.append(("the old shop read sent again (changed), pointing at the trimmed room visit: taken, without it",
               (refused, db.execute("SELECT crawl_id FROM scans").fetchone()[0], db.execute("SELECT quantity FROM listings").fetchone()[0]),
               (None, None, 2)))
cs.ingest({"machine": "pc", "table": "crawl_shops", "rows": [{"rowid": 1, "crawl_id": 1, "x": 1, "y": 1, "outcome": "full"}]})
checks.append(("...a shop found sent again for the trimmed visit: not kept, not refused", count("crawl_shops"), 1))
cs.ingest({"machine": "pc", "table": "crawls", "rows": [{"id": 3, "started_at": iso(0.1), "channel": 6, "room": 1}]})
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": dict(old_scan, id=2, scanned_at=iso(0.1), crawl_id=3), "listings": []}]})
checks.append(("a new visit and its read: linked as always", db.execute(
    "SELECT c.channel FROM scans s JOIN crawls c ON c.id = s.crawl_id WHERE s.local_id = 2").fetchone(), (6,)))
try:
    cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": dict(old_scan, id=4, scanned_at=iso(0.1), crawl_id=9), "listings": []}]})
    refused = None
except ValueError as e:
    refused = str(e)
checks.append(("a read of a visit not here yet (newer than the trim): still refused till it arrives",
               refused, "scans.crawl_id = 9: pc's crawls row 9 hasn't arrived yet"))
checks.append(("coverage reads the last hour", round(cs.COVERAGE_H), 1))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
