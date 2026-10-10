"""The central server: every scraping PC uploads its data here (sync_client.py), and the review page is
served from here, password-protected.

Data: one SQLite database, MARKET_ROOT/central.db, with the same tables as each PC's market.db, plus
`origin`, which maps each machine's own row ids to the central ones. Screenshots go to
MARKET_ROOT/images/<machine>/captures/... (the same layout as on the PC) and are kept IMAGE_DAYS days.

Uploads (each needs the header "Authorization: Bearer <INGEST_TOKEN>"):
    POST /api/ingest     {"machine": "desk1", "table": "scans", "rows": [...]}   rows as in the PC's
                         database; a scan comes with its listings ({"scan": {...}, "listings": [...]})
    POST /api/files      a zip of screenshots (paths inside it as on the PC: captures/...)
    POST /api/reference  {"table": "game_items", "columns": [...], "rows": [[...], ...]}  (replaced whole)
    POST /api/correct    {"corrections": [{"listing": central id, "set": {...}, "note": "..."}]}  fixes worked
                         out here from the uploaded readings (deploy/verify_central.py); kept over re-uploads
Sales: worked out in the order the shops were visited, not the order uploads arrive (sales.record_new): a
new scan, or a scan sent again because it changed on the PC (a correction), waits in the database
(session_note IS NULL) until the worker records it; one visited before scans already recorded makes those
be worked out again, at most every REBUILD_EVERY_S seconds when that's more than REDO_NOW scans. After a
(re)start with a changed sales.py (a deploy may bring new sales rules) everything is worked out again
(sales.rebuild).
An upload pointing at a row that hasn't arrived yet (a scan of a crawl not sent yet) is refused: the PC
sends it again next round, after that row.

    MARKET_ROOT=/srv/market INGEST_TOKEN=... REVIEW_PASSWORD=... python3 central_server.py [--port 8765]
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import sqlite3
import threading
import time
import zipfile
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.environ.setdefault("MARKET_ROOT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "central"))
os.environ.setdefault("MARKET_DB", os.path.join(ROOT, "central.db"))
import review_server   # noqa: E402  (reads MARKET_ROOT / MARKET_DB)
# The public page: Sales and Quotes only (the full checking tool, review.html, is for a scraping PC's own data)
review_server.PAGE = os.path.join(review_server.CODE, "review", "market.html")
import sales           # noqa: E402
import schema          # noqa: E402

DB_PATH = os.environ["MARKET_DB"]
IMAGES = os.path.join(ROOT, "images")
TOKEN = os.environ.get("INGEST_TOKEN")
IMAGE_DAYS = 14
REBUILD_EVERY_S = 600
REDO_NOW = 2000   # scans already recorded that are worked out again at once after a late one (0.4 s on desk2)
MAX_BODY = 200 * 1024 * 1024

# Which columns point at rows of which table (machine ids, mapped to central ids on arrival).
REFS = {"scans": {"crawl_id": "crawls"},
        "listings": {"scan_id": "scans", "reused_from": "listings"},
        "crawl_shops": {"crawl_id": "crawls", "scan_id": "scans"}}
IMAGE_COLUMNS = {"scans": ("image_path", "title_image", "seller_image")}
COMPUTED = {"scans": ("session_id", "session_note")}   # worked out here by sales.py, not taken from the PC
TABLES = ("crawls", "scans", "listings", "crawl_shops", "channel_log", "item_kinds")
REFERENCE_TABLES = ("game_items", "nx_boxes", "nx_box_items")

write_lock = threading.Lock()
state = {"rebuild": True, "last_rebuild": 0.0}   # rebuild: work every sale out again (start_state: sales.py changed)


def open_db():
    db = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    schema.ensure(db)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS channel_log (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL,
            channel INTEGER, expected INTEGER, note TEXT);
        CREATE TABLE IF NOT EXISTS origin (       -- a machine's row id -> the central row id
            machine TEXT NOT NULL, tbl TEXT NOT NULL, local_id INTEGER NOT NULL, central_id INTEGER NOT NULL,
            PRIMARY KEY (machine, tbl, local_id));
        CREATE INDEX IF NOT EXISTS idx_origin_central ON origin(tbl, central_id);
        CREATE TABLE IF NOT EXISTS uploads (      -- when each machine last sent something
            machine TEXT PRIMARY KEY, last_at TEXT, rows INTEGER DEFAULT 0, files INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sales_rules (version TEXT);   -- the sales.py every sale was last worked out with
        CREATE TABLE IF NOT EXISTS corrections (  -- fixes made here (deploy/verify_central.py) to a machine's rows
            machine TEXT NOT NULL, tbl TEXT NOT NULL, local_id INTEGER NOT NULL, col TEXT NOT NULL,
            value, was, note TEXT, at TEXT, PRIMARY KEY (machine, tbl, local_id, col));
    """)
    if "machine" not in [r[1] for r in db.execute("PRAGMA table_info(scans)")]:
        db.execute("ALTER TABLE scans ADD COLUMN machine TEXT")   # which PC scraped it
    db.commit()
    return db


DB = None


def central_id(db, machine, tbl, local_id):
    if local_id is None:
        return None
    r = db.execute("SELECT central_id FROM origin WHERE machine=? AND tbl=? AND local_id=?", (machine, tbl, local_id)).fetchone()
    return r[0] if r else None


def columns(db, tbl):
    return [r[1] for r in db.execute(f"PRAGMA table_info({tbl})")]


def upsert(db, machine, tbl, row, local_id):
    """Insert or update one row from a machine; returns (central id, new?)."""
    row = dict(row)
    row.pop("id", None)
    for col, target in REFS.get(tbl, {}).items():
        if row.get(col) is not None:
            mapped = central_id(db, machine, target, row[col])
            if mapped is None:
                # Not here yet, e.g. a crawl that started after this round read the crawls. Stored as NULL
                # it would stay NULL (the row isn't sent again unless it changes): refused instead, and the
                # PC sends it again next round, after crawls (2026-10-09).
                raise ValueError(f"{tbl}.{col} = {row[col]}: {machine}'s {target} row {row[col]} hasn't arrived yet")
            row[col] = mapped
    for col in IMAGE_COLUMNS.get(tbl, ()):
        if row.get(col):
            row[col] = os.path.join(IMAGES, machine, row[col].replace("\\", "/"))
    for col in COMPUTED.get(tbl, ()):
        row.pop(col, None)
    # A correction made here (correct) stays while the machine still sends the value it replaced; if the
    # machine changes that value itself, its own reading is taken.
    for col, value, was in db.execute("SELECT col, value, was FROM corrections WHERE machine = ? AND tbl = ? AND local_id = ?",
                                      (machine, tbl, local_id)).fetchall():
        if col in row and row[col] == was:
            row[col] = value
    if tbl == "scans":
        row["machine"] = machine
        if (row.get("excluded") or "").startswith("auto:"):
            row["excluded"] = None   # sales.py works these out again here
    cols = [c for c in row if c in columns(db, tbl)]
    existing = central_id(db, machine, tbl, local_id)
    if existing is None:
        cur = db.execute(f"INSERT INTO {tbl} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                         [row[c] for c in cols])
        cid = cur.lastrowid
        db.execute("INSERT INTO origin (machine, tbl, local_id, central_id) VALUES (?, ?, ?, ?)", (machine, tbl, local_id, cid))
        return cid, True
    key = "rowid" if tbl == "crawl_shops" else "id"
    db.execute(f"UPDATE {tbl} SET {', '.join(c + ' = ?' for c in cols)} WHERE {key} = ?", [row[c] for c in cols] + [existing])
    return existing, False


def ingest(body):
    machine, tbl, rows = body["machine"], body["table"], body["rows"]
    if tbl not in TABLES or not machine.replace("-", "").replace("_", "").isalnum():
        raise ValueError("bad table or machine name")
    new_scans = 0
    with write_lock:
        db = DB
        try:
            for r in rows:
                if tbl == "scans":
                    existing = central_id(db, machine, "scans", r["scan"]["id"])
                    old = existing and db.execute("SELECT scanned_at FROM scans WHERE id = ?", (existing,)).fetchone()
                    cid, new = upsert(db, machine, "scans", r["scan"], r["scan"]["id"])
                    for li in r.get("listings", []):
                        upsert(db, machine, "listings", li, li["id"])
                    new_scans += new
                    if not new:   # changed on the PC: worked out again (a new scan has no session_note yet)
                        db.execute("UPDATE scans SET session_note = NULL WHERE id = ?", (cid,))
                        if old and old[0] != r["scan"].get("scanned_at"):
                            # It moved in visit order: what followed its old place is worked out again too, from
                            # the next scan there (sales.record_new, throttled like any late scan; a full rebuild
                            # per moved scan would redo the whole history for each chunk of a PC's fixed times).
                            db.execute("UPDATE scans SET session_note = NULL WHERE id = (SELECT id FROM scans WHERE "
                                       "julianday(scanned_at) >= julianday(:old) AND (julianday(scanned_at), id) > (julianday(:old), :id) "
                                       f"ORDER BY {sales.VISIT_ORDER} LIMIT 1)", {"old": old[0], "id": cid})
                elif tbl == "item_kinds":
                    db.execute("INSERT OR REPLACE INTO item_kinds (item_name, has_stats) VALUES (?, ?)", (r["item_name"], r["has_stats"]))
                else:
                    local_id = r.pop("rowid", None) if tbl == "crawl_shops" else r["id"]
                    cid, _ = upsert(db, machine, tbl, r, local_id)
                    if tbl == "listings":   # a scan's rows changed: worked out again
                        db.execute("UPDATE scans SET session_note = NULL WHERE id = (SELECT scan_id FROM listings WHERE id = ?)", (cid,))
            db.execute("INSERT INTO uploads (machine, last_at, rows) VALUES (?, datetime('now'), ?) "
                       "ON CONFLICT(machine) DO UPDATE SET last_at = excluded.last_at, rows = rows + excluded.rows", (machine, len(rows)))
            db.commit()
        except Exception:
            db.rollback()   # none of a refused upload is kept: the PC sends all of it again
            raise
    return {"ok": True, "rows": len(rows), "new_scans": new_scans}


CORRECTABLE = ("item_name", "name_checked", "stats", "stats_checked", "item_id", "item_id_checked")   # listings


def correct(body):
    """Corrections worked out on the website PC from the uploaded readings and screenshots
    (deploy/verify_central.py): {"corrections": [{"listing": central id, "set": {column: value}, "note": why}]}.
    Each is applied now and kept in `corrections`, so the machine's later uploads of the row don't undo it
    (upsert). The scan's sales are worked out again."""
    n = 0
    with write_lock:
        db = DB
        try:
            for c in body["corrections"]:
                lid, values = int(c["listing"]), c["set"]
                o = db.execute("SELECT machine, local_id FROM origin WHERE tbl = 'listings' AND central_id = ?", (lid,)).fetchone()
                if o is None or not values or any(col not in CORRECTABLE for col in values):
                    raise ValueError(f"listing {lid}: not here, or a column that can't be corrected")
                now = db.execute(f"SELECT {', '.join(values)} FROM listings WHERE id = ?", (lid,)).fetchone()
                for (col, value), current in zip(values.items(), now):
                    old = db.execute("SELECT value, was FROM corrections WHERE machine = ? AND tbl = 'listings' AND local_id = ? AND col = ?",
                                     (o[0], o[1], col)).fetchone()
                    # (corrected again: it still replaces what the machine sent, unless the machine has sent something else since)
                    was = old[1] if old and old[0] == current else current
                    db.execute("INSERT OR REPLACE INTO corrections (machine, tbl, local_id, col, value, was, note, at) "
                               "VALUES (?, 'listings', ?, ?, ?, ?, ?, datetime('now'))", (o[0], o[1], col, value, was, c.get("note")))
                db.execute(f"UPDATE listings SET {', '.join(col + ' = ?' for col in values)} WHERE id = ?", [*values.values(), lid])
                db.execute("UPDATE scans SET session_note = NULL WHERE id = (SELECT scan_id FROM listings WHERE id = ?)", (lid,))
                n += 1
            db.commit()
        except Exception:
            db.rollback()   # all or nothing
            raise
    return {"ok": True, "corrected": n}


def store_files(machine, data):
    """A zip of screenshots: saved under images/<machine>/ (only captures/... paths)."""
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            clean = os.path.normpath(name.replace("\\", "/"))
            if not clean.startswith("captures" + os.sep) or ".." in clean.split(os.sep) or not clean.endswith((".png", ".jpg")):
                continue
            dest = os.path.join(IMAGES, machine, clean)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(z.read(name))
            n += 1
    with write_lock:
        DB.execute("INSERT INTO uploads (machine, last_at, files) VALUES (?, datetime('now'), ?) "
                   "ON CONFLICT(machine) DO UPDATE SET last_at = excluded.last_at, files = files + excluded.files", (machine, n))
        DB.commit()
    return {"ok": True, "files": n}


def replace_reference(body):
    tbl = body["table"]
    if tbl not in REFERENCE_TABLES:
        raise ValueError("bad table")
    cols = body["columns"]
    with write_lock:
        DB.execute(f"DROP TABLE IF EXISTS {tbl}")
        DB.execute(f"CREATE TABLE {tbl} ({', '.join(cols)})")
        DB.executemany(f"INSERT INTO {tbl} VALUES ({', '.join('?' * len(cols))})", body["rows"])
        if tbl == "game_items":
            DB.execute("CREATE INDEX IF NOT EXISTS idx_game_items_name ON game_items(name)")
            DB.execute("CREATE INDEX IF NOT EXISTS idx_game_items_id ON game_items(item_id)")   # sales._game_info
        DB.commit()
    return {"ok": True, "rows": len(body["rows"])}


def rules_version():
    """sales.py's contents, hashed: sales worked out by another version may follow other rules."""
    with open(sales.__file__, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def start_state(db):
    """At start: every sale is worked out again only if sales.py changed since the last time (a deploy that
    brings new rules). Not at every start: it holds up uploads longer the bigger the history gets (8 s for
    35,160 made-up scans on desk2, 2026-10-09; the server is slower); what waits is in the database anyway."""
    stored = db.execute("SELECT version FROM sales_rules").fetchone()
    state.update(rebuild=stored is None or stored[0] != rules_version(), last_rebuild=0.0)


def record_sales():
    """Work out the sessions and sales of the scans waiting (session_note IS NULL), in visit order; all of
    them again when state["rebuild"] (start_state). What waits is in the database, so a restart or an
    error loses nothing; a scan that can't be worked out is noted and doesn't hold up the others (sales.py)."""
    with write_lock:
        try:
            if state["rebuild"]:
                # Once: if more than 1% of the scans fail (a bug in new rules), the rebuild is rolled back and
                # logged, the sales stay as they were, and it's tried again at the next start.
                state["rebuild"], state["last_rebuild"] = False, time.time()
                sales.rebuild(DB, error_share=0.01)
                DB.execute("DELETE FROM sales_rules")
                DB.execute("INSERT INTO sales_rules (version) VALUES (?)", (rules_version(),))
            else:
                due = time.time() - state["last_rebuild"] >= REBUILD_EVERY_S
                if (sales.record_new(DB, max_redo=None if due else REDO_NOW) or 0) > REDO_NOW:
                    state["last_rebuild"] = time.time()
            DB.commit()
        except Exception:
            DB.rollback()   # nothing half done is kept: it's all tried again next round
            raise


def worker():
    """Record sales (record_sales) every 5 seconds; delete screenshots older than IMAGE_DAYS once an hour."""
    last_cleanup = 0.0
    while True:
        time.sleep(5)
        try:
            record_sales()
            if time.time() - last_cleanup > 3600:
                cleanup_images()
                last_cleanup = time.time()
        except Exception as e:   # keep serving; the next round tries again
            print(f"worker error: {type(e).__name__}: {e}", flush=True)


def cleanup_images():
    cutoff = time.time() - IMAGE_DAYS * 86400
    for machine in os.listdir(IMAGES) if os.path.isdir(IMAGES) else []:
        days = os.path.join(IMAGES, machine, "captures")
        for day in os.listdir(days) if os.path.isdir(days) else []:
            path = os.path.join(days, day)
            if os.path.isdir(path) and os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True)


class Handler(review_server.Handler):
    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/ingest", "/api/files", "/api/reference", "/api/correct"):
            return super().do_POST()
        if not TOKEN or self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.send({"error": "unauthorized"}, code=401)
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            return self.send({"error": "too large"}, code=413)
        data = self.rfile.read(length)
        try:
            if path == "/api/files":
                machine = self.headers.get("X-Machine", "")
                if not machine.replace("-", "").replace("_", "").isalnum():
                    raise ValueError("bad machine name")
                self.send(store_files(machine, data))
            elif path == "/api/ingest":
                self.send(ingest(json.loads(data)))
            elif path == "/api/correct":
                self.send(correct(json.loads(data)))
            else:
                self.send(replace_reference(json.loads(data)))
        except (ValueError, KeyError, zipfile.BadZipFile, sqlite3.Error) as e:
            print(f"{path} refused: {type(e).__name__}: {e}", flush=True)   # the PC's log only shows "HTTP Error 400"
            self.send({"error": f"{type(e).__name__}: {e}"}, code=400)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/reference":   # a new scraping PC's starting data (sync_client.py --bootstrap)
            if not TOKEN or self.headers.get("Authorization") != f"Bearer {TOKEN}":
                return self.send({"error": "unauthorized"}, code=401)
            tbl = parse_qs(url.query).get("table", [""])[0]
            if tbl not in REFERENCE_TABLES + ("item_kinds",):
                return self.send({"error": "bad table"}, code=400)
            db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
            cur = db.execute(f"SELECT * FROM {tbl}")
            return self.send({"table": tbl, "columns": [d[0] for d in cur.description], "rows": [list(r) for r in cur]})
        if url.path == "/api/status":   # for the PCs: is the server up, what has it got
            if not TOKEN or self.headers.get("Authorization") != f"Bearer {TOKEN}":
                return self.send({"error": "unauthorized"}, code=401)
            db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
            return self.send({"uploads": [dict(zip(("machine", "last_at", "rows", "files"), r))
                                          for r in db.execute("SELECT machine, last_at, rows, files FROM uploads")],
                              "scans": db.execute("SELECT COUNT(*) FROM scans").fetchone()[0],
                              "sales": db.execute("SELECT COUNT(*) FROM sales").fetchone()[0]})
        return super().do_GET()


def main():
    global DB
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    os.makedirs(IMAGES, exist_ok=True)
    DB = open_db()
    start_state(DB)
    if not TOKEN:
        print("warning: INGEST_TOKEN not set: uploads are refused", flush=True)
    threading.Thread(target=worker, daemon=True).start()
    print(f"central server on {args.host}:{args.port}, data in {ROOT}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
