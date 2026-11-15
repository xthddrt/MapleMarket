"""Sales from the game server's data (packet_shop): each slot says how many it was put up with (listed_quantity), so
what has sold is exact, never "assumed". Made-up scans in a throwaway database; ends with "FAILURES: n".

    python tests/test_sales_exact.py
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
        channel INTEGER, room INTEGER, title_checked INTEGER, title_image TEXT, source TEXT);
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


def scan(db, items, title="Cheap ores", t="2026-11-15T10:00:00", server=True):
    """items: (name, left, price, listed [, serial]); listed None: a screen reading (no listed_quantity)."""
    sid = db.execute("INSERT INTO scans (scanned_at, seller, shop_title, channel, room, title_checked, sign_x, sign_y, "
                     "complete, started_at, source) VALUES (?,'Bob',?,1,3,1,100,200,1,?,?)",
                     (t, title, t, "server" if server else None)).lastrowid
    for i, (name, left, price, listed, *serial) in enumerate(items):
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked, "
                   "item_id, price_checked, item_id_checked, listed_quantity, serial) VALUES (?,?,?,?,1,?,?,1,?,1,1,?,?)",
                   (sid, i, name, left, price, int(left == 0), IDS[name], listed, serial[0] if serial else None))
    evs = sales.record_for_scan(db, sid)
    db.commit()
    return [(e["kind"], e["item_name"], e["quantity"], e["quantity_assumed"]) for e in evs]


checks = []
db = fresh()
checks.append(("first sight: 35 put up, sold out = 35 sold, exact",
               scan(db, [("Ore", 0, 100, 35), ("Ore", 4, 50, 10)]),
               [("sold_on_first_sight", "Ore", 35, 0), ("partial_on_first_sight", "Ore", 6, 0)]))
checks.append(("next visit, same listing: 4 -> 1 left = 3 sold", scan(db, [("Ore", 0, 100, 35), ("Ore", 1, 50, 10)],
                                                                       t="2026-11-15T11:00:00"),
               [("partial", "Ore", 3, 0)]))
checks.append(("title changed (a new session), the slot stayed: 1 -> 0 = 1 sold between visits, not 10 again",
               scan(db, [("Ore", 0, 100, 35), ("Ore", 0, 50, 10)], title="ores!", t="2026-11-15T12:00:00"),
               [("sold", "Ore", 1, 0)]))
checks.append(("the next visit: nothing new", scan(db, [("Ore", 0, 100, 35), ("Ore", 0, 50, 10)], title="ores!",
                                                   t="2026-11-15T13:00:00"), []))

db = fresh()
scan(db, [("Ore", 0, 100, None)], server=False)   # (a screen reading: sold, how many not shown)
checks.append(("from the screen to the server's data: a row the screen saw sold isn't counted again",
               scan(db, [("Ore", 0, 100, 35)], title="new title", t="2026-11-15T11:00:00"), []))

db = fresh()
scan(db, [("Ore", 7, 100, None)], server=False)
checks.append(("from the screen (7 left) to the server's data (2 left, 10 put up) = 5 sold between visits",
               scan(db, [("Ore", 2, 100, 10)], title="new title", t="2026-11-15T11:00:00"), [("partial", "Ore", 5, 0)]))

db = fresh()
scan(db, [("Gloves", 1, 9000, 1, "aa01"), ("Gloves", 1, 9000, 1, "aa02")])
checks.append(("the same copy (serial), shop retitled: the one sold is that copy, sold between visits",
               scan(db, [("Gloves", 1, 9000, 1, "aa01"), ("Gloves", 0, 9000, 1, "aa02")], title="gloves",
                    t="2026-11-15T11:00:00"), [("sold", "Gloves", 1, 0)]))
checks.append(("a new copy (another serial) sold on first sight", scan(db, [("Gloves", 0, 8000, 1, "bb01")], title="g2",
                                                                          t="2026-11-15T12:00:00"),
               [("sold_on_first_sight", "Gloves", 1, 0)]))
row = db.execute("SELECT serial, listed_quantity, source FROM sales ORDER BY id DESC LIMIT 1").fetchone()
checks.append(("the sale keeps the copy's serial, what was put up, and that it's server data", row, ("bb01", 1, "server")))

# (review 2026-11-15) a screen misread before the server's data
db = fresh()
scan(db, [("Ore", 70, 100, None)], server=False)   # (7 misread as 70)
checks.append(("a screen misread (70 of a slot put up with 10): capped, 10 - 2 = 8, not 68",
               scan(db, [("Ore", 2, 100, 10)], title="new title", t="2026-11-15T11:00:00"), [("partial", "Ore", 8, 0)]))
src = db.execute("SELECT source FROM sales ORDER BY id DESC LIMIT 1").fetchone()[0]
checks.append(("... and not marked the server's alone (the screen reading before it)", src, None))

db = fresh()
scan(db, [("Ore", 9, 100, None)], server=False)
scan(db, [("Ore", 1, 100, None)], server=False, t="2026-11-15T10:30:00")   # (7 misread as 1: 8 counted then)
checks.append(("a slot left at 1 by a misread, now 2 of 10: the same slot, not 8 more on first sight",
               scan(db, [("Ore", 2, 100, 10)], title="new title", t="2026-11-15T11:00:00"), []))

db = fresh()
scan(db, [("Ore", 10, 100, 20), ("Ore", 6, 100, 20)])
checks.append(("two identical slots that swapped places: 1 sold, not 5",
               scan(db, [("Ore", 6, 100, 20), ("Ore", 9, 100, 20)], title="new title", t="2026-11-15T11:00:00"),
               [("partial", "Ore", 1, 0)]))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
