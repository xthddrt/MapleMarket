"""Upload this PC's scraped data to the central server (central_server.py), every INTERVAL seconds.

Each round: every row of market.db is compared with what was last sent (a fingerprint per row, kept
in sync_state.db), and new or changed rows go up in order (crawls, then each scan with its listings,
then the rest), so corrections made here (reverify.py etc.) reach the server too. Then new screenshots
from the last IMAGE_DAYS days (item rows, title, seller and tooltip images, and each room with its shops
circled and as the game showed it, as JPEG) go up as zips. The game's reference tables (game_items, nx boxes) are sent whole when they change.

Settings in config.local.json (not in git):
    {"machine": "desk1", "server": "https://...", "token": "...", "interval_s": 60}

    python sync_client.py            keep uploading (Ctrl+C to stop)
    python sync_client.py --once     one round, then exit (e.g. after a correction)
    python sync_client.py --bootstrap   a new scraping PC: create market.db from the server (with a NEW
                                        machine name in config.local.json)
"""
import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys
import time
import urllib.error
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
ZIP_BYTES = 20 * 2 ** 20   # screenshots per upload request
IMAGE_SUFFIXES = ("_rows.png", "_title.png", "_seller.png", "_sellerbox.png") + ROOM_SHOTS
TABLES = ("crawls", "scans", "crawl_shops", "channel_log", "item_kinds")   # listings go with their scan
REFERENCE_TABLES = ("game_items", "nx_boxes", "nx_box_items")
IMAGE_COLUMNS = ("image_path", "title_image", "seller_image")


LOG = None   # a file to write progress to (when run inside the scraper's task), else the console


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


def post(cfg, path, data, ctype="application/json", extra=None):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    headers = {"Authorization": f"Bearer {cfg['token']}", "Content-Type": ctype, **(extra or {})}
    req = urllib.request.Request(cfg["server"].rstrip("/") + path, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def get(cfg, path):
    req = urllib.request.Request(cfg["server"].rstrip("/") + path, headers={"Authorization": f"Bearer {cfg['token']}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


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
    import schema
    db = sqlite3.connect(DB_PATH)
    schema.ensure(db)
    for tbl in REFERENCE_TABLES + ("item_kinds",):
        d = get(cfg, f"/api/reference?table={tbl}")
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
    db.close()
    say(f"bootstrap: {DB_PATH} ready for machine {cfg['machine']!r}")


def fingerprint(row):
    return hashlib.sha1(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()


def open_state():
    st = sqlite3.connect(STATE_PATH)
    st.executescript("""
        CREATE TABLE IF NOT EXISTS sent (tbl TEXT, key TEXT, hash TEXT, PRIMARY KEY (tbl, key));
        CREATE TABLE IF NOT EXISTS sent_files (path TEXT PRIMARY KEY, size INTEGER, mtime REAL);
    """)
    return st


def relative(path):
    """A screenshot path as the server stores it: relative to the project (captures/...)."""
    if not path:
        return path
    rel = os.path.relpath(path, ROOT).replace("\\", "/")
    return rel if rel.startswith("captures/") else None


def changed_rows(db, st, tbl, rows, key_of):
    """The rows whose fingerprint differs from what was last sent: [(key, hash, row)]."""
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


def send_rows(cfg, db, st):
    db.row_factory = sqlite3.Row
    total = 0
    for tbl in TABLES:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone():
            continue
        if tbl == "scans":
            # A scan goes up with all its listings whenever it or any of them changed.
            scans = {r["id"]: dict(r) for r in db.execute("SELECT * FROM scans ORDER BY id")}
            listings = {}
            for r in db.execute("SELECT * FROM listings ORDER BY scan_id, position"):
                listings.setdefault(r["scan_id"], []).append(dict(r))
            for s in scans.values():
                for c in IMAGE_COLUMNS:
                    s[c] = relative(s.get(c))
                s.pop("session_id", None), s.pop("session_note", None)   # worked out on the server
            bundles = [{"id": sid, "scan": s, "listings": listings.get(sid, [])} for sid, s in scans.items()]
            items = changed_rows(db, st, "scans", bundles, lambda b: b["id"])
            payload = lambda chunk: [{"scan": b["scan"], "listings": b["listings"]} for _, _, b in chunk]
        elif tbl == "crawl_shops":
            rows = [dict(r) for r in db.execute("SELECT rowid AS rowid, * FROM crawl_shops ORDER BY rowid")]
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
        step = 50 if tbl == "scans" else CHUNK_ROWS
        for i in range(0, len(items), step):
            chunk = items[i:i + step]
            post(cfg, "/api/ingest", {"machine": cfg["machine"], "table": tbl, "rows": payload(chunk)})
            mark_sent(st, tbl, chunk)
            total += len(chunk)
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


def new_screenshots(st):
    """Screenshots from the last IMAGE_DAYS days not yet sent (or changed since): [(path, size, mtime)]."""
    sent = {p: (s, m) for p, s, m in st.execute("SELECT path, size, mtime FROM sent_files")}
    first_day = (datetime.now() - timedelta(days=IMAGE_DAYS)).strftime("%Y-%m-%d")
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


def sync_once(cfg):
    t = time.time()
    db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    st = open_state()
    try:
        refs = send_reference(cfg, db, st)
        rows = send_rows(cfg, db, st)
    finally:
        db.close()
    files = send_screenshots(cfg, st)
    st.close()
    say(f"sync: {rows} rows, {files} screenshots, {refs} reference tables ({time.time() - t:.1f}s)")


def run(once=False):
    """Upload every interval_s seconds (or once). Errors (server down, no network) are logged and
    tried again next round: the data waits safely in market.db."""
    cfg = load_config()
    while True:
        try:
            sync_once(cfg)
        except (urllib.error.URLError, OSError, sqlite3.Error, ValueError) as e:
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
    args = ap.parse_args(argv)
    if args.bootstrap:
        return bootstrap(load_config())
    return run(args.once)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
