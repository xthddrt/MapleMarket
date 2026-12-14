"""The central server holds what the PCs logged, and publishes honestly what's unverified (audit of
2026-10-09): rows deleted on a PC are deleted on the server; a restored or new market.db is refused; columns
the server lacks are added, not dropped; a game_items upload is atomic and, when it changes anything, every
sale is worked out again; offers and sales carry every verification flag; scans whose sales failed are tried
again; a row sent again is overwritten by its own key, never stored twice. A made-up PC database in a temp folder is synced through sync_client's own functions, its uploads
handed to central_server's handlers in this process (no network; the review page's JSON is fetched from a
server on 127.0.0.1). Prints each case and ends with "FAILURES: n"."""
import os as _os
_os.environ["MARKET_LISTS"] = "on"   # (the Sales and Quotes lists, off on the site since 2026-12-06: tested on)
import json, os, shutil, sqlite3, sys, tempfile, threading, urllib.error, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_integrity_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import review_server          # noqa: E402
import sales                  # noqa: E402
import schema                 # noqa: E402
import sync_client            # noqa: E402

checks = []
CFG = {"machine": "desk1", "server": "http://unused", "token": "t"}
ITEMS = [(1, "Arrows", "Use"), (2, "Work Gloves", "Equip"), (3, "Iron Ore", "Etc"), (4, "Blue Potion", "Use")]
posted = []


def fake_post(cfg, path, data, ctype="application/json", extra=None):
    """sync_client.post, handed to the server's handlers here (through JSON, as over HTTP)."""
    posted.append(path)
    body = json.loads(json.dumps(data))
    return {"/api/ingest": cs.ingest, "/api/delete": cs.delete_rows, "/api/reference": cs.replace_reference}[path](body)


sync_client.post = fake_post


def server():
    """A fresh central database, as just after a start."""
    if cs.DB is not None:
        cs.DB.close()
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(cs.DB_PATH + suffix):
            os.remove(cs.DB_PATH + suffix)
    cs.DB = cs.open_db()
    cs.start_state(cs.DB)
    return cs.DB


class PC:
    """A scraping PC's market.db (a temp file) and its sync_state.db."""
    def __init__(self, name="pc"):
        self.path = os.path.join(TMP, name + ".db")
        self.state = os.path.join(TMP, name + "_state.db")
        for p in (self.path, self.state):
            if os.path.exists(p):
                os.remove(p)
        self.db = sqlite3.connect(self.path)
        self.db.execute("CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
                        "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER)")
        self.db.executemany("INSERT INTO game_items VALUES (?, ?, ?, ?, 0, 0, NULL, NULL)", [(i, n, c, c) for i, n, c in ITEMS])
        schema.ensure(self.db)
        self.db.execute("CREATE TABLE channel_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL, "
                        "channel INTEGER, expected INTEGER, note TEXT)")   # (channel.py's)
        self.db.executemany("INSERT INTO channel_log (at, event, channel) VALUES (?, 'read', 1)",
                            [("2026-10-09T09:00:00-06:00",), ("2026-10-09T09:30:00-06:00",)])
        self.db.commit()

    def crawl(self, at, ch=1, room=1):
        cid = self.db.execute("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, shops_failed, "
                              "finished_all, channel_confirmed) VALUES (?, ?, ?, ?, 1, 1, 0, 1, 1)", (at, at, ch, room)).lastrowid
        self.db.commit()
        return cid

    def scan(self, at, items, seller="Baggie", crawl=None, seller_checked=1, title_checked=1, ch=1, room=1,
             image="/home/elsewhere/MapleMarket/captures/2026-10-09/ch1-fm1/101010_baggie_rows.png"):
        """items: (name, quantity, price, sold[, name_checked[, item_id_checked]])"""
        sid = self.db.execute(
            "INSERT INTO scans (scanned_at, started_at, channel, room, seller, shop_title, title_checked, seller_checked, "
            "image_path, sign_x, sign_y, complete, crawl_id) VALUES (?, ?, ?, ?, ?, 'Cheap stuff', ?, ?, ?, 100, 200, 1, ?)",
            (at, at, ch, room, seller, title_checked, seller_checked, image, crawl)).lastrowid
        for pos, it in enumerate(items):
            name, qty, price, sold = it[:4]
            nc = it[4] if len(it) > 4 else 1
            ic = it[5] if len(it) > 5 else 1
            item_id = next((i for i, n, _ in ITEMS if n == name), None)
            self.db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, raw_price, "
                            "name_checked, item_id, price_checked, item_id_checked) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, 1, ?)",
                            (sid, pos, name, qty, price, sold, str(price), nc, item_id, ic))
        if crawl:
            self.db.execute("INSERT INTO crawl_shops (crawl_id, x, y, outcome, scan_id) VALUES (?, 100, 200, 'logged', ?)", (crawl, sid))
        self.db.commit()
        return sid

    def sync(self, accept=False):
        ro = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        sync_client.STATE_PATH = self.state
        st = sync_client.open_state()
        try:
            return sync_client.sync_db(CFG, ro, st, accept)
        finally:
            ro.close()
            st.close()

    def sent(self):
        st = sqlite3.connect(self.state)
        try:
            return st.execute("SELECT * FROM sent ORDER BY tbl, key").fetchall()
        finally:
            st.close()


def own_ids(db):
    """(table, central id) -> (machine, its own id), from each row's own key (central_server.own_keys): a quote as
    (machine, (its scan's own id, its slot))."""
    o = {}
    for t in ("scans", "crawls", "channel_log"):
        for c, m, l in db.execute(f"SELECT id, machine, local_id FROM {t}"):
            o[(t, c)] = (m, l)
    for c, m, l in db.execute("SELECT cs.rowid, c.machine, cs.local_id FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id"):
        o[("crawl_shops", c)] = (m, l)
    for c, s, p in db.execute("SELECT id, scan_id, position FROM listings"):
        if ("scans", s) in o:
            o[("listings", c)] = (o[("scans", s)][0], (o[("scans", s)][1], p))
    return o


def origin(db):
    return own_ids(db)


def pc_ids(db):
    """The PC's own ids the same way: scans and crawls ("desk1", id), a quote ("desk1", (its scan, its slot))."""
    o = {(t, c): ("desk1", c) for t in ("scans", "crawls") for (c,) in db.execute(f"SELECT id FROM {t}")}
    o.update({("listings", c): ("desk1", (s, p)) for c, s, p in db.execute("SELECT id, scan_id, position FROM listings")})
    return o


def sales_as_ids(db, o=None):
    """Sales with every id as (machine, its own id) (o: own_ids), or as the PC's own (pc_ids)."""
    o = pc_ids(db) if o is None else o
    refs = {"scan_id": "scans", "prev_scan_id": "scans", "session_id": "scans", "listing_id": "listings",
            "prev_listing_id": "listings", "crawl_id": "crawls"}
    out = []
    for r in db.execute(f"SELECT {', '.join(sales.SALE_COLUMNS)} FROM sales"):
        d = dict(zip(sales.SALE_COLUMNS, r))
        for c, t in refs.items():
            if d[c] is not None:
                d[c] = o.get((t, d[c]), ("gone", d[c]))
        out.append(tuple(sorted(d.items())))
    return sorted(out, key=repr)


def equals_rebuild(pc, fix=None):
    """The server's sales are the PC's scans worked out from scratch (sales.rebuild on a copy; fix: SQL run on
    the copy first, for what the server holds differently on purpose)."""
    cs.record_sales()
    copy = pc.path + ".rebuilt"
    shutil.copy(pc.path, copy)
    reb = sqlite3.connect(copy)
    if fix:
        reb.execute(fix)
    sales.rebuild(reb)
    want = sales_as_ids(reb)
    reb.close()
    got = sales_as_ids(cs.DB, origin(cs.DB))
    return got == want or (len(got), len(want))


def count(sql, args=()):
    return cs.DB.execute(sql, args).fetchone()[0]


# ---- L1: screenshot paths cut at their captures folder ----
checks.append(("relative(): another folder's captures path kept",
               [sync_client.relative(p) for p in ("/home/elsewhere/MapleMarket/captures/2026-10-09/ch1-fm1/x_rows.png",
                                                  os.path.join(sync_client.ROOT, "captures", "2026-10-09", "y.png"),
                                                  "captures/2026-10-09/z.png", "/nowhere/x.png", None, "")],
               ["captures/2026-10-09/ch1-fm1/x_rows.png", "captures/2026-10-09/y.png", "captures/2026-10-09/z.png", None, None, ""]))

# ---- round trip; M1(a): a listing deleted on the PC is deleted on the server and leaves the offers ----
server()
pc = PC()
c1 = pc.crawl("2026-10-09T10:00:00-06:00")
s1 = pc.scan("2026-10-09T10:00:00-06:00", [("Arrows", 10, 100, 0), ("Iron Ore", 5, 300, 0), ("Blue Potion", 3, 50, 0)], crawl=c1)
c2 = pc.crawl("2026-10-09T11:00:00-06:00")
s2 = pc.scan("2026-10-09T11:00:00-06:00", [("Arrows", 7, 100, 0), ("Iron Ore", 5, 300, 0), ("Blue Potion", 0, 50, 1)], crawl=c2)
first = pc.sync()
checks.append(("first sync: game_items, 2 crawls + 2 scans + 2 crawl_shops + 2 channel_log, nothing deleted; then nothing",
               (first, pc.sync()), ((1, 8, 0), (0, 0, 0))))
checks.append(("image path from another folder stored (not NULL)",
               cs.DB.execute("SELECT image_path FROM scans").fetchone()[0].endswith("captures/2026-10-09/ch1-fm1/101010_baggie_rows.png"), True))
checks.append(("sales = rebuild", equals_rebuild(pc), True))
ore = pc.db.execute("SELECT id FROM listings WHERE scan_id = ? AND item_name = 'Iron Ore'", (s2,)).fetchone()[0]
o = {v: k for k, v in origin(cs.DB).items()}
c_ore = o[("desk1", tuple(pc.db.execute("SELECT scan_id, position FROM listings WHERE id = ?", (ore,)).fetchone()))][1]
before = count("SELECT COUNT(*) FROM current_offers WHERE listing_id = ?", (c_ore,))
pc.db.execute("DELETE FROM listings WHERE id = ?", (ore,))
pc.db.commit()
r = pc.sync()
checks.append(("listing deleted on the PC: its scan goes up again, the listing is gone from the server and the offers",
               (before, r, count("SELECT COUNT(*) FROM listings WHERE id = ?", (c_ore,)),
                count("SELECT COUNT(*) FROM current_offers WHERE listing_id = ?", (c_ore,))),
               (1, (0, 1, 0), 0, 0)))
checks.append(("...and the sales are worked out again (= rebuild)", equals_rebuild(pc), True))

# ---- M1(c): whole rows deleted on the PC are deleted on the server ----
s3 = pc.scan("2026-10-09T12:00:00-06:00", [("Arrows", 4, 100, 0), ("Blue Potion", 0, 50, 1)])
s4 = pc.scan("2026-10-09T13:00:00-06:00", [("Arrows", 4, 100, 0), ("Blue Potion", 0, 50, 1)])
pc.sync()
cs.record_sales()
# a listing whose stats were reused from s3's arrows (reused_from): sent later, after s3 is deleted
arrows3 = pc.db.execute("SELECT id FROM listings WHERE scan_id = ? AND position = 0", (s3,)).fetchone()[0]
c_s3 = {v: k for k, v in origin(cs.DB).items()}[("desk1", s3)][1]
had = count("SELECT COUNT(*) FROM sales WHERE scan_id = ?", (c_s3,))
c_s4 = {v: k for k, v in origin(cs.DB).items()}[("desk1", s4)][1]
had4 = sorted(cs.DB.execute("SELECT kind, item_name, quantity FROM sales WHERE scan_id = ?", (c_s4,)).fetchall())
pc.db.execute("DELETE FROM listings WHERE scan_id = ?", (s3,))
pc.db.execute("DELETE FROM scans WHERE id = ?", (s3,))
pc.db.execute("DELETE FROM channel_log WHERE id = (SELECT MIN(id) FROM channel_log)")
pc.db.commit()
r = pc.sync()
checks.append(("scan (and a channel_log row) deleted on the PC: deleted on the server, the scan with its listings and sales",
               (had > 0, r[2], count("SELECT COUNT(*) FROM scans WHERE id = ?", (c_s3,)),
                count("SELECT COUNT(*) FROM listings WHERE scan_id = ?", (c_s3,)),
                count("SELECT COUNT(*) FROM sales WHERE scan_id = ?", (c_s3,)),
                count("SELECT COUNT(*) FROM scans WHERE machine = 'desk1' AND local_id = ?", (s3,)),
                count("SELECT COUNT(*) FROM channel_log")),
               (True, 2, 0, 0, 0, 0, 1)))
cs.record_sales()
checks.append(("...the next scan keeps what it recorded: nothing worked out again (owner, 2026-12-06: no redo)",
               sorted(cs.DB.execute("SELECT kind, item_name, quantity FROM sales WHERE scan_id = ?", (c_s4,)).fetchall()), had4))
pc.db.execute("UPDATE listings SET reused_from = ? WHERE scan_id = ? AND position = 0", (arrows3, s4))
pc.db.commit()
try:
    pc.sync()
    res = count("SELECT COUNT(*) FROM listings WHERE reused_from IS NOT NULL")
except ValueError as e:
    res = f"refused: {e}"
checks.append(("a row pointing at a deleted row arrives (points at nothing), not refused for good", res, 0))
# a crawl deleted: its crawl_shops go, its scans point at no crawl; its crawl_shops row sent again is let go
c_c1 = {v: k for k, v in origin(cs.DB).items()}[("desk1", c1)][1]
before_sales = sales_as_ids(cs.DB, origin(cs.DB))
pc.db.execute("DELETE FROM crawls WHERE id = ?", (c1,))
pc.db.commit()
r = pc.sync()
checks.append(("crawl deleted: deleted, its crawl_shops too, its scan points at no crawl",
               (r[2], count("SELECT COUNT(*) FROM crawls WHERE id = ?", (c_c1,)), count("SELECT COUNT(*) FROM crawl_shops WHERE crawl_id = ?", (c_c1,)),
                cs.DB.execute("SELECT crawl_id FROM scans WHERE id = ?", ({v: k for k, v in origin(cs.DB).items()}[("desk1", s1)][1],)).fetchone()[0]),
               (1, 0, 0, None)))
pc.db.execute("UPDATE crawl_shops SET outcome = 'full' WHERE crawl_id = ?", (c1,))   # still on the PC, pointing at the deleted crawl
pc.db.commit()
try:
    res = pc.sync()
except ValueError as e:
    res = f"refused: {e}"
checks.append(("its crawl_shops row changed on the PC and sent again: let go, not refused", res, (0, 1, 0)))
# (the PC's scan still points at the deleted crawl, the server's at none: so do its sales)
cs.record_sales()
checks.append(("the sales unchanged by the crawl's deletion", sales_as_ids(cs.DB, origin(cs.DB)) == before_sales, True))

# ---- M1(b): a restored backup or a new market.db is refused; deletions of the newest rows need --accept-deletions ----
shutil.copy(pc.path, pc.path + ".now")
pc.db.execute("DELETE FROM listings WHERE scan_id = ?", (s4,))
pc.db.execute("DELETE FROM scans WHERE id = ?", (s4,))   # as in a backup from before s4
pc.db.commit()
sent, n_posted = pc.sent(), len(posted)
try:
    pc.sync()
    res = "sent"
except sync_client.Refused as e:
    res = "refused"
checks.append(("highest scans id below what was sent: refused, nothing sent, nothing marked",
               (res, pc.sent() == sent, len(posted) == n_posted), ("refused", True, True)))
r = pc.sync(accept=True)
checks.append(("--accept-deletions: the newest scan deleted on the server too", (r[2], count("SELECT COUNT(*) FROM scans WHERE machine = 'desk1' AND local_id = ?", (s4,))), (1, 0)))
pc.db.close()
shutil.copy(pc.path + ".now", pc.path)   # s4 back, as a new row (its id deleted on the server)
pc.db = sqlite3.connect(pc.path)
r = pc.sync(accept=True)
checks.append(("its id used again: arrives as a new row", (r[1] >= 1, count("SELECT COUNT(*) FROM scans WHERE machine = 'desk1' AND local_id = ?", (s4,))), (True, 1)))
cs.record_sales()
old, sync_client.MAX_DELETIONS = sync_client.MAX_DELETIONS, 1
extra = [pc.scan(f"2026-10-09T14:0{i}:00-06:00", [("Arrows", 4, 100, 0)], seller=f"S{i}") for i in range(3)]
pc.sync()
pc.db.executemany("DELETE FROM scans WHERE id = ?", [(i,) for i in extra[:2]])   # 2 deleted, the newest kept
pc.db.commit()
try:
    pc.sync()
    res = "sent"
except sync_client.Refused:
    res = "refused"
sync_client.MAX_DELETIONS = old
checks.append(("more rows gone than MAX_DELETIONS: refused", res, "refused"))
try:
    pc.sync()
    res = "sent"
except sync_client.Refused:
    res = "refused"
checks.append(("...the refusal sticks (the limit back as it was, nothing changed here): still refused", res, "refused"))
checks.append(("...a few deleted (the newest kept), with --accept-deletions: sent", pc.sync(accept=True)[2], 2))
pc.db.execute("DELETE FROM scans")
pc.db.commit()
try:
    pc.sync()
    res = "sent"
except sync_client.Refused:
    res = "refused"
checks.append(("an empty (new) market.db with the old sync state: refused", res, "refused"))
pc.db.close()
shutil.copy(pc.path + ".now", pc.path)
pc.db = sqlite3.connect(pc.path)

# A restored backup refused, then its new scans reuse the lost ids (code review 2026-10-11, sync_client.py:175): both
# checks would pass again, and the new rows would overwrite the server's; the refusal sticks until --accept-deletions.
pc = PC("pc_restore")
server()
first = [pc.scan(f"2026-10-09T1{i}:00:00-06:00", [("Arrows", 10, 100, 0)], seller=f"R{i}") for i in range(4)]
pc.sync()
shutil.copy(pc.path, pc.path + ".full")
pc.db.executemany("DELETE FROM scans WHERE id = ?", [(i,) for i in first[2:]])   # the backup from before the last 2
pc.db.commit()
res = []
for step in ("restored", "new scans reuse the lost ids"):
    if step != "restored":
        [pc.scan(f"2026-10-09T2{i}:00:00-06:00", [("Arrows", 3, 100, 0)], seller=f"N{i}") for i in range(2)]
    try:
        pc.sync()
        res.append("sent")
    except sync_client.Refused:
        res.append("refused")
checks.append(("a restored backup: refused, and still refused once its new scans reuse the lost ids", res, ["refused", "refused"]))
pc.db.close()
shutil.copy(pc.path + ".full", pc.path)   # the right database put back, then one round with --accept-deletions
pc.db = sqlite3.connect(pc.path)
pc.sync(accept=True)
try:
    pc.sync()
    res = "sent"
except sync_client.Refused:
    res = "refused"
checks.append(("...the right database back and one --accept-deletions round: the refusal lifted, normal rounds go", res, "sent"))

# an older server (no /api/delete): the deletions wait, the rest still goes up
pc = PC("pc_old_server")
server()
pc.scan("2026-10-09T10:00:00-06:00", [("Arrows", 10, 100, 0)])
s2 = pc.scan("2026-10-09T11:00:00-06:00", [("Arrows", 10, 100, 0)])
pc.scan("2026-10-09T12:00:00-06:00", [("Arrows", 10, 100, 0)])
pc.sync()
pc.db.execute("DELETE FROM scans WHERE id = ?", (s2,))
pc.db.commit()


def old_server_post(cfg, path, data, ctype="application/json", extra=None):
    if path == "/api/delete":
        raise urllib.error.HTTPError(cfg["server"] + path, 404, "Not Found", None, None)
    return fake_post(cfg, path, data, ctype, extra)


sync_client.post = old_server_post
r = pc.sync()
sync_client.post = fake_post
checks.append(("older server: deletions wait (still to send next round)", (r[2], pc.sync()[2]), (0, 1)))

# ---- M2: a column the server doesn't have is added, its values kept ----
server()
pc = PC("pc_columns")
s1 = pc.scan("2026-10-09T10:00:00-06:00", [("Arrows", 10, 100, 0), ("Iron Ore", 5, 300, 0)])
pc.sync()
pc.db.execute("ALTER TABLE listings ADD COLUMN reused_name INTEGER")   # (shop_reader adds these on the PCs)
pc.db.execute("ALTER TABLE listings ADD COLUMN reused_stats INTEGER")
pc.db.execute("UPDATE listings SET reused_name = position, reused_stats = CASE WHEN position = 1 THEN 1 END")
pc.db.commit()
r1, r2 = pc.sync(), pc.sync()
checks.append(("new listings columns: added on the server with their values (types kept), then nothing to send",
               (r1[1], r2, cs.DB.execute("SELECT reused_name, typeof(reused_name), reused_stats FROM listings ORDER BY position").fetchall()),
               (1, (0, 0, 0), [(0, "integer", None), (1, "integer", 1)])))
try:
    cs.ingest({"machine": "desk1", "table": "listings", "rows": [{"id": 1, "scan_id": s1, "position": 0, "sold": 0, 'x" TEXT); --': 1}]})
    res = "taken"
except ValueError:
    res = "refused"
checks.append(("a column name that isn't a plain name: refused, nothing kept",
               (res, [c for c in cs.columns(cs.DB, "listings") if "x" == c[:1]], cs.DB.in_transaction), ("refused", [], False)))

# ---- M3: game_items replaced atomically; a change of contents works every sale out again ----
server()
pc = PC("pc_items")
pc.scan("2026-10-09T10:00:00-06:00", [("Work Gloves", 0, 5000, 1), ("Arrows", 10, 100, 0)])   # gloves: sold on first sight
pc.sync()
cs.record_sales()
other = sqlite3.connect(cs.DB_PATH)
gi = other.execute("SELECT * FROM game_items ORDER BY rowid").fetchall()
cols = ["item_id", "name", "category", "item_type", "is_cash", "req_level", "nx_price", "nx_period_days"]
try:
    cs.replace_reference({"table": "game_items", "columns": cols, "rows": [list(x) for x in gi]
                          + [[9, "New", "Etc", "Etc", 0, 0, None, None], [10, "Short"]]})
    res = "taken"
except sqlite3.Error:
    res = "refused"
cs.ingest({"machine": "desk1", "table": "channel_log", "rows": [{"id": 50, "at": "x", "event": "e", "channel": 1, "expected": None, "note": None}]})
checks.append(("failed game_items upload: refused, the table as it was (also after the next commit), indexes there",
               (res, cs.DB.in_transaction, other.execute("SELECT * FROM game_items ORDER BY rowid").fetchall() == gi,
                {r[1] for r in other.execute("PRAGMA index_list(game_items)")} >= {"idx_game_items_id", "idx_game_items_name"}),
               ("refused", False, True, True)))
try:
    cs.replace_reference({"table": "game_items", "columns": ["item_id", "name); DROP TABLE scans; --"], "rows": []})
    res = "taken"
except ValueError:
    res = "refused"
checks.append(("game_items column names checked", (res, count("SELECT COUNT(*) FROM scans")), ("refused", 1)))
# an older list (a PC that missed a patch's items: Brahma's 7,581 of 8,463, 2026-12-14) never replaces a newer one
older = cs.replace_reference({"table": "game_items", "columns": cols, "rows": [list(x) for x in gi[1:]]})
checks.append(("game_items without an item we have: ours kept, said so, no rebuild",
               (older.get("kept", "")[:5], other.execute("SELECT * FROM game_items ORDER BY rowid").fetchall() == gi,
                older["sales_rebuild"]), ("ours:", True, False)))
cs.state["rebuild"] = False
r = pc.sync()   # same contents: not sent (sync_state), and if it were, no rebuild
cs.replace_reference({"table": "game_items", "columns": cols, "rows": [list(x) for x in gi]})
checks.append(("same game_items again: no rebuild", (r[0], cs.state["rebuild"]), (0, False)))
quantity = lambda: cs.DB.execute("SELECT quantity_assumed FROM sales WHERE item_name = 'Work Gloves'").fetchone()
q_equip = quantity()
pc.db.execute("UPDATE game_items SET category = 'Etc' WHERE item_id = 2")
pc.db.commit()
r = pc.sync()
flag = cs.state["rebuild"]
stored = cs.DB.execute("SELECT version FROM sales_rules").fetchone()[0]
checks.append(("game_items changed: sent, every sale to be worked out again (also after a restart first)",
               (r[0], flag, stored != cs.rules_version()), (1, True, True)))
cs.record_sales()
checks.append(("...and the gloves, Etc now, sold on first sight as one bundle assumed (Equip: exactly one)",
               (q_equip, quantity(), cs.DB.execute("SELECT version FROM sales_rules").fetchone()[0] == cs.rules_version()), ((0,), (1,), True)))
other.close()

# ---- M4 / L5 / L6: every verification flag published; unverified never shown as verified ----
server()
pc = PC("pc_flags")
pc.scan("2026-10-09T10:00:00-06:00", [("Work Gloves", 0, 5000, 1, 1, 1), ("Arrows", 10, 100, 0, 1, 1)], seller="Sure")
pc.scan("2026-10-09T10:01:00-06:00", [("Work Gloves", 0, 5000, 1, 0, 1), ("Iron Ore", 5, 300, 0, 0, 1)],
        seller="Guess", seller_checked=0, title_checked=None, room=2)   # name OCR-guessed; title not known (older scan)
pc.sync()
cs.record_sales()
got = {r[0]: r[1:] for r in cs.DB.execute("SELECT seller, quantity, quantity_assumed, name_verified, item_id_verified, "
                                          "seller_verified, title_verified FROM sales")}
checks.append(("sales: seller/title flags from the scan (NULL stays NULL); unverified name: game id not verified, "
               "an Equip not taken as exactly one (L5)",
               got, {"Sure": (1, 0, 1, 1, 1, 1), "Guess": (1, 1, 0, 0, 0, None)}))
old_cols = ["item_name", "quantity", "bundle_size", "price", "price_each", "channel", "room", "shop_x", "shop_y", "seller",
            "shop_title", "last_checked", "slot", "item_id", "category", "item_type", "is_cash", "stats", "name_checked",
            "price_checked", "stats_checked", "scan_id", "listing_id", "last_visit_unopened", "last_visit_outcome",
            "room_visit_complete", "room_visited_at"]
for view, before_cols in (("current_offers", old_cols), ("previous_offers", old_cols + ["last_seen", "reason"])):
    cur = cs.DB.execute(f"SELECT * FROM {view}")
    names = [d[0] for d in cur.description]
    checks.append((f"{view}: the flags added at the end, the older columns as they were",
                   names, before_cols + ["seller_checked", "title_checked", "item_id_checked",   # (+ the game server's data, 2026-11-15)
                                         "listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "pet_level",
                                         "source", "seller_id"]))
offers = {r[0]: r[1:] for r in cs.DB.execute("SELECT item_name, name_checked, item_id_checked, seller_checked, title_checked FROM current_offers")}
checks.append(("current_offers: the flags as read", offers, {"Arrows": (1, 1, 1, 1), "Iron Ore": (0, 1, 0, None)}))

# the review page's JSON (and its connections closed: L8)
opened, real_connect = [], sqlite3.connect


def tracking_connect(*a, **k):
    c = real_connect(*a, **k)
    opened.append(c)
    return c


httpd = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{httpd.server_address[1]}"
cs.TOKEN = "t"
sqlite3.connect = tracking_connect
try:
    get = lambda path, auth=False: json.loads(urllib.request.urlopen(urllib.request.Request(
        url + path, headers={"Authorization": "Bearer t"} if auth else {}), timeout=30).read())
    sl, qu, scan1, status = get("/api/sales"), get("/api/quotes"), get("/api/scan?id=1"), get("/api/status", auth=True)
    sl, qu = ([dict(zip(d["cols"], v)) for v in d["rows"]] for d in (sl, qu))   # (rows as lists of values under "cols")
    coverage = get("/api/coverage", auth=True)
    try:
        get("/api/coverage")
        coverage_open = True
    except urllib.error.HTTPError as e:
        coverage_open = e.code != 401
    public = urllib.request.urlopen(url + "/", timeout=30).read().decode()   # the server's page: market.html
finally:
    sqlite3.connect = real_connect
    httpd.shutdown()
    httpd.server_close()


def closed(c):
    try:
        c.execute("SELECT 1")
        return False
    except sqlite3.ProgrammingError:
        return True


want_sale = ("name_verified", "price_verified", "item_id_verified", "stats_checked", "seller_verified", "title_verified")
want_quote = ("name_checked", "price_checked", "item_id_checked", "stats_checked", "seller_checked", "title_checked")
checks.append(("review JSON: sales, quotes and a scan's sales carry every flag",
               (all(k in s for s in sl for k in want_sale), all(k in x for x in qu for k in want_quote),
                all(k in s for s in scan1["sales"] for k in want_sale)), (True, True, True)))
# The review page (review.html, on the PCs) and the public page the server shows (market.html, 188e6c4).
page = open(os.path.join(ROOT, "review", "review.html"), encoding="utf-8").read()
checks.append(("public page: NULL counts as not verified; 'Not verified' looks at every flag",
               ("const notOk = v => v !== 1;" in public, ".some(notOk)" in public,
                "=== 0, \"" not in public and "flagIf(!r." not in public), (True, True, True)))
checks.append(("review page: NULL counts as not verified; 'Not verified' looks at every flag",
               ("const notOk = v => v !== 1;" in page, "Object.values(checks(t, r)).some(notOk)" in page,
                "r.name_checked === 0" not in page and "r.price_checked === 0" not in page), (True, True, True)))
# (but the ops database's one connection, central_server.OPS: opened by the first request that needs it and kept for the
#  server's life on purpose, ops(); LINUX_PORT.md called it this check's one failure)
checks.append(("every database connection the requests opened is closed (L8), but the server's lasting ops connection",
               (len(opened) >= 4, all(closed(c) for c in opened if c is not cs.OPS), cs.OPS is None or not closed(cs.OPS)),
               (True, True, True)))
checks.append(("/api/status: the machine names only (no counts read over every scan)", sorted(status), ["uploads"]))
checks.append(("/api/coverage: every room's last crawl and the busy channels, as lists; not without the token",
               (isinstance(coverage.get("rooms"), list), isinstance(coverage.get("active"), list), "now" in coverage,
                all(len(r) == 4 for r in coverage["rooms"]), coverage_open), (True, True, True, True, False)))

# a PC whose sales table is still the older layout: the review page shows the flags as not known
legacy = sqlite3.connect(":memory:")
legacy.execute("CREATE TABLE sales (id INTEGER PRIMARY KEY, kind TEXT)")
checks.append(("older sales layout: seller/title flags read as NULL", review_server.sale_flags(legacy, "s."),
               "NULL AS seller_verified, NULL AS title_verified"))

# ---- L7: scans whose sales failed are tried again (at the start, then every REBUILD_EVERY_S) ----
server()
pc = PC("pc_errors")
pc.scan("2026-10-09T10:00:00-06:00", [("Arrows", 10, 100, 0)])
pc.scan("2026-10-09T11:00:00-06:00", [("Arrows", 7, 100, 0)])
pc.sync()
cs.record_sales()   # (the start's rebuild)
pc.db.execute("UPDATE listings SET quantity = 6 WHERE scan_id = 2")
pc.db.commit()
pc.sync()
real, fail = sales.record_for_scan, {"on": True}


def flaky(db, scan_id):
    if fail["on"]:
        raise RuntimeError("made up")
    return real(db, scan_id)


sales.record_for_scan = flaky
try:
    cs.record_sales()
    failed = count("SELECT COUNT(*) FROM scans WHERE session_note LIKE 'error:%'")
    fail["on"] = False
    cs.record_sales()   # not due yet
    still = count("SELECT COUNT(*) FROM scans WHERE session_note LIKE 'error:%'")
    cs.state["last_retry"] = 0.0   # REBUILD_EVERY_S later (or a restart: start_state)
    cs.record_sales()
    after = count("SELECT COUNT(*) FROM scans WHERE session_note LIKE 'error:%'")
finally:
    sales.record_for_scan = real
checks.append(("failed scan noted, tried again when due, then recorded", (failed, still, after), (1, 1, 0)))
checks.append(("...= rebuild", equals_rebuild(pc), True))
cs.start_state(cs.DB)
checks.append(("a start tries failed scans at its first round", cs.state["last_retry"], 0.0))

# ---- L4: a crawl's room picture only from its own machine's screenshots ----
server()
cs.ingest({"machine": "desk2", "table": "crawls", "rows": [{"id": 7, "started_at": "2026-10-09T10:00:00-06:00", "channel": 1, "room": 1}]})
crawl = cs.DB.execute("SELECT id, started_at, channel, room, machine FROM crawls").fetchone()
crawl = dict(zip(("id", "started_at", "channel", "room", "machine"), crawl))
checks.append(("central: the crawl's machine's folder only", review_server.crawl_roots(cs.DB, crawl),
               [os.path.abspath(os.path.join(TMP, "images", "desk2", "captures"))]))
checks.append(("a PC (a crawl without its machine): its own folders",
               review_server.crawl_roots(sqlite3.connect(":memory:"), {k: v for k, v in crawl.items() if k != "machine"}),
               review_server.capture_roots()))

# ---- a scan sent again with only its seller's capitals changed is not worked out again (2026-11-30: a 2-week-old scan
#      renamed Pomzalp -> PomZalp held every upload behind a redo of 667,079 scans); a real change still is ----
server()
pc = PC()
c1 = pc.crawl("2026-10-09T10:00:00-06:00")
s1 = pc.scan("2026-10-09T10:00:00-06:00", [("Arrows", 1, 10, 0)], seller="Baggie", crawl=c1)
pc.sync()
cs.record_sales()
pc.db.execute("UPDATE scans SET seller = 'BAGGIE' WHERE id = ?", (s1,))
pc.db.commit()
pc.sync()
checks.append(("sent again, only the seller's capitals changed: still worked out, the new spelling kept",
               (count("SELECT COUNT(*) FROM scans WHERE session_note IS NULL"), count("SELECT seller FROM scans")),
               (0, "BAGGIE")))
pc.db.execute("UPDATE listings SET price = 12 WHERE scan_id = ?", (s1,))
pc.db.commit()
pc.sync()
checks.append(("... then its price changed: worked out again", count("SELECT COUNT(*) FROM scans WHERE session_note IS NULL"), 1))
checks.append(("...= rebuild", equals_rebuild(pc), True))

# ---- each uploaded row found again by its own key (machine, its own id), never stored twice (owner, 2026-12-06: "if you
#      upload the exact same data don't you just overwrite the last one and its fine?") ----
server()
cs.ingest({"machine": "pc", "table": "crawls", "rows": [{"id": 7, "started_at": "2026-12-06T01:00:00Z", "channel": 5, "room": 3}]})
ks = {"id": 8, "scanned_at": "2026-12-06T01:00:05Z", "channel": 5, "room": 3, "seller": "S", "crawl_id": 7}
kl = [{"id": 1, "scan_id": 8, "position": 0, "item_name": "x", "item_id": 2040804, "quantity": 3, "bundle_size": 1, "price": 50, "sold": 0},
      {"id": 2, "scan_id": 8, "position": 1, "item_name": "y", "item_id": 2040805, "quantity": 1, "bundle_size": 1, "price": 70, "sold": 0}]
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": ks, "listings": kl}]})
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": ks, "listings": kl}]})
checks.append(("a scan sent twice (an upload timed out after the server kept it): one scan, its quotes once each",
               (count("SELECT count(*) FROM scans"), count("SELECT count(*) FROM listings")), (1, 2)))
kl2 = [dict(kl[0], quantity=2)]
cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": ks, "listings": kl2}]})
checks.append(("...sent again changed (slot 0 now 2 left, slot 1 gone): overwritten in place, the gone one deleted",
               cs.DB.execute("SELECT position, quantity FROM listings").fetchall(), [(0, 2)]))
cs.ingest({"machine": "other", "table": "scans", "rows": [{"scan": dict(ks, crawl_id=None), "listings": kl2}]})
checks.append(("another PC's scan with the same row id: its own row", count("SELECT count(*) FROM scans"), 2))
cs.ingest({"machine": "pc", "table": "crawl_shops", "rows": [{"rowid": 4, "crawl_id": 7, "x": 1, "y": 2, "outcome": "logged", "scan_id": 8}]})
cs.ingest({"machine": "pc", "table": "crawl_shops", "rows": [{"rowid": 4, "crawl_id": 7, "x": 1, "y": 2, "outcome": "full", "scan_id": None}]})
checks.append(("a shop-per-room sent again: overwritten by its room visit and own id",
               tuple(cs.DB.execute("SELECT count(*), max(outcome) FROM crawl_shops").fetchone()), (1, "full")))
cs.delete_rows({"machine": "pc", "table": "crawl_shops", "ids": [4]})
checks.append(("...deleted on the PC: deleted here (found by its machine's room visits)", count("SELECT count(*) FROM crawl_shops"), 0))
cs.delete_rows({"machine": "pc", "table": "scans", "ids": [8]})
checks.append(("a scan deleted on the PC: gone here with its quotes; the other PC's kept",
               (cs.DB.execute("SELECT machine FROM scans").fetchall(), count("SELECT count(*) FROM listings")), ([("other",)], 1)))

cs.DB.close()
bad = 0
for name, got, want_ in checks:
    ok = got == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want_}")
shutil.rmtree(TMP, ignore_errors=True)
print("FAILURES:", bad)
