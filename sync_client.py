"""Upload this PC's scraped data to the central server (central_server.py), every INTERVAL seconds.

Each round: every row of market.db is compared with what was last sent (a fingerprint per row, kept
in sync_state.db), and new or changed rows go up in order (crawls, then each scan with its listings,
then the rest), so corrections made here (reverify.py etc.) reach the server too. Rows deleted here go
too: a scan's listings as they are now, whole rows (crawls, scans with their listings, crawl_shops,
channel_log) deleted on the server by id. A market.db that looks restored from a backup or new (a table's
highest id below what was sent, or many rows gone) is refused: nothing is sent (check_ids). Then new screenshots
from the last IMAGE_DAYS days (item rows, title, seller and tooltip images, and each room with its shops
circled and as the game showed it, as JPEG) go up as zips. The game's reference tables (game_items, nx boxes) are sent whole when they change.
Once an hour (and whenever the disk runs short) files here that are safe to go are deleted and finished packet
recordings compressed, so a scraper can run for weeks: prune (the rules: ROOM_KEEP_DAYS and the lines after it).

Speed (owner, 2026-10-18: "room scraping has to be fast ... correctness needs to not be lowered at all"): the uploads
run in their own low-priority process (start_background; a thread inside the scraper competed with the shop reading for
Python's lock while each round re-read and fingerprinted all 1.2M listings: shops took up to 28 s to read instead of
1-2), and a round only fingerprints the scans (with their listings) and crawl_shops rows that changed since the last
round: triggers in market.db (ensure_change_log, installed by the scraper when it opens it) note every insert, update
and delete there, whoever makes it (the scraper, sales.py, channel.py, reverify.py, a hand edit). Everything else is as
before: the same rows go up, compared with the same fingerprints. A full round (every row, as before) the first time,
once a day (FULL_EVERY_S), and whenever the change log can't be trusted (its triggers missing, a gap in it, a different
database).

Settings in config.local.json (not in git):
    {"machine": "desk1", "server": "https://...", "token": "...", "interval_s": 60}

    python sync_client.py            keep uploading (Ctrl+C to stop)
    python sync_client.py --once     one round, then exit (e.g. after a correction)
    python sync_client.py --once --accept-deletions   rows deleted here on purpose, refused otherwise
                                                      (the newest ones, or many); also lifts a held refusal
                                                      (a restored backup: put the right database back first)
    python sync_client.py --bootstrap   a new scraping PC: create market.db from the server (with a NEW
                                        machine name in config.local.json)
"""
import argparse
import atexit
import glob
import gzip
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "market.db")
STATE_PATH = os.path.join(ROOT, "sync_state.db")
CONFIG = os.path.join(ROOT, "config.local.json")
IMAGE_DAYS = 14
ROOM_SHOTS = ("_room.png", "_room_raw.png")   # the room with its shops circled, and as the game showed it
                                              # (the page circles one shop on that): sent as JPEG (~0.4 MB, not ~1.3)
ROOM_JPEG_QUALITY = 85
CHUNK_ROWS = 500           # rows per upload request
SCAN_PAGE = 2000           # scans read at a time, with their listings: a full round held every listing at once, 1.4 GB
                           # at 1.2 million listings and growing daily, in the runner's scope (code review, 2026-11-22)
ZIP_BYTES = 20 * 2 ** 20   # screenshots per upload request
IMAGE_SUFFIXES = ("_rows.png", "_title.png", "_seller.png", "_sellerbox.png") + ROOM_SHOTS
TABLES = ("crawls", "scans", "crawl_shops", "channel_log", "item_kinds")   # listings go with their scan
REFERENCE_TABLES = ("game_items", "nx_boxes", "nx_box_items")
IMAGE_COLUMNS = ("image_path", "title_image", "seller_image")
ID_TABLES = {"crawls": "id", "scans": "id", "crawl_shops": "rowid", "channel_log": "id"}   # rows deleted here are deleted there
MAX_DELETIONS = 100   # rows of a table deleted since the last round, at most, without --accept-deletions


LOG = None   # a file to write progress to (when run inside the scraper's task), else the console
LOCK_PATH = os.path.join(ROOT, "logs", "sync.lock")   # one uploading process at a time (run)
CHANGE_TABLES = ("scans", "crawl_shops")   # sent by what changed (the change log); the other tables are small: every
#   row compared every round, as before
TRIGGERS = tuple(f"sync_{t}_{op}" for t in ("scans", "listings", "crawl_shops") for op in ("ins", "upd", "del"))
FULL_EVERY_S = 24 * 3600   # a full round (every row compared) at least this often anyway
# Local clean-up (prune; 2026-11-16: the linux PC's disk filled at 14:30, "No space left on device", the scraper and
# market.db's writes failed: screenshots were never deleted here, ~10 GB a day, 96% of it the room shots)
# 2026-11-21 (owner, "automatic storage management" for weeks unattended): one runner wrote ~3 GB a day and the disk
# filled in ~10 days. Since 11-16 every shop is read from packets, so its screenshots are evidence only (uploaded; the
# server keeps IMAGE_DAYS) and the packet recordings are the data itself: kept long, compressed (~19x).
ROOM_KEEP_DAYS = 1     # uploaded screenshots (room shots; rows, title and seller images of a packet-read shop): today's
#   and yesterday's kept here
SMALL_KEEP_DAYS = 30   # everything else in captures/<day>/ (a screen-read shop's images reverify.py reads again,
#   tooltips, sign-in shots)
FAILED_KEEP_DAYS = 7   # captures/<day>/failed/ (full-screen shots regress.py tests on; ~0.35 GB a day)
PACKET_KEEP_DAYS = 30  # captures/packets/ (packet_proxy.py's recordings: the source of every shop read; 90 until 2026-12-16,
#   owner: "cut stored additional per day in half": ~50 MB a day per display, ~13 GB a PC at 90 days)
RECORDING_KEEP_DAYS = 7   # client-server's full sandbox recordings (linux/packet_redirect.sh; ~2 GB a day, ~6x smaller
#   compressed); the scraper doesn't read them
LOG_KEEP_DAYS = 30     # logs/crawl_*.log
FINISHED_S = 3600      # a recording not written to for this long is finished: compressed (.gz), never before
CS_CAPTURES = os.path.join(os.environ.get("MM_CS_DIR") or os.path.expanduser("~/client-server"), "captures")
MIN_FREE_GB = 10       # less free than this: deleted early, oldest first, until there's enough: uploaded screenshots,
#   then failed/ shots, then client-server's recordings, then crawl logs (never packets/ nor market.db)
STOP_FREE_GB = 2       # still less: the scraper stops between rooms (stop_now.txt) and an alert, before market.db fails
PRUNE_EVERY_S = 3600


def say(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    else:
        print(line, flush=True)


def configured():
    return os.path.exists(CONFIG)


def load_config():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("machine", "server", "token"):
        if not cfg.get(key):
            raise SystemExit(f"{CONFIG}: missing {key!r}")
    return cfg


def _pin_server_ip():
    """config "server_ip": the server's name resolves to that IP in this process, for a network whose DNS can't find
    the name (Linux PC, 2026-11-09: the router answered SERVFAIL after the server was rebuilt). HTTPS still checks the
    certificate against the name. shortcut: the IP is fixed by hand, remove the key once the network's DNS finds it."""
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return
    ip, host = cfg.get("server_ip"), urllib.parse.urlparse(cfg.get("server") or "").hostname
    if ip and host:
        real = socket.getaddrinfo
        socket.getaddrinfo = lambda h, *a, **k: real(ip if h == host else h, *a, **k)


_pin_server_ip()   # (every module that talks to the server imports this one)


def post(cfg, path, data, ctype="application/json", extra=None, timeout=120):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    headers = {"Authorization": f"Bearer {cfg['token']}", "Content-Type": ctype, **(extra or {})}
    req = urllib.request.Request(cfg["server"].rstrip("/") + path, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def get(cfg, path, timeout=120):
    return get_new(cfg, path, None, timeout)[0]


def get_new(cfg, path, since, timeout=120):
    """(data, its Last-Modified), or (None, since) when the server's copy is the one we hold (304, no body: the pricing
    feed and the equipment table, central_server.send_pulled_file). Asks for gzip: the website's Caddy compresses
    (the equipment table 8.6 MB -> 3.2, the feed 0.64 -> 0.08; owner, 2026-12-09)."""
    headers = {"Authorization": f"Bearer {cfg['token']}", "Accept-Encoding": "gzip"}
    if since:
        headers["If-Modified-Since"] = since
    req = urllib.request.Request(cfg["server"].rstrip("/") + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return json.loads(body), r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code == 304 and since:
            return None, since
        raise


def bootstrap(cfg):
    """Start a new scraping PC: create market.db with the tables and the game data (item names, stats,
    upgrade slots: what readings are checked against) from the server. Refused if market.db already
    has scans, or if the server already has data from this machine name: a fresh database numbers its
    rows from 1 again, and under an old name those would overwrite that machine's records."""
    if os.path.exists(DB_PATH):
        old = sqlite3.connect(DB_PATH)
        has = old.execute("SELECT 1 FROM sqlite_master WHERE name = 'scans'").fetchone() and             old.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
        old.close()
        if has:
            raise SystemExit(f"{DB_PATH} already has scans: not starting over")
    names = [u["machine"] for u in get(cfg, "/api/status")["uploads"]]
    if cfg["machine"] in names:
        raise SystemExit(f"the server already has data from machine {cfg['machine']!r} (machines: {names}); "
                         "a new PC needs a new machine name in config.local.json, e.g. desk2")
    # every table fetched first, then written in one transaction: the DROPs used to commit at once (Python's
    # sqlite3 opens no transaction for them), so a failed fetch (502 on nx_boxes, 2026-11-16) left game_items empty
    data = {tbl: get(cfg, f"/api/reference?table={tbl}") for tbl in REFERENCE_TABLES + ("item_kinds",)}
    import schema
    db = sqlite3.connect(DB_PATH)
    schema.ensure(db)
    db.commit()
    db.execute("BEGIN")
    try:
        for tbl, d in data.items():
            cols = d["columns"]
            if tbl == "item_kinds":
                db.executemany("INSERT OR REPLACE INTO item_kinds (item_name, has_stats) VALUES (?, ?)", d["rows"])
            else:
                db.execute(f"DROP TABLE IF EXISTS {tbl}")
                db.execute(f"CREATE TABLE {tbl} ({', '.join(cols)})")
                db.executemany(f"INSERT INTO {tbl} VALUES ({', '.join('?' * len(cols))})", d["rows"])
            say(f"bootstrap: {tbl}: {len(d['rows'])} rows")
        db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_name ON game_items(name)")
        db.commit()
    except BaseException:
        db.rollback()   # the tables as they were
        raise
    finally:
        db.close()
    say(f"bootstrap: {DB_PATH} ready for machine {cfg['machine']!r}")


def ensure_change_log(db):
    """The scraper, opening market.db: the change log (sync_changes) and its triggers: every insert, update and delete of
    a scan or a listing notes the scan's id, of a crawl_shops row its rowid. Then what the uploader has already handled
    (sync_state.db's last_seq) is cleared from it. Not the central server's database (it doesn't upload)."""
    rows = []
    for t, key, logged in (("scans", "id", "scans"), ("listings", "scan_id", "scans"), ("crawl_shops", "rowid", "crawl_shops")):
        new, old = f"NEW.{key}", f"OLD.{key}"
        rows.append(f"""
            CREATE TRIGGER IF NOT EXISTS sync_{t}_ins AFTER INSERT ON {t} BEGIN
                INSERT INTO sync_changes (tbl, key) VALUES ('{logged}', {new}); END;
            CREATE TRIGGER IF NOT EXISTS sync_{t}_upd AFTER UPDATE ON {t} BEGIN
                INSERT INTO sync_changes (tbl, key) VALUES ('{logged}', {new});
                INSERT INTO sync_changes (tbl, key) SELECT '{logged}', {old} WHERE {old} IS NOT {new}; END;
            CREATE TRIGGER IF NOT EXISTS sync_{t}_del AFTER DELETE ON {t} BEGIN
                INSERT INTO sync_changes (tbl, key) VALUES ('{logged}', {old}); END;""")
    db.executescript("CREATE TABLE IF NOT EXISTS sync_changes (seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT NOT NULL, "
                     "key INTEGER);" + "".join(rows))
    done = handled_seq()
    if done is not None:
        db.execute("DELETE FROM sync_changes WHERE seq <= ?", (done,))
    db.commit()


def handled_seq():
    """The change log's last entry the uploader has handled (sync_state.db), or None."""
    if not os.path.exists(STATE_PATH):
        return None
    try:
        st = sqlite3.connect(f"file:{STATE_PATH}?mode=ro", uri=True, timeout=10)
        try:
            row = st.execute("SELECT v FROM meta WHERE k = 'last_seq'").fetchone()
        finally:
            st.close()
    except sqlite3.Error:
        return None
    return int(row[0]) if row and row[0] is not None else None


def plan_round(db, st, full=False):
    """(keys, mark): keys {table: {key, ...}} of the rows to compare this round (what the change log noted since the last
    round, and the rows that waited for another to arrive), or None for a full round (every row); mark: the change log's
    newest entry, read BEFORE any row (a change after it is noted after it: the next round's), or None without one."""
    have = {n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'sync_%'")}
    if not set(TRIGGERS) <= have:
        return None, None
    # (the highest number ever given to an entry, not MAX(seq): an entry gone from the end would lower that unseen)
    mark = (db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'sync_changes'").fetchone() or (0,))[0]
    meta = dict(st.execute("SELECT k, v FROM meta"))
    last = int(meta["last_seq"]) if meta.get("last_seq") is not None else None
    if full or last is None or time.time() - float(meta.get("full_at") or 0) > FULL_EVERY_S:
        return None, mark
    # (every entry since the last round still there: AUTOINCREMENT numbers them without gaps (a rolled-back insert's
    # number is given again) and only handled ones are ever cleared; anything else, another database or entries gone
    # unseen: a full round)
    n = db.execute("SELECT COUNT(*) FROM sync_changes WHERE seq > ? AND seq <= ?", (last, mark)).fetchone()[0]
    if mark < last or n != mark - last:
        return None, mark
    keys = {t: set() for t in CHANGE_TABLES}
    for t, k in db.execute("SELECT tbl, key FROM sync_changes WHERE seq > ? AND seq <= ?", (last, mark)):
        if k is not None:
            keys.setdefault(t, set()).add(int(k))
    for t, k in st.execute("SELECT tbl, key FROM pending"):
        keys.setdefault(t, set()).add(int(k))
    return keys, mark


def _rows_in(db, sql, keys):
    """sql ("... WHERE {col} IN ({qs}) ...") for every key, 500 at a time."""
    ks, out = sorted(keys), []
    for i in range(0, len(ks), 500):
        chunk = ks[i:i + 500]
        out += db.execute(sql.format(qs=", ".join("?" * len(chunk))), chunk).fetchall()
    return out


def fingerprint(row):
    return hashlib.sha1(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()


def open_state():
    st = sqlite3.connect(STATE_PATH)
    st.executescript("""
        CREATE TABLE IF NOT EXISTS sent (tbl TEXT, key TEXT, hash TEXT, PRIMARY KEY (tbl, key));
        CREATE TABLE IF NOT EXISTS sent_files (path TEXT PRIMARY KEY, size INTEGER, mtime REAL);
        CREATE TABLE IF NOT EXISTS refused (id INTEGER PRIMARY KEY CHECK (id = 1), msg TEXT, at TEXT);  -- (check_ids)
        CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);   -- last_seq, full_at (plan_round)
        CREATE TABLE IF NOT EXISTS pending (tbl TEXT, key INTEGER, PRIMARY KEY (tbl, key));   -- rows waiting (_arrived)
    """)
    return st


def relative(path):
    """A screenshot path as the server stores it: from its captures folder on (captures/...). Cut at the
    folder's name, not relative to this project: a path saved by a copy of the project elsewhere (another
    folder, a renamed user) went up as NULL and the row was marked sent (audit 2026-10-09)."""
    if not path:
        return path
    parts = path.replace("\\", "/").split("/")
    if "captures" not in parts:
        return None
    i = len(parts) - 1 - parts[::-1].index("captures")   # the last one: the project's own folder may be inside another "captures"
    return "/".join(parts[i:])


class Refused(Exception):
    """market.db doesn't look like the database the rows already sent came from: nothing is sent."""


def _refuse(st, msg):
    """Refused(msg), recorded so that it sticks (check_ids)."""
    st.execute("INSERT OR REPLACE INTO refused (id, msg, at) VALUES (1, ?, datetime('now'))", (msg,))
    st.commit()
    return Refused(msg)


def check_ids(db, st, accept_deletions=False):
    """The rows sent before that market.db no longer has: {table: [keys]}, to delete on the server too.

    Refused (nothing sent, nothing marked) when a table's highest id is below the highest one already
    sent, or when more than MAX_DELETIONS of a table's rows are gone: market.db restored from a backup
    (market_backup_*.db) or started over. Its new rows would reuse ids the server already holds for other
    rows and overwrite them, and the rows only the server still has would be deleted (audit 2026-10-09).
    accept_deletions (--accept-deletions): rows deleted here on purpose (e.g. the newest scan, by hand).
    A refusal sticks (sync_state.db) until --accept-deletions: the scraper hands the lost ids out again, and once it
    has reused the last of them both checks pass and its new rows would overwrite the server's (code review
    2026-10-11: restoring the day's newest backup would have cleared the refusal within about an hour)."""
    held = st.execute("SELECT msg, at FROM refused").fetchone()
    if held and not accept_deletions:
        raise Refused(f"{held[0]} (Refused since {held[1]} UTC, whatever market.db holds now: the refusal stays "
                      "until a round with --accept-deletions succeeds.)")
    gone = {}
    fast = _attach_state(db, st)
    try:
        for tbl, key in ID_TABLES.items():
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone()
            if fast:
                top = _gone_in_sql(db, tbl, key, exists)
                if top is None:
                    continue
                top_sent, top_here, gone[tbl] = top
            else:
                sent = [k for (k,) in st.execute("SELECT key FROM sent WHERE tbl = ?", (tbl,))]
                if not sent:
                    continue
                have = {str(k) for (k,) in db.execute(f"SELECT {key} FROM {tbl}")} if exists else set()
                top_sent, top_here = max(int(k) for k in sent), max((int(k) for k in have), default=0)
                gone[tbl] = sorted((k for k in sent if k not in have), key=int)
            _check_gone(st, tbl, top_sent, top_here, gone[tbl], accept_deletions)
    finally:
        if fast:
            db.execute("DETACH DATABASE sync_state")
    return gone


def _attach_state(db, st):
    """sync_state.db attached to market.db's connection as sync_state (check_ids then compares in SQLite), when st has
    nothing uncommitted (the attached file shows only what's committed). True if attached."""
    if st.in_transaction:
        return False
    try:
        db.execute("ATTACH DATABASE ? AS sync_state", (STATE_PATH,))
    except sqlite3.Error:
        return False
    return True


def _gone_in_sql(db, tbl, key, exists):
    """check_ids' (top_sent, top_here, gone) for one table, in SQLite: the keys sent that market.db no longer has, as
    the plain Python sets give them, for a third of the CPU (2026-12-12, linux-B :7's copy: 1.47 -> 0.49 s a round,
    every minute; owner: "make it less cpu draining but the exact same scraper outcome"). None if nothing was sent."""
    top_sent = db.execute("SELECT MAX(CAST(key AS INTEGER)) FROM sync_state.sent WHERE tbl = ?", (tbl,)).fetchone()[0]
    if top_sent is None:
        return None
    if not exists:
        return top_sent, 0, [k for (k,) in db.execute(
            "SELECT key FROM sync_state.sent WHERE tbl = ? ORDER BY CAST(key AS INTEGER)", (tbl,))]
    top_here = db.execute(f"SELECT MAX({key}) FROM main.{tbl}").fetchone()[0] or 0
    gone = [k for (k,) in db.execute(
        f"SELECT key FROM sync_state.sent WHERE tbl = ? AND NOT EXISTS (SELECT 1 FROM main.{tbl} WHERE {key} = "
        f"CAST(sync_state.sent.key AS INTEGER)) ORDER BY CAST(key AS INTEGER)", (tbl,))]
    return top_sent, top_here, gone


def _check_gone(st, tbl, top_sent, top_here, gone, accept_deletions):
    """check_ids' refusals for one table (raises Refused)."""
    if accept_deletions:
        return
    if top_here < top_sent:
        raise _refuse(st, f"market.db's highest {tbl} id is {top_here}, but {tbl} up to {top_sent} were already "
                          "sent: restored from a backup, or a new database? Nothing sent: its rows would "
                          "overwrite other rows on the server under the same ids.")
    if len(gone) > MAX_DELETIONS:
        raise _refuse(st, f"{len(gone)} {tbl} rows sent before are no longer in market.db (more than "
                          f"{MAX_DELETIONS}): restored from a backup? Nothing sent.")


def send_deletions(cfg, db, st, gone):
    """Delete on the server the rows deleted here (check_ids), a scan with its listings. Returns how many.
    (A listing deleted from a scan that's still here goes with its scan: the server keeps a scan's
    listings as sent.)"""
    n = 0
    for tbl in ("crawl_shops", "scans", "crawls", "channel_log"):   # what points at a row before it
        key = ID_TABLES[tbl]
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone()
        # Still gone: an id used again since check_ids went up as that new row (send_rows), not deleted.
        keys = [k for k in gone.get(tbl, [])
                if not (exists and db.execute(f"SELECT 1 FROM {tbl} WHERE {key} = ?", (int(k),)).fetchone())]
        for i in range(0, len(keys), CHUNK_ROWS):
            chunk = keys[i:i + CHUNK_ROWS]
            try:
                post(cfg, "/api/delete", {"machine": cfg["machine"], "table": tbl, "ids": [int(k) for k in chunk]})
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                say(f"sync: the server doesn't take deletions yet (an older central_server.py): "
                    f"{len(keys) - i} deleted {tbl} rows wait")
                return n
            st.executemany("DELETE FROM sent WHERE tbl = ? AND key = ?", [(tbl, k) for k in chunk])
            st.commit()
            n += len(chunk)
    return n


def changed_rows(db, st, tbl, rows, key_of, sent=None):
    """The rows whose fingerprint differs from what was last sent: [(key, hash, row)]. sent: the table's {key: hash}
    when the caller already read it (a table sent a page at a time)."""
    if sent is None:
        sent = dict(st.execute("SELECT key, hash FROM sent WHERE tbl = ?", (tbl,)))
    out = []
    for row in rows:
        k, h = str(key_of(row)), fingerprint(row)
        if sent.get(k) != h:
            out.append((k, h, row))
    return out


def mark_sent(st, tbl, items):
    st.executemany("INSERT OR REPLACE INTO sent (tbl, key, hash) VALUES (?, ?, ?)", [(tbl, k, h) for k, h, _ in items])
    st.commit()


def _sent_ids(st, tbl):
    return {int(k) for (k,) in st.execute("SELECT key FROM sent WHERE tbl = ?", (tbl,))}


def _arrived(row, refs, st):
    """False if a row this one points at (refs: {column: table}) is here but not sent yet. The tables are read one after
    another while the crawler goes on writing, so a row can point at a scan or crawl saved after that table was read
    (2026-10-11: the server refused 1 round in 10, 3 in a row on the Mac: "crawl_shops.scan_id = 3604: mac's scans
    row 3604 hasn't arrived yet"); such a row waits for the next round. (A row pointing at one deleted here goes:
    the server takes it as pointing at nothing.)"""
    for col, tbl in refs.items():
        k = row.get(col)
        sent = st.sent_cache.get(tbl)
        if sent is None:   # (once per table and round: setdefault(tbl, _sent_ids(...)) read the whole table every row)
            sent = st.sent_cache[tbl] = _sent_ids(st, tbl)
        if k is None or int(k) in sent:
            continue
        if st.db.execute(f"SELECT 1 FROM {tbl} WHERE id = ?", (int(k),)).fetchone():
            return False
    return True


class _State:
    """sync_state.db with a cache of the ids sent per table (for _arrived)."""
    def __init__(self, st, db):
        self.st, self.db, self.sent_cache = st, db, {}

    def execute(self, *a):
        return self.st.execute(*a)


def send_rows(cfg, db, st, keys=None, waiting=None):
    """New or changed rows up (keys: plan_round's, only those rows of CHANGE_TABLES; None: every row). waiting: a set the
    keys of rows not sent because a row they point at hasn't arrived yet are added to, (table, key)."""
    db.row_factory = sqlite3.Row
    total = 0

    def send(tbl, items, payload, step=CHUNK_ROWS):
        for i in range(0, len(items), step):
            chunk = items[i:i + step]
            post(cfg, "/api/ingest", {"machine": cfg["machine"], "table": tbl, "rows": payload(chunk)})
            mark_sent(st, tbl, chunk)
        return len(items)

    for tbl in TABLES:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone():
            continue
        some = keys.get(tbl, set()) if keys is not None and tbl in CHANGE_TABLES else None
        if tbl == "scans":
            # A scan goes up with all its listings whenever it or any of them changed. Read and sent SCAN_PAGE scans at
            # a time, a full round too.
            ids = sorted(some) if some is not None else [r[0] for r in db.execute("SELECT id FROM scans ORDER BY id")]
            state, sent = _State(st, db), dict(st.execute("SELECT key, hash FROM sent WHERE tbl = 'scans'"))
            for i in range(0, len(ids), SCAN_PAGE):
                scans = {r["id"]: dict(r) for r in sorted(_rows_in(db, "SELECT * FROM scans WHERE id IN ({qs})",
                                                                   ids[i:i + SCAN_PAGE]), key=lambda r: r["id"])}
                listings = {}
                for r in sorted(_rows_in(db, "SELECT * FROM listings WHERE scan_id IN ({qs})", scans),
                                key=lambda r: (r["scan_id"], r["position"])):
                    listings.setdefault(r["scan_id"], []).append(dict(r))
                bundles = []
                for sid, s in scans.items():
                    for c in IMAGE_COLUMNS:
                        s[c] = relative(s.get(c))
                    s.pop("session_id", None), s.pop("session_note", None)   # worked out on the server
                    if _arrived(s, {"crawl_id": "crawls"}, state):
                        bundles.append({"id": sid, "scan": s, "listings": listings.get(sid, [])})
                    elif waiting is not None:
                        waiting.add(("scans", sid))
                total += send("scans", changed_rows(db, st, "scans", bundles, lambda b: b["id"], sent),
                              lambda chunk: [{"scan": b["scan"], "listings": b["listings"]} for _, _, b in chunk], 50)
            continue
        elif tbl == "crawl_shops":
            state = _State(st, db)
            if some is None:
                rows = [dict(r) for r in db.execute("SELECT rowid AS rowid, * FROM crawl_shops ORDER BY rowid")]
            else:
                rows = sorted((dict(r) for r in _rows_in(db, "SELECT rowid AS rowid, * FROM crawl_shops WHERE rowid IN ({qs})",
                                                         some)), key=lambda r: r["rowid"])
            ok = []
            for r in rows:
                if _arrived(r, {"scan_id": "scans", "crawl_id": "crawls"}, state):
                    ok.append(r)
                elif waiting is not None:
                    waiting.add(("crawl_shops", r["rowid"]))
            rows = ok
            items = changed_rows(db, st, tbl, rows, lambda r: r["rowid"])
            payload = lambda chunk: [r for _, _, r in chunk]
        elif tbl == "item_kinds":
            rows = [dict(r) for r in db.execute("SELECT * FROM item_kinds")]
            items = changed_rows(db, st, tbl, rows, lambda r: r["item_name"])
            payload = lambda chunk: [r for _, _, r in chunk]
        else:
            rows = [dict(r) for r in db.execute(f"SELECT * FROM {tbl} ORDER BY id")]
            items = changed_rows(db, st, tbl, rows, lambda r: r["id"])
            payload = lambda chunk: [r for _, _, r in chunk]
        total += send(tbl, items, payload)
    db.row_factory = None
    return total


def send_reference(cfg, db, st):
    n = 0
    for tbl in REFERENCE_TABLES:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone():
            continue
        cur = db.execute(f"SELECT * FROM {tbl}")
        cols = [d[0] for d in cur.description]
        rows = [list(r) for r in cur]
        h = fingerprint([cols, rows])
        if st.execute("SELECT hash FROM sent WHERE tbl = 'reference' AND key = ?", (tbl,)).fetchone() != (h,):
            post(cfg, "/api/reference", {"table": tbl, "columns": cols, "rows": rows})
            mark_sent(st, "reference", [(tbl, h, None)])
            n += 1
    return n


FULL_SCAN_S = 3600   # all IMAGE_DAYS days looked through this often; between, only today's and yesterday's folders (the
                     # only ones still written to): every round walked ~245,000 files, 2026-11-17
_LAST_FULL = [0.0]


def new_screenshots(st, full=None):
    """Screenshots not yet sent (or changed since): [(path, size, mtime)]; from the last IMAGE_DAYS days on a full scan
    (every FULL_SCAN_S, or full=True), else from today and yesterday."""
    if full is None:
        full = time.time() - _LAST_FULL[0] >= FULL_SCAN_S
    if full:
        _LAST_FULL[0] = time.time()
    first_day = (datetime.now() - timedelta(days=IMAGE_DAYS if full else 1)).strftime("%Y-%m-%d")
    sent = {p: (s, m) for p, s, m in st.execute("SELECT path, size, mtime FROM sent_files WHERE path >= ?",
                                                 ("captures/" + first_day,))}
    out, now = [], time.time()
    captures = os.path.join(ROOT, "captures")
    for day in sorted(os.listdir(captures)) if os.path.isdir(captures) else []:
        if len(day) != 10 or day < first_day:
            continue
        for dirpath, _, files in os.walk(os.path.join(captures, day)):
            in_tooltips = os.path.basename(dirpath) == "tooltips"
            if os.path.basename(dirpath) == "failed":
                continue
            for name in files:
                if not (in_tooltips and name.endswith(".png")) and not name.endswith(IMAGE_SUFFIXES):
                    continue
                path = os.path.join(dirpath, name)
                stat = os.stat(path)
                if now - stat.st_mtime < 5:
                    continue   # maybe still being written: next round
                rel = os.path.relpath(path, ROOT).replace("\\", "/")
                if sent.get(rel) != (stat.st_size, stat.st_mtime):
                    out.append((rel, stat.st_size, stat.st_mtime))
    return out


def screen_read(since):
    """The captures/... path prefixes ("captures/<day>/<room>/<time>_<seller>") of shops read from the screen since
    the day `since` (no listing read from the server's data; an empty shop counts too), whose images reverify.py may
    read again; None when market.db can't be read (then every image is kept as such)."""
    try:
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            rows = db.execute("SELECT image_path FROM scans WHERE scanned_at >= ? AND image_path IS NOT NULL AND NOT "
                              "EXISTS (SELECT 1 FROM listings l WHERE l.scan_id = scans.id AND l.raw_price LIKE "
                              "'%(server data)')", (since,)).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return None
    out = set()
    for (p,) in rows:
        p = p.replace("\\", "/")
        k = p.rfind("captures/")
        if k >= 0 and p.endswith("_rows.png"):
            out.add(p[k:-len("_rows.png")])
    return out


def compress(path):
    """path -> path.gz (same mtime), then path deleted. Returns the bytes freed (0: not done)."""
    tmp = f"{path}.gz.{os.getpid()}"   # (two checkouts may prune the same client-server folder)
    try:
        stat = os.stat(path)
        with open(path, "rb") as src, gzip.open(tmp, "wb") as dst:
            shutil.copyfileobj(src, dst, 2 ** 20)
        os.utime(tmp, (stat.st_atime, stat.st_mtime))
        os.replace(tmp, path + ".gz")
        os.remove(path)
        return stat.st_size - os.path.getsize(path + ".gz")
    except OSError as e:
        say(f"prune: {path} not compressed ({type(e).__name__}: {e})")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return 0


def prune(st, now=None, free=None):
    """Delete local files that are safe to go (the module's ROOM_KEEP_DAYS etc.; a screenshot not yet uploaded stays
    while the server would still take it) and compress finished packet recordings. Then, if the disk is still short of
    MIN_FREE_GB, delete early, oldest first (MIN_FREE_GB's order); short of STOP_FREE_GB even so: the scraper is
    stopped between rooms and an alert raised. free(): the free bytes (a test's stand-in).
    Returns (files deleted, bytes freed, stopped)."""
    now = now or time.time()
    free = free or (lambda: shutil.disk_usage(ROOT).free)
    day = lambda n: (datetime.fromtimestamp(now) - timedelta(days=n)).strftime("%Y-%m-%d")
    sent = {p: (s, m) for p, s, m in st.execute("SELECT path, size, mtime FROM sent_files")}
    captures = os.path.join(ROOT, "captures")
    screen = screen_read(day(SMALL_KEEP_DAYS))
    gone, freed = [0], [0]
    spare = {"shots": [], "failed": [], "recordings": [], "logs": []}   # kept for now, deleted early if short [(mtime, path, size)]

    def rm(path, size):
        try:
            os.remove(path)
        except OSError:
            return
        gone[0] += 1
        freed[0] += size

    def files(folder, prefix, suffixes):
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            if name.startswith(prefix) and name.endswith(suffixes) and os.path.isfile(path):
                yield path, os.stat(path)

    for d in sorted(os.listdir(captures)) if os.path.isdir(captures) else []:
        if len(d) != 10 or not d[:4].isdigit():
            continue   # (tooltip_lab and the like: kept)
        for dirpath, _, names in os.walk(os.path.join(captures, d)):
            for name in names:
                path = os.path.join(dirpath, name)
                stat = os.stat(path)
                rel = os.path.relpath(path, ROOT).replace("\\", "/")
                image = next((x for x in IMAGE_SUFFIXES if name.endswith(x)), None)
                if os.path.basename(dirpath) == "failed":
                    if d < day(FAILED_KEEP_DAYS):
                        rm(path, stat.st_size)
                    else:
                        spare["failed"].append((stat.st_mtime, path, stat.st_size))
                elif not image or (image not in ROOM_SHOTS and (screen is None or rel[:-len(image)] in screen)):
                    if d < day(SMALL_KEEP_DAYS):
                        rm(path, stat.st_size)
                elif d < day(ROOM_KEEP_DAYS):   # (room shots: no longer uploaded, so kept ROOM_KEEP_DAYS whether sent or not)
                    rm(path, stat.st_size)
                else:
                    spare["shots"].append((stat.st_mtime, path, stat.st_size))
    for folder, prefix, keep, kind in ((os.path.join(captures, "packets"), "proxy-", PACKET_KEEP_DAYS, None),
                                       (CS_CAPTURES, "sandbox-", RECORDING_KEEP_DAYS, "recordings")):
        for path, stat in list(files(folder, prefix, (".jsonl", ".jsonl.gz"))):
            if now - stat.st_mtime > keep * 86400:
                rm(path, stat.st_size)
                continue
            if path.endswith(".jsonl") and now - stat.st_mtime > FINISHED_S:
                freed[0] += compress(path)
                path += ".gz"
                if not os.path.exists(path):
                    continue
            if kind:
                spare[kind].append((os.path.getmtime(path), path, os.path.getsize(path)))
    logs = sorted(files(os.path.join(ROOT, "logs"), "crawl_", (".log",)), key=lambda f: f[1].st_mtime)
    for path, stat in logs[:-1]:   # (never the newest: the running crawl's)
        if now - stat.st_mtime > LOG_KEEP_DAYS * 86400:
            rm(path, stat.st_size)
        else:
            spare["logs"].append((stat.st_mtime, path, stat.st_size))
    left = free()
    for kind in ("shots", "failed", "recordings", "logs"):
        for _, path, size in sorted(spare[kind]):
            if left >= MIN_FREE_GB * 2 ** 30:
                break
            if kind == "recordings" and now - os.path.getmtime(path) <= FINISHED_S:
                continue   # (being recorded)
            rm(path, size)
            left += size
    for d in sorted(os.listdir(captures)) if os.path.isdir(captures) else []:
        if len(d) != 10 or not d[:4].isdigit() or d >= day(ROOM_KEEP_DAYS):
            continue   # (not today's or yesterday's: the scraper may have just made one, to write into)
        for dirpath, dirs, names in os.walk(os.path.join(captures, d), topdown=False):
            if not os.listdir(dirpath):
                os.rmdir(dirpath)   # (an emptied room or day folder)
    st.execute("DELETE FROM sent_files WHERE path < ?", ("captures/" + day(IMAGE_DAYS),))   # (no longer looked at)
    st.commit()
    stopped = False
    if free() < STOP_FREE_GB * 2 ** 30:
        stopped = True
        msg = (f"only {free() / 2 ** 30:.1f} GB free on this PC's disk after deleting what could go: the scraper stops "
               "between rooms. Free some space (screenshots waiting for the server stay until uploaded), then start it again.")
        say("DISK FULL: " + msg)
        try:
            open(os.path.join(ROOT, "stop_now.txt"), "a").close()
            import alerts
            alerts.record("disk_full", msg)
        except Exception as e:   # noqa: BLE001  (the stop file is what matters; an alert that can't show is logged)
            say(f"disk_full alert not shown ({type(e).__name__}: {e})")
    if gone[0] or freed[0]:
        say(f"prune: {gone[0]} files deleted here, {freed[0] / 2 ** 30:.2f} GB freed, {free() / 2 ** 30:.1f} GB free")
    return gone[0], freed[0], stopped


# A stopped display's folder (its own uploader not running) is pruned by a running one's, with that folder's own
# code and sync_state.db (2026-11-24: :5 and :6 stopped, 26 GB of their screenshots left, 3.7 GB free on the disk)
IDLE_PRUNE = """
import fcntl, sync_client as sc
f = open(sc.LOCK_PATH, "a+")
try:
    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    raise SystemExit   # (its own uploader runs: it prunes its folder itself)
sc.STOP_FREE_GB = 0    # (no stop_now.txt in a stopped folder: its next run would stop at its first room)
st = sc.open_state()
sc.prune(st)
st.close()
"""


def prune_idle_checkouts(parent=None):
    """The other checkouts next to this one (MapleMarket*: shortcut: found by folder name, list them in config if
    one is ever elsewhere) pruned by their own sync_client, unless their uploader holds its lock. Linux only."""
    if sys.platform == "win32":
        return
    parent = parent or os.path.dirname(os.path.realpath(ROOT))
    for d in sorted(glob.glob(os.path.join(parent, "MapleMarket*"))):
        if os.path.realpath(d) == os.path.realpath(ROOT) or not os.path.isfile(os.path.join(d, "sync_state.db")):
            continue
        py = os.path.join(d, ".venv", "bin", "python")
        os.makedirs(os.path.join(d, "logs"), exist_ok=True)
        try:
            out = subprocess.run([py if os.path.exists(py) else sys.executable, "-c", IDLE_PRUNE], cwd=d,
                                 capture_output=True, text=True, timeout=1800)
        except (OSError, subprocess.TimeoutExpired) as e:
            say(f"prune of {d}: failed ({type(e).__name__}: {e})")
            continue
        for line in (out.stdout + out.stderr).strip().splitlines()[-3:]:
            say(f"prune of {d}: {line}")


def room_jpeg(path):
    """A room shot as JPEG bytes, or None if it can't be read or encoded (then the PNG goes up as it
    is): a cv2.error here isn't one of the errors run() retries on, and would stop the uploads."""
    import cv2
    try:
        im = cv2.imread(path)
        ok, jpg = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, ROOM_JPEG_QUALITY]) if im is not None else (False, None)
    except cv2.error:
        return None
    return jpg.tobytes() if ok else None


def send_screenshots(cfg, st):
    files, n = new_screenshots(st), 0
    while files:
        batch, size = [], 0
        while files and (not batch or size + files[0][1] <= ZIP_BYTES):
            batch.append(files.pop(0))
            size += batch[-1][1]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:   # PNGs are compressed already
            for rel, _, _ in batch:
                jpg = room_jpeg(os.path.join(ROOT, rel)) if rel.endswith(ROOM_SHOTS) else None
                if jpg is not None:
                    z.writestr(rel[:-4] + ".jpg", jpg)
                else:
                    z.write(os.path.join(ROOT, rel), rel)
        post(cfg, "/api/files", buf.getvalue(), "application/zip", {"X-Machine": cfg["machine"]})
        st.executemany("INSERT OR REPLACE INTO sent_files (path, size, mtime) VALUES (?, ?, ?)", batch)
        st.commit()
        n += len(batch)
    return n


def sync_db(cfg, db, st, accept_deletions=False, full=False):
    """The database part of a round: (reference tables, rows, deleted rows) sent. Refused: nothing sent. full: every row
    compared even with a change log (plan_round)."""
    keys, mark = plan_round(db, st, full)   # (first: the change log's mark before any row is read)
    gone = check_ids(db, st, accept_deletions)
    refs = send_reference(cfg, db, st)
    waiting = set()
    rows = send_rows(cfg, db, st, keys, waiting)
    deleted = send_deletions(cfg, db, st, gone)
    if accept_deletions:   # (a held refusal is lifted only once this round has gone through: check_ids)
        st.execute("DELETE FROM refused")
        st.commit()
    # (only now, every row of it sent: what the change log noted up to mark is done; the rows that waited, next round)
    st.execute("DELETE FROM pending")
    st.executemany("INSERT OR REPLACE INTO pending (tbl, key) VALUES (?, ?)", sorted(waiting))
    if mark is not None:
        st.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('last_seq', ?)", (str(mark),))
        if keys is None:
            st.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('full_at', ?)", (str(time.time()),))
    else:   # (no change log: the next round with one starts with a full round)
        st.execute("DELETE FROM meta WHERE k IN ('last_seq', 'full_at')")
    st.commit()
    LAST_ROUND[0] = "full" if keys is None else f"{sum(map(len, keys.values()))} changed"
    return refs, rows, deleted


LAST_ROUND = [None]   # the last round's kind, for the log line


def sync_once(cfg, accept_deletions=False):
    t = time.time()
    if sys.platform != "win32":
        # On the Mac a mode=ro connection made the crawler's writes fail with "disk I/O error" (2026-10-11: 6 rooms
        # skipped in 4.5 h; a stress test: a third of the writer's commits with a mode=ro reader, none with this):
        # a normal connection, refusing writes. Linux too (the cause wasn't found, and this way is safe everywhere).
        db = sqlite3.connect(DB_PATH, timeout=30)
        db.execute("PRAGMA query_only = ON")
    else:
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    st = open_state()
    try:
        try:
            refs, rows, deleted = sync_db(cfg, db, st, accept_deletions)
        finally:
            db.close()
        files = 0   # (screenshots aren't sent: the server doesn't keep them since 2026-11-24, owner; send_screenshots kept for reference)
    finally:
        st.close()
    say(f"sync: {rows} rows, {deleted} deleted, {files} screenshots, {refs} reference tables ({time.time() - t:.1f}s; "
        f"{LAST_ROUND[0]})")


def start_background(log_path):
    """The uploads in their own process at low priority, for as long as this one runs (owner, 2026-10-18: a thread in
    the scraper competed with the shop reading). Its output goes to log_path."""
    args = [sys.executable, os.path.abspath(__file__), "--log", log_path, "--parent", str(os.getpid())]
    kw = {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW} \
        if sys.platform == "win32" else {"preexec_fn": lambda: os.nice(10)}
    err = open(log_path, "a", encoding="utf-8")
    p = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=err, stderr=err, **kw)
    atexit.register(lambda: p.poll() is None and p.terminate())
    return p


def _alive(pid):
    """Whether process pid still runs."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, pid)   # (SYNCHRONIZE)
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102   # (WAIT_TIMEOUT: still running)
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _lock(parent=None):
    """The uploading lock (LOCK_PATH), held while this process lives: one uploader at a time (a scraper started again
    while the last one's uploader finishes its round waits for it). The open file, or None if parent ended meanwhile."""
    os.makedirs(os.path.dirname(LOCK_PATH), exist_ok=True)
    f = open(LOCK_PATH, "a+")
    said = False
    while True:
        try:
            if sys.platform == "win32":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if parent is not None and not _alive(parent):
                return None
            if not said:
                say("sync: another upload is still running: waiting for it")
                said = True
            time.sleep(5)


class _Stopped(BaseException):
    """SIGTERM to the background uploader: its scraper's scope stopped (systemctl stop signals every process in it at
    once, the scraper too). 2026-12-02: two runners stopped that way left their last ~20 s unsent for 4.5 and 6 h, and
    the server's refresh rebuilt everything from the start when they came."""


def _last_round(cfg, accept_deletions, why):
    # (one last round first: the readings of its last minute would otherwise wait for its next run, and every other
    # scraper's shared skip (/api/known_shops) would open those shops again; 2026-11-15 23:04: 38 rows)
    try:
        sync_once(cfg, accept_deletions)
        say(f"sync: {why}: its last readings uploaded; so does its upload")
    except Exception as e:   # noqa: BLE001  (server down: they wait in market.db for the next run, as before)
        say(f"sync: {why}: its last readings not uploaded ({type(e).__name__}: {e})")


def run(once=False, accept_deletions=False, parent=None):
    """Upload every interval_s seconds (or once). Errors (server down, no network) are logged and
    tried again next round: the data waits safely in market.db. A refused round (check_ids) is logged
    every round until someone looks: nothing is sent meanwhile, and nothing is lost."""
    cfg = load_config()
    lock = _lock(parent)
    if lock is None:
        return
    if parent is not None and sys.platform != "win32":   # (stopped: a last round, a round cut short is redone whole)
        import signal

        def _term(*_):
            signal.signal(signal.SIGTERM, signal.SIG_IGN)   # (one is enough; systemd's SIGKILL still ends it)
            raise _Stopped()
        signal.signal(signal.SIGTERM, _term)
    try:
        if not once:   # (freed memory handed back every minute: a round's rows and readings, 25 -> 129 MB on :10 after
            import mem_trim   # 9 h, 2026-12-11; owner, 2026-12-11: "Yes, build them". Inside the try: a stop while
            mem_trim.start()  # its thread starts still gets the last round)
        return _loop(cfg, once, accept_deletions, parent)
    except _Stopped:
        _last_round(cfg, accept_deletions, "stopped")


def _loop(cfg, once, accept_deletions, parent):
    pruned = 0
    while True:
        if time.time() - pruned > PRUNE_EVERY_S or shutil.disk_usage(ROOT).free < MIN_FREE_GB * 2 ** 30:
            pruned = time.time()
            st = open_state()
            try:
                prune(st)
                prune_idle_checkouts()
            except (OSError, sqlite3.Error) as e:
                say(f"prune failed ({type(e).__name__}: {e}); tried again next round")
            finally:
                st.close()
        if parent is not None and not _alive(parent):
            _last_round(cfg, accept_deletions, "the scraper has stopped")
            return
        try:
            sync_once(cfg, accept_deletions)
        except Refused as e:
            say(f"SYNC REFUSED: {e} Put back the database the server's data came from (or ask), check it, then run "
                "python sync_client.py --once --accept-deletions once (also if rows were deleted here on purpose: "
                "they're deleted on the server too): that round runs without the id checks and lifts the refusal.")
            if once:
                return 2
        except Exception as e:   # noqa: BLE001  (any error: an uploader that ended on one took the prune with it)
            say(f"sync failed ({type(e).__name__}: {e}); trying again next round")
            if once:
                return 1
        if once:
            return 0
        time.sleep(cfg.get("interval_s", 60))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--bootstrap", action="store_true", help="new scraping PC: create market.db from the server")
    ap.add_argument("--accept-deletions", action="store_true",
                    help="with --once: rows deleted from market.db on purpose are deleted on the server too, "
                         "even the newest ones or many (otherwise refused: a restored backup looks the same)")
    ap.add_argument("--log", help="write progress to this file (start_background)")
    ap.add_argument("--parent", type=int, help="stop when this process has (start_background)")
    args = ap.parse_args(argv)
    global LOG
    if args.log:
        LOG = args.log
    if args.accept_deletions and not args.once:
        ap.error("--accept-deletions only with --once (one round, looked at by someone)")
    if args.bootstrap:
        return bootstrap(load_config())
    return run(args.once, args.accept_deletions, args.parent)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
