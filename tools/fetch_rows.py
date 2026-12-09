"""The server's scans, listings and sales of any window and any items, kept in a local database (owner, 2026-12-09:
"so we don't have to pull all each time"; "dont limit me"): GET /api/rows (market_rows.py), the rows put in as they come.

    .venv/bin/python tools/fetch_rows.py <local.db> --from <time> [--to <time>] [--items id,id,...] [--config <file>]

  <time>     ms since 1970, an ISO time ("2026-12-08T22:00", this PC's zone when it names none), "now", or "-7d" / "-12h"
             / "-30m" (back from --to, or from now for --to itself)
  --items    only these items' listings and sales (and the reads holding them); none: every item
  --config   the PC config with the server and token (default: this checkout's config.local.json, sync_client's)

The local database gets the server's tables with the server's columns: scans (keyed by the server's id; also first_read,
1 for a shop's first read, whose unsold listings are the fair formula's quotes), listings and sales (kept by their read:
the server's id is a plain column, as a sales rebuild numbers the sales again), game_items and item_kinds (replaced
whole each run, /api/reference), and fetches (one row a run: its window, items, counts, the server's sales rules
version, whether it ended). A run makes its window as the server holds it now, for its items: every read it sends is
put in again whole for those items, and the local reads of the window the server no longer has lose those items' rows
(and the read itself, when no items were named). So a window fetched again, or one that overlaps an earlier, is never
counted twice, and the database grows by what is new. A run cut off keeps the reads that came whole, says so and exits
1: a run again puts it right.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sync_client  # noqa: E402

TABLES = {"scan": "scans", "listing": "listings", "sale": "sales"}
COMMIT_EVERY = 50_000   # rows (committed at a read's start: a cut-off keeps whole reads only)
JD_MS = 86_400_000


def when(text, base_ms):
    """ms since 1970 from the command line's time; base_ms: what "-7d" counts back from."""
    t = text.strip()
    if t == "now":
        return int(time.time() * 1000)
    m = re.fullmatch(r"-(\d+(?:\.\d+)?)([dhm])", t)
    if m:
        return int(base_ms - float(m.group(1)) * {"d": JD_MS, "h": 3_600_000, "m": 60_000}[m.group(2)])
    if re.fullmatch(r"\d{11,}", t):
        return int(t)
    d = dt.datetime.fromisoformat(t)
    if d.tzinfo is None:
        d = d.astimezone()   # (this PC's zone)
    return int(d.timestamp() * 1000)


def table_for(db, name, cols):
    """The local table with at least these columns (created, or the missing ones added); only scans keyed by id.
    Returns the INSERT for a row with these columns."""
    have = [r[1] for r in db.execute(f"PRAGMA table_info({name})")]
    q = lambda c: '"' + c.replace('"', '""') + '"'   # noqa: E731
    if not have:
        db.execute(f"CREATE TABLE {name} (" + ", ".join(q(c) + (" INTEGER PRIMARY KEY" if c == "id" and name == "scans" else "")
                                                         for c in cols) + ")")
    else:
        for c in cols:
            if c not in have:
                db.execute(f"ALTER TABLE {name} ADD COLUMN {q(c)}")
    return f"INSERT {'OR REPLACE ' if name == 'scans' else ''}INTO {name} ({','.join(map(q, cols))}) VALUES ({','.join('?' * len(cols))})"


def reference(cfg, db):
    for tbl in ("game_items", "item_kinds"):
        got = sync_client.get(cfg, f"/api/reference?table={tbl}", timeout=300)
        db.execute(f"DROP TABLE IF EXISTS {tbl}")
        db.execute(f"CREATE TABLE {tbl} (" + ", ".join('"' + c + '"' for c in got["columns"]) + ")")
        db.executemany(f"INSERT INTO {tbl} VALUES ({','.join('?' * len(got['columns']))})", got["rows"])
    db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_id ON game_items(item_id)")


def lines(cfg, lo, hi, items, timeout):
    """The answer's lines (Python values) as they come; the empty ones (the server's keep-alive) left out."""
    q = f"/api/rows?from={lo}&to={hi}" + (f"&items={','.join(map(str, items))}" if items else "")
    req = urllib.request.Request(cfg["server"].rstrip("/") + q, headers={"Authorization": f"Bearer {cfg['token']}",
                                                                         "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        src = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
        for raw in src:
            if raw.strip():
                yield json.loads(raw)


def fetch(cfg, path, lo, hi, items=None, timeout=600, log=print):
    """The window into the local database. Returns (the end line's counts or None when cut off, the error, seconds)."""
    db = sqlite3.connect(path, isolation_level=None)
    db.executescript("PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;"
                     "CREATE TABLE IF NOT EXISTS fetches (at INTEGER, from_ms INTEGER, to_ms INTEGER, items TEXT, scans INTEGER, "
                     "listings INTEGER, sales INTEGER, sales_rules TEXT, ended INTEGER, error TEXT, seconds REAL)")
    db.execute("CREATE TEMP TABLE sent (id INTEGER PRIMARY KEY)")
    want = sorted(set(items)) if items else None
    t0 = time.time()
    db.execute("BEGIN")
    reference(cfg, db)
    ins, end, err, n, since, rules = {}, None, None, 0, 0, None

    def take_out(scan_id):
        """A read's rows of the fetched items (all of them with no items named), before it is put in again."""
        for t in ("listings", "sales"):
            if want is None:
                db.execute(f"DELETE FROM {t} WHERE scan_id = ?", (scan_id,))
            else:
                db.execute(f"DELETE FROM {t} WHERE scan_id = ? AND item_id IN ({','.join('?' * len(want))})", (scan_id, *want))
    try:
        for line in lines(cfg, lo, hi, want, timeout):
            if isinstance(line, dict):
                if "columns" in line:
                    rules = line.get("sales_rules")
                    for k, c in line["columns"].items():
                        ins[k] = table_for(db, TABLES[k], c)
                    for sql in ("CREATE INDEX IF NOT EXISTS idx_listings_scan ON listings(scan_id)",
                                "CREATE INDEX IF NOT EXISTS idx_listings_item ON listings(item_id)",
                                "CREATE INDEX IF NOT EXISTS idx_sales_scan ON sales(scan_id)",
                                "CREATE INDEX IF NOT EXISTS idx_sales_item ON sales(item_id)",
                                "CREATE INDEX IF NOT EXISTS idx_scans_visit ON scans(julianday(scanned_at))"):
                        db.execute(sql)
                elif "end" in line:
                    end = line
                elif "error" in line:
                    err = line["error"]
                continue
            kind, row = line[0], line[1:]
            if kind == "scan":
                if since >= COMMIT_EVERY:
                    db.execute("COMMIT")
                    db.execute("BEGIN")
                    log(f"  {n:,} rows, {time.time() - t0:.0f} s")
                    since = 0
                db.execute("INSERT OR IGNORE INTO temp.sent VALUES (?)", (row[0],))
                take_out(row[0])
            db.execute(ins[kind], row)
            n += 1
            since += 1
    except (OSError, ValueError, EOFError) as e:   # (the connection dropped, or a line or the gzip cut in two)
        err = f"{type(e).__name__}: {e}"
    if end is None:
        db.execute("ROLLBACK")   # (the read being put in when it was cut off: the reads before it stay, whole)
        db.execute("BEGIN")
    else:
        a, b = lo / JD_MS + 2440587.5, hi / JD_MS + 2440587.5
        gone = [i for (i,) in db.execute("SELECT id FROM scans WHERE julianday(scanned_at) >= ? AND julianday(scanned_at) < ? "
                                         "AND id NOT IN (SELECT id FROM temp.sent)", (a, b))]
        for i in gone:   # (the window's local reads the server no longer has, for these items: their rows out)
            take_out(i)
            if want is None:
                db.execute("DELETE FROM scans WHERE id = ?", (i,))
        if gone:
            log(f"  {len(gone):,} local reads of the window no longer on the server (for these items): their rows taken out")
    counts = (end["scans"], end["listings"], end["sales"]) if end else (None, None, None)
    db.execute("INSERT INTO fetches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (int(time.time() * 1000), lo, hi, ",".join(map(str, want)) if want else None, *counts, rules,
                int(end is not None), err, round(time.time() - t0, 1)))
    db.execute("COMMIT")
    db.close()
    return end, err, time.time() - t0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("--from", dest="lo", required=True)
    ap.add_argument("--to", dest="hi", default="now")
    ap.add_argument("--items", default="")
    ap.add_argument("--config", default=None)
    a = ap.parse_args()
    if a.config:
        sync_client.CONFIG = a.config
    cfg = sync_client.load_config()
    hi = when(a.hi, time.time() * 1000)
    lo = when(a.lo, hi)
    if hi <= lo:
        raise SystemExit("--to must be after --from")
    items = sorted({int(x) for x in a.items.split(",") if x.strip()}) or None
    print(f"fetching {dt.datetime.fromtimestamp(lo / 1000):%Y-%m-%d %H:%M} to {dt.datetime.fromtimestamp(hi / 1000):%Y-%m-%d %H:%M}"
          f" ({(hi - lo) / JD_MS:.2f} days), {'items ' + ','.join(map(str, items)) if items else 'every item'}, into {a.db}")
    end, err, s = fetch(cfg, a.db, lo, hi, items)
    if end is None:
        print(f"cut off after {s:.0f} s ({err or 'no end line'}): the reads that came whole are kept; run it again")
        sys.exit(1)
    print(f"done in {s:.0f} s: {end['scans']:,} reads, {end['listings']:,} listings, {end['sales']:,} sales")


if __name__ == "__main__":
    main()
