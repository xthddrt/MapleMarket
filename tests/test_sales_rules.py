"""Sales rules on made-up scans in a throwaway database: sessions, sold / partial / first-sight
sales, misread guards and no double counting. Prints each case and ends with "FAILURES: n"."""
import sqlite3, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
import sales

def fresh():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, seller TEXT, shop_title TEXT, image_path TEXT,
        channel INTEGER, room INTEGER, title_checked INTEGER, title_image TEXT);
    CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_name TEXT, quantity INTEGER,
        bundle_size INTEGER, price INTEGER, sold INTEGER, raw_price TEXT, name_checked INTEGER, stats TEXT,
        stats_checked INTEGER, item_id INTEGER);
    CREATE TABLE game_items (item_id INTEGER, category TEXT, item_type TEXT, is_cash INTEGER, req_level INTEGER,
        nx_price INTEGER, nx_period_days INTEGER);
    INSERT INTO game_items VALUES (1, 'Etc', 'Ore', 0, 0, NULL, NULL), (2, 'Cash', 'Charm', 1, 0, 700, 90),
        (3, 'Equip', 'Gloves', 0, 20, NULL, NULL), (4, 'Use', 'Arrow', 0, 0, NULL, NULL);
    """)
    sales.ensure_table(db)
    return db

IDS = {"Ore": 1, "Charm": 2, "Gloves": 3, "Arrows": 4, "Charm...": 2}
def scan(db, items, title="Cheap ores", room=3, sign=(100, 200), t="2026-10-08T10:00:00", seller="Bob", tc=1, complete=1):
    sid = db.execute("INSERT INTO scans (scanned_at, seller, shop_title, channel, room, title_checked, sign_x, sign_y, complete, started_at) "
                     "VALUES (?,?,?,1,?,?,?,?,?,?)", (t, seller, title, room, tc, *sign, complete, t)).lastrowid
    for i, it in enumerate(items):
        name, qty, price, sold = it[:4]
        bundle = it[4] if len(it) > 4 else 1
        stats = __import__("json").dumps(it[5]) if len(it) > 5 else None
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked, item_id, price_checked, item_id_checked, stats, stats_checked) "
                   "VALUES (?,?,?,?,?,?,?,1,?,1,1,?,?)", (sid, i, name, qty, bundle, price, sold, IDS[name], stats, 1 if stats else None))
    evs = sales.record_for_scan(db, sid); db.commit()
    return [(e["kind"], e["item_name"], e["quantity"], e["quantity_assumed"], e["mesos"]) for e in evs], \
        db.execute("SELECT session_id, session_note FROM scans WHERE id=?", (sid,)).fetchone()

base = [("Ore", 10, 100, 0), ("Charm", 1, 5000, 0)]
checks = []
db = fresh()
checks.append(("first visit, nothing sold", scan(db, base), []))
checks.append(("qty 10->7 = partial 3", scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)]), [("partial", "Ore", 3, 0, 300)]))
checks.append(("charm sold out = sold 1", scan(db, [("Ore", 7, 100, 0), ("Charm", 0, 5000, 1)]), [("sold", "Charm", 1, 0, 5000)]))
checks.append(("still sold = no double count", scan(db, [("Ore", 7, 100, 0), ("Charm", 0, 5000, 1)]), []))
checks.append(("ore sold out from 7 = sold 7", scan(db, [("Ore", 0, 100, 1), ("Charm", 0, 5000, 1)]), [("sold", "Ore", 7, 0, 700)]))
checks.append(("relisted at new price = new session, no sale", scan(db, [("Ore", 10, 120, 0), ("Charm", 1, 5000, 0)]), []))
db = fresh()
checks.append(("first visit greyed NX charm = 1 bundle, assumed", scan(db, [("Ore", 4, 100, 0), ("Charm", 0, 5000, 1)]),
               [("sold_on_first_sight", "Charm", 1, 1, 5000)]))
checks.append(("DOUBLE COUNT: shop looks relisted (qty up) but the charm was already counted sold = no sale", scan(db, [("Ore", 9, 100, 0), ("Charm", 0, 5000, 1)]), []))
db = fresh()
checks.append(("greyed equipment on first sight = exactly 1", scan(db, [("Gloves", 0, 9000, 1)]), [("sold_on_first_sight", "Gloves", 1, 0, 9000)]))
db = fresh()
checks.append(("greyed bundle of 1000 arrows = 1 bundle", scan(db, [("Arrows", 0, 850, 1, 1000)]), [("sold_on_first_sight", "Arrows", 1000, 1, 850)]))
db = fresh(); scan(db, [("Ore", 0, 50, 1), ("Ore", 0, 50, 1), ("Ore", 5, 100, 0)])
checks.append(("DOUBLE COUNT: 2 sold before, 3 sold now in a 'relisted' shop = 1 new sale",
               scan(db, [("Ore", 0, 50, 1), ("Ore", 0, 50, 1), ("Ore", 0, 50, 1), ("Ore", 5, 100, 0)], title="new"),
               [("sold_on_first_sight", "Ore", 1, 1, 50)]))
db = fresh(); scan(db, [("Ore", 0, 50, 1), ("Ore", 5, 100, 0)])
scan(db, [("Ore", 0, 50, 1), ("Ore", 5, 100, 0)])
checks.append(("DOUBLE COUNT: still sold on the 3rd visit of the same listing = no sale",
               scan(db, [("Ore", 0, 50, 1), ("Ore", 5, 100, 0)]), []))
db = fresh(); scan(db, base)
checks.append(("reordered = new session", scan(db, list(reversed(base))), []))
db = fresh(); scan(db, base)
checks.append(("title changed = new session", scan(db, [("Ore", 5, 100, 0), ("Charm", 1, 5000, 0)], title="Ores!"), []))
db = fresh(); scan(db, base)
checks.append(("sign moved (camera) = still same session", scan(db, [("Ore", 5, 100, 0), ("Charm", 1, 5000, 0)], sign=(300, 50)),
               [("partial", "Ore", 5, 0, 500)]))
db = fresh(); scan(db, base)
checks.append(("other room = new session", scan(db, [("Ore", 5, 100, 0), ("Charm", 1, 5000, 0)], room=4), []))
db = fresh(); scan(db, base, tc=0)
checks.append(("unverified title one letter off = same", scan(db, [("Ore", 5, 100, 0), ("Charm", 1, 5000, 0)], title="Cheap ore5", tc=0),
               [("partial", "Ore", 5, 0, 500)]))
db = fresh(); scan(db, base)
checks.append(("verified title one letter off = new", scan(db, [("Ore", 5, 100, 0), ("Charm", 1, 5000, 0)], title="Cheap ore5"), []))
db = fresh(); scan(db, base)
checks.append(("item added = new session", scan(db, base + [("Ore", 3, 50, 0)]), []))
# misread guards
db = fresh(); scan(db, base + [("Ore", 3, 50, 1)])
r_mid = scan(db, [("Ore", 10, 100, 0), ("Charm", 1, 5000, 0)])   # page/row lost: looks like a relist
checks.append(("misread middle scan (row lost) at first looks like a relist", r_mid, []))
r_after = scan(db, [("Ore", 8, 100, 0), ("Charm", 0, 5000, 1), ("Ore", 3, 50, 1)])
checks.append(("next good scan matches the one before: middle auto-excluded, sales vs the good one", r_after,
               [("partial", "Ore", 2, 0, 200), ("sold", "Charm", 1, 0, 5000)]))
print("   middle scan now:", db.execute("select excluded, session_note from scans where id=2").fetchone())
db = fresh(); scan(db, base)
r = scan(db, base, complete=0)
checks.append(("incomplete scan is left out", r, []))
checks.append(("next scan compares with the last complete one", scan(db, [("Ore", 6, 100, 0), ("Charm", 1, 5000, 0)]), [("partial", "Ore", 4, 0, 400)]))
db = fresh(); scan(db, base, seller="Kokoko")
r = scan(db, [("Ore", 6, 100, 0), ("Charm", 0, 5000, 1)], seller="KokoKo")
checks.append(("seller misread KokoKo: same shop, not a first visit", r, [("partial", "Ore", 4, 0, 400), ("sold", "Charm", 1, 0, 5000)]))
print("   note:", r[1][1])
# Three readings of one name (2026-10-12: 'Eomik', 'Eomih', 'Eomiuk'): the third is like the first, not the second,
# and was compared with the first visit, counting what sold before the second again.
db = fresh(); scan(db, base, seller="Eomik", t="2026-10-08T10:00:00")
scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], seller="Eomih", t="2026-10-08T11:00:00")
checks.append(("DOUBLE COUNT: 3rd misreading compares with the shop's latest visit, not the first",
               scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], seller="Eomiuk", t="2026-10-08T12:00:00"), []))
db = fresh(); scan(db, base, seller="Eomiuk", room=5, t="2026-10-08T09:00:00")   # (its own earlier visit elsewhere)
scan(db, base, seller="Eomik", t="2026-10-08T10:00:00")
scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], seller="Eomih", t="2026-10-08T11:00:00")
checks.append(("DOUBLE COUNT: ...also when the third name has a visit of its own elsewhere",
               scan(db, [("Ore", 6, 100, 0), ("Charm", 1, 5000, 0)], seller="Eomiuk", t="2026-10-08T12:00:00"),
               [("partial", "Ore", 1, 0, 100)]))
# A misread visit in between, while another shop under the same name is open elsewhere (2026-10-12: the Mac's
# 'Carlos' 08:23 and 17:07, desk1's 'CarlosJ' 10:54; another 'Carlos' in ch9 room 1): the third compares with the
# shop's latest visit, not the first, though the 'two shops at once' branch picks the visit here.
db = fresh(); scan(db, [("Arrows", 100, 2, 0)], seller="Carlos", room=1, title="Budget", t="2026-10-08T07:00:00")
scan(db, base, seller="Carlos", t="2026-10-08T08:00:00")
scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], seller="CarlosJ", t="2026-10-08T10:00:00")
scan(db, [("Arrows", 100, 2, 0)], seller="Carlos", room=1, title="Budget", t="2026-10-08T11:00:00")
checks.append(("DOUBLE COUNT: a misread visit in between, the same name's other shop elsewhere",
               scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], seller="Carlos", t="2026-10-08T12:00:00"), []))
db = fresh(); scan(db, base, seller="Kokoko")
checks.append(("different seller in same room with different listing = first visit", scan(db, [("Ore", 2, 999, 0)], seller="Kokoka"), []))
# Equipment: a reading cut short (its last lines missing) is still the same copy; a stat both readings
# show that differs means a different copy.
glove = {"Type": "Gloves", "Weapon Def.": {"value": 6, "base": 5}}
glove_full = {**glove, "Remaining Enhancements": {"value": 5}}
db = fresh(); scan(db, [("Ore", 10, 100, 0), ("Gloves", 1, 900, 0, 1, glove)])
r = scan(db, [("Ore", 8, 100, 0), ("Gloves", 1, 900, 0, 1, glove_full)])
checks.append(("stats read in full after a cut-short reading: same copy, same session", r, [("partial", "Ore", 2, 0, 200)]))
r = scan(db, [("Ore", 8, 100, 0), ("Gloves", 1, 900, 0, 1, {**glove_full, "Weapon Def.": {"value": 4, "base": 5}})])
checks.append(("a stat both readings show differs: a different copy, new session", r, []))
db = fresh(); scan(db, [("Ore", 10, 100, 0), ("Charm...", 1, 5000, 0)])
r = scan(db, [("Ore", 8, 100, 0), ("Charm", 1, 5000, 0)])
checks.append(("a cut-off name, then its full name: same item, same session", r, [("partial", "Ore", 2, 0, 200)]))
# One seller, two shops open at once in different rooms (a hired merchant and a personal shop: Fluxy, 2026-10-10),
# visited in turn: each is compared with its own last visit. (Compared with the seller's latest visit anywhere,
# every visit looked relisted and the second shop's visits were excluded as misreads.)
db = fresh()
glass = [("Gloves", 1, 9000, 0), ("Arrows", 1000, 850, 0, 1000)]
scan(db, base, t="2026-10-08T10:00:00", seller="Fluxy")
checks.append(("two shops at once: the second one's first visit", scan(db, glass, title="Glass Shoe", room=4, t="2026-10-08T10:05:00", seller="Fluxy"), []))
checks.append(("two shops at once: the first one continues (10 -> 7 ore)",
               scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], t="2026-10-08T11:00:00", seller="Fluxy"), [("partial", "Ore", 3, 0, 300)]))
r = scan(db, [("Gloves", 1, 9000, 0), ("Arrows", 0, 850, 1, 1000)], title="Glass Shoe", room=4, t="2026-10-08T11:05:00", seller="Fluxy")
checks.append(("two shops at once: the second one continues (arrows sold, exact)", r, [("sold", "Arrows", 1000, 0, 850)]))
checks.append(("two shops at once: nothing excluded as a misread",
               (db.execute("SELECT COUNT(*) FROM scans WHERE excluded IS NOT NULL").fetchone()[0], (None, "")), 0))
checks.append(("...a shop that really moved is still a move", scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], room=5,
               t="2026-10-08T12:00:00", seller="Fluxy"), []))
# A shop that moves to another room, sells there, and moves back: compared with its latest visit (the other
# room), not its old one here, or the ore sold in the other room would be counted again.
db = fresh()
scan(db, base, t="2026-10-08T10:00:00", seller="Mover")
scan(db, base, room=4, t="2026-10-08T10:30:00", seller="Mover")
checks.append(("moved away and sold there", scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)], room=4,
               t="2026-10-08T11:00:00", seller="Mover"), [("partial", "Ore", 3, 0, 300)]))
checks.append(("...moved back: those 3 ore not counted again", scan(db, [("Ore", 7, 100, 0), ("Charm", 1, 5000, 0)],
               t="2026-10-08T11:30:00", seller="Mover"), []))

bad = 0
for name, (got, sess), want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "|", sess[1], "" if ok else f"| got {got} want {want}")
db = fresh(); scan(db, [("Charm", 0, 5000, 1)])
cur = db.execute("SELECT * FROM sales"); row = dict(zip([c[0] for c in cur.description], cur.fetchone()))
print({k: row[k] for k in ("kind", "is_cash", "nx_price", "nx_period_days", "category", "room", "channel", "sign_x", "price_verified", "item_id_verified", "seen_at", "session_first_seen")})
print("FAILURES:", bad)
