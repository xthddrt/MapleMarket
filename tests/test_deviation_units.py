"""export_deviation.build: one shop's slots of an item at the same price each, in one visit, are one offer with their units
together; the same offer read again later stays as first seen; another price is another offer (owner, 2026-11-16: "i dont
see a quantity next to the offer"). The window's sales are rows too, marked sold, at the price and units they sold at,
ours left out (owner, 2026-11-26: "all sold including what we haven't seen before"). Offline: a tiny database and Fair tab.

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
dbp = os.path.join(tmp, "c.db")
db = sqlite3.connect(dbp)
db.executescript("""
CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at, machine, seller);
CREATE TABLE listings (scan_id, item_id, item_name, price, bundle_size, quantity, sold, expires_at, listed_quantity);
CREATE TABLE nx_trade_reads (item_id, untradable);
CREATE TABLE game_items (item_id, name);
CREATE TABLE sales (id INTEGER PRIMARY KEY, item_id, seen_at, scan_id, seller, item_name, unit_price, bundle_size, quantity, expires_at);
INSERT INTO scans VALUES (1, '2026-11-16T05:00:00-06:00', 'linux2', 'Bob'), (2, '2026-11-16T06:00:00-06:00', 'linux2', 'Bob');
-- visit 1: two slots at 1,000 each (5 + 3), one at 900 (2); visit 2: the 1,000 offer again (7)
INSERT INTO listings VALUES (1, 7, 'Scroll', 1000, 1, 5, 0, NULL, NULL), (1, 7, 'Scroll', 1000, 1, 3, 0, NULL, NULL),
                            (1, 7, 'Scroll', 900, 1, 2, 0, NULL, NULL), (2, 7, 'Scroll', 1000, 1, 7, 0, NULL, NULL);
""")
db.executemany("INSERT INTO sales (item_id, seen_at) VALUES (7, ?)", [(f"2026-11-15T{h:02d}:00:00-06:00",) for h in range(10)])   # (MIN_SALES)
# visit 2 saw two sales: Ann's 4 units in bundles of 2 at 1,600 a bundle (800 each), never seen listed, and one of ours
db.executemany("INSERT INTO sales (item_id, seen_at, scan_id, seller, item_name, unit_price, bundle_size, quantity) VALUES (7, ?, 2, ?, 'Scroll', ?, ?, ?)",
               [("2026-11-16T06:00:00-06:00", "Ann", 1600, 2, 4), ("2026-11-16T06:00:00-06:00", "Thrifty", 500, 1, 1)])
db.commit()
os.makedirs(os.path.join(tmp, "fair"))
json.dump({"items": [{"key": "7", "fair": 2000, "sigma_pct": 25.9, "sales": 50, "sales_24h": 3}]},
          open(os.path.join(tmp, "fair", "items.json"), "w"))
saved = ED.trade_items.buy_ids, ED.stackable, ED.FAIR
ED.trade_items.buy_ids, ED.stackable, ED.FAIR = lambda db: {7: "stat scroll"}, lambda db: {7}, os.path.join(tmp, "fair")
try:
    out = ED.build(dbp, hours=24)
finally:
    ED.trade_items.buy_ids, ED.stackable, ED.FAIR = saved
rows = [dict(zip(out["cols"], r)) for r in out["rows"]]
got = sorted((r["price"], r["units"]) for r in rows if not r["sold"])
want = [(900, 2), (1000, 8)]
bad = int(got != want)
print(("ok  " if not bad else "FAIL"), "two offers: 900 x 2, and 1,000 x 8 (5 + 3 in one visit; the later visit's 7 not added)",
      "" if not bad else f"(got {got})")
got = [(r["price"], r["units"], r["fair"]) for r in rows if r["sold"]], (out["meta"]["n"], out["meta"]["n_sold"])
want = [(800, 4, 2000)], (2, 1)
bad += got != want
print(("ok  " if got == want else "FAIL"), "one sold row: Ann's 4 units at 800 each (ours left out); the meta counts offers and sales apart",
      "" if got == want else f"(got {got})")
print("FAILURES:", bad)
