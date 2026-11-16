"""export_deviation.build: one shop's slots of an item at the same price each, in one visit, are one offer with their units
together; the same offer read again later stays as first seen; another price is another offer (owner, 2026-11-16: "i dont
see a quantity next to the offer"). Offline: a tiny database and feed.

    .venv/bin/python tests/test_deviation_units.py      ends with FAILURES: n
"""
import json
import os
import sqlite3
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "research", "optimize"))
import export_deviation as ED  # noqa: E402

tmp = tempfile.mkdtemp()
dbp, feedp = os.path.join(tmp, "c.db"), os.path.join(tmp, "feed.json")
db = sqlite3.connect(dbp)
db.executescript("""
CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at, machine, seller);
CREATE TABLE listings (scan_id, item_id, item_name, price, bundle_size, quantity, sold, expires_at, listed_quantity);
CREATE TABLE nx_trade_reads (item_id, untradable);
CREATE TABLE game_items (item_id, name);
INSERT INTO scans VALUES (1, '2026-11-16T05:00:00-06:00', 'linux2', 'Bob'), (2, '2026-11-16T06:00:00-06:00', 'linux2', 'Bob');
-- visit 1: two slots at 1,000 each (5 + 3), one at 900 (2); visit 2: the 1,000 offer again (7)
INSERT INTO listings VALUES (1, 7, 'Scroll', 1000, 1, 5, 0, NULL, NULL), (1, 7, 'Scroll', 1000, 1, 3, 0, NULL, NULL),
                            (1, 7, 'Scroll', 900, 1, 2, 0, NULL, NULL), (2, 7, 'Scroll', 1000, 1, 7, 0, NULL, NULL);
""")
db.commit()
json.dump({"items": [{"item_id": 7, "kind": "stackable", "fair": 2000, "sigma_log10": 0.1, "n_sales": 50,
                      "sales_24h": 3}]}, open(feedp, "w"))
saved = ED.trade_items.buy_ids
ED.trade_items.buy_ids = lambda db: {7: "stat scroll"}
try:
    out = ED.build(dbp, feedp, hours=24)
finally:
    ED.trade_items.buy_ids = saved
rows = [dict(zip(out["cols"], r)) for r in out["rows"]]
got = sorted((r["price"], r["units"]) for r in rows)
want = [(900, 2), (1000, 8)]
bad = int(got != want)
print(("ok  " if not bad else "FAIL"), "two offers: 900 x 2, and 1,000 x 8 (5 + 3 in one visit; the later visit's 7 not added)",
      "" if not bad else f"(got {got})")
print("FAILURES:", bad)
