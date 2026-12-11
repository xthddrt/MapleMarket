"""Sales per read (owner, 2026-12-06: "i only care about scraping the rooms once. i actually never intend to scrape it twice
to see if anything has since sold ... can we not just scrap all secondary sales calculation links or any link work
period"): sales.record_for_scan works a read out from the read alone. A slot the game server says was put up with N and
has M left sold N - M; a screen reading's greyed row sold; a shop read twice keeps one sale a slot and item, the later
read's, in whatever order the reads are worked out. Made-up reads in a throwaway database; ends with "FAILURES: n".

    python tests/test_sales_per_read.py
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sales  # noqa: E402

IDS = {"Ore": 1, "Gloves": 3}


def fresh():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, seller TEXT, shop_title TEXT, image_path TEXT,
        channel INTEGER, room INTEGER, title_checked INTEGER, title_image TEXT, source TEXT, seller_id INTEGER,
        shop_id INTEGER);
    CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_name TEXT, quantity INTEGER,
        bundle_size INTEGER, price INTEGER, sold INTEGER, raw_price TEXT, name_checked INTEGER, stats TEXT,
        stats_checked INTEGER, item_id INTEGER, listed_quantity INTEGER, serial TEXT, upgrades INTEGER,
        expires_at TEXT, tag TEXT, pet_name TEXT, pet_level INTEGER);
    CREATE TABLE game_items (item_id INTEGER, category TEXT, item_type TEXT, is_cash INTEGER, req_level INTEGER,
        nx_price INTEGER, nx_period_days INTEGER);
    INSERT INTO game_items VALUES (1, 'Etc', 'Ore', 0, 0, NULL, NULL), (3, 'Equip', 'Gloves', 0, 20, NULL, NULL);
    """)
    sales.ensure_table(db)
    return db


def add(db, items, t="2026-11-15T10:00:00", server=True, shop=9, seller_id=7, excluded=None, complete=1):
    """A read: items (name, left, price, listed [, serial]); listed None: a screen reading. Its id."""
    sid = db.execute("INSERT INTO scans (scanned_at, seller, shop_title, channel, room, title_checked, sign_x, sign_y, "
                     "complete, started_at, source, seller_id, shop_id, excluded) VALUES (?,'Bob','t',1,3,1,100,200,?,?,?,?,?,?)",
                     (t, complete, t, "server" if server else None, seller_id if shop else None, shop, excluded)).lastrowid
    for i, (name, left, price, listed, *serial) in enumerate(items):
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked, "
                   "item_id, price_checked, item_id_checked, listed_quantity, serial) VALUES (?,?,?,?,1,?,?,1,?,1,1,?,?)",
                   (sid, i, name, left, price, int(left == 0), IDS[name], listed, serial[0] if serial else None))
    return sid


def work(db, sid):
    evs = sales.record_for_scan(db, sid)
    db.commit()
    return [(e["kind"], e["item_name"], e["quantity"], e["quantity_assumed"]) for e in evs]


def held(db):
    return sorted((k, n, q, s) for k, n, q, s in db.execute("SELECT kind, item_name, quantity, scan_id FROM sales"))


checks = []
db = fresh()
a = add(db, [("Ore", 0, 100, 35), ("Ore", 4, 50, 10), ("Ore", 5, 70, 5)])
checks.append(("one read: 35 put up, none left = 35 sold; 10 put up, 4 left = 6; 5 of 5 left: none",
               work(db, a), [("sold_on_first_sight", "Ore", 35, 0), ("partial_on_first_sight", "Ore", 6, 0)]))
checks.append(("...its note: read (no session)", db.execute("SELECT session_id, session_note FROM scans WHERE id = ?", (a,)).fetchone(),
               (a, "read")))
b = add(db, [("Ore", 0, 100, 35), ("Ore", 1, 50, 10)], t="2026-11-15T11:00:00")
work(db, b)
checks.append(("the same shop read again (10 put up, now 1 left): one sale a slot, the later read's (9), the first's gone",
               held(db), [("partial_on_first_sight", "Ore", 9, b), ("sold_on_first_sight", "Ore", 35, b)]))
db2 = fresh()
a2 = add(db2, [("Ore", 4, 50, 10)])
b2 = add(db2, [("Ore", 1, 50, 10)], t="2026-11-15T11:00:00")
work(db2, b2)
work(db2, a2)   # (the earlier read worked out last: a late upload)
checks.append(("...worked out in the other order (the earlier read last): the same, the later read's sale",
               held(db2), [("partial_on_first_sight", "Ore", 9, b2)]))
c = add(db, [("Ore", 0, 100, 35)], t="2026-11-15T12:00:00", shop=10)
work(db, c)
checks.append(("another shop of the seller's (shop 10): its own sale", len(held(db)), 3))
d = add(db, [("Gloves", 0, 9000, 1, "aa01")], t="2026-11-15T12:00:00", shop=11)
checks.append(("an equipment copy sold: 1 of 1", work(db, d), [("sold_on_first_sight", "Gloves", 1, 0)]))
db3 = fresh()
s1 = add(db3, [("Ore", 0, 100, None)], server=False, shop=None)
s2 = add(db3, [("Ore", 0, 100, None)], server=False, shop=None, t="2026-11-15T11:00:00")
checks.append(("a screen reading (no amount put up): a greyed row sold, one bundle assumed", work(db3, s1),
               [("sold_on_first_sight", "Ore", 1, 1)]))
work(db3, s2)
checks.append(("...a screen-read shop read twice (no ids to know it's the same): counted twice (accepted)", len(held(db3)), 2))
e = add(db, [("Ore", 0, 100, 35)], excluded="misread", shop=12)
f = add(db, [("Ore", 0, 100, 35)], complete=0, shop=13)
checks.append(("a read left out (excluded, or its list not read to the end): no sales, noted",
               (work(db, e), work(db, f), db.execute("SELECT session_note FROM scans WHERE id IN (?, ?) ORDER BY id", (e, f)).fetchall()),
               ([], [], [("left out: misread",), ("left out: the list wasn't read to the end",)])))

# our own buys are never a sale (owner, 2026-12-10): sales.OURS says how many of a sale's units were ours
db4 = fresh()
sales.OURS = lambda ev: {"Ore": 35, "Gloves": 1}.get(ev["item_name"], 0) if ev["unit_price"] in (100, 9000) else (
    4 if ev["unit_price"] == 50 else 0)
g = add(db4, [("Ore", 0, 100, 35), ("Ore", 0, 50, 10), ("Ore", 2, 70, 5), ("Gloves", 0, 9000, 1, "aa01")])
checks.append(("our buys: all 35 Ore at 100 ours: no sale; 4 of 10 at 50 ours: 6 sold; at 70 none ours: 3; the Gloves ours: none",
               (work(db4, g), db4.execute("SELECT mesos FROM sales WHERE unit_price = 50").fetchone()[0]),
               ([("sold_on_first_sight", "Ore", 6, 0), ("partial_on_first_sight", "Ore", 3, 0)], 300)))
sales.OURS = None

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
