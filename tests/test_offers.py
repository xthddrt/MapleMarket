"""current_offers / previous_offers on made-up crawls in a throwaway database: closed shops, full shops
kept from their last visit, interrupted crawls, two PCs writing different UTC offsets, crawls from before
shop spots were recorded, rooms with no complete crawl. Prints each case and ends with "FAILURES: n"."""
import os
import sqlite3
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import review_server
import schema


def fresh():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
               "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER)")
    schema.ensure(db)
    return db


def crawl(db, start, finished_all=1, ch=1, room=1, confirmed=None, failed=0, spots=True):
    """A crawl; spots=False: from before crawl_shops were recorded."""
    cid = db.execute("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, shops_failed, "
                     "finished_all, channel_confirmed) VALUES (?, ?, ?, ?, 0, 0, ?, ?, ?)",
                     (start, None if finished_all is None else start, ch, room, failed, finished_all, confirmed)).lastrowid
    SPOTS[cid] = spots
    return cid


SPOTS = {}


def scan(db, crawl_id, at, seller, x=None, y=None, ch=1, room=1, complete=1, excluded=None, items=(("Iron Ore", 0),)):
    """A shop read at `at`; items: (name, sold). Logged in crawl_shops when the crawl records spots."""
    sid = db.execute("INSERT INTO scans (scanned_at, started_at, channel, room, seller, shop_title, title_checked, complete, "
                     "excluded, crawl_id, sign_x, sign_y) VALUES (?, ?, ?, ?, ?, 't', 1, ?, ?, ?, ?, ?)",
                     (at, at, ch, room, seller, complete, excluded, crawl_id, x, y)).lastrowid
    for pos, (name, sold) in enumerate(items):
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked) "
                   "VALUES (?, ?, ?, ?, 1, 300, ?, 1)", (sid, pos, name, 0 if sold else 5, sold))
    if crawl_id is not None and SPOTS.get(crawl_id):
        spot(db, crawl_id, x, y, "logged", sid)
    return sid


def spot(db, crawl_id, x, y, outcome, scan_id=None):
    db.execute("INSERT INTO crawl_shops (crawl_id, x, y, outcome, scan_id) VALUES (?, ?, ?, ?, ?)", (crawl_id, x, y, outcome, scan_id))


def current(db):
    """{(channel, room, seller): (scan id, last_visit_unopened, last_visit_outcome, room_visit_complete)}"""
    return {(r[0], r[1], r[2]): tuple(r[3:]) for r in db.execute(
        "SELECT DISTINCT channel, room, seller, scan_id, last_visit_unopened, last_visit_outcome, room_visit_complete "
        "FROM current_offers")}


def previous(db):
    """{(channel, room, seller): (scan id, reason)}"""
    return {(r[0], r[1], r[2]): tuple(r[3:]) for r in db.execute(
        "SELECT DISTINCT channel, room, seller, scan_id, reason FROM previous_offers")}


checks = []
NOT_IN = "not in the room's latest complete visit"
MOVED = "seen later in another channel or room"

# 1. A shop closed: the latest complete crawl found no shop at its spot. Another stayed open.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
b1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Ben", 300, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00")
a2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Anna", 100, 200)
checks.append(("closed shop: previous; open one: current with its newest reading",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a2, 0, None, 1)}, {(1, 1, "Ben"): (b1, NOT_IN)})))

# 2. Full in the latest complete crawl (sign 12 px from where it stood): kept, flagged, from its last visit.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
b1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Ben", 300, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00", failed=1)
a2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Anna", 100, 200)
spot(db, c2, 312, 195, "full")
checks.append(("full shop in the latest complete crawl: kept current, flagged, last read 10:02",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a2, 0, None, 1), (1, 1, "Ben"): (b1, 1, "full", 1)}, {})))
print("   Ben's last_checked:", db.execute("SELECT DISTINCT last_checked FROM current_offers WHERE seller = 'Ben'").fetchone()[0])

# 3. The latest crawl was interrupted: the last complete one defines the room; shops the interrupted one
#    read count with their newer readings (Anna) or are new (Cleo); one it didn't reach stays (Dora).
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
b1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Ben", 300, 200)
d1 = scan(db, c1, "2026-10-09T10:03:00-06:00", "Dora", 500, 200)
e1 = scan(db, c1, "2026-10-09T10:04:00-06:00", "Emil", 700, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00", failed=1)
a2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Anna", 100, 200)
d2 = scan(db, c2, "2026-10-09T14:03:00-06:00", "Dora", 500, 200)
spot(db, c2, 300, 200, "full")                       # Ben full; Emil's spot empty: closed
c3 = crawl(db, "2026-10-09T18:00:00-06:00", finished_all=0)
a3 = scan(db, c3, "2026-10-09T18:01:00-06:00", "Anna", 100, 200)
f3 = scan(db, c3, "2026-10-09T18:02:00-06:00", "Cleo", 900, 200)
spot(db, c3, 300, 200, "not_tried")
checks.append(("interrupted latest crawl: room as of the last complete one, plus the newer readings",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a3, 0, None, 1), (1, 1, "Ben"): (b1, 1, "full", 1), (1, 1, "Cleo"): (f3, 0, None, 1),
                 (1, 1, "Dora"): (d2, 0, None, 1)}, {(1, 1, "Emil"): (e1, NOT_IN)})))
c4 = crawl(db, "2026-10-09T19:00:00-06:00", finished_all=None)   # still running: the same
a4 = scan(db, c4, "2026-10-09T19:01:00-06:00", "Anna", 100, 200)
checks.append(("crawl still in progress (finished_all NULL) counts like an interrupted one",
               current(db)[(1, 1, "Anna")], (a4, 0, None, 1)))

# 4. Two PCs, different UTC offsets: desk2 (-05:00) crawled at 11:00 = 16:00Z, desk1 (-06:00) at 10:30 =
#    16:30Z, i.e. later, though its text sorts first and its row arrived first (lower id).
db = fresh()
d1 = crawl(db, "2026-10-09T10:30:00-06:00")
x1 = scan(db, d1, "2026-10-09T10:31:00-06:00", "Xena", 100, 200)
d2 = crawl(db, "2026-10-09T11:00:00-05:00")
x2 = scan(db, d2, "2026-10-09T11:01:00-05:00", "Xena", 100, 200)
y2 = scan(db, d2, "2026-10-09T11:02:00-05:00", "Yuri", 300, 200)
checks.append(("two PCs, -06:00 vs -05:00: the latest visit by time (desk1, 16:30Z) defines the room",
               (current(db), previous(db)),
               ({(1, 1, "Xena"): (x1, 0, None, 1)}, {(1, 1, "Yuri"): (y2, NOT_IN)})))

# 5. Crawls from before shop spots were recorded: only the shops read count (Ben's shop may have been the
#    one that didn't open, but that can't be told).
db = fresh()
c1 = crawl(db, "2026-10-08T10:00:00-06:00", spots=False)
a1 = scan(db, c1, "2026-10-08T10:01:00-06:00", "Anna")
b1 = scan(db, c1, "2026-10-08T10:02:00-06:00", "Ben")
c2 = crawl(db, "2026-10-08T14:00:00-06:00", failed=1, spots=False)
a2 = scan(db, c2, "2026-10-08T14:01:00-06:00", "Anna")
checks.append(("old crawls without crawl_shops: shops read in the latest complete one",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a2, 0, None, 1)}, {(1, 1, "Ben"): (b1, NOT_IN)})))

# 6. A room with only interrupted crawls: every shop read there, newest reading each, room_visit_complete 0.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00", finished_all=0)
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
b1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Ben", 300, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00", finished_all=0)
a2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Anna", 100, 200)
checks.append(("only interrupted crawls: every shop read, newest reading, room_visit_complete = 0",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a2, 0, None, 0), (1, 1, "Ben"): (b1, 0, None, 0)}, {})))

# 7. A seller seen later in another room has moved: current there only.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00", room=1)
m1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Milo", 100, 200, room=1)
c2 = crawl(db, "2026-10-09T11:00:00-06:00", room=2)
m2 = scan(db, c2, "2026-10-09T11:01:00-06:00", "milo", 400, 300, room=2)   # name read in another case
checks.append(("seller moved to another room: current there, previous here",
               (current(db), previous(db)),
               ({(1, 2, "milo"): (m2, 0, None, 1)}, {(1, 1, "Milo"): (m1, MOVED)})))

# 8. A full spot whose last known shop had closed in between (a complete crawl found the spot empty):
#    someone else's shop is there now; the old listing isn't kept.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
x1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Xena", 100, 200)
a1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Anna", 500, 200)
c2 = crawl(db, "2026-10-09T12:00:00-06:00")
a2 = scan(db, c2, "2026-10-09T12:01:00-06:00", "Anna", 500, 200)
c3 = crawl(db, "2026-10-09T14:00:00-06:00", failed=1)
a3 = scan(db, c3, "2026-10-09T14:01:00-06:00", "Anna", 500, 200)
spot(db, c3, 100, 200, "full")
checks.append(("full spot, its last known shop closed before: not kept",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a3, 0, None, 1)}, {(1, 1, "Xena"): (x1, NOT_IN)})))

# 9. A full spot whose last known seller now stands elsewhere in the room: that seller's new reading,
#    unflagged, and nothing kept for the spot.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
x1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Xena", 100, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00", failed=1)
x2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Xena", 600, 200)
spot(db, c2, 100, 200, "full")
checks.append(("full spot, its last known seller now elsewhere in the room: no duplicate",
               (current(db), previous(db)),
               ({(1, 1, "Xena"): (x2, 0, None, 1)}, {})))

# 10. Read in the latest complete crawl but the reading was left out (not read to the end): the last
#     usable reading stays, flagged left_out; a new seller whose only reading was left out isn't shown.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
x1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Xena", 100, 200)
z1 = scan(db, c1, "2026-10-09T10:02:00-06:00", "Zack", 300, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00")
x2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Xena", 100, 200, complete=0)
n2 = scan(db, c2, "2026-10-09T14:02:00-06:00", "Nell", 300, 200, excluded="misread")   # took Zack's spot
checks.append(("reading left out in the latest complete crawl: last usable one, flagged left_out",
               (current(db), previous(db)),
               ({(1, 1, "Xena"): (x1, 1, "left_out", 1)}, {(1, 1, "Zack"): (z1, NOT_IN)})))

# 11. A newer complete crawl whose channel turned out wrong (channel_confirmed = 0) is ignored, and its
#     readings (labelled with the wrong channel) are in neither view.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00", confirmed=1)
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
c2 = crawl(db, "2026-10-09T14:00:00-06:00", confirmed=0)
q2 = scan(db, c2, "2026-10-09T14:01:00-06:00", "Quin", 300, 200)
checks.append(("crawl with the wrong channel: ignored",
               (current(db), previous(db)), ({(1, 1, "Anna"): (a1, 0, None, 1)}, {})))

# 12. A scan whose crawl isn't known (crawl_id NULL, e.g. it reached the server before its crawl), made
#     after the latest complete crawl started: counts as read since.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00")
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200)
b0 = scan(db, None, "2026-10-09T09:00:00-06:00", "Ben", 300, 200)   # before: not in the room any more
g1 = scan(db, None, "2026-10-09T10:05:00-06:00", "Gus", 500, 200)   # since: current
checks.append(("scans without a crawl: current if made since the latest complete crawl started",
               (current(db), previous(db)),
               ({(1, 1, "Anna"): (a1, 0, None, 1), (1, 1, "Gus"): (g1, 0, None, 1)}, {(1, 1, "Ben"): (b0, NOT_IN)})))

# 13. Listings: unsold rows only; previous = the seller's newest usable reading in the room, not older ones.
db = fresh()
c1 = crawl(db, "2026-10-09T08:00:00-06:00")
b0 = scan(db, c1, "2026-10-09T08:01:00-06:00", "Ben", 300, 200, items=(("Old Hat", 0),))
c2 = crawl(db, "2026-10-09T10:00:00-06:00")
b1 = scan(db, c2, "2026-10-09T10:02:00-06:00", "Ben", 300, 200, items=(("Iron Ore", 0), ("Gold Ore", 1), ("Silver Ore", 0)))
a1 = scan(db, c2, "2026-10-09T10:03:00-06:00", "Anna", 100, 200, items=(("Iron Ore", 0), ("Gold Ore", 1)))
c3 = crawl(db, "2026-10-09T14:00:00-06:00")
a3 = scan(db, c3, "2026-10-09T14:01:00-06:00", "Anna", 100, 200, items=(("Iron Ore", 0), ("Gold Ore", 1)))
got = (sorted(db.execute("SELECT seller, item_name, slot FROM current_offers")),
       sorted(db.execute("SELECT seller, item_name, slot, last_seen FROM previous_offers")))
checks.append(("listings: unsold only, previous from the seller's newest reading only", got,
               ([("Anna", "Iron Ore", 1)],
                [("Ben", "Iron Ore", 1, "2026-10-09T10:02:00-06:00"), ("Ben", "Silver Ore", 3, "2026-10-09T10:02:00-06:00")])))

# 14. Each room on its own: a shop in another channel's room isn't touched by this room's crawls.
db = fresh()
c1 = crawl(db, "2026-10-09T10:00:00-06:00", ch=1)
a1 = scan(db, c1, "2026-10-09T10:01:00-06:00", "Anna", 100, 200, ch=1)
c2 = crawl(db, "2026-10-09T11:00:00-06:00", ch=2)
b2 = scan(db, c2, "2026-10-09T11:01:00-06:00", "Ben", 100, 200, ch=2)
c3 = crawl(db, "2026-10-09T12:00:00-06:00", ch=1)
checks.append(("rooms of other channels are separate (empty latest crawl closes channel 1's shop only)",
               (current(db), previous(db)), ({(2, 1, "Ben"): (b2, 0, None, 1)}, {(1, 1, "Anna"): (a1, NOT_IN)})))

# 15. The review page's room list: each room's latest crawl by visit time, a finished one before one still
#     running, whatever the ids say.
db = fresh()
db.row_factory = sqlite3.Row
r1a = crawl(db, "2026-10-09T11:00:00-05:00", room=1)                       # 16:00Z
r1b = crawl(db, "2026-10-09T10:30:00-06:00", room=1, finished_all=0)       # 16:30Z, interrupted but finished
r2a = crawl(db, "2026-10-09T10:00:00-06:00", room=2)
r2b = crawl(db, "2026-10-09T12:00:00-06:00", room=2, finished_all=None)    # still running
got = [(c["room"], c["id"]) for c in review_server.latest_crawls(db, 1)]
checks.append(("review rooms: latest finished crawl per room by visit time", got, [(2, r2a), (1, r1b)]))
# On the central server (origin table) a crawl's room screenshot is looked for only in its own PC's folder.
db.execute("CREATE TABLE origin (machine TEXT, tbl TEXT, local_id INTEGER, central_id INTEGER)")
db.execute("INSERT INTO origin VALUES ('desk2', 'crawls', 7, ?)", (r1b,))
got = [os.path.relpath(p, review_server.ROOT).replace("\\", "/") for p in review_server.crawl_capture_roots(db, r1b)]
checks.append(("server: a crawl's screenshots only from the PC that made it", got, ["images/desk2/captures"]))
checks.append(("feedback keys: the same on every PC (visit, not row id)",
               [review_server.room_key(1, 3, "2026-10-09T19:11:07-06:00"),
                review_server.sale_key("sold", 1, 3, "2026-10-09T19:12:14-06:00", "Ilbi", 14)],
               ["ch1-fm3-2026-10-09T19:11:07-06:00", "sold-ch1-fm3-2026-10-09T19:12:14-06:00-Ilbi-slot15"]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"\n      got  {got}\n      want {want}")
print("FAILURES:", bad)
