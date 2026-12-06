"""The incremental upload (sync_client's change log, owner 2026-10-18: "correctness needs to not be lowered at all")
sends exactly what the full one does. Two identical made-up PC databases get the same changes, round after round: one
uploads with every row compared (full=True, as before the change log), the other by its change log. After every round
both must have posted the same rows (table, key, fingerprint) and deletions, hold the same "sent" records, and the
central server (its real handlers, in this process) must hold the same rows for both. Covered: new scans and listings,
an old listing corrected (reverify), an old scan's field, a mass update that changes no fingerprint (sales' rebuild),
deletions, a row waiting for another (_arrived), crawl_shops / crawls / channel_log / item_kinds changes, the log pruned
when the scraper opens market.db again, a gap in the log and a missing trigger (both: a full round). Prints each case and
ends with "FAILURES: n"."""
import json, os, sqlite3, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_syncinc_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import schema                 # noqa: E402
import sync_client            # noqa: E402

fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok  " if ok else "FAIL") + f" {name}" + ("" if ok else f" | got {got!r} want {want!r}"), flush=True)
    if not ok:
        fails.append(name)


posted = {"A": [], "B": []}
WHO = [None]


def fake_post(cfg, path, data, ctype="application/json", extra=None):
    body = json.loads(json.dumps(data))
    if path == "/api/ingest":
        for r in body["rows"]:
            key = r["scan"]["id"] if body["table"] == "scans" else r.get("rowid", r.get("id", r.get("item_name")))
            posted[WHO[0]].append(("ingest", body["table"], key, sync_client.fingerprint(r)))
    elif path == "/api/delete":
        posted[WHO[0]].append(("delete", body["table"], tuple(body["ids"])))
    return {"/api/ingest": cs.ingest, "/api/delete": cs.delete_rows, "/api/reference": cs.replace_reference}[path](body)


sync_client.post = fake_post
if cs.DB is not None:
    cs.DB.close()
cs.DB = cs.open_db()
cs.start_state(cs.DB)


class PC:
    def __init__(self, name, machine):
        self.name, self.cfg = name, {"machine": machine, "server": "http://unused", "token": "t"}
        self.path, self.state = os.path.join(TMP, name + ".db"), os.path.join(TMP, name + "_state.db")
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
                        "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER)")
        self.db.executemany("INSERT INTO game_items VALUES (?, ?, 'Use', 'Use', 0, 0, NULL, NULL)",
                            [(1, "Arrows"), (2, "Iron Ore"), (3, "Blue Potion")])
        schema.ensure(self.db)
        self.db.execute("CREATE TABLE channel_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL, "
                        "channel INTEGER, expected INTEGER, note TEXT)")
        self.db.commit()
        self.open()

    def open(self):   # (what shop_reader.open_db does: the change log, and the handled part of it cleared)
        sync_client.STATE_PATH = self.state
        sync_client.ensure_change_log(self.db)

    def sync(self, full):
        WHO[0] = self.name
        sync_client.STATE_PATH = self.state
        ro = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        st = sync_client.open_state()
        try:
            sync_client.sync_db(self.cfg, ro, st, full=full)
        finally:
            ro.close()
            st.close()
        return sync_client.LAST_ROUND[0]

    def sent(self):
        st = sqlite3.connect(self.state)
        try:
            return st.execute("SELECT tbl, key, hash FROM sent ORDER BY tbl, key").fetchall()
        finally:
            st.close()


A, B = PC("A", "desk1"), PC("B", "desk2")


def both(sql, args=()):
    for pc in (A, B):
        pc.db.execute(sql, args)
        pc.db.commit()


def crawl(at, ch=1, room=1):
    both("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, shops_failed, finished_all, "
         "channel_confirmed) VALUES (?, ?, ?, ?, 1, 1, 0, 1, 1)", (at, at, ch, room))
    return A.db.execute("SELECT MAX(id) FROM crawls").fetchone()[0]


def scan(at, items, seller="Baggie", crawl_id=None):
    both("INSERT INTO scans (scanned_at, started_at, channel, room, seller, shop_title, title_checked, seller_checked, "
         "image_path, sign_x, sign_y, complete, crawl_id) VALUES (?, ?, 1, 1, ?, 'Cheap', 1, 1, "
         "'C:/x/captures/2026-10-18/ch1-fm1/a_rows.png', 100, 200, 1, ?)", (at, at, seller, crawl_id))
    sid = A.db.execute("SELECT MAX(id) FROM scans").fetchone()[0]
    for pos, (name, qty, price) in enumerate(items):
        both("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, raw_price, name_checked, "
             "item_id, price_checked, item_id_checked) VALUES (?, ?, ?, ?, 1, ?, 0, ?, 1, NULL, 1, 1)",
             (sid, pos, name, qty, price, str(price)))
    if crawl_id:
        both("INSERT INTO crawl_shops (crawl_id, x, y, outcome, scan_id) VALUES (?, 100, 200, 'logged', ?)", (crawl_id, sid))
    return sid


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


def server_rows(machine):
    """The central rows of one machine, by its own ids (scans with their listings, crawl_shops, crawls, channel_log; a
    quote by its scan's own id and its slot)."""
    o = {k: l for k, (m, l) in own_ids(cs.DB).items() if m == machine}
    out = {}
    for tbl in ("scans", "listings", "crawls", "crawl_shops", "channel_log"):
        cols = [r[1] for r in cs.DB.execute(f"PRAGMA table_info({tbl})")]
        rows = []
        idcol = "rowid" if tbl == "crawl_shops" else "id"
        for r in cs.DB.execute(f"SELECT {idcol}, * FROM {tbl}"):
            local = o.get((tbl, r[0]))
            if local is None:
                continue
            d = dict(zip(cols, r[1:]))
            for c, t in (("scan_id", "scans"), ("crawl_id", "crawls")):
                if d.get(c) is not None:
                    d[c] = o.get((t, d[c]), ("?", d[c]))
            d.pop("id", None), d.pop("machine", None), d.pop("local_id", None)   # (the machine's own name and id, aside)
            rows.append((local, tuple(sorted((k, repr(v).replace(machine, "PC")) for k, v in d.items()))))
        out[tbl] = sorted(rows)
    return out


def round_(name, expect_full_b=None):
    posted["A"].clear(), posted["B"].clear()
    A.sync(full=True)
    kind = B.sync(full=False)
    check(f"{name}: the same rows posted", sorted(posted["B"]), sorted(posted["A"]))
    check(f"{name}: the same 'sent' records", B.sent(), A.sent())
    check(f"{name}: the server holds the same rows for both", server_rows("desk2"), server_rows("desk1"))
    if expect_full_b is not None:
        check(f"{name}: B's round was {'full' if expect_full_b else 'by the change log'} ({kind})",
              kind == "full", expect_full_b)
    return kind


c1 = crawl("2026-10-18T07:00:00-06:00")
s1 = scan("2026-10-18T07:00:05-06:00", [("Arrows", 100, 10), ("Iron Ore", 5, 300)], crawl_id=c1)
s2 = scan("2026-10-18T07:00:09-06:00", [("Blue Potion", 20, 50)], seller="Cozy", crawl_id=c1)
both("INSERT INTO channel_log (at, event, channel) VALUES ('2026-10-18T07:00:00-06:00', 'read', 1)")
both("INSERT INTO item_kinds (item_name, has_stats) VALUES ('Arrows', 0)")
sync_client.SCAN_PAGE = 1   # (scans are read and sent a page at a time: here every scan is its own page)
round_("1 first round", expect_full_b=True)
check("1: every scan and its listings arrived, a page at a time",
      (len(server_rows("desk1")["scans"]), len(server_rows("desk1")["listings"])), (2, 3))
round_("2 nothing new", expect_full_b=False)
c2 = crawl("2026-10-18T07:05:00-06:00", room=2)
s3 = scan("2026-10-18T07:05:05-06:00", [("Arrows", 50, 11)], seller="Dory", crawl_id=c2)
k = round_("3 a new crawl, scan, listings and crawl_shops row", expect_full_b=False)
check("3: B compared only what changed", k, "2 changed")
both("UPDATE listings SET item_name = 'Iron Ore', name_checked = 0 WHERE scan_id = ? AND position = 0", (s1,))   # (reverify)
both("UPDATE scans SET excluded = 'auto: test' WHERE id = ?", (s2,))
round_("4 an old listing corrected, an old scan's field changed", expect_full_b=False)
both("UPDATE scans SET session_id = NULL, session_note = 'rebuilt'")   # (sales' rebuild: no fingerprint changes)
round_("5 a mass update that changes no fingerprint", expect_full_b=False)
check("5: nothing posted", posted["B"], [])
both("DELETE FROM crawl_shops WHERE scan_id = ?", (s2,))   # (an older scan: deleting the newest is refused, as before)
both("DELETE FROM listings WHERE scan_id = ?", (s2,))
both("DELETE FROM scans WHERE id = ?", (s2,))
round_("6 a scan, its listings and crawl_shops row deleted", expect_full_b=False)
check("6: the deletion posted", any(p[0] == "delete" and p[1] == "scans" for p in posted["B"]), True)
real_arrived = sync_client._arrived
s4 = scan("2026-10-18T07:10:05-06:00", [("Arrows", 9, 12)], seller="Ember", crawl_id=c2)
sync_client._arrived = lambda row, refs, st: not (row.get("id") == s4 or row.get("scan_id") == s4)   # (s4 must wait)
round_("7 a scan waiting for another row", expect_full_b=False)
check("7: s4 not sent yet", any(k == s4 for _, t, k, _ in [p for p in posted["B"] if p[0] == "ingest"] if t == "scans"), False)
sync_client._arrived = real_arrived
round_("8 the waiting scan goes up the next round (nothing else changed)", expect_full_b=False)
check("8: s4 sent", any(p[0] == "ingest" and p[1] == "scans" and p[2] == s4 for p in posted["B"]), True)
both("UPDATE crawl_shops SET outcome = 'full' WHERE scan_id = ?", (s1,))
both("UPDATE crawls SET channel_confirmed = 0 WHERE id = ?", (c1,))   # (channel.py's later read)
both("INSERT INTO channel_log (at, event, channel) VALUES ('2026-10-18T07:11:00-06:00', 'change', 2)")
both("INSERT OR REPLACE INTO item_kinds (item_name, has_stats) VALUES ('Arrows', 1)")
round_("9 crawl_shops, crawls, channel_log, item_kinds changed", expect_full_b=False)
n_before = B.db.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0]
A.open(), B.open()   # (the scraper started again: the handled part of the log cleared)
check("10: the handled change log cleared on opening", B.db.execute("SELECT COUNT(*) FROM sync_changes").fetchone()[0] < n_before
      or n_before == 0, True)
s5 = scan("2026-10-18T07:12:05-06:00", [("Blue Potion", 3, 60)], seller="Fern", crawl_id=c2)
round_("10 after the log was cleared: a new scan", expect_full_b=False)
s6 = scan("2026-10-18T07:13:05-06:00", [("Iron Ore", 1, 999)], seller="Gale", crawl_id=c2)
last = int(sqlite3.connect(B.state).execute("SELECT v FROM meta WHERE k = 'last_seq'").fetchone()[0])
B.db.execute("DELETE FROM sync_changes WHERE seq = (SELECT MAX(seq) FROM sync_changes WHERE seq > ?) "
             "AND (SELECT COUNT(*) FROM sync_changes WHERE seq > ?) > 1", (last, last))   # (a gap inside: an entry gone unseen)
B.db.commit()
check("11: an unhandled entry was removed", B.db.total_changes > 0, True)
round_("11 a gap in the change log: a full round", expect_full_b=True)
both("DROP TRIGGER sync_listings_upd")
both("UPDATE listings SET price = 77 WHERE scan_id = ?", (s5,))
round_("12 a trigger missing: full rounds", expect_full_b=True)
A.open(), B.open()   # (the scraper puts it back)
both("UPDATE listings SET price = 78 WHERE scan_id = ?", (s5,))
round_("13 the trigger back: a full round first (the change log restarts)", expect_full_b=True)
both("UPDATE listings SET price = 79 WHERE scan_id = ?", (s5,))
round_("14 then by the change log again", expect_full_b=False)
st = sqlite3.connect(B.state)
st.execute("UPDATE meta SET v = '0' WHERE k = 'full_at'")   # (a day since the last full round)
st.commit(), st.close()
round_("15 a day since the last full round: a full round", expect_full_b=True)
print(f"FAILURES: {len(fails)}")
