"""Our own stores' sales, every one, in the market's (owner, 2026-12-16; OWNER_DECISIONS 255): own_sales puts a ledger's
sales in as reads of our store (new ones only, the same key in the file and in a report), sales.record_for_scan works
each out as a sale; a sale both our ledger and a scraper's read have counts once, by the copy in first (own_sales.counted;
OWNER_DECISIONS 263); own_sales.again leaves a scraper's reads of our stores to be worked out again. A throwaway central database; ends with "FAILURES: n".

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

# a scraper's reads of our store: before our ledger's first sale a sale as before; after it none (the ledger has those 3
# of its 6); a stranger's the same time a sale
before = read("brahma", "2026-12-06T23:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 5, 6)
after = read("Brahma", "2026-12-07T02:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 5, 7)
other = read("Kim", "2026-12-07T02:00:00-06:00", [(2040002, 3, 0, 1999, None, None)], 8, 9)
checks.append(("a scraper's read of our store: before the ledger 3 sold, after it none; a stranger's 3",
               [sum(e["quantity"] for e in work(s)) for s in (before, after, other)], [3, 0, 3]))
db.execute("UPDATE scans SET session_note = 'read'")
checks.append(("again: only our store's scraper read since the ledger's first sale waits to be worked out again",
               (own_sales.again(db), [i for (i,) in db.execute("SELECT id FROM scans WHERE session_note IS NULL")]), (1, [after])))

# each sale of ours once, by the copy in first (owner, 2026-12-16: "if scraped then ignore. if not then included")
ITEM, DAY = 2040002, "2026-12-09T"


def sold(at, units, slot=1, each=5000, serial=None, item=ITEM):
    """A sale of our ledger's put in: its read's id."""
    s = {"buyer": f"{at}{slot}{serial}", "slot": slot, "item_id": item, "units": units, "paid": units * each, "at": f"{DAY}{at}-06:00"}
    assert own_sales.add(db, "Brahma", [{**s, "serial": serial} if serial else s]) == 1
    return db.execute("SELECT MAX(id) FROM scans").fetchone()[0]


def shop(at, shop_id, *rows, item=ITEM, each=5000):
    """A scraper's read of our store: rows (put up with, left)."""
    return read("Brahma", f"{DAY}{at}-06:00", [(item, n, left, each, None, None) for n, left in rows], 5, shop_id)


def fresh():
    for t in ("sales", "listings", "scans"):
        db.execute(f"DELETE FROM {t}")


def counts(*ids):
    """What the sales hold of each read, every one worked out in this order first."""
    for i in ids:
        work(i)
    return [db.execute("SELECT COALESCE(SUM(quantity), 0) FROM sales WHERE scan_id = ?", (i,)).fetchone()[0] for i in ids]


fresh()
checks.append(("sold, then scraped: the ledger's counts, the scraper's copy not",
               counts(sold("10:00:00", 2), shop("10:05:00", 50, (5, 3))), [2, 0]))
fresh()
checks.append(("scraped, then the ledger's comes in: already there, ignored; a sale after that read is included",
               counts(shop("10:05:00", 50, (5, 3)), sold("10:00:00", 2), sold("10:09:00", 1)), [2, 0, 1]))
checks.append(("...and the next read of that opening: its 3 sold, nothing new of the ledger's",
               (counts(shop("10:20:00", 50, (5, 2))), db.execute("SELECT SUM(quantity) FROM sales").fetchone()[0]), ([2], 3)))
fresh()
checks.append(("one slot sold in two goes, one of them in by the ledger: the scraper's adds the other one only, "
               "and the ledger's late copy of it is ignored",
               counts(sold("10:00:00", 2), shop("10:05:00", 50, (5, 2)), sold("10:02:00", 1)), [2, 1, 0]))
fresh()
checks.append(("two slots of one item at one price, both scraped: each of the ledger's two ignored, a third one isn't",
               counts(shop("10:05:00", 50, (1, 0), (1, 0)), sold("10:00:00", 1, 0), sold("10:01:00", 1, 1), sold("10:02:00", 1, 2)), [2, 0, 0, 1]))
fresh()
a, b = sold("10:00:00", 1), sold("11:00:00", 1)
shop("10:30:00", 50, (1, 1))
checks.append(("another opening, another price, another item: its own sale",
               counts(a, shop("10:05:00", 49, (1, 0)), shop("11:10:00", 51, (1, 0)), b, shop("11:20:00", 52, (1, 0), each=6000),
                      shop("11:30:00", 53, (1, 0), item=1051016)), [1, 0, 1, 0, 1, 1]))
before_ = db.execute("SELECT SUM(quantity) FROM sales").fetchone()[0]
sales.rebuild(db)
checks.append(("...all worked out again: as many", db.execute("SELECT SUM(quantity) FROM sales").fetchone()[0], before_))
STAR = 2070008   # (a star set sold out has no listed_quantity in a scraper's read)
for late in (False, True):
    fresh()
    first = [sold("10:00:00", 1, 1, 149999, item=STAR)]
    star = read("Brahma", f"{DAY}10:05:00-06:00", [(STAR, None, 0, 149999, None, None)] * 3 + [(STAR, None, 1, 149999, None, None)], 5, 50)
    more = [sold(f"10:0{i}:00", 1, 1 + i, 149999, item=STAR) for i in (1, 2)]
    checks.append((f"three star sets sold, {'the scraper first' if late else 'one of them in by the ledger, then the scraper'}: 3 in all",
                   counts(star, *first, *more) if late else counts(*first, star, *more), [3, 0, 0, 0] if late else [1, 2, 0, 0]))
checks.append(("...uncounted has the star slots too: none while the scraper's count", len(own_sales.uncounted(db, ("Brahma",))[0]), 0))
fresh()
counts(*[sold(f"10:0{i}:00", 1, i, 149999, item=STAR) for i in range(3)],
       read("Brahma", f"{DAY}10:05:00-06:00", [(STAR, None, 0, 149999, None, None)] * 3, 5, 50))
checks.append(("...and the three once the ledger's count", sorted(k[1] for k in own_sales.uncounted(db, ("Brahma",))[0]),
               ["5|50|0", "5|50|1", "5|50|2"]))
fresh()
one = [sold("10:00:00", 1), shop("10:05:00", 50, (1, 0))]
counts(*one)
gone, alone = own_sales.uncounted(db, ("Brahma", "AMWF"))
checks.append(("uncounted: the scraper's copy of a sale our ledger has, with its slot and where it was read",
               ([(k, [x[1:] for x in v]) for k, v in gone.items()], alone), ([((ITEM, "5|50|0"), [(1, 2)])], 0)))

bad = 0
for name, got_, want_ in checks:
    ok = got_ == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got_} want {want_}")
print("FAILURES:", bad)
