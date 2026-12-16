"""Our own stores' sales, every one, in the market's (owner, 2026-12-16; OWNER_DECISIONS 255): own_sales puts a ledger's
sales in as reads of our store (new ones only, the same key in the file and in a report), sales.record_for_scan works
each out as a sale, a scraper's read of our store from the ledger's first sale on is no sale (central_server.our_units)
and own_sales.again leaves those reads to be worked out again. A throwaway central database; ends with "FAILURES: n".

    python tests/test_own_sales.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import own_sales              # noqa: E402
import sales                  # noqa: E402

cs.DB = db = cs.open_db()
db.execute("CREATE TABLE IF NOT EXISTS game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
           "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER)")
db.executemany("INSERT INTO game_items (item_id, name, category, is_cash) VALUES (?, ?, ?, 0)",
               [(2040002, "Hat Accuracy Scroll: Greater", "Use"), (1051016, "Dark Avenger", "Equip")])
STATS = '{"STR": 3}'


def read(seller, at, rows, seller_id=None, shop_id=None):
    """A scraper's read: rows (item id, listed, left, price, serial, stats). Its id."""
    sid = db.execute("INSERT INTO scans (scanned_at, started_at, seller, channel, room, complete, source, machine, seller_id, "
                     "shop_id) VALUES (?, ?, ?, 1, 2, 1, 'server', 'desk1', ?, ?)", (at, at, seller, seller_id, shop_id)).lastrowid
    for i, (iid, listed, left, price, serial, stats) in enumerate(rows):
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked, stats, "
                   "item_id, price_checked, item_id_checked, listed_quantity, serial) VALUES (?,?,'x',?,1,?,?,1,?,?,1,1,?,?)",
                   (sid, i, left, price, int(left == 0), stats, iid, listed, serial))
    return sid


def work(sid):
    evs = sales.record_for_scan(db, sid)
    db.commit()
    return evs


checks = []
# a stranger's shop had the armour (its stats) before we bought it
read("Kim", "2026-12-07T00:00:00-06:00", [(1051016, 1, 1, 50000, "68f0c7926a000000", STATS)])
LEDGER = [
    {"buyer": "a", "slot": 1, "item_id": 2040002, "units": 5, "paid": 9995, "fee": 299, "at": "2026-12-07T01:00:00-06:00", "name": "Hat Accuracy Scroll: Greater"},
    {"buyer": "b", "slot": 1, "item_id": 2040002, "units": 1, "paid": 1999, "fee": 59, "at": "2026-12-07T01:00:00-06:00", "name": "Hat Accuracy Scroll: Greater"},
    {"buyer": "c", "slot": 2, "item_id": 1051016, "units": 1, "paid": 69499, "fee": 2084, "at": "2026-12-07T01:14:15-06:00", "name": "Dark Avenger",
     "serial": "68f0c7926a"},
]
# a copy sold without a serial (the ledgers' older lines): the stats of our store's listing at its price, read by a scraper
read("Brahma", "2026-12-06T12:00:00-06:00", [(1051016, 1, 1, 70000, None, '{"DEX": 2}')])
LEDGER.append({"buyer": "d", "slot": 3, "item_id": 1051016, "units": 1, "paid": 70000, "at": "2026-12-07T01:20:00-06:00"})
checks.append(("the ledger's 4 sales in; again: none; a report with the last two (the same keys): none",
               (own_sales.add(db, "Brahma", LEDGER), own_sales.add(db, "Brahma", LEDGER), own_sales.add(db, "Brahma", LEDGER[1:])),
               (4, 0, 0)))
db.commit()
own = [i for (i,) in db.execute("SELECT id FROM scans WHERE source = 'own' ORDER BY id")]
for i in own:
    work(i)
got = sorted(db.execute("SELECT seller, kind, quantity, unit_price, bundle_size, mesos, item_id, stats IS NOT NULL, seen_at FROM sales "
                        "WHERE scan_id IN (%s)" % ",".join(map(str, own))).fetchall(), key=lambda r: (r[8], r[2]))
checks.append(("each a sale of our store: units, the price each, at its time; the armour with its stats as read before",
               got, [("Brahma", "sold_on_first_sight", 1, 1999, 1, 1999, 2040002, 0, "2026-12-07T01:00:00-06:00"),
                     ("Brahma", "sold_on_first_sight", 5, 1999, 1, 9995, 2040002, 0, "2026-12-07T01:00:00-06:00"),
                     ("Brahma", "sold_on_first_sight", 1, 69499, 1, 69499, 1051016, 1, "2026-12-07T01:14:15-06:00"),
                     ("Brahma", "sold_on_first_sight", 1, 70000, 1, 70000, 1051016, 1, "2026-12-07T01:20:00-06:00")]))
checks.append(("...the one without a serial: our listing's stats at its price",
               db.execute("SELECT stats FROM sales WHERE unit_price = 70000 AND scan_id IN (%s)" % ",".join(map(str, own))).fetchone()[0],
               '{"DEX": 2}'))
checks.append(("no machine on our reads (the PCs tab's dots), nothing left for the server to work out",
               db.execute("SELECT COUNT(*) FROM scans WHERE source = 'own' AND (machine IS NOT NULL OR session_note IS NULL)").fetchone()[0], 0))

# a scraper's reads of our store: before our ledger's first sale a sale as before; after it none (the ledger has it);
# a stranger's the same time a sale
before = read("brahma", "2026-12-06T23:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 5, 6)
after = read("Brahma", "2026-12-07T02:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 5, 7)
other = read("Kim", "2026-12-07T02:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 8, 9)
checks.append(("a scraper's read of our store: before the ledger 3 sold, after it none; a stranger's 3",
               [sum(e["quantity"] for e in work(s)) for s in (before, after, other)], [3, 0, 3]))
db.execute("UPDATE scans SET session_note = 'read'")
checks.append(("again: only our store's scraper read since the ledger's first sale waits to be worked out again",
               (own_sales.again(db), [i for (i,) in db.execute("SELECT id FROM scans WHERE session_note IS NULL")]), (1, [after])))

bad = 0
for name, got_, want_ in checks:
    ok = got_ == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want_}")
print("FAILURES:", bad)
