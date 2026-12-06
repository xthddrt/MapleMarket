"""The website's Sales list kept up to date by what changed (owner, 2026-11-29: "you should be building them smartly an
only updating with the new information added since last rebuild"; "make sure ... there isn't any duplication of data
or list or missing values"): after every kind of change the triggers log (a sale added, changed, deleted; a listing or
scan added, deleted, changed in a shown column; an id used again; a rebuild) the store's list is byte for byte the
list made whole from every sale, and only the sales touched were read again. Offline, on a made-up central database.

    python tests/test_sales_store.py      ends with FAILURES: n
"""
import os as _os
_os.environ["MARKET_LISTS"] = "on"   # (the Sales and Quotes lists, off on the site since 2026-12-06: tested on)
import gzip
import os
import sqlite3
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402
import review_server as rs  # noqa: E402
import sales  # noqa: E402

rs.DB_PATH = os.environ["MARKET_DB"]
rs.LIST_DIR = os.path.join(TMP, "web_lists")
db = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
db.commit()
cs.DB = db
checks = []
read = []
_add = rs._store_add
rs._store_add = lambda store, d, cols, where="", params=(): (read.append(where), _add(store, d, cols, where, params))[1]


def scan(i, source=None):
    db.execute("INSERT INTO scans (id, scanned_at, channel, room, seller, source) VALUES (?, ?, 1, 2, 'S', ?)",
               (i, f"2026-11-29T10:{i % 60:02d}:00-06:00", source))


def listing(i, scan_id, pos, serial=None):
    db.execute("INSERT INTO listings (id, scan_id, position, sold, item_name, serial) VALUES (?, ?, ?, 0, 'X', ?)",
               (i, scan_id, pos, serial))


def sale(i, scan_id, lid, plid, seen, price=100):
    db.execute("INSERT INTO sales (id, kind, item_name, quantity, unit_price, bundle_size, seen_at, scan_id, listing_id, "
               "prev_listing_id, channel, room, seller, category) VALUES (?, 'sold', ?, 1, ?, 1, ?, ?, ?, ?, 1, 2, 'S', 'Use')",
               (i, f"item{i % 7}", price, seen, scan_id, lid, plid))


def same(name, check_s=10 ** 9, full=False):
    """The store's list (and head) against the whole build, in one moment; and how much it read again."""
    db.commit()
    read.clear()
    ro = sqlite3.connect(f"file:{rs.DB_PATH}?mode=ro", uri=True)
    ro.row_factory = sqlite3.Row
    got = rs.sales_store(ro, check_s=check_s)
    whole = rs._list_gz_whole(ro, "sales")
    ro.close()
    ok = got is not None and gzip.decompress(got[0]) == gzip.decompress(whole[0]) and \
        gzip.decompress(got[1]) == gzip.decompress(whole[1])
    checks.append((name, (ok, ("" in read) if full is not None else None), (True, full if full is not None else None)))
    return got


for i in range(1, 41):
    scan(i)
    listing(100 + i, i, 1)
    listing(200 + i, i, 2, serial=i)
for i in range(1, 31):
    sale(i, i, 100 + i, 200 + i, f"2026-11-{10 + i % 9:02d}T0{i % 10}:00:00-06:00" if i % 5 else "2026-11-15T05:00:00-06:00")
same("first: the store filled from every sale, as the whole build", full=True)
same("nothing changed: nothing read again, the same list")
sale(31, 31, 131, 231, "2026-11-29T11:00:00-06:00")
sale(32, 32, 132, 232, None)
same("two new sales (one without a time: last)")
db.execute("DELETE FROM sales WHERE id = 7")
same("a sale deleted: out of the list, no gap or copy")
db.execute("DELETE FROM sales WHERE scan_id >= 20")
sale(90, 20, 120, 220, "2026-11-28T09:00:00-06:00")
sale(91, 21, 121, 221, "2026-11-28T09:00:00-06:00")   # (the same time: id high to low)
same("a late scan's redo: its sales deleted, new ones under new ids")
db.execute("UPDATE sales SET unit_price = 555 WHERE id = 3")
same("a sale's price changed")
db.execute("UPDATE listings SET position = 9 WHERE id = 104")
db.execute("UPDATE listings SET serial = 77 WHERE id = 205")
same("a listing's position and serial changed (the sale's own and its previous listing)")
n_log = db.execute("SELECT max(id) FROM web_changes").fetchone()[0]
db.execute("UPDATE listings SET item_name = 'Y' WHERE id = 106")
checks.append(("a listing changed in a column the list doesn't show: nothing logged",
               db.execute("SELECT max(id) FROM web_changes").fetchone()[0], n_log))
same("... the same list")
db.execute("UPDATE scans SET source = 'server' WHERE id = 8")
same("a scan's source changed")
db.execute("DELETE FROM listings WHERE id = 109")
same("a listing deleted: its sale shows no position")
listing(109, 9, 4)
same("... its id used again by a new listing: the sale shows the new one's")
db.execute("DELETE FROM scans WHERE id = 10")
same("a scan deleted")
scan(10, "server")
same("... its id used again")
db.execute("INSERT INTO web_changes (tbl, row_id) VALUES ('*', 0)")
same("a rebuild's mark: the store filled again from every sale", full=True)

# a store that went wrong is caught by the daily comparison, and filled again
store = sqlite3.connect(rs.sales_store_path())
store.execute("UPDATE rows SET v = '[]' WHERE id = 3")
store.commit()
store.close()
db.commit()
ro = sqlite3.connect(f"file:{rs.DB_PATH}?mode=ro", uri=True)
ro.row_factory = sqlite3.Row
got = rs.sales_store(ro, check_s=0)
whole = rs._list_gz_whole(ro, "sales")
ro.close()
checks.append(("a store gone wrong: the daily comparison serves the whole build",
               gzip.decompress(got[0]) == gzip.decompress(whole[0]), True))
same("... and the next build fills the store again", full=True)

# the log trimmed up to what the store read
cs.trim_web_changes()
left = db.execute("SELECT count(*), min(id) FROM web_changes").fetchone()
last = sqlite3.connect(rs.sales_store_path()).execute("SELECT v FROM meta WHERE k = 'last_change'").fetchone()[0]
checks.append(("the log trimmed to the last change read (kept: ids never used again)", (left[0], left[1]), (1, last)))
sale(92, 22, 122, 222, "2026-11-29T12:00:00-06:00")
same("after the trim: a new sale still found")

# a missing trigger (a dropped sales table): the whole build, and a full fill once they're back
db.execute("DROP TRIGGER web_sales_ins")
db.commit()
ro = sqlite3.connect(f"file:{rs.DB_PATH}?mode=ro", uri=True)
checks.append(("a trigger missing: no store list (the whole build instead)", rs.sales_store(ro), None))
ro.close()
cs.ensure_web_changes(db)
sale(93, 23, 123, 223, "2026-11-29T13:00:00-06:00")
same("... the triggers back: filled from every sale", full=True)

# a list with other columns (new code): filled again
saved = rs.SERVER_LISTING_COLUMNS
rs.SERVER_LISTING_COLUMNS = saved[:-1]
same("the list's columns changed: filled again", full=True)
rs.SERVER_LISTING_COLUMNS = saved
same("... and back", full=True)

# list_gz picks the store where the database keeps a log, and a PC's database without one is made whole as before
pc = sqlite3.connect(os.path.join(TMP, "pc.db"))
src = sqlite3.connect(rs.DB_PATH)
src.backup(pc)
src.close()
for t in rs.SALES_TRIGGERS:
    pc.execute(f"DROP TRIGGER {t}")
pc.execute("DROP TABLE web_changes")
pc.commit()
pc.row_factory = sqlite3.Row
checks.append(("a PC's database (no log): sales_store None, list_gz the whole build",
               (rs.sales_store(pc), rs.list_gz(pc, "sales") == rs._list_gz_whole(pc, "sales")), (None, True)))

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got_!r}, want {want!r})")
print("FAILURES:", bad)
