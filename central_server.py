"""The central server: every scraping PC uploads its data here (sync_client.py), and the website is served from here
(with REVIEW_PASSWORD set, every tab but PCs asks for it).

Data: the uploads in MARKET_ROOT/central.db (SQLite), with the same tables as each PC's market.db. Each uploaded row is
found again by its own key: a shop read, room visit or channel log line by its PC and that PC's row id (machine,
local_id), a quote by its shop read and slot, a shop-per-room by its room visit and its PC's row id. Screenshots are no
longer kept (store_files); a scan still names the path of its own, MARKET_ROOT/images/<machine>/captures/... (the same
layout as on the PC).

Uploads (each needs the header "Authorization: Bearer <INGEST_TOKEN>"):
    POST /api/ingest     {"machine": "desk1", "table": "scans", "rows": [...]}   rows as in the PC's
                         database; a scan comes with its listings ({"scan": {...}, "listings": [...]})
    POST /api/files      a zip of screenshots: counted and dropped
    POST /api/reference  {"table": "game_items", "columns": [...], "rows": [[...], ...]}  (replaced whole)
    POST /api/delete     {"machine": "desk1", "table": "scans", "ids": [...]}   rows deleted on the PC
    POST /api/correct    {"corrections": [{"listing": central id, "set": {...}, "note": "..."}]}  fixes worked
                         out from the uploaded readings (deploy/verify_central.py); kept over re-uploads
Reads (the same header):
    GET /api/rows?from=<ms>&to=<ms>[&items=id,id,...]   every shop read of the window with its listings and the sales it
                         saw, any window and any items, streamed as JSON lines (market_rows.py; tools/fetch_rows.py
                         keeps them in a local database)
The server keeps what each PC has: a scan's listings as last sent (rows no longer in it are deleted), rows
deleted on the PC are deleted here (delete_rows), and columns a PC has that this database lacks are added
(add_columns).
Sales: every SALES_EVERY_S the worker works out the scans waiting (session_note IS NULL: new, or sent again because
they changed on the PC) that are at least SALES_LAG_S old, in visit order, each once: a late one is worked out on its
own and nothing recorded is worked out again (record_sales). Everything is worked out again (sales.rebuild) only when an
upload changes game_items' contents, or at a start that asks for it (start_state). Scans that failed ("error: ...") are
tried again every REBUILD_EVERY_S.
An upload pointing at a row that hasn't arrived yet (a scan of a crawl not sent yet) is refused: the PC
sends it again next round, after that row.

    MARKET_ROOT=/srv/market INGEST_TOKEN=... REVIEW_PASSWORD=... python3 central_server.py [--port 8765]
"""
import argparse
import email.utils
import gzip
import hashlib
import io
import json
import math
import os
import re
import shutil
import tempfile
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.environ.setdefault("MARKET_ROOT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "central"))
os.environ.setdefault("MARKET_DB", os.path.join(ROOT, "central.db"))
import channel_age     # noqa: E402
import review_server   # noqa: E402  (reads MARKET_ROOT / MARKET_DB)
# The public page: Sales and Quotes only, off since 2026-12-06 (review_server.LISTS_ON). The full checking tool,
# review.html, is for a scraping PC's own data
review_server.PAGE = os.path.join(review_server.CODE, "review", "market.html")
review_server.SCAN_OFFERS = False   # (the public page shows no seller's offers list: a click's detail ~0.1 s, not ~0.85)
import sales           # noqa: E402
import own_sales       # noqa: E402  (our stores' sales, every one, in the market's)
import trade_items     # noqa: E402  (OUR_SELLERS)
import schema          # noqa: E402
import buyers          # noqa: E402  (the Buyers tab)
import buy_level       # noqa: E402  (our buy level, the Fair and Variants tabs' line; feed_cl's step 2)
import level_store     # noqa: E402  (... its history, saved)
import variants        # noqa: E402  (the Variants tab)
import never_sold      # noqa: E402  (what was offered but never sold, on the Fair and Variants tabs)
import gear            # noqa: E402  (the Gear tab)
import whispers        # noqa: E402  (the Whispers tab)
import low_history     # noqa: E402  (the lowest other offers' history file)
import low_offers      # noqa: E402  (the lowest other offers of the last hour, in memory)
import pricing         # noqa: E402  (the five steps every item is priced by: feed_cl's step 2, _rule's steps 3 and 4)
import equip_feed      # noqa: E402  (an equipment copy's steps: _rule)
import market_rows     # noqa: E402  (/api/rows: any window's scans, listings and sales, streamed)

DB_PATH = os.environ["MARKET_DB"]
IMAGES = os.path.join(ROOT, "images")
TOKEN = os.environ.get("INGEST_TOKEN")
IMAGE_DAYS = 14
PC_SHOT_DAYS = 7   # (PC failure screenshots)
REF_IMAGE_DAYS = 3   # (a buy order's row image: the order is stale after an hour; kept 3 days to look back)
REF_IMAGE_MAX = 64 * 1024
REBUILD_EVERY_S = 600
SALES_EVERY_S = 600   # sales worked out this often, in one batch, from the reads at least SALES_LAG_S old (owner,
SALES_LAG_S = 600     # 2026-12-06): a read sent later is worked out on its own, the others keep what they recorded
MAX_BODY = 200 * 1024 * 1024

# Which columns point at rows of which table (machine ids, mapped to central ids on arrival; reused_from isn't kept).
REFS = {"scans": {"crawl_id": "crawls"},
        "listings": {"scan_id": "scans", "reused_from": "listings"},
        "crawl_shops": {"crawl_id": "crawls", "scan_id": "scans"}}
REQUIRED = {("listings", "scan_id"), ("crawl_shops", "crawl_id")}   # NOT NULL: no row without it
IMAGE_COLUMNS = {"scans": ("image_path", "title_image", "seller_image")}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")   # a column name a machine may add (add_columns)
COMPUTED = {"scans": ("session_id", "session_note")}   # worked out here by sales.py, not taken from the PC
TABLES = ("crawls", "scans", "listings", "crawl_shops", "channel_log", "item_kinds")
REFERENCE_TABLES = ("game_items", "nx_boxes", "nx_box_items")

write_lock = threading.Lock()
state = {"rebuild": True,      # work every sale out again (start_state)
         "last_retry": 0.0}    # when scans noted "error: ..." were last tried again


def open_db():
    db = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    # (the write-ahead log is cut back to 64 MB each time it starts over; without it, it stays at its largest, 1.1 GB)
    db.execute("PRAGMA journal_size_limit=67108864")
    schema.ensure(db)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS channel_log (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL,
            channel INTEGER, expected INTEGER, note TEXT);
        CREATE TABLE IF NOT EXISTS uploads (      -- when each machine last sent something
            machine TEXT PRIMARY KEY, last_at TEXT, rows INTEGER DEFAULT 0, files INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sales_rules (version TEXT);   -- the sales.py (and game_items) new reads follow
                                                                 -- (rules_version)
        CREATE TABLE IF NOT EXISTS trimmed (      -- a machine's rows up to its row id upto deleted here after LIVE_KEEP_H
            machine TEXT NOT NULL, tbl TEXT NOT NULL, upto INTEGER NOT NULL, PRIMARY KEY (machine, tbl));
        CREATE TABLE IF NOT EXISTS deleted (      -- a machine's rows deleted there (and here): what points at one
            machine TEXT NOT NULL, tbl TEXT NOT NULL, local_id INTEGER NOT NULL,   -- points at nothing
            PRIMARY KEY (machine, tbl, local_id));
        CREATE TABLE IF NOT EXISTS corrections (  -- fixes made here (deploy/verify_central.py) to a machine's rows
            machine TEXT NOT NULL, tbl TEXT NOT NULL, local_id INTEGER NOT NULL, col TEXT NOT NULL,
            value, was, note TEXT, at TEXT, PRIMARY KEY (machine, tbl, local_id, col));
        CREATE TABLE IF NOT EXISTS buy_orders (   -- a scraping PC saw a buy; the money account goes and buys it (orders.py)
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, machine TEXT, seen_at TEXT,
            channel INTEGER NOT NULL, room INTEGER NOT NULL, seller TEXT, title TEXT, sign_x INTEGER, sign_y INTEGER,
            slot INTEGER, item_id INTEGER, item_name TEXT, price INTEGER, bundle_size INTEGER, units INTEGER,
            buy_limit REAL, fair REAL, expected_profit REAL,
            status TEXT NOT NULL DEFAULT 'open',      -- open, claimed, done
            claimed_by TEXT, claimed_at TEXT, result TEXT, done_at TEXT);
        CREATE INDEX IF NOT EXISTS idx_buy_orders_status ON buy_orders(status, id);
        CREATE TABLE IF NOT EXISTS channel_claims (   -- the channel each PC is scraping now (claim_channel): never two at once
            machine TEXT PRIMARY KEY, channel INTEGER NOT NULL, claimed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS inventory (        -- the money account's stock, read item by item (store.record_inventory;
            id INTEGER PRIMARY KEY, machine TEXT NOT NULL, -- owner, 2026-10-12: when the store closes, for the buy rule's
            taken_at TEXT NOT NULL, reason TEXT,           -- stacks): items = [{item_id, name, units, where, slot}]
            mesos INTEGER, items TEXT NOT NULL, received_at TEXT NOT NULL);
        -- The two money accounts' shop swap (owner, 2026-10-12; money_swap.py; not used any more): one account holds
        -- the stock and runs the store, the other scrapes and buys; when the buyer runs low (or can't afford an order)
        -- the shop closes and trades it every stock item, and they swap.
        CREATE TABLE IF NOT EXISTS money_accounts (   -- each money account's latest heartbeat
            account TEXT PRIMARY KEY, machine TEXT, role TEXT, mesos INTEGER, note TEXT, at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS money_shop (       -- who holds the stock and runs the store: the latest row
            id INTEGER PRIMARY KEY, account TEXT, at TEXT NOT NULL, why TEXT);
        CREATE TABLE IF NOT EXISTS swaps (            -- a swap: the giver trades every stock item to the receiver
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, receiver TEXT NOT NULL, giver TEXT NOT NULL,
            reason TEXT, order_json TEXT,             -- the order the receiver couldn't afford (the giver buys it if fresh)
            status TEXT NOT NULL DEFAULT 'open',      -- open, done, failed
            receiver_step TEXT, receiver_at TEXT, giver_step TEXT, giver_at TEXT,
            info TEXT,                                -- {"receiver": {...}, "giver": {...}}: what each side posted
            result TEXT, done_at TEXT);
        -- Each PC's runner log and failure screenshots, as they're written, and notes between the PCs' Claude
        -- sessions (owner, 2026-10-12: "share logs and communicate over the server"; pc_share.py).
        CREATE TABLE IF NOT EXISTS pc_log (
            id INTEGER PRIMARY KEY, machine TEXT NOT NULL, at TEXT NOT NULL, line TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_pc_log ON pc_log(machine, id);
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, sender TEXT, recipient TEXT, text TEXT NOT NULL);
        -- NX items' tooltips read for "Untradable after transaction" (nx_trade.py; owner, 2026-10-13: "share the nx
        -- tradable labels between all pcs through the server"): every reading by every PC kept
        CREATE TABLE IF NOT EXISTS nx_trade_reads (
            id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, name TEXT, untradable INTEGER NOT NULL, tag TEXT,
            machine TEXT, read_at TEXT, received_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_nx_trade_reads ON nx_trade_reads(item_id);
    """)
    for tbl, col in (("scans", "machine"),            # which PC scraped it
                     ("buy_orders", "raced_by"),      # the money accounts that took it in a race
                     ("buy_orders", "passed_by"),     # the money accounts that couldn't afford it
                     ("buy_orders", "for_account")):  # only this money account may take it
        if col not in columns(db, tbl):
            db.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} TEXT")
    own_keys(db)
    db.commit()
    return db


CRAWL_SHOPS_KEYED = 2_000_000   # shops-per-room rows given their PC's row id from origin (the newest: a PC sends one
                                # again only while its room visit's shops are still being read)


def own_keys(db):
    """Each uploaded row found again by its own key, on the row, so the same data sent again overwrites it (owner,
    2026-12-06): shop reads, room visits and channel log lines carry their PC and its row id (machine, local_id: what
    the PC's later rows and corrections point at), a shop-per-room its PC's row id within its room visit, a quote its
    shop read and slot. An older database's table that mapped every row (origin) fills these in once, then is dropped."""
    def add(tbl, col):
        if col not in columns(db, tbl):
            db.execute(f"ALTER TABLE {tbl} ADD COLUMN {col}")
    for tbl in ("scans", "crawls", "channel_log"):
        add(tbl, "machine")
        add(tbl, "local_id")
    add("crawl_shops", "local_id")
    if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'origin'").fetchone():
        for tbl in ("scans", "crawls", "channel_log"):
            db.execute(f"UPDATE {tbl} SET machine = o.machine, local_id = o.local_id FROM origin o "
                       f"WHERE o.tbl = '{tbl}' AND o.central_id = {tbl}.id")
        top = db.execute("SELECT max(rowid) FROM crawl_shops").fetchone()[0] or 0
        db.execute("UPDATE crawl_shops SET local_id = o.local_id FROM origin o WHERE o.tbl = 'crawl_shops' "
                   "AND o.central_id = crawl_shops.rowid AND crawl_shops.rowid > ?", (top - CRAWL_SHOPS_KEYED,))
        db.execute("DROP TABLE origin")
    for tbl in ("scans", "crawls", "channel_log"):
        db.execute(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_own ON {tbl}(machine, local_id)")


DB = None


def central_id(db, machine, tbl, local_id):
    """The central row of a machine's row id (own_keys), or None: shop reads, room visits and channel log lines by their
    own (machine, local_id); a shop-per-room by its PC's row id among that machine's room visits (a deletion: rare, no
    index); a quote has none (its shop read and slot: upsert)."""
    if local_id is None:
        return None
    if tbl in ("scans", "crawls", "channel_log"):
        r = db.execute(f"SELECT id FROM {tbl} WHERE machine = ? AND local_id = ?", (machine, local_id)).fetchone()
    elif tbl == "crawl_shops":
        r = db.execute("SELECT cs.rowid FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id WHERE c.machine = ? "
                       "AND cs.local_id = ?", (machine, local_id)).fetchone()
    else:
        return None
    return r[0] if r else None


def columns(db, tbl):
    return [r[1] for r in db.execute(f"PRAGMA table_info({tbl})")]


def add_columns(db, tbl, names):
    """Add the columns a machine sends that this database doesn't have yet (e.g. listings.reused_name,
    added by shop_reader on the PCs): the PC marks the rows sent, so a value dropped here never arrives.
    No declared type: values are kept exactly as sent (an INTEGER column would turn the text '5' into 5)."""
    have = {c.lower() for c in columns(db, tbl)}
    for name in names:
        if name.lower() in have:
            continue
        if not isinstance(name, str) or not IDENT.match(name) or name.lower() in ("rowid", "oid", "_rowid_"):
            raise ValueError(f"{tbl}: bad column name {name!r}")
        db.execute(f'ALTER TABLE {tbl} ADD COLUMN "{name}"')
        have.add(name.lower())


def was_deleted(db, machine, tbl, local_id):
    """Deleted on the PC, or trimmed here (trim_live: a room visit older than LIVE_KEEP_H): a row pointing at it is
    taken without it (or not kept, when it can't be without), never refused as "not arrived yet" (a PC re-sending a
    changed old shop read would be held up for good)."""
    trimmed = db.execute("SELECT 1 FROM trimmed WHERE machine = ? AND tbl = ? AND upto >= ?", (machine, tbl, local_id)).fetchone()
    return trimmed is not None or db.execute("SELECT 1 FROM deleted WHERE machine = ? AND tbl = ? AND local_id = ?",
                                             (machine, tbl, local_id)).fetchone() is not None


def forget(db, machine, tbl, local_ids):
    """These rows of a machine (its own ids) deleted there and here: noted as deleted (what still points at one on the
    PC points at nothing here), and a correction made here to one gone with it (not a later row the PC gives its id)."""
    for local_id in local_ids:
        db.execute("INSERT OR IGNORE INTO deleted (machine, tbl, local_id) VALUES (?, ?, ?)", (machine, tbl, local_id))
        db.execute("DELETE FROM corrections WHERE machine = ? AND tbl = ? AND local_id = ?", (machine, tbl, local_id))


def drop_listings(db, ids):
    """Delete these central listings (a scan's rows deleted on the PC, or the scan itself), with any correction kept
    for one (keyed by its central id: correct)."""
    for lid in ids:
        db.execute("DELETE FROM listings WHERE id = ?", (lid,))
        db.execute("DELETE FROM corrections WHERE tbl = 'listings' AND local_id = ?", (lid,))
        db.execute("UPDATE listings SET reused_from = NULL WHERE reused_from = ?", (lid,))   # a central id: may be used again


def upsert(db, machine, tbl, row, local_id):
    """Insert or update one row from a machine; returns (central id, new?), or (None, False) when the row
    it belongs to (REQUIRED) was deleted on the PC: not kept, as there's nothing for it to belong to here."""
    row = dict(row)
    row.pop("id", None)
    if tbl == "listings":
        sales.one_set(row)   # (a PC on older code sends a star set's charge as its bundle)
    for col, target in REFS.get(tbl, {}).items():
        if col == "reused_from":   # (a screen-era listing's earlier reading, a PC's listing id: not kept, nothing reads it)
            row[col] = None
        if row.get(col) is not None:
            mapped = central_id(db, machine, target, row[col])
            if mapped is None:
                if was_deleted(db, machine, target, row[col]):
                    # Deleted on the PC since (sync_client.send_deletions, or a scan's listings sent without
                    # it): refusing would hold up every upload after this one for good.
                    if (tbl, col) in REQUIRED:
                        return None, False
                else:
                    # Not here yet, e.g. a crawl that started after this round read the crawls. Stored as NULL
                    # it would stay NULL (the row isn't sent again unless it changes): refused instead, and the
                    # PC sends it again next round, after crawls.
                    raise ValueError(f"{tbl}.{col} = {row[col]}: {machine}'s {target} row {row[col]} hasn't arrived yet")
            row[col] = mapped
    for col in IMAGE_COLUMNS.get(tbl, ()):
        if row.get(col):
            row[col] = os.path.join(IMAGES, machine, row[col].replace("\\", "/"))
    for col in COMPUTED.get(tbl, ()):
        row.pop(col, None)
    # the row found again by its own key (own_keys)
    if tbl == "listings":
        r = db.execute("SELECT id FROM listings WHERE scan_id = ? AND position IS ?", (row.get("scan_id"), row.get("position"))).fetchone()
        existing = r[0] if r else None
    elif tbl == "crawl_shops":
        row["local_id"] = local_id
        r = db.execute("SELECT rowid FROM crawl_shops WHERE crawl_id = ? AND local_id = ?", (row.get("crawl_id"), local_id)).fetchone()
        existing = r[0] if r else None
    else:
        row["machine"], row["local_id"] = machine, local_id
        existing = central_id(db, machine, tbl, local_id)
    # A correction made here (correct) stays while the machine still sends the value it replaced; if the
    # machine changes that value itself, its own reading is taken. (A quote's: by its central id.)
    key_id = existing if tbl == "listings" else local_id
    for col, value, was in (db.execute("SELECT col, value, was FROM corrections WHERE machine = ? AND tbl = ? AND local_id = ?",
                                       (machine, tbl, key_id)).fetchall() if key_id is not None else ()):
        if col in row and row[col] == was:
            row[col] = value
    if tbl == "scans" and (row.get("excluded") or "").startswith("auto:"):
        row["excluded"] = None   # (an old automatic exclusion: sales.py makes none any more)
    add_columns(db, tbl, row)
    cols = list(row)
    names = [f'"{c}"' for c in cols]   # (checked by add_columns, or the table's own)
    if existing is None:
        cur = db.execute(f"INSERT INTO {tbl} ({', '.join(names)}) VALUES ({', '.join('?' * len(cols))})",
                         [row[c] for c in cols])
        cid = cur.lastrowid
        if tbl != "listings":
            db.execute("DELETE FROM deleted WHERE machine = ? AND tbl = ? AND local_id = ?", (machine, tbl, local_id))   # id used again
        return cid, True
    key = "rowid" if tbl == "crawl_shops" else "id"
    db.execute(f"UPDATE {tbl} SET {', '.join(n + ' = ?' for n in names)} WHERE {key} = ?", [row[c] for c in cols] + [existing])
    return existing, False


def _scan_as_read(db, cid):
    """A scan and its rows as sales.py reads them: what it works out itself left out, the seller's capitals too (names
    are matched whatever their capitals: a runner may correct them on an old scan and send it again). A scan sent again
    with this unchanged needs nothing worked out again (owner, 2026-11-30)."""
    cur = db.execute("SELECT * FROM scans WHERE id = ?", (cid,))
    row = cur.fetchone()
    if row is None:
        return None
    scan = {d[0]: v for d, v in zip(cur.description, row) if d[0] not in ("session_id", "session_note")}
    scan["seller"] = (scan.get("seller") or "").lower()
    return scan, db.execute("SELECT * FROM listings WHERE scan_id = ? ORDER BY id", (cid,)).fetchall()


def forget_scan(db, cid):
    """Delete a central scan (deleted on its PC) with its listings and sales; a scan it had shown to be misread
    (auto_exclusions: nothing shows that any more) is worked out again. The scans after it keep what they recorded."""
    if db.execute("SELECT 1 FROM scans WHERE id = ?", (cid,)).fetchone() is None:
        return
    for (excluded,) in db.execute("SELECT scan_id FROM auto_exclusions WHERE by_scan_id = ?", (cid,)).fetchall():
        db.execute("UPDATE scans SET excluded = NULL WHERE id = ? AND excluded LIKE 'auto:%'", (excluded,))
        db.execute("UPDATE scans SET session_note = NULL WHERE id = ?", (excluded,))
        db.execute("DELETE FROM auto_exclusions WHERE scan_id = ?", (excluded,))
    db.execute("DELETE FROM auto_exclusions WHERE scan_id = ?", (cid,))
    db.execute("DELETE FROM sales WHERE scan_id = ?", (cid,))
    drop_listings(db, [i for (i,) in db.execute("SELECT id FROM listings WHERE scan_id = ?", (cid,)).fetchall()])
    db.execute("UPDATE crawl_shops SET scan_id = NULL WHERE scan_id = ?", (cid,))   # (central ids may be used again)
    db.execute("DELETE FROM scans WHERE id = ?", (cid,))


DELETABLE = ("crawls", "scans", "crawl_shops", "channel_log")


def delete_rows(body):
    """Rows a machine deleted (sync_client.send_deletions): {"machine", "table", "ids": [its row ids]}.
    Deleted here too, with what belongs to them (a scan's listings and sales, a crawl's crawl_shops);
    what still points at them points at nothing (NULL), and sales are worked out again where they
    depended on them. An id not here (never arrived, or deleted already) is only noted."""
    machine, tbl, ids = body["machine"], body["table"], body["ids"]
    if tbl not in DELETABLE or not machine.replace("-", "").replace("_", "").isalnum():
        raise ValueError("bad table or machine name")
    if not all(isinstance(i, int) for i in ids):
        raise ValueError("bad ids")
    n = 0
    with write_lock:
        db = DB
        try:
            for local_id in ids:
                cid = central_id(db, machine, tbl, local_id)
                forget(db, machine, tbl, [local_id])
                if cid is None:
                    continue
                if tbl == "scans":
                    forget_scan(db, cid)
                elif tbl == "crawls":
                    db.execute("UPDATE scans SET crawl_id = NULL, session_note = NULL WHERE crawl_id = ?", (cid,))
                    forget(db, machine, "crawl_shops", [i for (i,) in db.execute(
                        "SELECT local_id FROM crawl_shops WHERE crawl_id = ? AND local_id IS NOT NULL", (cid,)).fetchall()])
                    db.execute("DELETE FROM crawl_shops WHERE crawl_id = ?", (cid,))
                    db.execute("DELETE FROM crawls WHERE id = ?", (cid,))
                elif tbl == "crawl_shops":
                    db.execute("DELETE FROM crawl_shops WHERE rowid = ?", (cid,))
                else:
                    db.execute(f"DELETE FROM {tbl} WHERE id = ?", (cid,))
                n += 1
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {"ok": True, "deleted": n}


def ingest(body):
    machine, tbl, rows = body["machine"], body["table"], body["rows"]
    if tbl not in TABLES or not machine.replace("-", "").replace("_", "").isalnum():
        raise ValueError("bad table or machine name")
    new_scans = 0
    seen = []   # (the scans' own times: who was scraping when, recorded after the upload; record_activity)
    fresh = []  # (the new scans with their listings: the lowest-offer store's, once the upload is kept; lows_add)
    with write_lock:
        db = DB
        try:
            for r in rows:
                if tbl == "scans":
                    seen.append(r["scan"].get("scanned_at"))
                    existing = central_id(db, machine, "scans", r["scan"]["id"])
                    as_read = existing and _scan_as_read(db, existing)
                    cid, new = upsert(db, machine, "scans", r["scan"], r["scan"]["id"])
                    kept = set()
                    for li in r.get("listings", []):   # (each by its scan and slot: one sent again is overwritten)
                        lid, _ = upsert(db, machine, "listings", li, li["id"])
                        kept.add(lid)
                    # A scan comes with all its listings: those it had here and no longer has were deleted on
                    # the PC (a misread row removed by hand).
                    gone = [i for (i,) in db.execute("SELECT id FROM listings WHERE scan_id = ?", (cid,)).fetchall()
                            if i not in kept]
                    drop_listings(db, gone)
                    new_scans += new
                    if new:
                        fresh.append((r["scan"], r.get("listings", [])))
                    elif _scan_as_read(db, cid) != as_read:   # changed on the PC: worked out again (it alone)
                        db.execute("UPDATE scans SET session_note = NULL WHERE id = ?", (cid,))
                elif tbl == "item_kinds":
                    db.execute("INSERT OR REPLACE INTO item_kinds (item_name, has_stats) VALUES (?, ?)", (r["item_name"], r["has_stats"]))
                else:
                    local_id = r.pop("rowid", None) if tbl == "crawl_shops" else r["id"]
                    cid, _ = upsert(db, machine, tbl, r, local_id)
                    if cid is not None and tbl == "listings":   # a scan's rows changed: worked out again
                        db.execute("UPDATE scans SET session_note = NULL WHERE id = (SELECT scan_id FROM listings WHERE id = ?)", (cid,))
            db.execute("INSERT INTO uploads (machine, last_at, rows) VALUES (?, datetime('now'), ?) "
                       "ON CONFLICT(machine) DO UPDATE SET last_at = excluded.last_at, rows = rows + excluded.rows", (machine, len(rows)))
            db.commit()
        except Exception:
            db.rollback()   # none of a refused upload is kept: the PC sends all of it again
            raise
    lows_add(fresh)
    if seen and MONEY is not None:
        try:
            with money_lock:
                for at in sorted(a for a in (_utc(x) for x in seen) if a):
                    record_activity(MONEY, machine, "machine", machine, "scraping", None, at, "scans",
                                    ACTIVITY_SCAN_GAP_S)
                MONEY.commit()
        except Exception as e:   # noqa: BLE001  (a record only)
            print(f"activity (scans) not recorded: {type(e).__name__}: {e}", flush=True)
    return {"ok": True, "rows": len(rows), "new_scans": new_scans}


CORRECTABLE = ("item_name", "name_checked", "stats", "stats_checked", "item_id", "item_id_checked", "price_checked")   # listings
CORRECTABLE_SCANS = ("seller_checked", "title_checked")   # (confirmations only, never a changed name)


def correct(body):
    """Corrections worked out on the website PC from the uploaded readings and screenshots
    (deploy/verify_central.py): {"corrections": [{"listing": central id, "set": {column: value}, "note": why}]},
    or {"scan": central id, ...} for a scan's seller_checked / title_checked. Each is applied now and kept in
    `corrections`, so the machine's later uploads of the row don't undo it (upsert). The scan's sales are
    worked out again."""
    n = 0
    with write_lock:
        db = DB
        try:
            for c in body["corrections"]:
                tbl = "scans" if "scan" in c else "listings"
                lid, values = int(c["scan" if tbl == "scans" else "listing"]), c["set"]
                o = (db.execute("SELECT machine, local_id FROM scans WHERE id = ?", (lid,)).fetchone() if tbl == "scans" else
                     db.execute("SELECT s.machine, l.id FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.id = ?",
                                (lid,)).fetchone())   # (a quote's correction: keyed by its central id, kept over re-uploads)
                allowed = CORRECTABLE_SCANS if tbl == "scans" else CORRECTABLE
                if o is None or not values or any(col not in allowed for col in values):
                    raise ValueError(f"{tbl} {lid}: not here, or a column that can't be corrected")
                now = db.execute(f"SELECT {', '.join(values)} FROM {tbl} WHERE id = ?", (lid,)).fetchone()
                for (col, value), current in zip(values.items(), now):
                    old = db.execute("SELECT value, was FROM corrections WHERE machine = ? AND tbl = ? AND local_id = ? AND col = ?",
                                     (o[0], tbl, o[1], col)).fetchone()
                    # (corrected again: it still replaces what the machine sent, unless the machine has sent something else since)
                    was = old[1] if old and old[0] == current else current
                    db.execute("INSERT OR REPLACE INTO corrections (machine, tbl, local_id, col, value, was, note, at) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))", (o[0], tbl, o[1], col, value, was, c.get("note")))
                db.execute(f"UPDATE {tbl} SET {', '.join(col + ' = ?' for col in values)} WHERE id = ?", [*values.values(), lid])
                db.execute("UPDATE scans SET session_note = NULL WHERE id = ?",
                           (lid if tbl == "scans" else db.execute("SELECT scan_id FROM listings WHERE id = ?", (lid,)).fetchone()[0],))
                n += 1
            db.commit()
        except Exception:
            db.rollback()   # all or nothing
            raise
    return {"ok": True, "corrected": n}


def store_files(machine, data):
    """A zip of screenshots from a PC that still sends them: counted and dropped, not saved (owner, 2026-11-24: packet
    data checks the scraped rows now, and they filled the disk at ~3 GB a day). Answered as stored, so the PC marks them
    sent and its own prune takes them."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        n = sum(1 for name in z.namelist() if name.endswith((".png", ".jpg")))
    with write_lock:
        DB.execute("INSERT INTO uploads (machine, last_at, files) VALUES (?, datetime('now'), ?) "
                   "ON CONFLICT(machine) DO UPDATE SET last_at = excluded.last_at, files = files + excluded.files", (machine, n))
        DB.commit()
    return {"ok": True, "files": n}


def table_hash(db, tbl):
    """A table's contents, hashed (None if there's no such table)."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tbl,)).fetchone():
        return None
    cur = db.execute(f"SELECT * FROM {tbl} ORDER BY rowid")
    h = hashlib.sha256(json.dumps([d[0] for d in cur.description]).encode())
    for row in cur:
        h.update(json.dumps(row, default=repr).encode())
    return h.hexdigest()


def replace_reference(body):
    """A reference table sent whole: replaced in one transaction, so a refused upload leaves it as it was (the
    BEGIN is ours: Python's sqlite3 opens no transaction for a DROP, which would commit at once). When game_items'
    contents change (a game update's items), the reads from then on follow them and the sales before stay as they are, as at a
    start (start_state): every sale worked out again held up all uploads (14 min, 2026-12-09; owner, 2026-12-28)."""
    tbl, cols, rows = body["table"], body["columns"], body["rows"]
    if tbl not in REFERENCE_TABLES:
        raise ValueError("bad table")
    if (not cols or not all(isinstance(c, str) and IDENT.match(c) for c in cols)
            or len({c.lower() for c in cols}) != len(cols)):
        raise ValueError("bad column names")
    with write_lock:
        db = DB
        if tbl == "game_items" and "item_id" in cols:
            # (an older list never replaces a newer one: a PC whose table missed a patch's items, Brahma's 7,581 of
            #  8,463 on 2026-12-14, would take them off every other PC's orders and the sales; owner, 2026-12-14)
            k = cols.index("item_id")
            sent = {r[k] for r in rows}
            have = ({r[0] for r in db.execute("SELECT item_id FROM game_items")} if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'game_items'").fetchone() else set())
            if have - sent:
                return {"ok": True, "rows": len(rows), "kept": f"ours: {len(have - sent)} of our items not in it"}
        db.execute("BEGIN")
        try:
            db.execute(f"DROP TABLE IF EXISTS {tbl}")
            db.execute(f"CREATE TABLE {tbl} ({', '.join(cols)})")
            db.executemany(f"INSERT INTO {tbl} VALUES ({', '.join('?' * len(cols))})", rows)
            if tbl == "game_items":
                db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_name ON game_items(name)")
                db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_id ON game_items(item_id)")   # sales._game_info
            db.commit()
        except Exception:
            db.rollback()   # the table as it was
            raise
    return {"ok": True, "rows": len(rows)}


def rules_version(db=None):
    """sales.py's contents and game_items', hashed: sales worked out by another version may follow other
    rules, or other game data (category, NX price, ...)."""
    with open(sales.__file__, "rb") as f:
        h = hashlib.sha256(f.read())
    h.update((table_hash(db or DB, "game_items") or "").encode())
    return h.hexdigest()


# What can change a line of the website's Sales list, logged for review_server.sales_store (which keeps that list up to
# date from it instead of making it again from every sale): a sale added, changed or deleted; a listing or scan added or
# deleted, or changed in a column the list shows. Made again after anything that drops the sales table (sales.py's
# ensure_table on an older layout): without every trigger the list is made whole as before.
LISTED = ("position",) + review_server.SERVER_LISTING_COLUMNS
def _logged(name, when, table, kind, rows):
    return (f"CREATE TRIGGER IF NOT EXISTS {name} AFTER {when} ON {table} "
            f"BEGIN INSERT INTO web_changes (tbl, row_id) VALUES {', '.join(f'({kind!r}, {r})' for r in rows)}; END")


WEB_CHANGES = (
    "CREATE TABLE IF NOT EXISTS web_changes (id INTEGER PRIMARY KEY, tbl TEXT NOT NULL, row_id INTEGER NOT NULL)",
    _logged("web_sales_ins", "INSERT", "sales", "s", ["NEW.id"]),
    _logged("web_sales_upd", "UPDATE", "sales", "s", ["OLD.id", "NEW.id"]),
    _logged("web_sales_del", "DELETE", "sales", "s", ["OLD.id"]),
    _logged("web_listings_ins", "INSERT", "listings", "l", ["NEW.id"]),
    _logged("web_listings_upd", "UPDATE", "listings WHEN OLD.id IS NOT NEW.id OR "
            + " OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in LISTED), "l", ["OLD.id", "NEW.id"]),
    _logged("web_listings_del", "DELETE", "listings", "l", ["OLD.id"]),
    _logged("web_scans_ins", "INSERT", "scans", "c", ["NEW.id"]),
    _logged("web_scans_upd", "UPDATE", "scans WHEN OLD.id IS NOT NEW.id OR OLD.source IS NOT NEW.source", "c",
            ["OLD.id", "NEW.id"]),
    _logged("web_scans_del", "DELETE", "scans", "c", ["OLD.id"]),
)


# The change logs of an earlier price refresh: nothing reads them (research/lean/sales_fair.py takes the new sales by id),
# so their triggers and tables are dropped at a start (ensure_web_changes).
OLD_LOGS = ("fp_changes", "sid_changes")


def ensure_web_changes(db):
    """The log and its triggers, in the caller's transaction (none while there's no sales table). The Sales list's
    (WEB_CHANGES) only while the Sales and Quotes tabs are on (review_server.LISTS_ON): off, its triggers are dropped
    and its log emptied, nothing written for it at each upload; on again, the store sees its log started over and fills
    itself from every sale."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sales'").fetchone():
        have = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not review_server.LISTS_ON:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name GLOB 'web_*'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            if "web_changes" in have:
                db.execute("DELETE FROM web_changes")
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND (name GLOB 'fp_*' OR "
                                  "name GLOB 'sid_*')").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        for table in OLD_LOGS:
            db.execute(f"DROP TABLE IF EXISTS {table}")
        for statement in WEB_CHANGES if review_server.LISTS_ON else WEB_CHANGES[:1]:
            if not statement.startswith("CREATE TRIGGER") or statement.split(" ON ")[1].split()[0] in have:
                db.execute(statement)   # (a table not made yet: its triggers later)


def trim_web_changes():
    """The log up to what the Sales store has read (the last read kept: ids never used again)."""
    try:
        store = sqlite3.connect(f"file:{review_server.sales_store_path()}?mode=ro", uri=True)
        try:
            last = store.execute("SELECT v FROM meta WHERE k = 'last_change'").fetchone()
        finally:
            store.close()
    except sqlite3.Error:
        return
    if last and last[0]:
        with write_lock:
            DB.execute("DELETE FROM web_changes WHERE id < ?", (last[0],))
            DB.commit()


def start_state(db):
    """At start: every sale is worked out again only on the owner's word (MARKET_SALES_REBUILD=1), or when none ever
    was (sales_rules empty): it reads the whole history and holds up uploads meanwhile. After a change of sales.py
    or game_items the reads from now on follow the new rules, and the sales before stay as they were worked out
    (owner, 2026-12-06). Scans whose sales couldn't be worked out ("error: ...") are tried again at the first round
    (record_sales)."""
    stored = db.execute("SELECT version FROM sales_rules").fetchone()
    asked = os.environ.get("MARKET_SALES_REBUILD") == "1"
    if stored is not None and stored[0] != rules_version(db) and not asked:
        print("sales rules changed: new reads follow them; the sales before kept (a rebuild: MARKET_SALES_REBUILD=1)",
              flush=True)
        db.execute("DELETE FROM sales_rules")
        db.execute("INSERT INTO sales_rules (version) VALUES (?)", (rules_version(db),))
        db.commit()
    state.update(rebuild=stored is None or asked, last_retry=0.0)


_OURS_DB = [None]


def our_units(ev):
    """sales.OURS: how many of a sale's units were our own buy (owner, 2026-12-10: our buys are never a sale): our orders
    done "bought N at P" from that seller of that item at that price, bought before the read that saw the slot sold and at
    most OURS_DAYS before it, but not another equipment copy's (both serials known and different). 0: none. A sale of our
    own store, by our ledger or a scraper's read: the units already in by the other copy, so each counts once (owner,
    2026-12-16; own_sales.counted; OWNER_DECISIONS 255, 263)."""
    if (ev.get("seller") or "").lower() in OUR_LOWER and ev.get("seen_at"):
        return own_sales.counted(DB, ev)
    if ev.get("item_id") is None or ev.get("unit_price") is None or not ev.get("seller") or not ev.get("seen_at"):
        return 0
    if _OURS_DB[0] is None:
        ops()
        _OURS_DB[0] = sqlite3.connect(f"file:{OPS_DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    rows = _OURS_DB[0].execute(
        "SELECT result, serial FROM buy_orders WHERE status = 'done' AND result LIKE 'bought %' AND lower(seller) = ? "
        "AND item_id = ? AND price = ? AND julianday(done_at) <= julianday(?) AND julianday(done_at) >= julianday(?) - ?",
        (ev["seller"].lower(), ev["item_id"], ev["unit_price"], ev["seen_at"], ev["seen_at"], OURS_DAYS)).fetchall()
    n = 0
    for result, serial in rows:
        if ev.get("serial") and serial and equip_feed.serial_key(ev["serial"]) != equip_feed.serial_key(serial):
            continue
        m = re.match(r"bought (\d+)", result or "")
        n += int(m.group(1)) if m else 0
    return n


OURS_DAYS = 14   # (a shop stays up for days: a read that late can still show the slot we bought from sold)
OUR_LOWER = {s.lower() for s in trade_items.OUR_SELLERS}
sales.OURS = our_units


def record_sales():
    """Work out the sessions and sales of the scans waiting (session_note IS NULL), in visit order; all of
    them again when state["rebuild"] (start_state). What waits is in the database, so a restart or an
    error loses nothing; a scan that can't be worked out is noted and doesn't hold up the others (sales.py)."""
    with write_lock:
        try:
            if state["rebuild"]:
                # Once: if more than 1% of the scans fail (a bug in new rules), the rebuild is rolled back and
                # logged, and the sales stay as they were.
                state["rebuild"] = False
                # (every sale and every scan's session worked out again: millions of log rows for what one mark says;
                #  the triggers are put back below; after a failed rebuild they're missing until the next start or
                #  rebuild, and each build of the Sales list reads every sale)
                for (name,) in DB.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name GLOB 'web_*'").fetchall():
                    DB.execute(f"DROP TRIGGER {name}")
                sales.rebuild(DB, error_share=0.01)
                ensure_web_changes(DB)   # (puts back the triggers dropped above)
                DB.execute("INSERT INTO web_changes (tbl, row_id) VALUES ('*', 0)")   # every sale: the store filled again
                DB.execute("DELETE FROM sales_rules")
                DB.execute("INSERT INTO sales_rules (version) VALUES (?)", (rules_version(),))
            else:
                if time.time() - state["last_retry"] >= REBUILD_EVERY_S:
                    # Scans whose sales couldn't be worked out: what made them fail may be fixed by now (a row
                    # arrived, game_items replaced).
                    state["last_retry"] = time.time()
                    DB.execute("UPDATE scans SET session_note = NULL WHERE session_note LIKE 'error:%'")
                ids = [i for (i,) in DB.execute(
                    "SELECT id FROM scans WHERE session_note IS NULL AND (julianday(scanned_at) IS NULL OR "
                    f"julianday(scanned_at) <= julianday('now') - ? / 86400.0) ORDER BY {sales.VISIT_ORDER}", (SALES_LAG_S,))]
                if ids:   # (one sent again: what it recorded before goes first)
                    batch = json.dumps(ids)
                    DB.execute("DELETE FROM sales WHERE scan_id IN (SELECT value FROM json_each(?))", (batch,))
                    DB.execute("DELETE FROM auto_exclusions WHERE scan_id IN (SELECT value FROM json_each(?))", (batch,))
                    DB.execute("UPDATE scans SET excluded = NULL WHERE excluded LIKE 'auto:%' AND id IN "
                               "(SELECT value FROM json_each(?))", (batch,))
                    sales._record_each(DB, ids)
            DB.commit()
        except Exception:
            DB.rollback()   # nothing half done is kept: what waits is tried again next round, a failed rebuild isn't
            raise


# Records that serve only the live processes are kept LIVE_KEEP_H (owner, 2026-12-06): room visits (with their rooms'
# shop lists) and the shops found in each, PC log lines and channel log lines. Quotes, sales and the shop reads they
# belong to are kept for good.
LIVE_KEEP_H = 24
TRIM_BATCH = 2000          # room visits deleted under one hold of the write lock (uploads wait a second, not minutes)
TRIM_AFTER_START_S = 1800  # not in the first half hour after a start: the server reads its cold disk then


def trim_live(batch=TRIM_BATCH):
    """Room visits older than LIVE_KEEP_H deleted, oldest first in batches, with their shops-per-room; each
    PC's last room visit trimmed noted (trimmed: a shop read sent again later that points at one is taken without it).
    PC and channel log lines older than that too, each PC's last line kept (the PCs tab lists the PCs heard from in 7
    days by it). {what: rows deleted}."""
    cut = time.time() / 86400.0 + 2440587.5 - LIVE_KEEP_H / 24.0
    gone = {"room visits": 0, "shops found": 0, "log lines": 0}
    while True:
        with write_lock:
            rows = DB.execute("SELECT id, julianday(started_at), machine, local_id FROM crawls ORDER BY id LIMIT ?",
                              (batch,)).fetchall()
            ids, upto = [], {}
            for i, jd, machine, local_id in rows:   # (oldest first by id; a late upload, an old time under a new id, waits its turn)
                if jd is not None and jd >= cut:
                    break
                ids.append(i)
                if machine and local_id is not None:
                    upto[machine] = max(upto.get(machine, local_id), local_id)
            if not ids:
                break
            q = ",".join("?" * len(ids))
            gone["shops found"] += DB.execute(f"DELETE FROM crawl_shops WHERE crawl_id IN ({q})", ids).rowcount
            gone["room visits"] += DB.execute(f"DELETE FROM crawls WHERE id IN ({q})", ids).rowcount
            DB.executemany("INSERT INTO trimmed (machine, tbl, upto) VALUES (?, 'crawls', ?) ON CONFLICT(machine, tbl) "
                           "DO UPDATE SET upto = max(upto, excluded.upto)", list(upto.items()))
            DB.commit()
        time.sleep(0.5)   # (uploads in between)
    since = datetime.fromtimestamp((cut - 2440587.5) * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for table in ("pc_log", "channel_log"):
        while True:
            with write_lock:
                below = _first_since(DB, table, "at", since, slack=0)
                keep = "AND id NOT IN (SELECT max(id) FROM pc_log GROUP BY machine) " if table == "pc_log" else ""
                n = DB.execute(f"DELETE FROM {table} WHERE id IN (SELECT id FROM {table} WHERE id < ? {keep}LIMIT ?)",
                               (below, batch * 25)).rowcount
                DB.commit()
            gone["log lines"] += n
            if n < batch * 25:
                break
            time.sleep(0.5)
    return gone


def worker():
    """Record sales (record_sales) every SALES_EVERY_S (a rebuild at once); once an hour, trim the Sales list's log, clean
    up (cleanup_images) and delete the live processes' old records (trim_live); every 3 h, add the PCs tab's dots."""
    last_cleanup = last_sales = 0.0
    started = time.time()
    while True:
        time.sleep(5)
        try:
            if state["rebuild"] or time.time() - last_sales >= SALES_EVERY_S:
                last_sales = time.time()
                record_sales()
        except Exception as e:   # keep serving; the next round tries again
            print(f"worker error: {type(e).__name__}: {e}", flush=True)
        if time.time() - last_cleanup > 3600:
            try:
                trim_web_changes()
            except Exception as e:   # noqa: BLE001
                print(f"web_changes trim: {type(e).__name__}: {e}", flush=True)
            try:
                cleanup_images()
            except Exception as e:   # noqa: BLE001
                print(f"cleanup error: {type(e).__name__}: {e}", flush=True)
            try:
                pc_dots_update()
            except Exception as e:   # noqa: BLE001
                print(f"PCs tab dots: {type(e).__name__}: {e}", flush=True)
            if time.time() - started >= TRIM_AFTER_START_S:
                try:
                    gone = trim_live()
                    if any(gone.values()):
                        print("trimmed (older than %d h): " % LIVE_KEEP_H + ", ".join(f"{v:,} {k}" for k, v in gone.items()), flush=True)
                except Exception as e:   # noqa: BLE001  (tried again next hour)
                    print(f"trim: {type(e).__name__}: {e}", flush=True)
            last_cleanup = time.time()


def cleanup_images():
    """Screenshots older than IMAGE_DAYS (none new arrive since 2026-11-24), PC failure shots older than PC_SHOT_DAYS, and
    central.db's write-ahead log folded back without holding up uploads (open_db's journal_size_limit cuts its size)."""
    cutoff = time.time() - PC_SHOT_DAYS * 86400
    for machine in os.listdir(PC_SHOTS) if os.path.isdir(PC_SHOTS) else []:
        d = os.path.join(PC_SHOTS, machine)
        for name in os.listdir(d) if os.path.isdir(d) else []:
            path = os.path.join(d, name)
            if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                os.remove(path)
    # A PASSIVE checkpoint on a connection of its own, no lock: it never waits for readers or the writer. (A TRUNCATE
    # one under write_lock waited ~14 min for the website's readers on 2026-11-25 12:03-12:17 CST, every upload behind it.)
    try:
        c = sqlite3.connect(DB_PATH, timeout=1)
        try:
            c.execute("PRAGMA wal_checkpoint(PASSIVE)")
        finally:
            c.close()
    except sqlite3.Error as e:   # (busy: the next hour's try, and SQLite's own checkpoints meanwhile)
        print(f"checkpoint: {e}", flush=True)
    with ops_lock:
        db = ops()
        try:
            db.execute("UPDATE buy_orders SET ref_image = NULL WHERE ref_image IS NOT NULL AND julianday(created_at) < "
                       "julianday('now') - ?", (REF_IMAGE_DAYS,))
            db.commit()
        except sqlite3.Error as e:   # (the shared ops connection stays open)
            print(f"ref image cleanup: {e}", flush=True)
    cutoff = time.time() - IMAGE_DAYS * 86400
    for machine in os.listdir(IMAGES) if os.path.isdir(IMAGES) else []:
        days = os.path.join(IMAGES, machine, "captures")
        for day in os.listdir(days) if os.path.isdir(days) else []:
            path = os.path.join(days, day)
            if os.path.isdir(path) and os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True)


# The trader's latency-critical tables live in their own database (ops.db) with their own lock: the sales worker's redo
# holds write_lock (and SQLite's one writer of central.db) for minutes, and a buy order or a channel claim waited behind
# it (90 s, 2026-10-15). Copied from central.db the first time; the old tables there are left as they were.
OPS_DB_PATH = os.environ.get("MARKET_OPS_DB") or os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "ops.db")
OPS_TABLES = ("buy_orders", "channel_claims", "inventory", "notes")   # (pc_log stays in central.db: big, trimmed, read
#   from the fetched copy by tools/missed_triggers.py)
ops_lock = threading.Lock()
_ops_open_lock = threading.Lock()
OPS = None


def open_ops_db(main=None):
    """The ops database (buy_orders, channel_claims; created with its tables, the first time what the main database
    holds of them copied in)."""
    db = sqlite3.connect(OPS_DB_PATH, timeout=10, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS buy_orders (
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, machine TEXT, seen_at TEXT,
            channel INTEGER NOT NULL, room INTEGER NOT NULL, seller TEXT, title TEXT, sign_x INTEGER, sign_y INTEGER,
            slot INTEGER, item_id INTEGER, item_name TEXT, price INTEGER, bundle_size INTEGER, units INTEGER,
            buy_limit REAL, fair REAL, expected_profit REAL, status TEXT NOT NULL DEFAULT 'open',
            claimed_by TEXT, claimed_at TEXT, result TEXT, done_at TEXT, raced_by TEXT, passed_by TEXT, for_account TEXT);
        CREATE INDEX IF NOT EXISTS idx_buy_orders_status ON buy_orders(status, id);
        CREATE TABLE IF NOT EXISTS channel_claims (machine TEXT PRIMARY KEY, channel INTEGER NOT NULL, claimed_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS channel_line (channel INTEGER PRIMARY KEY, taken_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY, machine TEXT NOT NULL, taken_at TEXT NOT NULL, reason TEXT,
            mesos INTEGER, items TEXT NOT NULL, received_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_inventory_machine ON inventory(machine, id);
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, sender TEXT, recipient TEXT, text TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS ops_copied (tbl TEXT PRIMARY KEY, at TEXT NOT NULL);   -- each table copied once
        CREATE TABLE IF NOT EXISTS room_spots (   -- a Free Market room's free store spots, as last counted (put_room_spots)
            channel INTEGER NOT NULL, room INTEGER NOT NULL, free INTEGER NOT NULL, shops INTEGER, at TEXT NOT NULL,
            machine TEXT, PRIMARY KEY (channel, room));
        CREATE TABLE IF NOT EXISTS setup_shops (  -- shops seen being set up, not open yet (put_room_spots; the patrol)
            channel INTEGER NOT NULL, room INTEGER NOT NULL, owner_id INTEGER NOT NULL, shop_id INTEGER NOT NULL,
            first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, looked_at TEXT, machine TEXT,
            PRIMARY KEY (channel, room, owner_id, shop_id));
        CREATE TABLE IF NOT EXISTS room_skip (    -- each room as last visited, for the skip rule (room_seen, skip_rooms)
            channel INTEGER NOT NULL, room INTEGER NOT NULL, at REAL NOT NULL, ids_at REAL, shops INTEGER, seen TEXT,
            new TEXT, skipped INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (channel, room));
        CREATE TABLE IF NOT EXISTS vpn_exit_log (   -- each VPN exit's starts and drops, by IP (vpn_quality.py)
            id INTEGER PRIMARY KEY, at TEXT NOT NULL, machine TEXT, display TEXT, ip TEXT NOT NULL, event TEXT NOT NULL,
            lived_s INTEGER, why TEXT, cc TEXT, city TEXT);
        CREATE INDEX IF NOT EXISTS idx_vpn_exit_log_ip ON vpn_exit_log(ip, at);
        CREATE TABLE IF NOT EXISTS traders (      -- each buyer/seller account's latest beat (traders.py; owner, 2026-12-01)
            account TEXT PRIMARY KEY, machine TEXT, at TEXT NOT NULL, mesos INTEGER, available INTEGER, in_game INTEGER,
            slots INTEGER, store_open INTEGER, held INTEGER, last_bought_at TEXT, chosen_at TEXT, note TEXT, top INTEGER,
            holds TEXT, alt INTEGER, setup INTEGER, channel INTEGER, backup INTEGER);
    """)
    db.executescript(buyers.SCHEMA)   # (the Buyers tab: order verdicts, the buyer PCs' reports)
    # The columns added since their table was first made
    for table, added in (
            ("traders", (
                ("chosen_at", "TEXT"), ("top", "INTEGER"), ("holds", "TEXT"), ("alt", "INTEGER"), ("setup", "INTEGER"),
                ("channel", "INTEGER"),
                ("fullest", "INTEGER"),     # the slots used in its fullest tab
                ("chosen_why", "TEXT"),     # why the buyer was made it
                ("tabs", "TEXT"),           # its slots used by tab, as JSON
                ("backup", "INTEGER"),
                ("store_since", "TEXT"),    # when its store opened (the PCs tab's store-up time)
                ("stock", "INTEGER"),       # the store rows its stock fills
                ("moved_at", "TEXT"),       # its last move (the PCs tab's idle colour)
                ("trip_at", "TEXT"),        # its last trip (the dual sellers' turns)
                ("role_set", "TEXT"),       # its PC's own role (PC_ROLES)
                ("live_at", "TEXT"))),      # its last beat that could take orders (_stays_buyer)
            ("room_spots", (
                ("door", "INTEGER"),)),     # the room's free door spot, px from the door; NULL: none free, or not counted
            ("buy_orders", (
                ("ref_image", "TEXT"),      # the offer's row as the PC saw it, a ~200x38 crop as base64 WebP;
                #                             emptied after REF_IMAGE_DAYS (cleanup_images)
                ("serial", "TEXT"), ("purpose", "TEXT"), ("seller_id", "INTEGER"),   # (ORDER_COLS)
                ("retries", "INTEGER"),     # the times its own claimer's trip was cut short and it opened again: MAX_RETRIES
                ("low_key", "TEXT"),        # the copy's key (ORDER_COLS)
                ("lows", "TEXT"),           # the lowest other offers beside the order, as JSON (_judge_order)
                ("shop_closed_s", "REAL"))),   # its shop went this long after the scraper was in it (order_closes)
            ("channel_claims", (
                ("first_at", "TEXT"),))):   # when the PC first claimed the channel; a renewal keeps it (live_claims)
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        for col, kind in added:
            if col not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")

    copied = {t for (t,) in db.execute("SELECT tbl FROM ops_copied")}
    for t in OPS_TABLES:   # (each table copied from the main database once, when ops.db first has it and it's empty)
        if main is None or t in copied:
            continue
        if db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() is None:
            try:
                cur = main.execute(f"SELECT * FROM {t}")
            except sqlite3.OperationalError:   # (no such table there)
                pass
            else:
                cols = [d[0] for d in cur.description]
                rows = cur.fetchall()
                if rows:
                    db.executemany(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows)
        db.execute(f"INSERT INTO ops_copied (tbl, at) VALUES (?, {UTC_NOW})", (t,))
    db.commit()
    return db


def ops():
    """The ops database connection (opened the first time it's needed)."""
    global OPS
    if OPS is None:
        with _ops_open_lock:   # (not ops_lock: the callers already hold that one)
            if OPS is None:
                OPS = open_ops_db(DB)
    return OPS


def _central_ro():
    """A read-only connection to the main database (crawls and their machines: never waits for the sales worker in WAL)."""
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


ORDER_COLS = ("machine", "seen_at", "channel", "room", "seller", "title", "sign_x", "sign_y", "slot", "item_id",
              "item_name", "price", "bundle_size", "units", "buy_limit", "fair", "expected_profit", "for_account", "ref_image",
              "serial", "purpose", "seller_id", "low_key")
# serial: an equipment copy's (owner, 2026-11-29): the buyer buys only that copy; purpose: "npc" for a buy to sell to an
# NPC (the only things ever sold there: store.npc_sell); seller_id: the shop owner's account number from the shop's header
# packet, the key of the room's shop list, so the buyer finds the shop by packets alone (order 1655, 2026-12-06: two
# "stuff" shops in one room); None from a screen read
# low_key: an equipment order's copy, as the lowest-offer store names it ("item id|copy key"; _judge_order)
# for_account: an order for one account only (money_swap.py's, not used any more; owner, 2026-10-14): only a claim
# naming that account takes it, and only its pending count shows it.


# ---------- the lowest other offers of the last hour (low_offers.py; owner, 2026-12-09) ----------
# Read by the buy line (_judge_order), the price a buy is judged on (_rule; pricing.cut) and the buyers' spot buys (POST
# /api/lows). Our stores' prices don't read it since OWNER_DECISIONS 227.
LOWS = low_offers.Store()
LOW_EQUIP = set()   # regular equipment, _equip_ids() as last read (_low_equip): its offers and orders go by the copy,
#                     not the item; a plain set, so an order never waits for the big database. Empty (game_items not
#                     read yet): nothing is kept and no order judged, as an equipment offer under its bare item id would
#                     stand for every copy of the item
LOW_COLS = ("item_id", "price", "bundle_size", "sold", "stats", "expires_at", "listed_quantity")   # a listing, for the store
LOW_HISTORY_S = 600
LOW_HISTORY = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "low_history.db")
LOW_LINE_ON = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "low_line_on")   # the switch, by hand on the server:
# while this file is absent the buy line refuses nothing, its verdict is only written on the order (_rule still refuses)


def _ms(ts):
    """A time as ms since 1970 (read as _utc reads it), or None."""
    u = _utc(ts)
    return u and int(datetime.strptime(u, _TS).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _low_equip():
    """LOW_EQUIP filled from game_items (_equip_ids: read again every 10 min there); False while there is none."""
    try:
        LOW_EQUIP.update(_equip_ids())
    except sqlite3.Error:
        pass
    return bool(LOW_EQUIP)


def _order_key(row):
    """(the lowest-offer key, the price each) of an order (its item_id, price, bundle_size, low_key), or (None, None):
    no price, no equipment list yet, or an equipment order without its copy's key (low_key, from buyer.py: a PC on older
    code sends none)."""
    iid = row["item_id"]
    each = low_offers.price_each(iid, row["price"], row["bundle_size"])
    if each is None or not LOW_EQUIP:
        return None, None
    if str(row["low_key"] or "").startswith(f"{int(iid)}|"):   # (an equipment copy, by the PC's own word)
        return row["low_key"], each
    return (None, None) if iid in LOW_EQUIP else (str(int(iid)), each)


def lows_add(fresh):
    """New scans [(scan, its listings)] as the PCs uploaded them, into the store. Never a reason to refuse an upload."""
    now = time.time() * 1000
    try:
        if not fresh or not (LOW_EQUIP or _low_equip()):
            return
        for scan, listings in fresh:
            t = _ms(scan.get("scanned_at"))
            # (older than the hour: sent late, of no use; ahead of our clock: a PC's clock is off, and the newest read
            #  time is what the store ages by)
            if t is not None and now - low_offers.KEEP_MS < t <= now + 5 * low_offers.MIN:
                LOWS.add_scan(t, scan.get("seller_id"), scan.get("seller"), listings, LOW_EQUIP)
    except Exception as e:   # noqa: BLE001
        print(f"lowest offers: scans not added: {type(e).__name__}: {e}", flush=True)


def lows_start():
    """The last hour from the databases into the store, once, before the first upload is taken (main, before READY): its
    scans, and the offers our orders of the hour took (forgotten by a restart, the five Steely ordered two minutes
    before it would stand as "another offer" against the next).
    shortcut: buy orders are answered from the first second of a deploy (EARLY), ~3 min before this has run: those find
    no offer and are bought as now. Load it before open_db from a read-only connection if a deploy ever has to happen
    while prices are falling."""
    t0 = time.time()
    if not _low_equip():
        print("lowest offers: no equipment list (game_items): nothing kept, no order judged until there is one", flush=True)
        return
    db = _central_ro()
    try:
        scans = db.execute("SELECT id, scanned_at, seller_id, seller FROM scans WHERE julianday(scanned_at) > "
                           "julianday('now') - ?", (low_offers.KEEP_MS / 86_400_000,)).fetchall()
        for sid, at, seller_id, seller in scans:   # (through lows_add: the same test of a scan's time as an upload's)
            lows_add([({"scanned_at": at, "seller_id": seller_id, "seller": seller}, [dict(zip(LOW_COLS, r)) for r in db.execute(
                f"SELECT {', '.join(LOW_COLS)} FROM listings WHERE scan_id = ?", (sid,))])])
        with ops_lock:   # (the last 2,000 orders at most: far more than an hour's, and no walk through the whole table)
            took = ops().execute(
                "SELECT created_at, seller_id, seller, item_id, price, bundle_size, low_key FROM buy_orders WHERE id > "
                "(SELECT MAX(id) FROM buy_orders) - 2000 AND julianday(created_at) > julianday('now') - ? AND "
                "(result IS NULL OR (result NOT LIKE 'skipped: over the line%' AND result NOT LIKE 'skipped: over the bid at our cut list%' "
                "AND result NOT LIKE 'skipped: not a buy at our list price%'))", (low_offers.KEEP_MS / 86_400_000,)).fetchall()   # (an
        #  order the line or the rule refused here never took its offer: _judge_order)
        for at, seller_id, seller, *o in took:
            key, each = _order_key(dict(zip(("item_id", "price", "bundle_size", "low_key"), o)))
            if key is not None and _ms(at) is not None:
                LOWS.take(_ms(at), seller_id, seller, key, each)
    except sqlite3.Error as e:   # (never a reason for the server not to start: the store then fills from the uploads)
        print(f"lowest offers: the last hour not read: {type(e).__name__}: {e}", flush=True)
    finally:
        db.close()
    keys, offers, held = LOWS.size()
    print(f"lowest offers: the last hour read in {time.time() - t0:.1f} s: {held:,} shop reads, {offers:,} offers of "
          f"{keys:,} items and copies; the buy line is {'ON' if os.path.exists(LOW_LINE_ON) else 'off'}", flush=True)


def lows_loop():
    """Every LOW_HISTORY_S: the 30- and 60-minute numbers of every key into the history file (low_history.py), from
    memory."""
    hist = None
    while True:
        time.sleep(LOW_HISTORY_S)
        _low_equip()   # (an item the game added since the start)
        try:
            hist = hist or low_history.open(LOW_HISTORY)
            now = time.time()
            low_history.write(hist, now, LOWS.snapshot(int(now * 1000)))
        except Exception as e:   # noqa: BLE001  (a record only; the file is opened again at the next snapshot)
            print(f"lowest offers: history not written: {type(e).__name__}: {e}", flush=True)
            hist = None


def post_lows(body):
    """POST /api/lows {"keys": [...], "exclude": a seller's account number or none}: the lowest other offers of each key
    now (low_offers.Store.lows; a key: str(item id), an equipment copy's "item id|copy key"), with the server's time and
    the shop reads behind the 30 minutes: {"at": ms, "scans_30": n, "lows": {key: {"30": [price each, offers read] or
    null, "60": ...}}}. Asked by the buyers' spot buys (buyer.over_low_line)."""
    keys = body.get("keys")
    if not isinstance(keys, list) or len(keys) > 5000:
        raise ValueError("keys: a list of at most 5000")
    now = int(time.time() * 1000)
    return {"at": now, "scans_30": LOWS.scans_30(now),
            "lows": {str(k): LOWS.lows(str(k), now, seller_id=body.get("exclude")) for k in keys}}


# ---------- the fair: the lower of the formula's and the credible low (owner, 2026-12-10) ----------
# The refresh writes the formula's feed (FEED_RAW, every 15 min: step 1); every FEED_CL_S this rewrites it with step 2
# (pricing.list_fair on the hour's offers in LOWS), keeping "fair_formula" and "cl" beside it. /api/feed, the claims'
# prices (with_prices) and the Buyers tab read it (_feed_path): the buyers buy on that fair, the stores list at its rows'
# blend (pricing.store_fair). Missing or older than FEED_CL_MAX_S (the loop stopped): the formula's.
FEED_RAW = os.path.join(ROOT, "feed_web", "items.json")
FEED_CL = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "feed_cl.json")
FEED_CL_S, FEED_CL_MAX_S = 300, 900


def feed_cl(feed, now_ms, credible=None, cheapest=None):
    """The feed after step 2 as of now_ms: each item's row by buy_level.feed_row, how many fairs went down in the meta's
    "cl_lower". credible, cheapest: (key, at, over) -> the credible low, the cheapest other offer (LOWS.credible,
    LOWS.cheapest); over: pricing.bargain, the price at or under which an offer is a bargain."""
    credible, cheapest = credible or LOWS.credible, cheapest or LOWS.cheapest
    made = [buy_level.feed_row(r, now_ms, credible, cheapest) for r in feed.get("items") or ()]
    rows, lower = [r for r, _ in made], sum(down for _, down in made)
    meta = dict(feed.get("meta") or {}, cl_at_ms=now_ms, cl_lower=lower,
                fair_rule="every item but NX: the lower of the formula's fair and the credible low of the hour, 15% band; "
                          "NX: the formula's fair alone (pricing.py)")
    return {"meta": meta, "items": rows}


def _feed_path():
    """The feed the buyers and stores go by: feed_cl's while it is fresh, else the formula's."""
    try:
        if time.time() - os.path.getmtime(FEED_CL) < FEED_CL_MAX_S:
            return FEED_CL
    except OSError:
        pass
    return FEED_RAW


def feed_cl_loop():
    """FEED_CL again every FEED_CL_S, and within 30 s of a new formula feed."""
    while True:
        try:
            raw_m = os.path.getmtime(FEED_RAW)
            cl_m = os.path.getmtime(FEED_CL) if os.path.exists(FEED_CL) else 0
            if cl_m < raw_m or time.time() - cl_m >= FEED_CL_S:
                with open(FEED_RAW, encoding="utf-8") as fh:
                    d = feed_cl(json.load(fh), int(time.time() * 1000))
                tmp = FEED_CL + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(d, fh, separators=(",", ":"))
                os.replace(tmp, FEED_CL)
        except Exception as e:   # noqa: BLE001  (the formula's feed is served meanwhile)
            print(f"credible-low feed not written: {type(e).__name__}: {e}", flush=True)
        time.sleep(30)


def _lows_beside(row, key, each, now):
    """The lowest other offers beside an offer at `each`, as they are kept on its order: "over": over the buy line
    (low_offers.over_line; not an order bought for an NPC, nor a held item: pricing.held_bid alone; owner, 2026-12-16,
    OWNER_DECISIONS 252); "on": the line refuses (LOW_LINE_ON)."""
    lows = LOWS.lows(key, now, row["seller_id"], row["seller"])
    over = row.get("purpose") != "npc" and not trade_items.held_key(row["item_id"], key) and low_offers.over_line(each, lows)
    lows.update(at=now, scans_30=LOWS.scans_30(now), each=each, over=over, on=os.path.exists(LOW_LINE_ON))
    return lows


def _judge_order(row):
    """A new order judged by the server, the one judge of every PC's orders: (the numbers kept on it or None, the result
    that closes it or None). Step 5, the buy line (low_offers.over_line: over pricing.BUY_LINE x the lowest other offer of
    the last 60 minutes), refuses only while LOW_LINE_ON exists; without it the verdict is only written ("over"). Then
    steps 3 and 4 (_rule). Not judged: an order bought for an NPC; one without a key (_order_key). An order let through
    takes its offer out of the others' "lowest" (it is ours now)."""
    key, each = _order_key(row)
    if key is None:
        return None, None
    now = int(time.time() * 1000)
    lows = _lows_beside(row, key, each, now)
    if lows["over"] and lows["on"]:
        low = low_offers.low_of(lows)
        return lows, (f"skipped: over the line: {each:,.0f} each is {each / low:.2f} of the lowest other offer of the "
                      f"last {low_offers.LINE_WINDOW} min, {low:,.0f}")
    if row["purpose"] != "npc":
        why, lp = _rule(row, key, each, lows, now)
        if lp:   # (the order's fair and profit: at the careful resale price it was judged on, not the sending PC's nor the
            #       blend our store starts at; a refused one's too: owner, 2026-12-15)
            row["fair"] = round(lp, 1)
            row["expected_profit"] = round(pricing.profit(lp, each, int(row["units"] or 1)))
        if why:
            return lows, why
    LOWS.take(now, row["seller_id"], row["seller"], key, each)
    return lows, None


def _rule(row, key, each, lows, now):
    """THE BUY DECISION asked by the server at pricing.py's step 3, the careful resale price (not our store's own, which
    starts at the blend: OWNER_DECISIONS 227): the same functions the scraper decided by (pricing.units for an item's feed
    row, equip_feed.decide_key for a copy on the buyers' table), with what only the server holds, the lowest other offer of
    every PC's last 60 minutes (step 3's cut). Returns (why it refuses or None, the list price it judged on or None:
    nothing to judge by, no feed row or no group for it, the sending PC's decision stands). lows["list"]: the list price
    when the cut lowered it; lows["cut"]: whether the rule refused; lows["blend"]: the page's fair then (sell_ok.py's check)."""
    low, iid = low_offers.low_of(lows), int(row["item_id"])
    frow = _feed_load()["rows"].get(iid)
    if "|" in key:
        ok, why, p = equip_feed.decide_key(_equip_table() or {}, iid, key.split("|", 1)[1], each, row.get("seller"),
                                            row.get("serial"), now_ms=now, first_seen_ms=(frow or {}).get("first_seen_ms"),
                                            low=low)
        if p is None:
            return None, None
        lf, lp, lows["blend"] = p["sell"], p["list"], round(p["blend"])
    else:
        if frow is None or not frow.get("fair") or pricing.kind_of(frow) == "Equipment":
            return None, None
        n, why, p = pricing.units(frow, int(row.get("units") or row.get("bundle_size") or 1), each, low, now, item_id=iid)
        ok, lf, lp = n > 0, pricing.row_list_fair(frow), p["list"]
        lows["blend"] = round(pricing.store_fair(frow) or 0) or None
    if lp and lf and lp < lf:
        lows["list"] = round(lp, 1)
    lows["cut"] = not ok
    if ok:
        return None, lp
    return (f"skipped: not a buy at our list price: {why}; {each:,.0f} each, our list price {lp:,.0f}"
            + (f" ({lf:,.0f} before the cut: another seller's offer of {low:,.0f} in the last {low_offers.LINE_WINDOW} min)"
               if lp < lf else "")), lp


def _judge_no_order(o):
    """A no-order beside the lowest other offers as an order of it would have been judged at the same moment
    (_judge_order, never taking it: we didn't buy it), or None: not judged (no key). The Buyers tab leaves one the line
    refuses out of the market edge, which counts only what we would trade (owner, 2026-12-09)."""
    row = {c: o.get(c) for c in ("item_id", "price", "bundle_size", "low_key", "seller_id", "seller")}
    if not isinstance(row["low_key"], str) or len(row["low_key"]) > 300:
        row["low_key"] = None
    key, each = _order_key(row)
    if key is None:
        return None
    now = int(time.time() * 1000)
    lows = _lows_beside(row, key, each, now)
    why, _ = _rule(dict(row, units=o.get("units"), serial=o.get("serial")), key, each, lows, now)   # (lows "list" / "cut")
    if why:   # (which rule said no, in an order's result's words: the tab's Refused table; owner, 2026-12-16)
        lows["why"] = why
    return lows


def _blocked_seller(name):
    """True if this seller name was read under a blocked account number (trade_items.BLOCKED_SELLER_IDS; owner,
    2026-12-04). By name: an order may come without its shop's account number (ORDER_COLS)."""
    ids = trade_items.BLOCKED_SELLER_IDS
    if not name or not ids:
        return False
    db = _central_ro()
    try:
        return db.execute(f"SELECT 1 FROM scans WHERE seller = ? AND seller_id IN ({', '.join('?' * len(ids))}) LIMIT 1",
                          (name, *ids)).fetchone() is not None
    finally:
        db.close()


def post_orders(body):
    """A scraping PC's buy orders: {"orders": [{ORDER_COLS...}]} -> {"ids": [the order id of each, new or existing; None:
    no order was made of it]}. The same offer already open or claimed isn't ordered twice (it's still to be checked); one
    done, bought or not, is ordered again when it's seen again (owner, 2026-10-14 and 10-15: an order is always checked,
    unless it's over an hour old). One with "no_order" (why) is the Buyers tab's "no order" row, sent the same way at the
    same moment (buyer.no_order): kept in edge.db, never an order. One with "bought" (its result, "bought N at P") was
    bought on the spot by the buyer's patrol and is kept done, its machine's, never routed (OWNER_DECISIONS 203)."""
    ids, no = [], []
    with ops_lock:
        db = ops()
        try:
            for o in body["orders"]:
                if o.get("no_order"):
                    try:
                        o["lows"] = _judge_no_order(o)
                    except Exception as e:   # noqa: BLE001  (kept unjudged: counted in the edge as before)
                        print(f"lowest offers: no-order not judged: {type(e).__name__}: {e}", flush=True)
                    no.append(o)
                    ids.append(None)
                    continue
                row = {c: o.get(c) for c in ORDER_COLS}
                if _blocked_seller(row["seller"]):   # (a PC on older code still orders from it: never routed)
                    print(f"order refused: {row['seller']} is a blocked seller (trade_items.BLOCKED_SELLER_IDS)", flush=True)
                    ids.append(None)
                    continue
                if trade_items.not_traded(row["item_id"]):   # (a PC on older code still orders it: never routed)
                    print(f"order refused: {row['item_name']} is on the not-traded list (trade_items.NOT_TRADED)",
                          flush=True)
                    ids.append(None)
                    continue
                if row["ref_image"] is not None and (not isinstance(row["ref_image"], str) or len(row["ref_image"]) > REF_IMAGE_MAX):
                    row["ref_image"] = None   # (a picture is a reference only: never a reason to refuse the order)
                if not isinstance(row["low_key"], str) or len(row["low_key"]) > 300:
                    row["low_key"] = None     # (the copy's key likewise)
                if row["channel"] is None or row["room"] is None:
                    raise ValueError("an order needs its channel and room")
                spot = str(o.get("bought") or "")[:500] or None
                same = None if spot else db.execute(
                    "SELECT id FROM buy_orders WHERE channel = ? AND room = ? AND seller IS ? AND slot IS ? AND item_id IS ? "
                    "AND price IS ? AND status != 'done' "
                    "ORDER BY id DESC LIMIT 1",
                    (row["channel"], row["room"], row["seller"], row["slot"], row["item_id"], row["price"])).fetchone()
                if same:
                    # (seen again: its hour counts from now; owner, 2026-12-02)
                    db.execute("UPDATE buy_orders SET seen_at = ? WHERE id = ? AND ? IS NOT NULL AND (seen_at IS NULL OR "
                               "julianday(?) > julianday(seen_at))", (row["seen_at"], same[0], row["seen_at"], row["seen_at"]))
                    ids.append(same[0])
                    continue
                try:
                    lows, refused = _judge_order(row)   # (refused: kept, closed, with why; never routed)
                except Exception as e:   # noqa: BLE001  (never a reason to lose an order: it goes on unjudged)
                    print(f"lowest offers: order not judged: {type(e).__name__}: {e}", flush=True)
                    lows = refused = None
                if spot:
                    refused = None   # (bought already: the line's verdict stays in its lows only)
                if refused:
                    print(f"order refused: {row['item_name']} from {row['seller']}: {refused}", flush=True)
                cur = db.execute(f"INSERT INTO buy_orders (created_at, {', '.join(ORDER_COLS)}, lows, status, result, "
                                 f"done_at) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), "
                                 f"{', '.join('?' * len(ORDER_COLS))}, ?, ?, ?, "
                                 "CASE WHEN ? THEN strftime('%Y-%m-%dT%H:%M:%SZ', 'now') END)",
                                 [row[c] for c in ORDER_COLS] + [lows and json.dumps(lows, separators=(",", ":")),
                                                                 "done" if refused else "open", refused, bool(refused)])
                if spot:
                    try:   # (claimed from when it was seen in the shop: the buyer's report looks for the buy from there)
                        at = datetime.fromisoformat(str(row["seen_at"])).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    except (TypeError, ValueError):
                        at = None
                    db.execute(f"UPDATE buy_orders SET status = 'done', result = ?, claimed_by = ?, claimed_at = "
                               f"COALESCE(?, created_at), done_at = {UTC_NOW} WHERE id = ?",
                               (spot, row["machine"], at, cur.lastrowid))
                ids.append(cur.lastrowid)
            db.commit()
        except Exception:
            db.rollback()
            raise
    orders_changed()
    if no:
        try:
            edge = sqlite3.connect(EDGE_DB_PATH, timeout=10)
            try:
                buyers.no_orders(edge, no, _group_of, nx_untradable())
            finally:
                edge.close()
        except Exception as e:   # noqa: BLE001  (a no-order row lost: never the orders beside it)
            print(f"no orders not kept: {type(e).__name__}: {e}", flush=True)
    return {"ids": ids}


ORDERS_CHANGED = threading.Condition()   # (a held order poll answers the moment this is told: orders_changed)
ORDERS_GEN = [0]                         # (told how many times: a change between a poll's count and its wait isn't missed)


def orders_changed():
    """Wake every held /api/orders/pending (after a commit: orders new, or open again for another account)."""
    with ORDERS_CHANGED:
        ORDERS_GEN[0] += 1
        ORDERS_CHANGED.notify_all()


def _account_machine(account):
    """The machine a money account runs on (its latest heartbeat), or None. A buyer/seller account (traders) too."""
    if not account:
        return None
    try:
        row = ops().execute("SELECT machine FROM traders WHERE account = ?", (str(account),)).fetchone()
    except sqlite3.Error:
        row = None
    if row and row[0]:
        return row[0]
    if MONEY is None:
        return None
    try:
        row = MONEY.execute("SELECT machine FROM money_accounts WHERE account = ?", (str(account),)).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row and row[0] else None


# ---------- buyer/seller accounts (traders.py; owner, 2026-12-01 and 2026-12-05) ----------
# Every account that buys on orders and runs our store beats here (POST /api/traders/beat, every traders.BEAT_S and right
# after each trip): its mesos (the game server's number), whether it can take an order now, its store's slots, how many
# items it holds, its fullest inventory tab and whether its store is open. Live: a beat within TRADER_LIVE_S saying it
# can take orders. No live account, or one: orders go to whoever claims them (one account is buyer and seller at once,
# or the buyer alone: _stays_buyer).
# Two or more:
#   ONE BUYER, chosen here (no store, waiting in the Free Market); every other live account is a seller (keeps its store,
#   buys too). The buyer stays it until it is full (FULL_AT slots used in a tab) or can't afford an order a seller can;
#   then a seller with room (under MUST_AT; for mesos ROOM_AT or fewer) becomes the buyer and the old one sells
#   (_swap_if_full, _swap_for_mesos). No seller with room: no swap.
#   1. A room's open orders go together to one account that can take them all (its mesos cover the room, a slot free,
#      not tried before): the buyer first, else the seller with the most room (route_room). The next trip is the room
#      whose open orders together are expected to make the most (_best_room; OWNER_DECISIONS 166).
#   2. A room whose open orders together are worth HOT_PROFIT or more goes to every live account that can take it, at
#      once: the first there buys (route_room's all, _hot_claims for one already claimed; _hot).
#   3. An account that can't take an order after all (it reports so: release; or its trip never reports:
#      reopen_stale_claims) isn't offered it again (_tried); the order is open for the others.
#   A room no one account can take whole: each order alone, by the same rules.
#   DUAL SELLERS (DUAL_SELLERS, only while the accounts' shifts are off: _dual; owner, 2026-12-10), any number live: the
#   buyer keeps a store too (the state's "dual": traders.no_store), closed for each buy trip and set up again after it.
#   No short-stock swap then (_swap_if_short: every store lists what it holds); full and mesos swaps stand.
#   TAKING TURNS (TAKE_TURNS, with dual sellers; owner, 2026-12-10): a room goes first to the account whose last trip
#   (trip_at: orders handed to it by claim_orders) is the oldest, not to the buyer; one that can't take it (mesos, a full
#   tab, tried before) leaves it to the others and keeps its turn for the next room. HOT_PROFIT rooms (rule 2) are still
#   raced by every account that can. The buyer label stays (the full and mesos swaps move it) but doesn't decide who goes.
#   THE PC'S OWN ROLE (owner, 2026-12-11): each beat carries its PC's config "role" (role_set; traders.role_set). A live
#   buyer_only account is the buyer, and every room it can take goes to it, turns or not (one it can't take goes to the
#   others as before); HOT_PROFIT rooms still go to every account that can; no swap moves the buyer off it.
#   seller_only takes no orders (its beat says available false, so it isn't live here).
DUAL_SELLERS = True
TAKE_TURNS = True
PC_ROLES = ("buyer_only", "seller_only")


def _pc_buyers(live):
    """The live accounts whose PC set them buyer_only (role_set), when two or more are live."""
    return [t for t in live if t.get("role_set") == "buyer_only"] if len(live) >= 2 else []


def _dual(live):
    """Dual sellers now (DUAL_SELLERS), however many are live: each keeps its store, the rooms by turns. Not while the
    accounts' shifts run (SHIFTS_ON; owner, 2026-12-13): the buyer, whichever account the swaps make it, keeps no store
    (traders.no_store) and gets the rooms first; the other is a seller that takes the rest."""
    return DUAL_SELLERS and not os.path.exists(SHIFTS_ON)
TRADER_LIVE_S = 60   # (four beats: a crashed runner stops getting orders within a minute, and a slow server window that holds
#  up a beat or two doesn't drop a live one back to the open pool; owner, 2026-12-01)
BUYER_HOLD_S = 600   # the buyer stays the buyer, no store, this long after the other one's last beat (a runner's restart, a
#   crash, an NPC trip by hand): _stays_buyer. (2026-12-15: alone for the 4 minutes of the other's NPC trip, Brahma was
#   told "both" and set up a store.)


def _live_traders(db):
    """[{account, machine, mesos, held, chosen_at, ...}] of the accounts live now, by name."""
    cols = ("account", "machine", "at", "mesos", "available", "in_game", "slots", "store_open", "held", "chosen_at",
            "holds", "setup", "channel", "fullest", "tabs", "stock", "trip_at", "role_set")
    try:
        rows = db.execute(f"SELECT {', '.join(cols)} FROM traders WHERE available = 1 AND julianday(at) >= "
                          "julianday('now') - ? / 86400.0 ORDER BY account", (TRADER_LIVE_S,)).fetchall()
    except sqlite3.OperationalError:   # (no table yet: an ops.db from before traders)
        return []
    out = [dict(zip(cols, r)) for r in rows]
    for t in out:
        try:
            t["holds"] = [str(k) for k in json.loads(t["holds"] or "[]")]
        except (TypeError, ValueError):
            t["holds"] = []
        try:
            t["tabs"] = dict(json.loads(t["tabs"] or "{}"))
        except (TypeError, ValueError):
            t["tabs"] = {}
    until = _turn_hour(out)
    for t in out:   # (its PC's own role, role_set, goes before the server's)
        t["sells_until"] = until if until and not t["role_set"] and not trade_shift(t["account"])["new"] else None
    return out


def _turn_hour(live):
    """The end of the first TURN_SELL_S after a shift's turn, while the account that came in at it is live with another;
    None: not in it; always None while TURN_SELL_S is 0. A swap whose new account isn't up is none: the one staying goes
    on as buyer and seller."""
    now = datetime.now(timezone.utc)
    shifts = [trade_shift(t["account"], now) for t in live]
    if len(live) < 2 or not all(shifts):   # (shifts off, or one not of TRADE_SHIFTS)
        return None
    ends = [s["since"] + timedelta(seconds=TURN_SELL_S) for s in shifts if s["new"]]
    return ends[0] if ends and now < ends[0] else None


FULL_AT = 29       # the buyer with this many slots used in any one tab (of TAB_SLOTS) is full: a seller takes over (owner,
#                    2026-12-09: storage_policy stores a tab down before it comes to that)
ROOM_AT = 20       # a seller with this many or fewer in its fullest tab (its store's rows counted: they come back when
#                    it closes) takes over for mesos or a short stock (_swap_for_mesos, _swap_if_short)
MUST_AT = 29       # the buyer with this many in a tab swaps with a seller under it, ROOM_AT or not (owner, 2026-12-09)
TAB_SLOTS = 30     # an inventory tab's slots (Equip, Use, Etc): an account with one full takes no order for that tab, still
#                    those for the others (owner, 2026-12-05)
TAB_OF_KIND = {"equipment": "equip", "stat scroll": "use", "stars": "use", "etc": "etc"}   # (_group_of's kinds; NX: Deco)
HOT_PROFIT = 500_000   # a room whose orders together are expected to make this much or more goes to every account that
#                        can take it: a seller closes its store for it (owner, 2026-12-24; OWNER_DECISIONS 322)
SHORT_GAP_S = 30 * 60  # the short-stock swap (_swap_if_short) waits this long after the last swap of any kind: a store
#                        closed and opened again costs minutes, and the mesos swap mustn't be undone on the next beat


def _held_by(db, account):
    """The kinds this buyer/seller account holds back (its beat's holds; none: not a live one)."""
    return set(next((t["holds"] for t in _live_traders(db) if t["account"] == account), []))
_GROUPS = {"groups": None, "at": 0.0}


def item_group(item_id):
    """An item's group as trade_items.tradeable_ids gives it ("NX", "stat scroll", "stars", "etc"; None: another kind),
    from the main database's game_items, read again every 10 min."""
    if _GROUPS["groups"] is None or time.time() - _GROUPS["at"] > 600:
        groups = _GROUPS["groups"] or {}
        try:
            db = _central_ro()
            try:
                groups = trade_items.tradeable_ids(db, etc=True)
            finally:
                db.close()
        except Exception:   # noqa: BLE001  (kept as it was; tried again in 10 min)
            pass
        _GROUPS.update(groups=groups, at=time.time())
    try:
        return _GROUPS["groups"].get(int(item_id))
    except (TypeError, ValueError):
        return None


# THE SHIFTS (owner, 2026-12-07): one clock on the server; each PC's timer (linux/shift_follow.sh) asks it which of its
# displays run now (shift_plan, /api/shift).
# Scrapers: two sets take turns, set 1 from 8 PM to 8 AM Regina (UTC-6 all year: 02:00 to 14:00 UTC), set 2 the other 12 h.
# Buyer/seller accounts: one logs in every TRADE_STEP_H hours, in TRADE_SHIFTS' order (TRADE_SCHEDULES).
SHIFT_ZERO = datetime(2026, 12, 7, 2, tzinfo=timezone.utc)   # an 8 PM in Regina: set 1's start, and the first account's login
SHIFT_H = 6   # (half a scraper set's 12 h)
SCRAPER_SETS = (   # (machines; their names on the PCs tab: PC_NAMES)
    {"Linux-A", "mini-2-21", "mini-3-9", "mini-4-9", "mini-5-12", "mini-6-2", "mini-7-5", "mini-8-6", "mini-9-8", "mini-10-10",
     "richard-linux-6", "linux-home-2-G", "linux-D", "linux-F", "linux-G", "linux-home-2-J"},   # set 1
    {"mini-1-12", "mini-2-19", "mini-3-7", "mini-4-10", "mini-5-11", "mini-6", "mini-7-6", "mini-8-7", "mini-9-6",
     "mini-10-6", "richard-linux-5", "linux-home-2-F", "linux", "linux2", "linux9", "linux-home-2-K"})   # set 2
TRADE_SHIFTS = ("Illusionists", "Brahma", "Counterfeits")   # (their login order, one in every TRADE_STEP_H from 8 PM Regina)
TRADE_STEP_H = 4   # (one account comes in every 4 h, in TRADE_SHIFTS' order)
# The two schedules, an account's shift in hours. The logins are the same in both, and every day (Regina): Illusionists 8 PM and
# 8 AM, Brahma midnight and noon, Counterfeits 4 AM and 4 PM (owner, 2026-12-24; OWNER_DECISIONS 327):
#   "solo"     in 7 h, out 5 (304). Each shift's hour 3 to 4 it is alone (the one before it logged off, the next not in yet): buy
#              only, no store, every order its own (_stays_buyer); 6 h a day with one account in, 18 with two
#   "overlap"  in 8 h, out 4, two in at any time (248): one logs out as the next logs in
# At a login the one coming in is the buyer (_shift_buyer) and the one staying a seller that takes orders too; the swap rules
# (slots, mesos) go on from there (TURN_SELL_S).
# Switched by tools/trader_schedule.py (POST /api/shift/trade), on the owner's word; kept in TRADE_SCHEDULE_FILE.
TRADE_SCHEDULES = {"solo": 7, "overlap": 8}
TRADE_SCHEDULE_FILE = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "trade_schedule")   # (its name; none: "solo")
TRADE_MACHINES = {"linux-home-2-E": "Illusionists", "linux-home-2-H": "Brahma", "linux-home-2-D": "Counterfeits"}
SHIFTS_ON = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "shifts_on")   # the switch, by hand on the server:
#   the shifts run only while this file is there. Without it every PC's timer leaves its displays as they are and no
#   account is logged out by the clock (the way to stop it all at once, SCRAPER_SHIFTS_ON removed too)
SCRAPER_SHIFTS_ON = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "scraper_shifts_on")   # the scrapers alone: their
#   sets swap by the clock every 12 h while this file (or SHIFTS_ON) is there; the buyer/seller accounts only with SHIFTS_ON
#   (owner, 2026-12-10)
SHIFT_ASKED = {}   # machine -> when its PC's timer last asked /api/shift (the PCs tab: the ones that swap by themselves)
SHIFT_ASKED_S = 20 * 60   # (a timer asks every 2 minutes, HOME-2's every 15)
# The Mini PCs' 16 h shifts, two displays of three in at any time (owner, 2026-12-12), WORK's too since 2026-12-20: each PC's
# three displays (machine names) in slot order. Slot j runs 16 h from 8 PM Regina + 8 h * j (SHIFT_ZERO), rests 8 h, and so
# on: slot 0 8 PM to noon, slot 1 4 AM to 8 PM, slot 2 noon to 4 AM. At each 8 h turn one stops and one starts, its PC's
# timer passing the stopped one's Mysterium sign-in to it (linux/shift_follow.sh with the three as one group, 5+6+7: two
# sign-ins, two tunnels at a time). A PC takes its rotation only once named in MINI_ROTATION_ON; until then its displays
# keep their 12 h sets.
ROTATION_H = 8
TURN_SELL_S = 0   # for this long after a turn the account staying only sells: no order goes to it (_can_take), and neither the
#   slots nor the stock swap moves the buyer, the new one. 0: no such time, the one staying takes the orders the buyer can't
#   and the HOT_PROFIT rooms, and the swaps go on, from the new one's login (owner, 2026-12-20, OWNER_DECISIONS 304)
MINI_ROTATIONS = {   # (slots 0, 1, 2; beside each the displays' names on the PCs tab (PC_NAMES) and numbers. What was in a
    #                     slot before: PCS_RETIRED, BLOCKED_FIRST)
    "work-1": ("richard-linux-6", "richard-linux-5", "richard-linux-8"),   # work-1.1.1 (:6), work-1.1 (:5), work-1.2 (:8)
    "mini-1": ("Linux-A", "mini-1-12", "mini-1-13"),   # mini-1, mini-1.3 (:12), mini-1.4 (:13)
    "mini-2": ("mini-2-21", "mini-2-19", "mini-2-20"),   # mini-2.10 (:15), mini-2.8 (:19), mini-2.9 (:16)
    "mini-3": ("mini-3-9", "mini-3-7", "mini-3-10"),   # mini-3.4 (:9), mini-3.2 (:7), mini-3.5 (:10)
    "mini-4": ("mini-4-9", "mini-4-10", "mini-4-11"),   # mini-4.2 (:9), mini-4.3 (:10), mini-4.4 (:11)
    "mini-5": ("mini-5-12", "mini-5-11", "mini-5-14"),   # mini-5.5 (:12), mini-5.4 (:11), mini-5.7 (:13)
    "mini-6": ("mini-6-2", "mini-6", "mini-6-6"),   # mini-6.1 (:7), mini-6 (:5), mini-6.2 (:6)
    "mini-7": ("mini-7-5", "mini-7-6", "mini-7-8"),   # mini-7 (:5), mini-7.1 (:6), mini-7.3 (:8)
    "mini-8": ("mini-8-6", "mini-8-7", "mini-8-8"),   # mini-8.1 (:6), mini-8.2 (:7), mini-8.3 (:8)
    "mini-9": ("mini-9-8", "mini-9-6", "mini-9-9"),   # mini-9.3 (:7, no account yet), mini-9.1 (:6), mini-9 (:5)
    "mini-10": ("mini-10-10", "mini-10-6", "mini-10-12"),   # mini-10.3 (:10), mini-10.1 (:6), mini-10.4 (:12)
}
MINI_ROTATION_ON = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "mini_rotation_on")   # by hand on the server:
#   the Minis on their 16 h shifts, one name a line (mini-1); the scrapers' switch (SCRAPER_SHIFTS_ON or SHIFTS_ON) on too


def scraper_set(machine):
    """A scraper's shift set, 1 or 2; None: not in one (a buyer/seller, or a display no set was given)."""
    return next((k + 1 for k, s in enumerate(SCRAPER_SETS) if machine in s), None)


# Displays whose account Nexon blocked for good: out of the turns and down to the Blocked list at the foot of the PCs tab by
# themselves (owner, 2026-12-22; OWNER_DECISIONS 312). Heard two ways: the runner's own log line as it ends (post_pclog), and
# the PC's turn timer, which says at every look which of its displays hold logs/account_blocked.json (/api/shift?blocked=;
# mini-10.2's last lines never came, 2026-12-22). In ops.db, so a deploy keeps them. Such a display always rests, so that its
# VPN sign-in goes to whoever's turn it is (linux/shift_follow.sh): one given its turn took the sign-in of the display still
# working beside it (mini-9.1, 2026-12-22). A new account is a new display with a name of its own; one the owner gives
# another account to is back in its turns as its mark goes (clean=), its line on the list kept.
BLOCKED_LINE = "=== Nexon blocked this display's account permanently at "
BLOCKED_FIRST = (   # (the ones from before the list: machine, PCs-tab name then, when (UTC; a day alone: the time not noted))
    ("mini-10-11", "mini-10.2", "2026-12-22T19:20:23Z"), ("mini-2-14", "mini-2.5", "2026-12-22T19:49:58Z"),
    ("mini-1-8", "mini-1.2", "2026-12-22T19:19:00Z"), ("linux7", "home-1-D", "2026-12-22T11:27:40Z"),
    ("mini-10-10", "mini-10.3", "2026-12-22T02:04:41Z"), ("mini-3-6", "mini-3.1", "2026-12-22T02:03:53Z"),
    ("mini-9-5", "mini-9", "2026-12-22T02:03:24Z"), ("mini-5-13", "mini-5.6", "2026-12-22T00:37:07Z"),
    ("mini-7-7", "mini-7.2", "2026-12-22T00:36:32Z"), ("mini-1-6", "mini-1.1", "2026-12-22T00:36:00Z"),
    ("mini-3-8", "mini-3.3", "2026-12-22T00:30:58Z"), ("linux-B-7", "mini-2.1", "2026-12-22T00:04:00Z"),
    ("mini-10-9", "mini-10.2", "2026-12-19T09:27:00Z"), ("mini-2-9", "mini-2.3", "2026-12-18T04:27:00Z"),
    ("mini-10-8", "mini-10.3", "2026-12-18T02:03:00Z"), ("mini-1-7", "mini-1.2", "2026-12-17T18:03:00Z"),
    ("mini-2-8", "mini-2.2", "2026-12-16T05:31:00Z"), ("mini-8-5", "mini-8", "2026-12-09T19:09:00Z"),
    ("mini-5-8", "mini-5", "2026-12-05T09:29:00Z"), ("mini-4-8", "mini-4.1", "2026-12-03T19:29:00Z"),
    ("mini-5", "mini-5", "2026-11-30"), ("mini-4", "mini-4", "2026-11-30"))
SPARE_DISPLAYS = set()   # (displays not blocked but defunct: they rest too, so a turn beside them can take their VPN sign-in)
_BLOCKED = {"m": None}


def _blocked_read(db):
    _BLOCKED["m"] = dict(db.execute("SELECT machine, at FROM blocked_displays WHERE back_at IS NULL ORDER BY at"))


def blocked_displays():
    """{machine: when (UTC)} of the displays whose account is blocked for good."""
    if _BLOCKED["m"] is None:
        with ops_lock:
            db = ops()
            new = not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'blocked_displays'").fetchone()
            db.execute("CREATE TABLE IF NOT EXISTS blocked_displays (id INTEGER PRIMARY KEY, machine TEXT NOT NULL, name TEXT NOT NULL, "
                       "at TEXT NOT NULL, first_at TEXT, account TEXT, back_at TEXT)")   # (back_at: another account on it since)
            if new:
                db.executemany("INSERT INTO blocked_displays (machine, name, at) VALUES (?, ?, ?)", BLOCKED_FIRST)
            db.commit()
            _blocked_read(db)
    return _BLOCKED["m"]


def note_blocked(machine, blocked=True):
    """A display's account blocked for good, or (blocked False) no longer: its mark is gone. A buyer/seller's isn't taken out
    here: its account is one of three, the owner's to decide. True when that is news."""
    have = blocked_displays()
    if machine in TRADE_MACHINES or (machine in have) == bool(blocked):
        return False
    at = datetime.now(timezone.utc).strftime(_TS)
    with ops_lock:
        db = ops()
        if blocked:
            db.execute("INSERT INTO blocked_displays (machine, name, at) VALUES (?, ?, ?)", (machine, PC_NAMES.get(machine, machine), at))
        else:
            db.execute("UPDATE blocked_displays SET back_at = ? WHERE machine = ? AND back_at IS NULL", (at, machine))
        db.commit()
        _blocked_read(db)
    print(f"{machine}: " + ("its account is blocked by Nexon: on the PCs tab's Blocked list, no turns" if blocked else
                            "no longer blocked: back in its turns"), flush=True)
    if blocked:
        threading.Thread(target=blocked_fill, daemon=True).start()
    return True


_FILL_LOCK = threading.Lock()


def blocked_fill():
    """What the Blocked list still lacks: each display's first shop read, when it first ran (a pass over all its shop reads,
    which are kept for good: in the background, once for each display), and its account."""
    with _FILL_LOCK:
        blocked_displays()
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=60)
        try:
            odb = _ops_ro()
            try:
                lack = odb.execute("SELECT id, machine, first_at, account FROM blocked_displays WHERE first_at IS NULL OR account IS NULL").fetchall()
            finally:
                odb.close()
            ms = sorted({m for _, m, first, _ in lack if first is None})
            firsts = {m: datetime.fromtimestamp((j - 2440587.5) * 86400, timezone.utc).strftime(_TS) for m, j in db.execute(
                f"SELECT machine, MIN(julianday(scanned_at)) FROM scans WHERE machine IN ({', '.join('?' * len(ms))}) GROUP BY machine", ms)
                if j is not None} if ms else {}
            accounts = pc_accounts(db)
        finally:
            db.close()
        with ops_lock:
            odb = ops()
            # ("": no shop read of its ever came, so it isn't looked for again)
            odb.executemany("UPDATE blocked_displays SET first_at = COALESCE(first_at, ?), account = COALESCE(account, ?) WHERE id = ?",
                            [(firsts.get(m, ""), accounts.get(m), i) for i, m, _, _ in lack])
            odb.commit()


def blocked_list(odb):
    """The Blocked list's rows, the newest first: {"pc", "name", "account", "first_at" (None: not known), "at", "back_at"}."""
    rows = odb.execute("SELECT name, account, first_at, at, back_at FROM blocked_displays ORDER BY at DESC, id").fetchall()
    return [{"pc": (re.match(r"(?:mini|home|work)-\d+", n) or [n])[0], "name": n, "account": a, "first_at": f or None, "at": at, "back_at": back}
            for n, a, f, at, back in rows]


def scraper_shift(now=None):
    """(the scraper set on now, when its 12 h end)."""
    k = int(((now or datetime.now(timezone.utc)) - SHIFT_ZERO).total_seconds() // (2 * SHIFT_H * 3600))
    return 1 + k % 2, SHIFT_ZERO + timedelta(hours=2 * SHIFT_H * (k + 1))


def _two_of_three(j, step_h, now):
    """Slot j (0, 1, 2) of three that take turns from SHIFT_ZERO in steps of step_h hours, two in at a time: each in for two
    steps and out for one, slot j starting j steps after slot 0. {"on", "since", "until"}: until its end when on, its next
    start when off."""
    k = int((now - SHIFT_ZERO).total_seconds() // (step_h * 3600))
    done = (k - j) % 3   # (the steps since its start: 0 and 1 in, 2 out)
    at = lambda i: SHIFT_ZERO + timedelta(hours=step_h * i)   # noqa: E731
    if done == 2:
        return {"on": False, "since": at(k), "until": at(k + 1)}
    return {"on": True, "since": at(k - done), "until": at(k + 2 - done)}


def mini_rotations_on():
    """The Minis whose 16 h shifts are switched on (MINI_ROTATION_ON's lines)."""
    try:
        with open(MINI_ROTATION_ON, encoding="utf-8") as f:
            return {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}
    except OSError:
        return set()


def rotation_shift(machine, now=None):
    """A Mini display's 16 h shift: {"pc", "slot", "on", "since", "until"}. None: not in a Mini's rotation, its Mini not
    switched on (MINI_ROTATION_ON), or the scrapers' shifts off (SCRAPER_SHIFTS_ON, SHIFTS_ON)."""
    if not (os.path.exists(SHIFTS_ON) or os.path.exists(SCRAPER_SHIFTS_ON)):
        return None
    on = mini_rotations_on()
    for pc, machines in MINI_ROTATIONS.items():
        if machine in machines and pc in on:
            return dict(_two_of_three(machines.index(machine), ROTATION_H, now or datetime.now(timezone.utc)),
                        pc=pc, slot=machines.index(machine))
    return None


def mini_slot(machine):
    """A Mini display's 16 h set on the PCs tab (0, 1, 2), which bands them by it (owner, 2026-12-12): its place in
    MINI_ROTATIONS, else by its 12 h set (set 1 -> 0, set 2 -> 1); None: neither."""
    for ms in MINI_ROTATIONS.values():
        if machine in ms:
            return ms.index(machine)
    k = scraper_set(machine)
    return k - 1 if k else None


def trade_schedule():
    """The buyer/seller accounts' schedule in force: a name of TRADE_SCHEDULES ("solo" with no file, or one that names none)."""
    try:
        with open(TRADE_SCHEDULE_FILE, encoding="utf-8") as f:
            name = f.read().strip()
    except OSError:
        name = ""
    return name if name in TRADE_SCHEDULES else "solo"


def set_trade_schedule(body):
    """POST /api/shift/trade {"schedule": a name of TRADE_SCHEDULES} (none: only told): the schedule from now on -> {"schedule",
    "was", "hours", "accounts": {account: {"on", "until"}}, "next_in", "at"}. It counts at once: to "overlap", the one in longest
    stays an hour more; to "solo" in the hour before a login, the one past its 7 hours is logged out at its runner's next beat
    (traders.sell_only_over)."""
    was, want = trade_schedule(), body.get("schedule")
    if want is not None:
        if want not in TRADE_SCHEDULES:
            raise ValueError(f"schedule: one of {', '.join(TRADE_SCHEDULES)}")
        with open(TRADE_SCHEDULE_FILE + ".tmp", "w", encoding="utf-8") as f:
            f.write(want + "\n")
        os.replace(TRADE_SCHEDULE_FILE + ".tmp", TRADE_SCHEDULE_FILE)
        _PCS[:] = [0.0, None]   # (the PCs tab made anew)
        if want != was:
            print(f"buyers/sellers' schedule: {was} -> {want}", flush=True)
    every, turn = {a: trade_shift(a) for a in TRADE_SHIFTS}, trade_turn()
    return {"schedule": trade_schedule(), "was": was, "hours": TRADE_SCHEDULES[trade_schedule()],
            "accounts": {a: s and {"on": s["on"], "until": s["until"].strftime(_TS)} for a, s in every.items()},
            "next_in": turn and turn["in"], "at": turn and turn["at"].strftime(_TS)}


def trade_shift(account, now=None):
    """A buyer/seller account's shift by the clock: {"on", "since" (its login when on, its logout when off), "until" (its
    logout when on, its next login when off), "new" (in the first TRADE_STEP_H of its shift: the buyer, _shift_buyer),
    "alone" (the hour of its shift with no other account in: buy only, _stays_buyer), "stage"}; stage None, or "off" (past
    its logout: a runner still up turns itself off at once, traders.sell_only_over). None: not one of TRADE_SHIFTS, or the
    shifts are not switched on (SHIFTS_ON). Logins every TRADE_STEP_H from SHIFT_ZERO in TRADE_SHIFTS' order, each shift as
    long as the schedule in force has it (trade_schedule; "overlap": nobody ever alone)."""
    if account not in TRADE_SHIFTS or not os.path.exists(SHIFTS_ON):
        return None
    now = now or datetime.now(timezone.utc)
    step, n, hours = TRADE_STEP_H * 3600, len(TRADE_SHIFTS), TRADE_SCHEDULES[trade_schedule()]
    k = int((now - SHIFT_ZERO).total_seconds() // step)
    k -= (k - TRADE_SHIFTS.index(account)) % n   # (its last login at or before now)
    login = SHIFT_ZERO + timedelta(seconds=k * step)
    logout = login + timedelta(hours=hours)
    if now >= logout:
        return {"on": False, "since": logout, "until": login + timedelta(seconds=n * step), "new": False, "alone": False,
                "stage": "off"}
    into = (now - login).total_seconds()
    # (alone: the one in before it gone, at its login + hours - TRADE_STEP_H, the next not in yet, TRADE_STEP_H)
    return {"on": True, "since": login, "until": logout, "new": into < step,
            "alone": (hours - TRADE_STEP_H) * 3600 <= into < step, "stage": None}


def trade_hours(account, now=None):
    """The account's shifts of a day, [(start, end), ...]: the one it is in, or its next, and those after it within 24 h (the
    three's round, 3 * TRADE_STEP_H, fits a day whole: the same hours every day). []: no shift (trade_shift)."""
    s = trade_shift(account, now)
    if not s:
        return []
    round_h, first, hours = 3 * TRADE_STEP_H, s["since"] if s["on"] else s["until"], TRADE_SCHEDULES[trade_schedule()]
    return [(first + timedelta(hours=h), first + timedelta(hours=h + hours)) for h in range(0, 24, round_h)]


def trade_turn(now=None):
    """The accounts' next login and logout: {"at": the next login, "in": the one that logs in then, "out": the next one to
    log out, "out_at": when}; the logout an hour before the login on the "solo" schedule (3 h after it in the lone hour), at the
    same moment on "overlap". None: the shifts off."""
    every = {a: trade_shift(a, now) for a in TRADE_SHIFTS}
    if not all(every.values()):
        return None
    into = min((a for a, s in every.items() if not s["on"]), key=lambda a: every[a]["until"])
    out = min((a for a, s in every.items() if s["on"]), key=lambda a: every[a]["until"])
    return {"at": every[into]["until"], "in": into, "out": out, "out_at": every[out]["until"]}


def _stage(account):
    return (trade_shift(account) or {}).get("stage")


def shift_plan(machines, now=None):
    """What each of a PC's displays (their machine names) does now, for the PC's timer: {"kind": "scraper" or "buyer",
    "run", "since", "until"} each; a Mini's on its 16 h shifts (rotation_shift) before its 12 h set; one in no shift, and
    every one while the shifts aren't switched on (SHIFTS_ON; a scraper also with SCRAPER_SHIFTS_ON): {"kind": None,
    "run": None} (the timer leaves it as it is)."""
    now = now or datetime.now(timezone.utc)
    on, until = scraper_shift(now)
    every, scrapers = os.path.exists(SHIFTS_ON), os.path.exists(SHIFTS_ON) or os.path.exists(SCRAPER_SHIFTS_ON)
    out, blocked = {}, blocked_displays()
    for m in machines:
        rot = rotation_shift(m, now)
        if scrapers and (m in blocked or m in SPARE_DISPLAYS):   # (never its turn: it rests, its sign-in free for the others)
            out[m] = {"kind": "scraper", "run": False, "blocked": blocked.get(m), "since": blocked.get(m), "until": None}
        elif rot:
            out[m] = {"kind": "scraper", "rotation": rot["pc"], "slot": rot["slot"], "run": rot["on"],
                      "since": rot["since"].strftime(_TS), "until": rot["until"].strftime(_TS)}
        elif scraper_set(m) and scrapers:
            out[m] = {"kind": "scraper", "set": scraper_set(m), "run": scraper_set(m) == on,
                      "since": (until - timedelta(hours=2 * SHIFT_H)).strftime(_TS), "until": until.strftime(_TS)}
        elif m in TRADE_MACHINES and every:
            s = trade_shift(TRADE_MACHINES[m], now)
            out[m] = {"kind": "buyer", "account": TRADE_MACHINES[m], "run": s["on"], "stage": s["stage"],
                      "since": s["since"].strftime(_TS), "until": s["until"].strftime(_TS)}
        else:
            out[m] = {"kind": None, "run": None}
    return {"now": now.strftime(_TS), "set": on, "set_until": until.strftime(_TS), "displays": out}


def _shift_buyer(db, live):
    """The account that came in at the last turn (trade_shift "new"), live with another, is the buyer: made it once in
    its shift (not again once made since its login, so the swap rules go on after). Its account, or None."""
    if len(live) < 2 or _pc_buyers(live):
        return None
    for t in live:
        s = trade_shift(t["account"])
        if s and s["new"] and (t.get("chosen_at") or "") < s["since"].strftime("%Y-%m-%dT%H:%M:%S.000Z"):
            _make_buyer(db, t["account"], f"{t['account']}'s {TRADE_SCHEDULES[trade_schedule()]} h shift began {s['since'].strftime('%H:%M')} UTC: the buyer, "
                                          "the one staying a seller")
            return t["account"]
    return None


def _buyer(live):
    """The buyer of two or more live accounts: one its PC set buyer_only (_pc_buyers; of two, the one made it last, then
    by name), else the one made it last (chosen_at); None: fewer than two, or none made yet."""
    pcs = _pc_buyers(live)
    if pcs:
        return max(pcs, key=lambda t: (t.get("chosen_at") or "", [-ord(c) for c in t["account"]]))["account"]
    marked = [t for t in live if t.get("chosen_at")] if len(live) >= 2 else []
    return max(marked, key=lambda t: t["chosen_at"])["account"] if marked else None


def _used(t):
    return t.get("fullest") or 0


def _roomiest(ts):
    """Of these accounts, the one with the most room (its fullest tab the emptiest), then the most mesos."""
    return min(ts, key=lambda t: (_used(t), -(t["mesos"] or 0), t["account"]))


def _next_turn(ts):
    """Of these accounts, the one whose turn it is to go for a room (TAKE_TURNS): the one whose last trip (trip_at) is the
    oldest, one never on a trip first; even: the one with the most room, then the most mesos."""
    return min(ts, key=lambda t: (t.get("trip_at") or "", _used(t), -(t["mesos"] or 0), t["account"]))


def _pc_buyer_made(db, live):
    """A buyer_only account (its PC's role, _pc_buyers) not the last one made the buyer: made it now, so the Buyers tab
    shows since when and why. Its account, or None."""
    b = _buyer(live) if _pc_buyers(live) else None
    if not b or max(live, key=lambda t: t.get("chosen_at") or "")["account"] == b:
        return None
    _make_buyer(db, b, f"{b}'s PC set it buyer only")
    return b


def _make_buyer(db, account, why):
    """`account` is the buyer from now; when and why kept for the Buyers tab (owner, 2026-12-05)."""
    db.execute("UPDATE traders SET chosen_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), chosen_why = ? WHERE account = ?",
               (why[:200], account))


def _swap_if_full(db, live):
    """The buyer full (FULL_AT in a tab), or none made yet: the seller with the most room (ROOM_AT or fewer; the buyer
    at MUST_AT: any under it; none made yet: any) is the buyer from now. Its account, or None: no swap."""
    if len(live) < 2 or _pc_buyers(live):   # (its PC set the buyer: no swap)
        return None
    buyer = _buyer(live)
    if buyer is None:
        to = _roomiest(live)
        why = f"first pick: {to['account']} has the most room ({_used(to)} slots in its fullest tab)"
    else:
        used = _used(next(t for t in live if t["account"] == buyer))
        if used < FULL_AT:
            return None
        sellers = [t for t in live if t["account"] != buyer
                   and (_used(t) <= ROOM_AT or used >= MUST_AT and _used(t) < MUST_AT)]
        if not sellers:
            return None
        to = _roomiest(sellers)
        why = f"{buyer} was full ({used} slots in a tab); {to['account']} had room ({_used(to)})"
    _make_buyer(db, to["account"], why)
    return to["account"]


def _fills(t):
    """The store rows an account's stock would fill: its stock (the beat's "stock": its open store's unsold rows and what
    else it holds that the store would list), at most its store's slots. None: not known (no pricing feed, or not counted yet)."""
    return None if t.get("stock") is None else min(int(t["stock"]), int(t.get("slots") or 18))


def _swap_if_short(db, live):
    """A seller whose stock can't fill its store, with room to buy (ROOM_AT), and a buyer whose stock would fill more
    rows of a store: the seller is the buyer from now, so the stock goes on sale (owner, 2026-12-06). Not within
    SHORT_GAP_S of the last swap, nor with dual sellers (_dual: the buyer's store lists its stock too). Its account, or
    None: no swap."""
    buyer = _buyer(live)
    if buyer is None or _dual(live) or _pc_buyers(live):
        return None
    b = next(t for t in live if t["account"] == buyer)
    try:
        last = datetime.fromisoformat(str(b["chosen_at"]).replace("Z", "+00:00"))
    except ValueError:
        return None
    if (datetime.now(timezone.utc) - last).total_seconds() < SHORT_GAP_S or _fills(b) is None:
        return None
    short = [t for t in live if t["account"] != buyer and _fills(t) is not None and _fills(t) < int(t.get("slots") or 18)
             and _used(t) <= ROOM_AT and _fills(t) < _fills(b)]
    if not short:
        return None
    s = min(short, key=lambda t: (_fills(t), t["account"]))
    _make_buyer(db, s["account"], f"{s['account']}'s stock filled {_fills(s)} of its {s.get('slots') or 18} store slots; "
                                  f"{buyer}'s fills {_fills(b)}")
    return s["account"]


def _swap_for_mesos(db, live, account, cost):
    """`account`, a seller with room, takes orders the buyer's mesos don't cover: it is the buyer from now. True: swapped."""
    buyer = _buyer(live)
    me = next((t for t in live if t["account"] == account), None)
    if buyer is None or buyer == account or me is None or _used(me) > ROOM_AT or _stage(account) or _pc_buyers(live):
        return False   # (_stage: past its logout)
    b = next(t for t in live if t["account"] == buyer)
    if _affords(b, cost):
        return False
    _make_buyer(db, account, f"{buyer} couldn't afford an order of {cost:,} ({b['mesos'] or 0:,} mesos); {account} took it")
    return True


def order_cost(o):
    """An order's whole cost: every bundle it names at its price (room_mover.split_affordable's bundles)."""
    bundle = o.get("bundle_size") or 1
    return (o.get("price") or 0) * max(1, int(o.get("units") or bundle) // bundle)


def _affords(t, cost):
    return t["mesos"] is None or t["mesos"] >= cost   # (mesos not known yet: it checks them itself before the trip)


MAX_TRIES = 3          # an order handed back (release; a pass or a stale claim counts too) this many times is done
MAX_RETRIES = 3        # an order opened again for every account, its claimer too (retry), at most this many times; after
#                        that a retry is a release (not offered to that account again), so a runner that keeps failing on
#                        it doesn't hold it for its hour
CLAIM_STALE_S = 600    # a claimed order with no result this long after its claim (its runner stopped mid-trip) is open again


def _tried(o):
    """The machines an order isn't offered to again: they raced for it, or handed it back (release, a stale claim)."""
    return set(json.loads(o.get("raced_by") or "[]")) | set(json.loads(o.get("passed_by") or "[]"))


def _order_tab(o):
    """The inventory tab an order's item goes into, of those with TAB_SLOTS slots (Equip, Use, Etc); None: another (NX:
    Deco), or not known."""
    try:
        iid = int(o.get("item_id"))
        g = _group_of(iid)
        if g == "etc":   # (the Etc and Use items of no other kind: trade_items.is_etc)
            return {2: "use", 4: "etc"}.get(iid // 1_000_000)
        return TAB_OF_KIND.get(g)
    except (TypeError, ValueError, sqlite3.Error):
        return None


def _has_slot(t, o):
    """Account t has a slot free in the tab the order's item goes into (not known: taken to have one)."""
    used = (t.get("tabs") or {}).get(_order_tab(o))
    return used is None or used < TAB_SLOTS


def _can_take(t, orders, tried=()):
    """Account t can take these orders together: its mesos cover them, a slot free for each, none tried by it before,
    and it isn't past its logout (trade_shift's stage) or only selling for TURN_SELL_S after a turn (0 now: never)."""
    return (not t.get("sells_until") and _affords(t, sum(order_cost(o) for o in orders)) and t["machine"] not in tried
            and all(_has_slot(t, o) for o in orders) and not _stage(t["account"]))


def reopen_stale_claims(db):
    """Claimed orders with no result CLAIM_STALE_S after their claim: open again for the other accounts (owner,
    2026-12-02); the one whose trip never reported isn't offered it again (_tried). How many."""
    rows = db.execute("SELECT id, claimed_by, passed_by FROM buy_orders WHERE status = 'claimed' AND julianday(claimed_at) "
                      "< julianday('now') - ? / 86400.0", (CLAIM_STALE_S,)).fetchall()
    for oid, by, passed in rows:
        who = json.loads(passed or "[]") + ([by] if by else [])
        db.execute("UPDATE buy_orders SET status = 'open', claimed_by = NULL, claimed_at = NULL, for_account = NULL, "
                   "passed_by = ?, result = ? WHERE id = ?",
                   (json.dumps(who), f"open again: its trip never reported (claimed {by})", oid))
    return len(rows)


def _hot_claims(db, account, live, max_age_s):
    """The orders another account has claimed, no result yet, in a room they make HOT_PROFIT in together (_hot),
    that `account` may race for now: made in the last max_age_s, never tried by its machine, the room they together
    make the most in (as much of it as it can take: the room, else its most profitable order alone). [] for none."""
    me = next((t for t in live if t["account"] == account), None)
    if me is None:
        return []
    cols = ("id", "channel", "room", "item_id", "price", "bundle_size", "units", "expected_profit", "raced_by", "claimed_by",
            "passed_by", "seller")
    rows = [dict(zip(cols, r)) for r in db.execute(
        f"SELECT {', '.join(cols)} FROM buy_orders WHERE status = 'claimed' AND claimed_by != ? AND (for_account IS NULL "
        "OR for_account = ?) AND julianday(created_at) >= julianday('now') - ? / 86400.0 ORDER BY id",
        (me["machine"], account, max_age_s))]
    rooms = {}
    for r in rows:
        rooms.setdefault((r["channel"], r["room"]), []).append(r)
    hot = {k for k, rs in rooms.items() if _hot(rs)}
    rows = [r for r in rows if (r["channel"], r["room"]) in hot and me["machine"] not in _tried(r)]
    if not rows:
        return []
    room = _best_room(rows)
    top = _most_profit(room)
    return room if _can_take(me, room) else [top] if _can_take(me, [top]) else []


def _goes_to(o, live, account):
    """True if open order o goes to `account` now (route_order). Fewer than two live: anyone's, a live account's only
    while its last mesos cover it (owner, 2026-12-02: an order nobody can afford waits open for the first that can)."""
    to = route_order(o, live)
    if to is None:
        me = next((t for t in live if t["account"] == account), None)
        return me is None or _affords(me, order_cost(o))
    return account is not None and account in to


def route_room(orders, live):
    """The accounts a room's open orders go to, together (rules 1 and 2 above): the buyer if it can take them all, else
    the seller with the most room that can; a room whose orders make HOT_PROFIT together (_hot): every account that
    can. Empty: no one account can take it whole."""
    tried = set().union(*(_tried(o) for o in orders))
    can = [t for t in live if _can_take(t, orders, tried)]
    if not can:
        return set()
    if _hot(orders):
        return {t["account"] for t in can}
    first = _pc_buyers(can)   # (its PC set it buyer_only: every room it can take)
    if first:
        return {_next_turn(first)["account"]}
    if _dual(live) and TAKE_TURNS:   # (whose turn it is, of those that can take it: the other's turn stays its own)
        return {_next_turn(can)["account"]}
    buyer = _buyer(live)
    return {(next((t for t in can if t["account"] == buyer), None) or _roomiest(can))["account"]}


def with_rooms(db, rows, live):
    """rows, each with "room_to": the accounts its whole room goes to (route_room over every open order there not handed
    to one account); empty: no one account can take the room (each order alone, route_order). Two or more live."""
    if len(live) < 2:
        return rows
    cols = ("id", "channel", "room", "item_id", "price", "bundle_size", "units", "expected_profit", "raced_by", "passed_by")
    rooms = {}
    for r in db.execute(f"SELECT {', '.join(cols)} FROM buy_orders WHERE status = 'open' AND for_account IS NULL"):
        o = dict(zip(cols, r))
        rooms.setdefault((o["channel"], o["room"]), []).append(o)
    to = {k: route_room(v, live) for k, v in rooms.items()}
    for o in rows:
        o["room_to"] = to.get((o.get("channel"), o.get("room")))
    return rows


def route_order(o, live):
    """The accounts an open order goes to now (a set); None: anyone's (fewer than two live). One handed to an account
    (for_account) stays its; its whole room's accounts (with_rooms); a room nobody takes whole: this order alone."""
    if o.get("for_account"):
        return {o["for_account"]}
    if len(live) < 2:
        return None
    return o.get("room_to") or route_room([o], live)


def _stays_buyer(live, rows):
    """True: the one live account goes on as the buyer, with no store, because
    - it is its shift's lone hour (trade_shift "alone"), whoever was the buyer (owner, 2026-12-20: buy only;
      OWNER_DECISIONS 304); or
    - another of ours, not past its logout, is up in sell only mode by its PC (role_set seller_only: not among the live),
      or was in the last BUYER_HOLD_S, and the live one came in at the last turn (trade_shift "new"): the buyer as at any
      turn (owner, 2026-12-15); or
    - another of ours, not past its logout, is gone for less than BUYER_HOLD_S (live_at: its last beat that could take
      orders), and the live one was the buyer of the two: the one made it last, or the one that came in at this turn and
      isn't made it yet (_shift_buyer).
    Else (the seller left alone, or nobody else up since BUYER_HOLD_S) it is buyer and seller."""
    if len(live) != 1:
        return False
    me, now = live[0], datetime.now(timezone.utc)
    since = (now - timedelta(seconds=BUYER_HOLD_S)).strftime(_TS)
    shift, made = trade_shift(me["account"], now) or {}, me.get("chosen_at") or ""
    if shift.get("alone"):
        return True
    new = bool(shift.get("new"))
    due = new and made < shift["since"].strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for t in rows:
        if t["account"] == me["account"] or _stage(t["account"]):
            continue
        if t["role_set"] == "seller_only":
            if new and (t["at"] or "") >= since:
                return True
        elif (t["live_at"] or "") >= since and (due or made and made >= (t["chosen_at"] or "")):
            return True
    return False


def trader_state(db, account=None):
    """Every trader's latest beat, the live ones, the buyer, each live one's role (buyer, seller; one live: both, or
    still the buyer: _stays_buyer) and, for `account`, its own role ("you")."""
    cols = ("account", "machine", "at", "mesos", "available", "in_game", "slots", "store_open", "held", "chosen_at",
            "note", "setup", "fullest", "chosen_why", "tabs", "role_set", "live_at")
    try:
        rows = [dict(zip(cols, r)) for r in db.execute(f"SELECT {', '.join(cols)} FROM traders ORDER BY account")]
    except sqlite3.OperationalError:
        rows = []
    live = _live_traders(db)
    buyer = _buyer(live)
    roles = {t["account"]: ("buyer" if t["account"] == buyer or _stays_buyer(live, rows) else "both" if len(live) == 1
                            else "seller") for t in live}
    made = next((t for t in rows if t["account"] == buyer), None)   # (the last swap: when the buyer was made it, and why)
    shift = trade_shift(account) if account else None
    dual = _dual(live)
    turns = bool(dual and TAKE_TURNS)
    return {"traders": rows, "live": [t["account"] for t in live], "buyer": buyer, "roles": roles,
            "you": roles.get(account), "live_s": TRADER_LIVE_S, "mode": None if len(live) < 2 else "auto",
            # (past its logout: its runner turns it off at once; traders.sell_only, sell_only_until)
            "sell_only": {"until": shift["since"].timestamp()} if shift and shift["stage"] == "off" else None,
            "full_at": FULL_AT, "room_at": ROOM_AT, "dual": dual,   # (the buyer keeps a store too)
            "sells_until": {t["account"]: t["sells_until"].strftime(_TS) for t in live if t["sells_until"]},   # (TURN_SELL_S)
            # (taking turns: who goes for the next room, of those live, as route_room picks it when both can take it)
            "turns": turns, "next_turn": _next_turn(_pc_buyers(live) or live)["account"] if turns and len(live) >= 2
            else None,
            "swap": {"at": made["chosen_at"], "to": buyer, "why": made["chosen_why"]} if made else None}


def trader_beat(body):
    """{"account", "machine", "mesos", "available", "in_game", "slots", "store_open", "held", "tabs", "fullest", "stock",
    "note"} -> trader_state for that account. The buyer swapped when it's full (_swap_if_full), or when a seller's stock
    can't fill its store and the buyer's fills more (_swap_if_short). Open orders are told again when what routes them
    changed (mesos, can take orders, its room, the buyer)."""
    account, machine = str(body.get("account") or ""), str(body.get("machine") or "")
    if not account or not machine:
        raise ValueError("a trader's beat needs its account and machine")
    num = lambda k: None if body.get(k) is None else int(body[k])
    with ops_lock:
        db = ops()
        old = db.execute("SELECT mesos, available, store_open, setup, fullest, tabs, role_set FROM traders WHERE account = ?",
                         (account,)).fetchone()
        tabs = {str(k): int(v) for k, v in (body.get("tabs") or {}).items() if v is not None}   # (slots used: equip, use, etc)
        fullest = max(tabs.values()) if tabs else num("fullest")
        tabs = json.dumps(tabs, sort_keys=True) if tabs else None
        setup = int(bool(body.get("store_setup")))
        holds = json.dumps(sorted({str(k) for k in body.get("holds") or []}))   # (the old race's, claim_orders)
        role_set = body.get("role_set") if body.get("role_set") in PC_ROLES else None   # (its PC's own role: PC_ROLES)
        db.execute("INSERT INTO traders (account, machine, at, mesos, available, in_game, slots, store_open, held, note, "
                   "holds, setup, channel, fullest, tabs, stock, store_since, moved_at, role_set, live_at) VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), ?, ?, ?, "
                   "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CASE WHEN ? THEN strftime('%Y-%m-%dT%H:%M:%SZ', 'now') END, "
                   "strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), ?, CASE WHEN ? THEN strftime('%Y-%m-%dT%H:%M:%SZ', 'now') END) "
                   "ON CONFLICT(account) "
                   "DO UPDATE SET machine = excluded.machine, at = excluded.at, mesos = excluded.mesos, available = "
                   "excluded.available, in_game = excluded.in_game, slots = excluded.slots, store_open = excluded.store_open, "
                   "held = excluded.held, note = excluded.note, holds = excluded.holds, setup = excluded.setup, "
                   "channel = excluded.channel, fullest = excluded.fullest, tabs = excluded.tabs, stock = excluded.stock, "
                   "role_set = excluded.role_set, live_at = COALESCE(excluded.live_at, traders.live_at), "
                   "store_since = CASE WHEN excluded.store_open = 1 THEN COALESCE(traders.store_since, excluded.at) END, "
                   # (its last move, the PCs tab's idle colour: back after TRADER_LIVE_S with no beat (a start), its store
                   #  opened, closed or being set up, in or out of the game, another channel; an order's trip is the
                   #  buy order's own times)
                   "moved_at = CASE WHEN traders.moved_at IS NULL OR julianday(excluded.at) - julianday(traders.at) > ? / "
                   "86400.0 OR traders.store_open IS NOT excluded.store_open OR traders.setup IS NOT excluded.setup OR "
                   "traders.in_game IS NOT excluded.in_game OR traders.channel IS NOT excluded.channel THEN excluded.at "
                   "ELSE traders.moved_at END",
                   (account, machine, num("mesos"), int(bool(body.get("available", True))), int(bool(body.get("in_game"))),
                    num("slots"), int(bool(body.get("store_open"))), num("held"), (str(body.get("note") or "")[:200] or None),
                    holds, setup, num("channel"), fullest, tabs, num("stock"), int(bool(body.get("store_open"))),
                    role_set, int(bool(body.get("available", True))), TRADER_LIVE_S))
        stale = reopen_stale_claims(db)
        live = _live_traders(db)
        stay = [t for t in live if not _stage(t["account"])]   # (one past its logout is never made the buyer)
        hour = any(t["sells_until"] for t in live)   # (within TURN_SELL_S of a turn, 0 now: the new one stays the buyer)
        swapped = (_shift_buyer(db, live) or not hour and (_swap_if_full(db, stay) or _swap_if_short(db, stay))
                   or _pc_buyer_made(db, live))
        db.commit()
        state = trader_state(db, account)
    if (stale or swapped or old is None or old[0] != num("mesos") or bool(old[1]) != bool(body.get("available", True))
            or bool(old[2]) != bool(body.get("store_open")) or bool(old[3]) != bool(setup) or old[4] != fullest
            or old[5] != tabs or (old[6] or None) != role_set):
        orders_changed()   # (who an open order goes to may have changed: every held poll counts again)
    return state


# Store spots, so that our accounts never set up their stores in the same place at once, as after a race for one order (owner,
# 2026-12-10; OWNER_DECISIONS 178): a seller claims a channel and room before it tries to set up its store there
# (store.claim_room); while another account of ours holds a claim on it, made in the last SPOT_CLAIM_S, it isn't tried. One
# claim an account: a new one replaces its last. In memory only (a restart forgets them: at most one more meeting).
SPOT_CLAIM_S = 120
_SPOT_CLAIMS = {}   # account -> (channel, room, time.time())
_spot_lock = threading.Lock()


def claim_spot(body, now=None):
    """{"account", "channel", "room"} -> {"ok": True} when no other account claimed that channel and room in the last
    SPOT_CLAIM_S (the claim is then this account's), else {"ok": False, "by": that account, "age_s": its claim's age}.
    "channel" or "room" null: this account's claim dropped (its search over without a store)."""
    account = str(body.get("account") or "")
    if not account:
        raise ValueError("a spot claim needs its account")
    now = time.time() if now is None else now
    ch, room = body.get("channel"), body.get("room")
    with _spot_lock:
        for a, (_, _, at) in list(_SPOT_CLAIMS.items()):
            if now - at >= SPOT_CLAIM_S:
                del _SPOT_CLAIMS[a]
        if ch is None or room is None:
            _SPOT_CLAIMS.pop(account, None)
            return {"ok": True}
        ch, room = int(ch), int(room)
        other = next(((a, at) for a, (c, r, at) in _SPOT_CLAIMS.items() if a != account and (c, r) == (ch, room)), None)
        if other is not None:
            return {"ok": False, "by": other[0], "age_s": round(now - other[1], 1)}
        _SPOT_CLAIMS[account] = (ch, room, now)
        return {"ok": True}


def _credit_buyer(db, oid, machine):
    """A "bought" result from `machine`: the order is that machine's (claimed_by), whoever claimed it first. In a race
    the first claim and the purchase can be different accounts (order 1211, 2026-12-04), and every reader names the
    order's account and PC from claimed_by (the Buyers tab, buyer_report's todo, the PCs tab, an order's shots). The
    first claimer stays in raced_by (it went too; each account once still holds), and a verdict another PC wrote for the
    order is dropped, so the buyer's report judges the purchase from its own recording."""
    row = db.execute("SELECT claimed_by, raced_by FROM buy_orders WHERE id = ?", (oid,)).fetchone()
    if not row or row[0] == machine:
        return
    raced = json.loads(row[1] or "[]")   # (a racing claim lists itself there already, the first claimer's too)
    if row[0] and row[0] not in raced:
        raced.append(row[0])
    # (no claimer: the first one handed it back, e.g. it couldn't afford it, before the racer's purchase came in: the
    #  order stood open again with claimed_by empty, and a bought order must still name its buyer)
    db.execute("UPDATE buy_orders SET claimed_by = ?, claimed_at = COALESCE(claimed_at, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')), "
               "raced_by = ? WHERE id = ?", (machine, json.dumps(raced) if raced else None, oid))
    try:
        db.execute("DELETE FROM order_verdicts WHERE order_id = ? AND machine IS NOT ?", (oid, machine))
    except sqlite3.OperationalError:   # (no verdicts table yet)
        pass


def _most_profit(orders):
    """The order of highest expected profit, the oldest (lowest id) of equals."""
    return max(orders, key=lambda r: (r.get("expected_profit") or 0, -r["id"]))


def _total(orders):
    """What orders are expected to make together."""
    return sum(r.get("expected_profit") or 0 for r in orders)


def _hot(orders):
    """True when these orders (one room's) are raced by every account that can take them: together expected to make
    HOT_PROFIT or more (owner, 2026-12-10; OWNER_DECISIONS 167), or one of them alone."""
    return _total(orders) >= HOT_PROFIT or any((r.get("expected_profit") or 0) >= HOT_PROFIT for r in orders)


def _best_room(orders):
    """The orders of the room (channel, room) they together are expected to make the most in, the room of the oldest
    order of equals: the next trip's (claim_orders; owner, 2026-12-10, OWNER_DECISIONS 165, 166)."""
    rooms = {}
    for r in orders:
        rooms.setdefault((r["channel"], r["room"]), []).append(r)
    return max(rooms.values(), key=lambda rs: (_total(rs), -min(r["id"] for r in rs)))


def _in_shop(shop):
    """A test of an order row (a dict): in that shop, {"channel", "room", "seller"} (claim_orders' "shop"); every order
    when none is given."""
    if not shop:
        return lambda r: True
    at = (int(shop["channel"]), int(shop["room"]), str(shop.get("seller") or "").lower())
    return lambda r: (r.get("channel"), r.get("room"), str(r.get("seller") or "").lower()) == at


def claim_orders(body):
    """The money account takes the open orders of the channel and room they together are expected to make the most in
    (_best_room), one trip: {"machine": name} -> {"orders": [...]} (none: []). With "race": true (two money accounts,
    neither the shop; owner, 2026-10-13) an order another account has already taken can be taken too, once per account,
    while it isn't done.
    With "shop": {"channel", "room", "seller"} (a buyer in that shop with nothing left to buy: room_crawler.more_here)
    only that shop's orders, by the same rules: the ones made for it since the trip's claim are bought before it leaves
    (owner, 2026-12-07)."""
    machine = str(body.get("machine") or "")
    race = bool(body.get("race"))
    here = _in_shop(body.get("shop"))
    account = body.get("account")   # (an order for one account, for_account, goes only to a claim naming it)
    mine = lambda r: r["for_account"] is None or r["for_account"] == account
    with ops_lock:
        db = ops()
        db.row_factory = sqlite3.Row
        try:
            if race:
                taken = lambda r: machine == r["claimed_by"] or machine in json.loads(r["raced_by"] or "[]")
                # (one another account took: only while young enough to chase, max_age_s; an open one always)
                open_ = [dict(r) for r in db.execute(
                    "SELECT * FROM buy_orders WHERE status = 'open' OR (status = 'claimed' AND julianday(created_at) >= "
                    "julianday('now') - ? / 86400.0) ORDER BY id", (float(body.get("max_age_s") or 180),))]
                held = _held_by(db, account)   # (a buyer/seller account racing: never a kind it holds back)
                open_ = [r for r in open_ if not taken(r) and mine(r) and item_group(r.get("item_id")) not in held
                         and here(r)]
                if not open_:
                    return {"orders": []}
                rows = _best_room(open_)
            else:
                live = _live_traders(db)
                if live:
                    # (buyer/seller accounts live: only the orders that go to this one now, route_order (anyone's, None,
                    #  when fewer than two are live); with two or more, a claim naming no account, or one not live,
                    #  gets none of them. Only the columns routing needs read first: an order nobody can take waits open)
                    cand = [dict(r) for r in db.execute(
                        "SELECT id, channel, room, for_account, price, bundle_size, units, item_id, expected_profit, "
                        "raced_by, passed_by, seller FROM buy_orders WHERE status = 'open' AND (for_account IS NULL OR "
                        "for_account = ?) ORDER BY id", (account,))]
                    cand = [r for r in with_rooms(db, cand, live) if _goes_to(r, live, account) and here(r)]
                    # (a room whose orders another account claimed make HOT_PROFIT together: raced at once when it pays
                    #  more than what's routed here, _hot_claims)
                    hot = [r for r in _hot_claims(db, account, live, float(body.get("max_age_s") or 180)) if here(r)]
                    room = _best_room(cand) if cand else []
                    if hot and (not room or _total(hot) > _total(room)):
                        ids = [r["id"] for r in hot]
                    elif room:
                        ids = [r["id"] for r in room]
                        # (the buyer's mesos don't cover them and ours do: we are the buyer from now)
                        _swap_for_mesos(db, live, account, sum(order_cost(r) for r in room))
                    else:
                        return {"orders": []}
                    rows = [dict(r) for r in db.execute(
                        f"SELECT * FROM buy_orders WHERE id IN ({', '.join('?' * len(ids))}) ORDER BY id", ids)]
                else:
                    first = db.execute("SELECT channel, room FROM buy_orders WHERE status = 'open' AND (for_account IS NULL "
                                       "OR for_account = ?) GROUP BY channel, room ORDER BY SUM(COALESCE(expected_profit, "
                                       "0)) DESC, MIN(id) LIMIT 1", (account,)).fetchone() if not body.get("shop") else \
                        {"channel": int(body["shop"]["channel"]), "room": int(body["shop"]["room"])}
                    if first is None:
                        return {"orders": []}
                    rows = [dict(r) for r in db.execute("SELECT * FROM buy_orders WHERE status = 'open' AND channel = ? AND "
                                                        "room = ? AND (for_account IS NULL OR for_account = ?) ORDER BY id",
                                                        (first["channel"], first["room"], account))]
                    rows = [r for r in rows if here(r)]
        finally:
            db.row_factory = None
        for r in rows:
            raced = json.loads(r.get("raced_by") or "[]") + ([machine] if race or r["status"] == "claimed" else [])
            db.execute("UPDATE buy_orders SET status = 'claimed', claimed_by = COALESCE(claimed_by, ?), claimed_at = "
                       "COALESCE(claimed_at, strftime('%Y-%m-%dT%H:%M:%SZ', 'now')), raced_by = ? WHERE id = ?",
                       (machine, json.dumps(raced) if raced else None, r["id"]))
        if rows and account:   # (its trip: the other's turn next, TAKE_TURNS)
            db.execute("UPDATE traders SET trip_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE account = ?", (account,))
        db.commit()
    if rows:
        orders_changed()   # (an account on a trip now: where the next rooms go may have changed, route_room)
    return with_prices({"orders": rows})


CLOSED_MIN = 15   # (a shop's close goes on its orders made this recently: a sweep is ~2.5 min, the report right after)
CANCEL_CLOSED_S = 1.0   # a shop that closed this soon after the scraper was in it: its orders are cancelled (owner,
#                         2026-12-15, order 5482; OWNER_DECISIONS 247)
CANCELLED_AS = "skipped: its shop closed"   # (how a cancelled order's result begins: buyers.no_trip, orders.still_open)


def order_closes(body):
    """POST /api/orders/closed {"machine", "closes": [{"seen_at", "seller_id", "channel", "room", "closed_s"}]}
    (orders.report_closes; owner, 2026-12-13): the scraper that sent these orders saw their shop go while it was still in
    the room, closed_s seconds after it was in the shop; kept beside every order of that shop (the owner's account,
    channel and room) made in the last CLOSED_MIN minutes, for the Buyers tab. By the shop, not the machine and seen_at:
    a repeat sighting of an open order keeps the first sender's name and moves its seen_at (post_orders). The first
    close kept.
    closed_s of CANCEL_CLOSED_S or less: the shop's orders still open, or with a buyer on its way, are cancelled (owner,
    2026-12-15): done, the buyer told at once (cancelled_orders). Only those last seen no later than this look: one a
    scraper saw since, the shop open again, stands.
    -> {"updated": n, "cancelled": [order ids]}."""
    machine, closes = str(body.get("machine") or ""), body.get("closes")
    if not machine or not isinstance(closes, list) or len(closes) > 200:
        raise ValueError("closes: the machine and a list of at most 200")
    n, dead = 0, []
    with ops_lock:
        db = ops()
        for c in closes:
            if 0 <= float(c["closed_s"]) <= CANCEL_CLOSED_S:
                ids = [r[0] for r in db.execute(
                    "SELECT id FROM buy_orders WHERE seller_id = ? AND channel = ? AND room = ? AND status IN ('open', "
                    "'claimed') AND julianday(COALESCE(seen_at, created_at)) <= julianday(?) + 1 / 86400.0",
                    (int(c["seller_id"]), int(c["channel"]), int(c["room"]), c.get("seen_at")))]
                for i in ids:
                    db.execute(f"UPDATE buy_orders SET status = 'done', result = ?, done_at = {UTC_NOW} WHERE id = ?",
                               (f"{CANCELLED_AS} {float(c['closed_s']):.2f} s after the scraper was in it", i))
                dead += ids
            n += db.execute("UPDATE buy_orders SET shop_closed_s = ? WHERE seller_id = ? AND channel = ? AND room = ? "
                            "AND shop_closed_s IS NULL AND julianday(created_at) >= julianday('now') - ? / 1440.0",
                            (round(float(c["closed_s"]), 2), int(c["seller_id"]), int(c["channel"]), int(c["room"]),
                             CLOSED_MIN)).rowcount
        db.commit()
    if dead:
        orders_changed()   # (a buyer on its way: cancelled_orders answers now)
    return {"updated": n, "cancelled": dead}


def cancelled_orders(ids, hold=0.0):
    """GET /api/orders/cancelled?ids=1,2&wait=S (orders.watch_cancel, a buyer's trip): {"cancelled": {order id: why}}, the
    ones of these order_closes has cancelled; none yet: the answer held up to S seconds (at most 25) and given the moment
    one is."""
    ids = [int(i) for i in str(ids or "").split(",") if i.strip()][:50]
    until = time.time() + min(25.0, max(0.0, float(hold or 0)))
    while True:
        gen = ORDERS_GEN[0]
        db = _ops_ro()
        try:
            got = dict(db.execute(f"SELECT id, result FROM buy_orders WHERE id IN ({', '.join('?' * len(ids))}) AND "
                                  "status = 'done' AND result LIKE ? || '%'", (*ids, CANCELLED_AS)).fetchall())
        finally:
            db.close()
        with ORDERS_CHANGED:
            if got or not ids or time.time() >= until:
                return {"cancelled": {str(k): v for k, v in got.items()}}
            if ORDERS_GEN[0] == gen:   # (nothing changed since the look: wait for a change)
                ORDERS_CHANGED.wait(until - time.time())


def order_results(body):
    """{"results": [{"id": order id, "result": text, "pass": bool}], "machine": name}: the orders are done. A "bought"
    result is never replaced by a later one that isn't (two money accounts racing for an order: the one that got it
    counts). "pass": this account couldn't afford it and leaves it to the other buyer (owner, 2026-10-13): the order stays
    claimed (the other can still take it), the account added to its passed_by; with "to_account" (one that
    hasn't passed it itself): open again for that account only (for_account), shop or buyer (owner, 2026-10-15).
    "release": this account didn't get it, its offer maybe still up (orders.still_open: it can't afford it, an error): open
    again for any account (_goes_to: one whose mesos cover it), done at MAX_TRIES.
    "retry": this account's own trip was cut short before it could look (a restart, an error): open again for every
    account, this one too, MAX_RETRIES times; then as a release (owner, 2026-12-06: no order is dropped before someone
    went for it; order 1650 was claimed 3 s before a restart and closed "not seen").
    -> {"done": n, "passed": {order id: [machines that passed it]}}."""
    passed = {}
    machine = str(body.get("machine") or "")
    with ops_lock:
        db = ops()
        try:
            for r in body["results"]:
                new = str(r["result"])[:500]
                old = db.execute("SELECT status, result, passed_by, retries FROM buy_orders WHERE id = ?",
                                 (int(r["id"]),)).fetchone()
                if old and old[0] == "done" and str(old[1] or "").startswith("bought") and not new.startswith("bought"):
                    continue
                if r.get("retry") and old and old[0] != "done" and (old[3] or 0) < MAX_RETRIES:
                    db.execute("UPDATE buy_orders SET status = 'open', for_account = NULL, claimed_by = NULL, "
                               "claimed_at = NULL, result = ?, retries = ? WHERE id = ?",
                               (new, (old[3] or 0) + 1, int(r["id"])))
                    passed[str(r["id"])] = json.loads(old[2] or "[]")
                    continue
                if r.get("release") and not (old and old[0] == "done"):
                    # (not got, its offer maybe still up: open again for any account, _goes_to gives it to one that can;
                    #  after MAX_TRIES it's done, so a shop we can't buy from doesn't take every trip for its hour)
                    who = json.loads((old[2] if old else None) or "[]") + [machine or "?"]
                    if len(who) >= MAX_TRIES:
                        db.execute("UPDATE buy_orders SET status = 'done', result = ?, passed_by = ?, done_at = "
                                   f"{UTC_NOW} WHERE id = ?", (f"{new} ({len(who)} tries)", json.dumps(who), int(r["id"])))
                        continue
                    db.execute("UPDATE buy_orders SET status = 'open', for_account = NULL, claimed_by = NULL, claimed_at = "
                               "NULL, result = ?, passed_by = ? WHERE id = ?", (new, json.dumps(who), int(r["id"])))
                    passed[str(r["id"])] = who
                    continue
                if r.get("pass") and not (old and old[0] == "done"):
                    who = json.loads((old[2] if old else None) or "[]")
                    first = not [m for m in who if m != machine]   # (nobody else has passed it yet)
                    if machine and machine not in who:
                        who.append(machine)
                    target = _account_machine(r.get("to_account"))   # (three accounts: handed on while the account
                    fresh = first if target is None else target not in who   # it goes to hasn't passed it itself)
                    if r.get("to_account") and fresh:
                        # (handed to the other account: open again, for it only, so its poll counts it and its claim takes
                        # it at once, shop or not; owner, 2026-10-15)
                        # ("units": what's left of a partly bought order, whole bundles; owner, 2026-10-15)
                        db.execute("UPDATE buy_orders SET status = 'open', for_account = ?, claimed_by = NULL, claimed_at = "
                                   "NULL, result = ?, passed_by = ?, units = COALESCE(?, units) WHERE id = ?",
                                   (str(r["to_account"]), new, json.dumps(who),
                                    int(r["units"]) if r.get("units") else None, int(r["id"])))
                    else:
                        db.execute("UPDATE buy_orders SET status = 'claimed', result = ?, passed_by = ? WHERE id = ?",
                                   (new, json.dumps(who), int(r["id"])))
                    passed[str(r["id"])] = who
                    continue
                db.execute("UPDATE buy_orders SET status = 'done', result = ?, done_at = strftime('%Y-%m-%dT%H:%M:%SZ', "
                           "'now') WHERE id = ?", (new, int(r["id"])))
                if new.startswith("bought") and machine:
                    _credit_buyer(db, int(r["id"]), machine)
            db.commit()
        except Exception:
            db.rollback()
            raise
    if passed:
        orders_changed()   # (handed on: open again for the other account)
    return {"done": len(body["results"]) - len(passed), "passed": passed}


# THE CHANNEL QUEUE (owner, 2026-12-05: "i want it simple and correct and addresses the main edge cases"). Five rules, the
# server's in claim_channel, the runner's in room_mover.enter_stalest:
#   1. the channels stand in one line, ordered by when each was last taken by a PC that then scraped it (channel_line);
#   2. a PC asking gets the first channel in line that no other PC is in (first: the longest wait over its turns, a
#      channel with one busy room or none waiting 2 or 3 times as long as a busier one: channel_turns);
#   3. a PC is in its channel until it asks for the next; one gone quiet CLAIM_IDLE_S, or CLAIM_FIRST_S without a crawl
#      there, is no longer in it (live_claims);
#   4. a channel moves to the back of the line only once scraped: refused or abandoned, it keeps its place;
#   5. a channel that refuses entry is tried room_mover.CHANNEL_TRIES times, then the next in line is asked for.
# The server silent: each PC walks the line of its last answer by itself (room_mover.walk_line).
CLAIM_S = 30 * 60        # a PC's channel claim lasts this long at most, or until it claims its next channel
CLAIM_IDLE_S = 8 * 60    # ... and only while its PC has started a crawl in that channel this recently (not as short as
                         # CLAIM_FIRST_S: crawls come up to ~1 min late, sync_client's interval_s)
CLAIM_FIRST_S = 2 * 60   # ... but a new claim holds this long without a crawl (owner, 2026-12-17: runners stopped right
                         # after claiming, by the shift turn or a restart, kept channels unscraped 5-8 min)
LEFT_MIN_S = 60          # a runner from before the queue doesn't say whether it scraped the channel it leaves: in it
                         # this long, it did (under: refused, never scraped)
ACTIVE_S = 3 * 60        # /api/coverage's "active" channels, for runners from before the queue (their busy channels)
def _ops_ro():
    """A read-only connection to the ops database (for the readers; created first if it isn't there yet)."""
    ops()
    return sqlite3.connect(f"file:{OPS_DB_PATH}?mode=ro", uri=True)


def live_claims(db):
    """The claims still in force [(channel, machine, first claimed at)]: within CLAIM_S, and young (CLAIM_FIRST_S) or
    their PC has started a crawl in that channel since and within the last CLAIM_IDLE_S (the claims from ops.db, the
    crawls from the main database). Young and since count from the PC's FIRST claim of that channel (first_at): a PC
    asking for the same channel again and again without crawling it (linux-B, 2026-11-27: its game wouldn't change
    channel) holds it CLAIM_FIRST_S, then not."""
    rows = db.execute("SELECT channel, machine, COALESCE(first_at, claimed_at), "
                      "(julianday('now') - julianday(COALESCE(first_at, claimed_at))) * 86400.0 "
                      "FROM channel_claims WHERE julianday(claimed_at) >= julianday('now') - ? / 86400.0",
                      (CLAIM_S,)).fetchall()
    old = [r for r in rows if r[3] > CLAIM_FIRST_S]
    out = [r[:3] for r in rows if r[3] <= CLAIM_FIRST_S]
    if old:
        central = _central_ro()
        try:
            for ch, m, at, _ in old:
                # (a crawl there in the last CLAIM_IDLE_S, not merely since the claim: a PC that crawled once and then
                #  stuck held its channel the whole CLAIM_S: linux2, 2026-11-29)
                if central.execute("SELECT 1 FROM crawls c "
                                   "WHERE c.machine = ? AND c.channel = ? AND julianday(c.started_at) >= "
                                   "julianday(?) - 60 / 86400.0 AND julianday(c.started_at) >= julianday('now') - ? / 86400.0 "
                                   "LIMIT 1", (m, ch, at, CLAIM_IDLE_S)).fetchone():
                    out.append((ch, m, at))
        finally:
            central.close()
    return out


def post_inventory(body):
    """A PC's stock, read item by item: {"machine", "taken_at", "reason", "mesos", "items": [{item_id, name, units, ...}]}
    -> {"id"}. Every record is kept (the latest per machine is the stock now: GET /api/inventory)."""
    machine = str(body.get("machine") or "")
    items = body.get("items")
    if not machine or not isinstance(items, list) or not body.get("taken_at"):
        raise ValueError("an inventory needs the machine, taken_at and its items")
    with ops_lock:   # (ops.db: never behind the sales worker)
        db = ops()
        cur = db.execute("INSERT INTO inventory (machine, taken_at, reason, mesos, items, received_at) VALUES "
                         "(?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
                         (machine, body["taken_at"], body.get("reason"), body.get("mesos"), json.dumps(items)))
        db.commit()
    return {"id": cur.lastrowid}


KNOWN_SQL = ("SELECT sign_x, sign_y, scanned_at, machine FROM scans WHERE channel = ? AND seller_id = ? AND shop_id = ? "
             "AND source = 'server' AND excluded IS NULL AND complete IS NOT 0 AND sign_x IS NOT NULL "
             "AND julianday(scanned_at) > julianday('now') - ? / 24.0 ORDER BY id DESC LIMIT 1")


def known_shops(db, channel, pairs, hours):
    """room_crawler.known_shops for every PC (owner, 2026-11-15: no PC reads again what any PC has read): of the
    (seller id, shop number) pairs in `channel`, those any PC read from the game server's data within `hours`, as
    {seller id: [sign_x, sign_y, scanned_at, machine]} (the newest reading)."""
    out = {}
    for seller, shop in pairs[:200]:
        row = db.execute(KNOWN_SQL, (channel, seller, shop, hours)).fetchone()
        if row:
            out[str(seller)] = list(row)
    return out


def claim_channel(body):
    """The channel queue's one request (the rules above; owner, 2026-10-11: two PCs must never scrape one channel at
    once): {"machine": name, "candidates": [the channels it may take], "scraped": the channel it has just scraped, or
    None (refused, or just started)} -> {"channel": the first candidate in line no other PC is in, now this PC's claim
    (None: every one is another PC's), "taken": [the others' channels], "line": the candidates in line (the others'
    by when they took them, the one handed out last), "n": the PCs scraping now}. With "patrol": true (a PC told to
    run the setup patrol, its config's "setup_patrol") the patrol's scraper gets a channel with a shop due a look and
    "rooms": its rooms with a shop seen being set up in the last PATROL_MAX_S and not looked at yet (patrol_pick; never a
    channel another PC is in; none due: the line as usual). With "skip": true (a PC that follows the skip rule: its config's
    "skip_rooms", on by default on Linux) the answer has "skip_rooms": the rooms of its channel to leave out of this pass
    (skip_rooms; not on a patrol stop).
    One request at a time (ops_lock): two PCs asking at the same moment get different channels. The candidates' order
    only breaks ties and places the channels never taken."""
    machine = str(body.get("machine") or "")
    cands = [int(c) for c in body.get("candidates") or []]
    if not machine or not cands:
        raise ValueError("a claim needs the machine and its candidate channels")
    with ops_lock:
        db = ops()
        db.execute("DELETE FROM channel_claims WHERE julianday(claimed_at) < julianday('now') - ? / 86400.0", (CLAIM_S,))
        live = live_claims(db)
        # (its stamp: when the channel was last handed to this PC, claimed_at, the start of the pass just scraped; not
        #  first_at, which a PC handed the same channel again keeps: with it the channel's stamp never moved, so it stayed
        #  first in line and mini-8-6 was handed it back after every pass for 43 min, 2026-12-05)
        mine = db.execute("SELECT channel, claimed_at, (julianday('now') - julianday("
                          "COALESCE(first_at, claimed_at))) * 86400.0 FROM channel_claims WHERE machine = ?",
                          (machine,)).fetchone()
        if "scraped" in body:
            done = int(body["scraped"]) if body["scraped"] is not None else None
        else:
            done = mine[0] if mine and mine[2] >= LEFT_MIN_S else None
        if done is not None:
            # (rule 4: to the back of the line, at the time it was taken; one scraped with no claim of it here, the
            #  server silent then: now)
            db.execute(f"INSERT INTO channel_line (channel, taken_at) VALUES (?, COALESCE(?, {UTC_NOW})) "
                       "ON CONFLICT(channel) DO UPDATE SET taken_at = excluded.taken_at",
                       (done, mine[1] if mine and mine[0] == done else None))
        held = {ch: at for ch, m, at in live if m != machine}
        line = dict(db.execute("SELECT channel, taken_at FROM channel_line"))
        # (each channel's time since it was last taken, over its turns: a channel every 2nd turn is handed out once it
        #  has waited twice as long as one every turn; never taken: first)
        waited = dict(db.execute("SELECT channel, (julianday('now') - julianday(taken_at)) * 86400.0 FROM channel_line"))
        turns = channel_turns(db)
        place = {c: i for i, c in reversed(list(enumerate(cands)))}
        rooms = None
        if body.get("patrol") and len({m for _, m, _ in live} | {machine}) >= PATROL_MIN_PCS and patroller(machine):
            age = "(julianday('now') - julianday(first_seen)) * 86400.0"
            job = patrol_pick([r for r in db.execute(f"SELECT channel, room, {age} FROM setup_shops WHERE looked_at IS NULL")
                               if r[0] in place and r[0] not in held], mine[0] if mine else None)
            if job:
                pick, rooms = job   # (every shop in its rooms has had its one look, a younger one too)
                db.execute(f"UPDATE setup_shops SET looked_at = {UTC_NOW} WHERE channel = ? AND looked_at IS NULL "
                           f"AND room IN ({', '.join('?' * len(rooms))})", (pick, *rooms))
        if rooms is None:
            pick = min((c for c in cands if c not in held), default=None, key=lambda c: (
                -(float("inf") if waited.get(c) is None else waited[c] / turns.get(c, 1)), place[c]))
        skip = skip_rooms(db, pick) if rooms is None and pick is not None and body.get("skip") else []
        if pick is not None:
            db.execute("INSERT INTO channel_claims (machine, channel, claimed_at, first_at) VALUES "
                       f"(?, ?, {UTC_NOW}, {UTC_NOW}) ON CONFLICT(machine) DO UPDATE SET claimed_at = excluded.claimed_at, "
                       "first_at = CASE WHEN channel = excluded.channel THEN COALESCE(first_at, claimed_at) "
                       "ELSE excluded.first_at END, channel = excluded.channel", (machine, pick))
        db.commit()
    order = sorted(dict.fromkeys(cands), key=lambda c: ("~" if c == pick else held.get(c) or line.get(c, ""), place[c]))
    return {"channel": pick, "taken": sorted(held), "line": order, "n": len({m for _, m, _ in live} | {machine}),
            **({"rooms": rooms} if rooms else {}), **({"skip_rooms": skip} if skip else {})}


UTC_NOW = "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"


# ---------- the rooms' free store spots, for choosing where to set up a store (owner, 2026-11-25) ----------
def put_room_spots(body):
    """{"machine": name, "rooms": [{"channel", "room", "free", "shops", "door"}]}: each room's free store spots as that
    PC just counted them on entering it (store.count_free on the game server's own list of the room's shops) and how
    far from the door its free door spot is (room_space.door_spot; None: none), kept as the room's latest, timed by
    this server's clock."""
    machine = str(body.get("machine") or "")
    num = lambda v: None if v is None else int(v)   # noqa: E731
    rows = [(int(r["channel"]), int(r["room"]), int(r["free"]), num(r.get("shops")), machine, num(r.get("door")))
            for r in body.get("rooms") or [] if r.get("free") is not None]
    # ("setup": the room's shops being set up [[owner id, shop number]], the patrol's table; a room the spot model
    #  doesn't count comes with no "free", for these and its "ids" alone)
    setups = [(int(r["channel"]), int(r["room"]), {(int(o), int(n)) for o, n in r["setup"]})
              for r in body.get("rooms") or [] if r.get("setup") is not None]
    # ("ids": the room's shop numbers by the game server's list, for the skip rule; a report without them, an older
    #  PC's or a room read without the list, still counts as the room's visit)
    visits = [(int(r["channel"]), int(r["room"]), None if r.get("ids") is None else {int(x) for x in r["ids"]},
               num(r.get("shops"))) for r in body.get("rooms") or []]
    if not rows and not setups and all(ids is None for _, _, ids, _ in visits):
        raise ValueError("needs rooms: [{channel, room, free}]")
    with ops_lock:
        db = ops()
        for ch, room, ids, shops in visits:
            room_seen(db, ch, room, ids, shops)
        db.executemany("INSERT OR REPLACE INTO room_spots (channel, room, free, shops, at, machine, door) "
                       f"VALUES (?, ?, ?, ?, {UTC_NOW}, ?, ?)", rows)
        for ch, room, shops in setups:
            # (the room as this PC just saw it: a shop no longer being set up, open or gone, leaves the table; one
            #  still at it keeps when it was first seen)
            had = set(db.execute("SELECT owner_id, shop_id FROM setup_shops WHERE channel = ? AND room = ?", (ch, room)))
            db.executemany("DELETE FROM setup_shops WHERE channel = ? AND room = ? AND owner_id = ? AND shop_id = ?",
                           [(ch, room, o, n) for o, n in had - shops])
            db.executemany("INSERT INTO setup_shops (channel, room, owner_id, shop_id, first_seen, last_seen, machine) "
                           f"VALUES (?, ?, ?, ?, {UTC_NOW}, {UTC_NOW}, ?) ON CONFLICT (channel, room, owner_id, shop_id) "
                           "DO UPDATE SET last_seen = excluded.last_seen", [(ch, room, o, n, machine) for o, n in shops])
        if setups:
            db.execute(f"DELETE FROM setup_shops WHERE julianday(first_seen) < julianday('now') - {SETUP_KEEP_H} / 24.0")
        db.commit()
    return {"ok": True, "rooms": len(rows)}


# ---------- the setup patrol (owner, 2026-12-07, OWNER_DECISIONS 96): every scraper reports the stores it sees being set
# up, and one scraper, if told to (config "setup_patrol"), goes back to those rooms while the others take the stalest
# channels. 78% of the deals we missed were in shops seen being set up the visit before (research/no_order_trades): 16% of
# such shops are open 1.3 min after the sighting, 40% by 2.3, 56% by 3.4, and a deal lasts ~4.3 min ----------
SETUP_KEEP_H = 24        # a row kept this long at most
PATROL_DUE_S = 90        # a channel is due a stop when one of its shops was first seen being set up this long ago ...
PATROL_MAX_S = 150       # ... until this long after (owner, 2026-12-08: 1.5 to 2.5 min; with one patroller 180 s replays
#                          the same: research/channel_queue section 7)
PATROL_CHANGE_S, PATROL_ROOM_S = 8.0, 6.5   # what a stop costs the scraper: the channel change, each room
PATROL_MIN_PCS = 8       # no patrol with fewer PCs scraping: there one more on the stalest channels catches more
PATROL_LEASE_S = 180     # two PCs told to patrol: the one that has it keeps it while it asks this often
PATROLLER = [None, 0.0]  # (its machine, when it last asked)


def patroller(machine, now=None):
    """True when `machine` is the patrol's scraper: the one that has it and asked within PATROL_LEASE_S, else whoever
    asks first (one patrol at a time; a display that rests or stops hands it on by itself)."""
    now = time.time() if now is None else now
    if PATROLLER[0] in (None, machine) or now - PATROLLER[1] > PATROL_LEASE_S:
        PATROLLER[:] = [machine, now]
    return PATROLLER[0] == machine


def patrol_pick(rows, here=None):
    """The scrapers' patrol's next stop (buyer_patrol_pick): a channel with one shop first seen PATROL_DUE_S to
    PATROL_MAX_S ago is enough (owner, 2026-12-07: one channel, all its rooms in one walk, no waiting for a shop to come
    due)."""
    return buyer_patrol_pick(rows, here, (PATROL_DUE_S, PATROL_MAX_S), 1)


# ---------- the buyer's patrol (owner, 2026-12-07 and 12-13, OWNER_DECISIONS 99 and 203): the buyer account, idle between
# its orders, goes back to the rooms with shops being set up, from the same setup_shops table as the scrapers' patrol
# above. The least shops a stop needs (owner: "we'll start with 1+ but might pivot to 2+"): 93% of the scrapers' channel
# visits saw 2+ first seen within 30 s of each other, more stops than one buyer can walk; 77% saw 3+, still several stops
# a minute to choose from (1,173 visits, 2026-12-06/07) ----------
BUYER_PATROL_ON = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "buyer_patrol_on")   # the switch, by hand on
#                          the server: there, the buyer patrols; its number, the least shops a stop needs (none: 1)
BUYER_PATROL_HALF_S = 15   # the window: half the revisit, this many seconds either side (160 s: 65-95 s)
REVISIT_DEFAULT_S = 160.0  # the revisit until the crawls have told it (the owner's ~160 s, 2026-12-13: median 160 s)
REVISIT_EVERY_S = 300      # worked out again this often, in the background
REVISIT_SPAN_S = 1800      # over the scrapers' room visits of the last this long
REVISIT_ROWS = 60000       # (at most this many latest crawls looked at: ~4 h of the fleet's room visits)
REVISIT = {"s": REVISIT_DEFAULT_S, "at": 0.0, "busy": False}


def buyer_patrol_min():
    """None: the buyer's patrol is off (no BUYER_PATROL_ON); else the least shops a stop needs (its number; 1 if none)."""
    try:
        with open(BUYER_PATROL_ON, encoding="utf-8") as f:
            m = re.search(r"\d+", f.read())
    except OSError:
        return None
    return max(1, int(m.group())) if m else 1


def measure_revisit(central, traders=()):
    """The scrapers' median room revisit in seconds: the gaps between two visits of a room (channel, room) by any
    scraper, over their visits of the last REVISIT_SPAN_S (the traders' own visits left out); None with too few."""
    rows = central.execute("SELECT machine, channel, room, started_at FROM crawls WHERE id > (SELECT max(id) - ? FROM "
                           "crawls) AND channel IS NOT NULL AND room IS NOT NULL", (REVISIT_ROWS,)).fetchall()
    visits = []
    for m, ch, room, at in rows:
        if m in traders or not at:
            continue
        try:
            visits.append((datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp(), ch, room))
        except ValueError:
            continue
    if not visits:
        return None
    end = max(t for t, _, _ in visits)
    last, gaps = {}, []
    for t, ch, room in sorted(v for v in visits if v[0] >= end - REVISIT_SPAN_S):
        if (ch, room) in last:
            gaps.append(t - last[(ch, room)])
        last[(ch, room)] = t
    if len(gaps) < 50:
        return None
    gaps.sort()
    return gaps[len(gaps) // 2]


def _revisit_update():
    try:
        with ops_lock:
            traders = {m for (m,) in ops().execute("SELECT DISTINCT machine FROM traders") if m}
        central = _central_ro()
        try:
            s = measure_revisit(central, traders)
        finally:
            central.close()
        if s:
            REVISIT["s"] = max(60.0, min(600.0, s))
    except Exception as e:   # noqa: BLE001  (the last revisit kept)
        print(f"buyer's patrol: the revisit not worked out: {type(e).__name__}: {e}", flush=True)
    finally:
        REVISIT["at"], REVISIT["busy"] = time.time(), False


def revisit_s():
    """The scrapers' median room revisit (s): measure_revisit, worked out at most every REVISIT_EVERY_S in a thread of
    its own (an ask never waits for it); REVISIT_DEFAULT_S until the first is in."""
    if time.time() - REVISIT["at"] >= REVISIT_EVERY_S and not REVISIT["busy"] and READY.is_set():
        REVISIT["busy"] = True
        threading.Thread(target=_revisit_update, daemon=True).start()
    return REVISIT["s"]


def buyer_patrol_window():
    """(from, to) seconds after a shop was first seen being set up that it counts toward the buyer's patrol: half the
    scrapers' revisit, BUYER_PATROL_HALF_S either side."""
    half = revisit_s() / 2
    return max(0.0, half - BUYER_PATROL_HALF_S), half + BUYER_PATROL_HALF_S


def buyer_patrol_pick(rows, here=None, window=(90, 120), least=3):
    """A patrol's next stop from rows [(channel, room, seconds since the shop was first seen being set up)], the shops no
    patrol has gone for yet: (a channel with `least` or more shops first seen `window` ago, every room of it with a shop
    first seen since the window's start, a younger one too: one channel, all its rooms in one walk), the one with the
    most such shops per second of the trip (no channel change for `here`), or None: no channel has enough."""
    lo, hi = window
    near, due = {}, {}
    for ch, room, age in rows:
        if age <= hi:
            near.setdefault(ch, {}).setdefault(room, 0)
            near[ch][room] += 1
            if age >= lo:
                due[ch] = due.get(ch, 0) + 1
    stops = [c for c in sorted(due) if due[c] >= least]
    if not stops:
        return None
    ch = max(stops, key=lambda c: sum(near[c].values()) / ((c != here) * PATROL_CHANGE_S + PATROL_ROOM_S * len(near[c])))
    return ch, sorted(near[ch])


def buyer_patrol(body):
    """POST /api/patrol/buyer {"machine", "account", "here": the channel it stands in, or None} -> {"channel": the
    stop's channel, "rooms": its rooms, "shops": the shops in them, "window": [from, to] s} or {"channel": None, "why":
    ...}. Only while the switch is on (BUYER_PATROL_ON) and only for the buyer of two or more live accounts (_buyer: the
    one with no store, waiting for orders); never a channel a scraper is in now (live_claims: it sees those shops
    itself). Every shop of the stop's rooms first seen since the window's start is marked looked at (one look each, as the
    scrapers' patrol; a scraper told to patrol, "setup_patrol", draws on the same table)."""
    account = str(body.get("account") or "")
    here = None if body.get("here") is None else int(body["here"])
    if not account:
        raise ValueError("the buyer's patrol needs the account")
    least = buyer_patrol_min()
    if least is None:
        return {"channel": None, "why": "off (no buyer_patrol_on on the server)"}
    lo, hi = buyer_patrol_window()
    with ops_lock:
        db = ops()
        if _buyer(_live_traders(db)) != account:
            return {"channel": None, "why": "not the buyer"}
        held = {ch for ch, _, _ in live_claims(db)}
        age = "(julianday('now') - julianday(first_seen)) * 86400.0"
        rows = [r for r in db.execute(f"SELECT channel, room, {age} FROM setup_shops WHERE looked_at IS NULL")
                if r[0] not in held]
        job = buyer_patrol_pick(rows, here, (lo, hi), least)
        if job is None:
            return {"channel": None, "why": f"no channel with {least}+ shops set up {lo:.0f}-{hi:.0f} s ago"}
        ch, rooms = job
        marks = ", ".join("?" * len(rooms))
        shops = db.execute(f"UPDATE setup_shops SET looked_at = {UTC_NOW} WHERE channel = ? AND looked_at IS NULL "
                           f"AND room IN ({marks}) AND {age} <= ?", (ch, *rooms, hi)).rowcount
        db.commit()
    return {"channel": ch, "rooms": rooms, "shops": shops, "window": [round(lo), round(hi)]}


# ---------- the skip rule (owner, 2026-12-07, OWNER_DECISIONS 97). A room costs a scraper ~6 s whatever is in it, and
# deals come with new shops: the rooms with few shops and none new are left out of most passes, so the others come round
# sooner. Fitted and replayed in research/no_order_trades/skip_rule.py (26% fewer room visits, deals caught 51.6% ->
# 54.9%). The channel's fullness added nothing to the room's own. ----------
SKIP_NEW_S = 1800           # new shops are counted over this long (the owner's 30 min)
SKIP_MEMORY_S = 6 * 3600    # a shop number not listed in the room this long is new again
SKIP_STALE_S = 2 * 3600     # a room nobody reported this long is not left out
SKIP_PASSES = ((5, 1), (3, 2), (1, 4), (0, 16))   # (from this many points, every k-th pass); points = the shops
#                             standing in the room + 2 x its new shops of the last SKIP_NEW_S. The passes: owner,
#                             2026-12-11, OWNER_DECISIONS 186. The points: owner, 2026-12-11, OWNER_DECISIONS 192, set so
#                             that the rooms of the biggest missed trades (5, 6 and 8 points) just count as every-pass rooms
# The channels' turns (owner, 2026-12-09): a channel with 2 busy rooms (SKIP_PASSES' every-pass points) or more is handed
# out every turn of the line, one with a single busy room every 2nd, one with none every 3rd (channel_turns): channels
# 13-40 held 23% of the shops and took 46% of the fleet's time.
CHANNEL_TURNS = ((2, 1), (1, 2), (0, 3))   # (from this many busy rooms, every k-th turn)


def skip_passes(shops, new):
    """Every how many passes a room with `shops` standing and `new` new ones in the last SKIP_NEW_S is visited."""
    return next(k for least, k in SKIP_PASSES if shops + 2 * new >= least)


def room_seen(db, ch, room, ids, shops, now=None):
    """A room's visit, for the skip rule: no pass skipped any more and, with its shop numbers `ids`, the shops standing
    and the new ones (a number not listed there in the SKIP_MEMORY_S before; the room's first list: none new). Without
    them (None) the room is unknown until a visit brings them: not left out."""
    now = time.time() if now is None else now
    if ids is None:
        db.execute("INSERT INTO room_skip (channel, room, at, shops) VALUES (?, ?, ?, ?) ON CONFLICT (channel, room) DO "
                   "UPDATE SET at = excluded.at, shops = COALESCE(excluded.shops, shops), skipped = 0", (ch, room, now, shops))
        return
    row = db.execute("SELECT seen, new FROM room_skip WHERE channel = ? AND room = ?", (ch, room)).fetchone()
    seen = json.loads(row[0]) if row and row[0] else None
    new = [[t, n] for t, n in (json.loads(row[1]) if row and row[1] else []) if t > now - SKIP_NEW_S]
    came = 0 if seen is None else sum(1 for x in ids if now - seen.get(str(x), 0) > SKIP_MEMORY_S)
    if came:
        new.append([now, came])
    seen = {x: t for x, t in (seen or {}).items() if now - t <= SKIP_MEMORY_S}
    seen.update({str(x): now for x in ids})
    db.execute("INSERT OR REPLACE INTO room_skip (channel, room, at, ids_at, shops, seen, new, skipped) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, 0)", (ch, room, now, now, len(ids), json.dumps(seen), json.dumps(new)))


def skip_rooms(db, channel):
    """The rooms of `channel` to leave out of the pass being handed out, each counted as skipped once more: a room
    comes every skip_passes-th pass by its last visit's shops and its new shops of the last SKIP_NEW_S. Never a room
    whose last visit came without its shop numbers, or one not reported for SKIP_STALE_S (unknown: every pass).
    In the order they were last visited, the longest ago first: a scraper left with none of its rooms to visit visits
    that one (room_mover.left_out)."""
    now, out = time.time(), []
    for room, at, ids_at, shops, new, skipped in db.execute(
            "SELECT room, at, ids_at, shops, new, skipped FROM room_skip WHERE channel = ? ORDER BY at, room", (channel,)):
        if ids_at == at and now - at <= SKIP_STALE_S and skipped + 1 < skip_passes(
                shops or 0, sum(n for t, n in json.loads(new or "[]") if t > now - SKIP_NEW_S)):
            out.append(room)
    db.executemany("UPDATE room_skip SET skipped = skipped + 1 WHERE channel = ? AND room = ?", [(channel, r) for r in out])
    return out


def channel_turns(db):
    """{channel: every how many turns of the line it is handed out (CHANNEL_TURNS)} by its busy rooms: those with
    SKIP_PASSES' every-pass points by their last visit (the shops standing then, by the game server's list or the
    screen, + 2 x the new ones of the last SKIP_NEW_S). A channel with no room reported isn't in it: every turn."""
    now, least, busy = time.time(), SKIP_PASSES[0][0], {}
    for ch, shops, new in db.execute("SELECT channel, shops, new FROM room_skip"):
        points = (shops or 0) + 2 * sum(n for t, n in json.loads(new or "[]") if t > now - SKIP_NEW_S)
        busy[ch] = busy.get(ch, 0) + (points >= least)
    return {ch: next(k for n, k in CHANNEL_TURNS if b >= n) for ch, b in busy.items()}


# ---------- each VPN exit's quality, by IP (owner, 2026-12-04; vpn_quality.py on the PCs) ----------
VPN_SHORT_MIN = 30   # a drop this soon after the exit's start: unreliable (as vpn_quality.SHORT_MIN)
VPN_BAD_DAYS = 7     # ... for this long


def put_vpn_exits(body):
    """{"machine": name, "events": [{"event": "up"|"drop", "ip", "at" (epoch, the PC's), "display", "lived_s", "why",
    "cc", "city"}]}: kept as sent, timed by this server's clock."""
    machine = str(body.get("machine") or "")
    rows = []
    for e in body.get("events") or []:
        ev, ip = str(e.get("event") or ""), str(e.get("ip") or "")
        if ev not in ("up", "drop") or not ip or len(ip) > 45:
            continue
        lived = e.get("lived_s")
        rows.append((machine, str(e.get("display") or "")[:8], ip, ev, None if lived is None else int(lived),
                     (str(e["why"])[:80] if e.get("why") else None), (str(e["cc"])[:4] if e.get("cc") else None),
                     (str(e["city"])[:40] if e.get("city") else None)))
    if not rows:
        raise ValueError("needs events: [{event: up|drop, ip}]")
    with ops_lock:
        db = ops()
        db.executemany("INSERT INTO vpn_exit_log (at, machine, display, ip, event, lived_s, why, cc, city) "
                       f"VALUES ({UTC_NOW}, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        db.commit()
    return {"ok": True, "events": len(rows)}


# ---------- which Mysterium plan (account) each PC's VPN tunnel is signed in to, for the PCs tab (owner, 2026-12-10;
# vpn_plans.py on the PCs). A plan is its account id's fingerprint ----------
VPN_PLAN_LINES = 10   # the connection limit of a plan that has none of its own, here or from the PCs tab
# The Mysterium accounts' names and how many tunnels each may have connected at once (owner, 2026-12-12 and 12-22, when the
# richardzhangg tunnels moved to physics11rz); the PCs tab's own name or limit for a plan (POST /api/vpn/plan_name) wins
# over these.
VPN_PLAN_DEFAULTS = {"0326ac65": ("sallyliu", 15), "1f0ba701": ("richardzhangg", 10), "3faab233": ("physics11rz", 15)}
# Who gets the connections (owner, 2026-12-12): each kind of PC's share of the connected tunnels, by its PCs-tab name
# (vpn_group)
VPN_BUDGET = (("minis", "Mini PCs", 20), ("home", "HOME PCs", 5), ("work", "WORK", 0), ("other", "others", 0))
MINI_LIVE = 2   # (a Mini's displays live at once: its Mysterium sign-ins, all connected once it has its three)
VPN_PLANS_FILE = os.environ.get("MARKET_VPN_PLANS") or os.path.join(os.path.dirname(os.path.abspath(OPS_DB_PATH)), "vpn_plans.json")
_VPN_PLANS_LOCK = threading.Lock()


def _vpn_plans_read():
    try:
        with open(VPN_PLANS_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return {"hosts": d.get("hosts") or {}, "names": d.get("names") or {}, "limits": d.get("limits") or {}}


def _vpn_plans_write(d):
    tmp = f"{VPN_PLANS_FILE}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, VPN_PLANS_FILE)


def put_vpn_plans(body):
    """{"host": the PC's host name, "machine": the reporting display's, "tunnels": [{ns: "mm<N>", plan: 8 hex digits | "-"
    (signed out) | "?", connected, machine: display :N's}]}: the PC's whole list, kept until its next report."""
    host = str(body.get("host") or "")[:64]
    if not host or not re.fullmatch(r"[A-Za-z0-9._-]+", host):
        raise ValueError("needs host")
    tunnels = []
    for t in body.get("tunnels") or []:
        ns, plan = str(t.get("ns") or ""), str(t.get("plan") or "")
        if re.fullmatch(r"mm\d{1,2}", ns) and re.fullmatch(r"[0-9a-f]{8}|-|\?", plan):
            tunnels.append({"ns": ns, "plan": plan, "connected": bool(t.get("connected")),
                            "machine": str(t["machine"])[:64] if t.get("machine") else None})
    # (its displays on the PC's own line, no VPN: home_line.py; owner, 2026-12-16)
    own = [str(m)[:64] for m in (body.get("own_line") or [])[:20] if isinstance(m, str) and m]
    with _VPN_PLANS_LOCK:
        d = _vpn_plans_read()
        d["hosts"][host] = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "machine": str(body.get("machine") or "")[:64],
                            "tunnels": tunnels, "own_line": own}
        _vpn_plans_write(d)
    return {"ok": True, "tunnels": len(tunnels)}


def name_vpn_plan(body):
    """The owner's name and connection limit for a plan fingerprint (the PCs tab), each only when given; an empty one
    removes it (back to VPN_PLAN_DEFAULTS')."""
    plan = str(body.get("plan") or "")
    if not re.fullmatch(r"[0-9a-f]{8}", plan):
        raise ValueError("needs plan: 8 hex digits")
    name = " ".join(str(body.get("name") or "").split())[:60] if "name" in body else None
    limit = None
    if "limit" in body and str(body["limit"]).strip():
        try:
            limit = int(str(body["limit"]).strip())
        except ValueError:
            raise ValueError("limit: a whole number") from None
        if not 1 <= limit <= 100:
            raise ValueError("limit: 1 to 100")
    with _VPN_PLANS_LOCK:
        d = _vpn_plans_read()
        if "name" in body:
            if name:
                d["names"][plan] = name
            else:
                d["names"].pop(plan, None)
        if "limit" in body:
            if limit is None:
                d["limits"].pop(plan, None)
            else:
                d["limits"][plan] = limit
        _vpn_plans_write(d)
    return {"ok": True}


def vpn_group(pc):
    """The share of the Mysterium connections a tunnel's display draws on (VPN_BUDGET), by its PCs-tab name."""
    pc = pc or ""
    return "minis" if mini_of(pc) else "home" if pc.startswith("home-") else "work" if pc.startswith("work-") else "other"


def vpn_plans_view():
    """{"lines": the default limit, "plans": [{plan, name, limit, lines (signed-in tunnels), connected, at_plan, tunnels:
    [{pc, host, ns, connected, at, group}]}] fullest first, "signed_out": [...], "hosts": [{host, pc, at, tunnels}],
    "own_line": [{pc, host, at}] (displays on their PC's own line, no VPN),
    "budget": [{key, label, share, connected}], "minis": [{mini, signins, connected}], "todo": [...], "now"}: every PC's
    last report against the accounts' limits and the owner's split (VPN_PLAN_DEFAULTS, VPN_BUDGET). at_plan: the
    connections the plan would hold with every Mini's sign-ins connected (two live displays each) and the rest as now."""
    d = _vpn_plans_read()
    plans, signed_out, hosts, minis, own_line = {}, [], [], {}, []
    for host, h in d["hosts"].items():
        hosts.append({"host": host, "pc": PC_NAMES.get(h.get("machine"), h.get("machine")), "at": h.get("at"),
                      "tunnels": len(h.get("tunnels") or [])})
        own_line += [{"pc": PC_NAMES.get(m, m), "host": host, "at": h.get("at")} for m in h.get("own_line") or []]
        for t in h.get("tunnels") or []:
            pc = PC_NAMES.get(t.get("machine"), t.get("machine")) or "no display"
            row = {"pc": pc, "host": host, "ns": t["ns"], "connected": t["connected"], "at": h.get("at"), "group": vpn_group(pc)}
            m = mini_of(pc)
            if m:
                minis.setdefault(m, {"mini": m, "signins": 0, "connected": 0, "plans": []})
            if t["plan"] == "-":
                signed_out.append(row)
                continue
            default = VPN_PLAN_DEFAULTS.get(t["plan"], (None, VPN_PLAN_LINES))
            p = plans.setdefault(t["plan"], {"plan": t["plan"], "name": d["names"].get(t["plan"]) or default[0],
                                             "limit": d["limits"].get(t["plan"]) or default[1], "lines": 0, "connected": 0,
                                             "at_plan": 0, "tunnels": []})
            p["lines"] += 1
            p["connected"] += t["connected"]
            p["at_plan"] += 1 if m else t["connected"]
            p["tunnels"].append(row)
            if m:
                minis[m]["signins"] += 1
                minis[m]["connected"] += t["connected"]
                minis[m]["plans"].append(t["plan"])
    for p in plans.values():
        p["tunnels"].sort(key=lambda r: (str(r["pc"]), r["ns"]))
    rows = [r for p in plans.values() for r in p["tunnels"]]
    budget = [{"key": k, "label": label, "share": share, "connected": sum(r["connected"] for r in rows if r["group"] == k)}
              for k, label, share in VPN_BUDGET]
    nat = lambda s: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]   # noqa: E731
    minis = sorted(minis.values(), key=lambda x: nat(x["mini"]))
    for x in minis:
        x["plans"] = [plans[k]["name"] or k for k in sorted(x["plans"])]
    todo = []
    for p in sorted(plans.values(), key=lambda p: (-p["lines"], p["plan"])):
        name = p["name"] or p["plan"]
        if p["connected"] > p["limit"]:
            todo.append(f"{name}: {p['connected']} connected, over its {p['limit']}")
        if p["at_plan"] > p["limit"]:
            off = [f"{r['pc']} {r['ns']}" for r in p["tunnels"] if r["group"] != "minis" and r["connected"]]
            todo.append(f"{name}: with every Mini on two live displays it needs {p['at_plan']} of its {p['limit']}" +
                        (f": move {', '.join(off)} to another plan" if off else ": a Mini sign-in to another plan"))
    for b in budget:
        if b["connected"] > b["share"]:
            todo.append(f"{b['label']}: {b['connected']} connected, {b['share']} in the split" +
                        (" (no VPN for now, or a test on sallyliu, 1 over: the owner's call)" if b["key"] == "work" else ""))
    short = [x["mini"] for x in minis if x["signins"] < MINI_LIVE]
    if short:
        todo.append(f"Minis with fewer than {MINI_LIVE} sign-ins (one for each live display, once on three accounts): " + ", ".join(short))
    # one on each account: a Mini stays half up if one account fails
    same = [f"{x['mini']} ({x['plans'][0]})" for x in minis if len(plans) > 1 and len(x["plans"]) > 1 and len(set(x["plans"])) == 1]
    if same:
        todo.append("Minis with both sign-ins on one account, one to the other account: " + ", ".join(same))
    return {"lines": VPN_PLAN_LINES, "plans": sorted(plans.values(), key=lambda p: (-p["lines"], p["plan"])),
            "signed_out": sorted(signed_out, key=lambda r: (str(r["pc"]), r["ns"])), "hosts": sorted(hosts, key=lambda h: str(h["pc"])),
            "budget": budget, "minis": minis, "todo": todo, "mini_live": MINI_LIVE,
            "own_line": sorted(own_line, key=lambda r: str(r["pc"])),
            "now": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def vpn_exits(days=30):
    """{"exits": [{ip, cc, city, sessions, drops, short, longest_min, last_at, bad}], "bad": [{ip, why, at}]}: each exit
    seen in the last `days`, and the unreliable ones: a drop within VPN_SHORT_MIN of its start in the last VPN_BAD_DAYS."""
    db = _ops_ro()
    try:
        exits = [dict(zip(("ip", "cc", "city", "sessions", "drops", "short", "longest_min", "last_at"), r)) for r in db.execute(
            "SELECT ip, MAX(cc), MAX(city), SUM(event = 'up'), SUM(event = 'drop'), "
            f"SUM(event = 'drop' AND lived_s IS NOT NULL AND lived_s <= {VPN_SHORT_MIN * 60}), "
            "ROUND(MAX(CASE WHEN event = 'drop' THEN lived_s END) / 60.0, 1), MAX(at) "
            "FROM vpn_exit_log WHERE julianday(at) >= julianday('now', ?) GROUP BY ip ORDER BY MAX(at) DESC", (f"-{int(days)} days",))]
        bad = [{"ip": ip, "why": why, "at": at} for ip, why, at in db.execute(
            "SELECT ip, MAX(why), MAX(at) FROM vpn_exit_log WHERE event = 'drop' AND lived_s IS NOT NULL "
            f"AND lived_s <= {VPN_SHORT_MIN * 60} AND julianday(at) >= julianday('now', '-{VPN_BAD_DAYS} days') GROUP BY ip")]
    except sqlite3.OperationalError:   # (ops.db can't be read now)
        exits, bad = [], []
    finally:
        db.close()
    badset = {b["ip"] for b in bad}
    for e in exits:
        e["bad"] = e["ip"] in badset
    return {"exits": exits, "bad": bad}


def room_spots():
    """{"rooms": [{channel, room, free, shops, at, age_min, machine, door}]}: every room counted so far, its latest
    count."""
    db = _ops_ro()
    try:
        cols = ("channel", "room", "free", "shops", "at", "age_min", "machine", "door")
        return {"rooms": [dict(zip(cols, r)) for r in db.execute(
            "SELECT channel, room, free, shops, at, ROUND((julianday('now') - julianday(at)) * 1440, 1), machine, door "
            "FROM room_spots ORDER BY channel, room")]}
    finally:
        db.close()
SWAP_COLS = ("id", "created_at", "receiver", "giver", "reason", "order_json", "status", "receiver_step", "receiver_at",
             "giver_step", "giver_at", "info", "result", "done_at", "both_shops")


def _swap(r):
    d = dict(zip(SWAP_COLS, r))
    d["order"] = json.loads(d.pop("order_json")) if d.get("order_json") else None
    d["info"] = json.loads(d["info"]) if d.get("info") else {}
    d["both_shops"] = bool(d.get("both_shops"))
    return d


# The money accounts' tables live in their own database (money.db) with their own lock: the sales worker can hold
# write_lock 90 s and more (record_sales), and every swap step and heartbeat waited behind it (swap 12 failed on a 90 s
# timeout, 2026-10-13).
MONEY_DB_PATH = os.environ.get("MARKET_MONEY_DB") or os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "money.db")
MONEY_TABLES = ("money_accounts", "money_shop", "swaps")
money_lock = threading.Lock()
MONEY = None


def open_money_db(main=None):
    """The money database (created with its tables; the first time, what the main database holds of them copied in)."""
    db = sqlite3.connect(MONEY_DB_PATH, timeout=30, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS money_accounts (
            account TEXT PRIMARY KEY, machine TEXT, role TEXT, mesos INTEGER, note TEXT, at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS money_shop (id INTEGER PRIMARY KEY, account TEXT, at TEXT NOT NULL, why TEXT);
        CREATE TABLE IF NOT EXISTS money_preshop (    -- the pre-shop (OWNER_DECISIONS 43): the latest row; account NULL: none
            id INTEGER PRIMARY KEY, account TEXT, at TEXT NOT NULL, why TEXT);
        CREATE TABLE IF NOT EXISTS money_maxshops (   -- how many shops may stand (OWNER_DECISIONS 44): the latest row
            id INTEGER PRIMARY KEY, n INTEGER NOT NULL, at TEXT NOT NULL, why TEXT);
        CREATE TABLE IF NOT EXISTS swaps (
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, receiver TEXT NOT NULL, giver TEXT NOT NULL,
            reason TEXT, order_json TEXT, status TEXT NOT NULL DEFAULT 'open',
            receiver_step TEXT, receiver_at TEXT, giver_step TEXT, giver_at TEXT, info TEXT, result TEXT, done_at TEXT);
    """)
    for table, col, typ in (("money_shop", "shops", "TEXT"), ("swaps", "both_shops", "INTEGER")):
        if col not in [r[1] for r in db.execute(f"PRAGMA table_info({table})")]:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    db.executescript(ACTIVITY_SCHEMA)
    db.execute("CREATE TABLE IF NOT EXISTS money_copied (at TEXT NOT NULL)")   # (the copy below: once)
    first = main is not None and db.execute("SELECT 1 FROM money_copied").fetchone() is None
    if first:
        db.execute(f"INSERT INTO money_copied (at) VALUES ({UTC_NOW})")
    if first and not any(db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in MONEY_TABLES):
        for t in MONEY_TABLES:
            try:
                rows = main.execute(f"SELECT * FROM {t}").fetchall()
            except sqlite3.OperationalError:
                continue
            if rows:
                cols = [d[0] for d in main.execute(f"SELECT * FROM {t} LIMIT 0").description]
                db.executemany(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows)
    db.commit()
    return db


# ---------- who was doing what, when: how many scrapers there were at any time, for backtests (owner, 2026-10-17); shops
# and swaps only of the old money accounts (money_swap.py), none of today's buyers/sellers (traders.py) ----------
# activity: one row per stretch of one thing done without a break.
#   kind 'account' (a money account, from its heartbeats, source 'beat'): activity 'scraping' (role buyer: scraping and
#     buying), 'shop_open' (detail: its store's channel/room/floor), 'shop_setup' (a shop without its store open yet:
#     searching, opening, listing; detail: its note), 'swap' (detail: the note), or the role as sent.
#   kind 'machine' (any PC that uploads scans, money account or data scraper, source 'scans'): activity 'scraping',
#     from the scans' own times (scanned_at), not their arrival.
#   started_at / last_at: UTC 'YYYY-MM-DDTHH:MM:SSZ'; a stretch ends at last_at. A new row starts when the activity or
#   its detail changes, or after a break longer than the gap (heartbeats ACTIVITY_BEAT_GAP_S, scans ACTIVITY_SCAN_GAP_S):
#   so a stopped PC shows as no row, never as a guess.
#   Backfilled once from what was kept before this table (sources 'backfill:scans', 'backfill:money_shop' (an account
#   on the shop list, its store open or not: activity 'shop'), 'backfill:swaps'), so the earlier data has a reference too.
# GET /api/activity?since=&until= -> the rows overlapping the window and the timeline: the stretches of time with the
# same set of scrapers and shops (counts and names), gaps included.
ACTIVITY_SCHEMA = """
    CREATE TABLE IF NOT EXISTS activity (
        id INTEGER PRIMARY KEY, who TEXT NOT NULL, kind TEXT NOT NULL, machine TEXT, activity TEXT NOT NULL,
        detail TEXT, started_at TEXT NOT NULL, last_at TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS activity_who ON activity (who, kind, source, id);
    CREATE INDEX IF NOT EXISTS activity_time ON activity (last_at, started_at);
    CREATE TABLE IF NOT EXISTS activity_meta (key TEXT PRIMARY KEY, value TEXT);
"""
ACTIVITY_BEAT_GAP_S = 180    # heartbeats come every ~30 s (a background thread on each PC): a longer break = stopped
ACTIVITY_SCAN_GAP_S = 900    # scans: a room takes ~6 s, a channel change ~5 s, a login a few min; longer = not scraping
_TS = "%Y-%m-%dT%H:%M:%SZ"


def _utc(ts):
    """A time as UTC 'YYYY-MM-DDTHH:MM:SSZ' (from an ISO string with or without an offset; naive = UTC), or None."""
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime(_TS)


def _secs(a, b):
    return (datetime.strptime(b, _TS) - datetime.strptime(a, _TS)).total_seconds()


def beat_activity(role, note):
    """(activity, detail) of a heartbeat."""
    note = str(note or "")
    if role == "shop":
        m = re.search(r"channel (\d+) room (\d+)(?: floor (\w+))?", note)
        if note.startswith("store open") and m:
            return "shop_open", f"ch{m.group(1)} r{m.group(2)}" + (f" {m.group(3)}" if m.group(3) else "")
        return "shop_setup", note[:120] or None
    if role == "swap":
        return "swap", note[:120] or None
    if role == "buyer":
        return "scraping", None
    return str(role or "unknown"), note[:120] or None


def record_activity(db, who, kind, machine, activity, detail, at, source, gap_s):
    """One sighting of who doing activity at `at` (UTC _TS): the latest stretch of who (of this source) extended if it's
    the same activity and detail within gap_s; else a new stretch. A sighting older than that stretch (a late upload) is
    kept only if no stretch of who covers it (a stretch of its own). Call with money_lock held; no commit."""
    if at is None:
        return
    row = db.execute("SELECT id, activity, detail, started_at, last_at FROM activity WHERE who = ? AND kind = ? AND "
                     "source = ? ORDER BY id DESC LIMIT 1", (who, kind, source)).fetchone()
    if row is not None and at < row[4]:
        if at >= row[3] or db.execute("SELECT 1 FROM activity WHERE who = ? AND kind = ? AND source = ? AND "
                                      "started_at <= ? AND last_at >= ? LIMIT 1", (who, kind, source, at, at)).fetchone():
            return
    elif row is not None and row[1] == activity and (row[2] or "") == (detail or "") and _secs(row[4], at) <= gap_s:
        db.execute("UPDATE activity SET last_at = ?, n = n + 1 WHERE id = ?", (at, row[0]))
        return
    db.execute("INSERT INTO activity (who, kind, machine, activity, detail, started_at, last_at, n, source) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)", (who, kind, machine, activity, detail, at, at, source))


def backfill_activity():
    """The backfill told of above ACTIVITY_SCHEMA: once (activity_meta 'backfilled'), in the background at start."""
    try:
        with money_lock:
            if MONEY.execute("SELECT 1 FROM activity_meta WHERE key = 'backfilled'").fetchone():
                return
            first = MONEY.execute("SELECT MIN(started_at) FROM activity WHERE source IN ('beat', 'scans')").fetchone()[0]
        until = first or datetime.now(timezone.utc).strftime(_TS)   # (only before the live rows began)
        db = _central_ro()
        try:
            scans = db.execute("SELECT machine, scanned_at FROM scans WHERE machine IS NOT NULL AND scanned_at IS NOT "
                               "NULL ORDER BY machine, scanned_at").fetchall()
        finally:
            db.close()
        spans, cur = [], None   # (machine, start, last, n)
        for machine, ts in scans:
            at = _utc(ts)
            if at is None or at >= until:
                continue
            if cur and cur[0] == machine and _secs(cur[2], at) <= ACTIVITY_SCAN_GAP_S:
                cur = (machine, cur[1], at, cur[3] + 1)
            else:
                if cur:
                    spans.append(cur)
                cur = (machine, at, at, 1)
        if cur:
            spans.append(cur)
        with money_lock:
            MONEY.executemany("INSERT INTO activity (who, kind, machine, activity, detail, started_at, last_at, n, source) "
                              "VALUES (?, 'machine', ?, 'scraping', NULL, ?, ?, ?, 'backfill:scans')",
                              [(m, m, a, b, n) for m, a, b, n in spans])
            shop_rows = MONEY.execute("SELECT at, account, shops FROM money_shop ORDER BY id").fetchall()
            now = datetime.now(timezone.utc).strftime(_TS)
            out = []
            for i, (at, account, shops) in enumerate(shop_rows):
                start, end = _utc(at), _utc(shop_rows[i + 1][0]) if i + 1 < len(shop_rows) else now
                if start is None or end is None or start >= until:
                    continue
                end = min(end, until)
                try:
                    names = list(json.loads(shops)) if shops else ([account] if account else [])
                except ValueError:
                    names = [account] if account else []
                out += [(a, start, end) for a in names]
            MONEY.executemany("INSERT INTO activity (who, kind, machine, activity, detail, started_at, last_at, n, source) "
                              "VALUES (?, 'account', NULL, 'shop', 'on the shop list (store open or not)', ?, ?, 1, "
                              "'backfill:money_shop')", out)
            sw = MONEY.execute("SELECT id, receiver, giver, created_at, COALESCE(done_at, created_at), status FROM swaps "
                               "ORDER BY id").fetchall()
            rows = []
            for sid, rec, giv, c0, d0, status in sw:
                a, b = _utc(c0), _utc(d0)
                if a is None or a >= until:
                    continue
                for who in (rec, giv):
                    rows.append((who, f"swap {sid} ({status})", a, min(b or a, until)))
            MONEY.executemany("INSERT INTO activity (who, kind, machine, activity, detail, started_at, last_at, n, source) "
                              "VALUES (?, 'account', NULL, 'swap', ?, ?, ?, 1, 'backfill:swaps')", rows)
            MONEY.execute("INSERT OR REPLACE INTO activity_meta (key, value) VALUES ('backfilled', ?)",
                          (f"{now}: {len(spans)} scan stretches, {len(out)} shop-list stretches, {len(rows)} swap rows; "
                           f"before {until}",))
            MONEY.commit()
        print(f"activity backfilled: {len(spans)} scan stretches, {len(out)} shop-list stretches, {len(rows)} swap rows",
              flush=True)
    except Exception as e:   # noqa: BLE001  (a record only: the server runs on)
        print(f"activity backfill failed: {type(e).__name__}: {e}", flush=True)


def activity_view(db, since=None, until=None):
    """{"rows": the activity rows overlapping [since, until], "timeline": the stretches of time with the same set of
    who-is-doing-what (scraping accounts, scraping machines, open shops, shops being set up, swaps), each with counts}.
    since/until: ISO times (default: the last 24 h, now)."""
    until = _utc(until) or datetime.now(timezone.utc).strftime(_TS)
    since = _utc(since) or (datetime.strptime(until, _TS) - timedelta(hours=24)).strftime(_TS)
    cols = ("id", "who", "kind", "machine", "activity", "detail", "started_at", "last_at", "n", "source")
    rows = [dict(zip(cols, r)) for r in db.execute(
        f"SELECT {', '.join(cols)} FROM activity WHERE last_at >= ? AND started_at <= ? ORDER BY started_at, id",
        (since, until))]
    edges = sorted({since, until} | {max(since, r["started_at"]) for r in rows} |
                   {min(until, r["last_at"]) for r in rows})
    timeline = []
    for a, b in zip(edges, edges[1:]):
        live = [r for r in rows if r["started_at"] <= a and r["last_at"] >= b]
        pick = lambda kind, act: sorted({r["who"] for r in live if r["kind"] == kind and r["activity"] == act})
        seg = {"from": a, "to": b, "seconds": int(_secs(a, b)),
               "scraping_accounts": pick("account", "scraping"), "scraping_machines": pick("machine", "scraping"),
               "shops_open": sorted({f"{r['who']} {r['detail']}" for r in live if r["activity"] == "shop_open"}),
               "shops_setup": pick("account", "shop_setup"), "shops_listed": pick("account", "shop"),
               "swaps": pick("account", "swap")}
        seg["n_scrapers"] = len(seg["scraping_machines"]) or len(seg["scraping_accounts"])
        seg["n_shops_open"] = len(seg["shops_open"])
        if timeline and all(timeline[-1][k] == seg[k] for k in seg if k not in ("from", "to", "seconds")):
            timeline[-1]["to"], timeline[-1]["seconds"] = b, timeline[-1]["seconds"] + seg["seconds"]
        else:
            timeline.append(seg)
    return {"since": since, "until": until, "rows": rows, "timeline": timeline}


PCS_PAGE = os.path.join(review_server.CODE, "review", "pcs.html")
_PCS = [0.0, None]   # (when made, the view): made at most once a minute, whoever asks (the page asks every 2 min)
_PCS_LOCK = threading.Lock()   # (one remake at a time)


def _mask(text):
    """A log line for the public page: e-mail addresses and the last two numbers of IP addresses left out."""
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "…@…", str(text))
    return re.sub(r"\b(\d{1,3}\.\d{1,3})\.\d{1,3}\.\d{1,3}\b", r"\1.x.x", text)[:160]


# Each machine's name on the PCs tab, the owner's choice (2026-11-28). "-buyer": a buyer/seller, listed first. home-1, home-2,
# work-1 and mini-N are the PCs; a PC's displays are told apart by a letter or a number, a Mini's mini-N, mini-N.1, mini-N.2,
# ... (owner, 2026-12-12): a new one takes the next free K, or a gone display's name (mini-9-9). A machine name itself has
# no dot: the server refuses one (_machine), every upload a 400. The Minis' and WORK's display numbers: beside MINI_ROTATIONS.
PC_NAMES = {
    "linux4": "home-1.1-buyer", "linux": "home-1-B", "linux2": "home-1-C",
    "linux9": "home-1-E",   # (HOME-1's :9)
    "linux-D": "home-1-D",   # (HOME-1's :7 since 2026-12-24, built anew after linux7's account was blocked)
    "linux7": "home-1-D",
    "Linux-A": "mini-1", "linux-B-6": "mini-2",
    "linux-home-2": "home-2-A", "linux-home-2-B": "home-2-B", "linux-home-2-C": "home-2-C", "linux-home-2-D": "home-2.1-buyer",
    "linux-home-2-E": "home-2.2-buyer",
    "linux-F": "home-1-F", "linux-G": "home-1-G", "linux-home-2-H": "home-2.3-buyer",   # (HOME-1's :10 and :11, HOME-2's :11)
    "linux-home-2-J": "home-2-E", "linux-home-2-K": "home-2-F",   # (HOME-2's :12 and :13)
    "linux-home-2-F": "home-2-C", "linux-home-2-G": "home-2-D",   # (HOME-2's :7 and :10)
    "richard-linux-8": "work-1.2", "richard-linux-6": "work-1.1.1", "richard-linux-5": "work-1.1",
    "mini-5-6": "mini-5.1", "mini-4-8": "mini-4.1", "mini-7-5": "mini-7", "mini-3-5": "mini-3",
    "mini-5-8": "mini-5",   # (the machine "mini-5" is another, older display's, in PCS_RETIRED)
    "mini-4-9": "mini-4.2", "mini-4-10": "mini-4.3", "mini-8-6": "mini-8.1", "mini-8-5": "mini-8", "mini-8-7": "mini-8.2",
    "mini-6-2": "mini-6.1", "mini-10-6": "mini-10.1", "mini-9-6": "mini-9.1",
    "mini-9-9": "mini-9", "mini-9-5": "mini-9",   # (mini-9-5: Mini-9's :5 before mini-9-9, its account blocked)
    "mini-1-12": "mini-1.3", "mini-1-13": "mini-1.4", "mini-3-6": "mini-3.1", "mini-3-7": "mini-3.2", "mini-7-6": "mini-7.1",
    "mini-5-10": "mini-5.3", "mini-5-14": "mini-5.7", "mini-7-8": "mini-7.3", "mini-10-12": "mini-10.4",
    "mini-5-11": "mini-5.4", "mini-5-12": "mini-5.5", "linux-B-7": "mini-2.1",
    "mini-2-8": "mini-2.2", "mini-2-9": "mini-2.3", "mini-2-11": "mini-2.4", "mini-2-19": "mini-2.8", "mini-2-20": "mini-2.9",
    "mini-2-21": "mini-2.10", "mini-4-11": "mini-4.4", "mini-6-6": "mini-6.2", "mini-8-8": "mini-8.3", "mini-9-7": "mini-9.2",
    "mini-9-8": "mini-9.3", "mini-3-9": "mini-3.4", "mini-3-10": "mini-3.5", "mini-10-10": "mini-10.3",
    "mini-6-1-buyer": "mini-6.1-buyer"}
# Machines left off the PCs tab: displays no longer used, their logs and data kept. Not one that only rests: a PC's displays
# take turns, and all of them stay on the tab (owner, 2026-12-05). In brackets why it went or who said so, and its tab name if
# that was neither the machine's own nor in PC_NAMES. "blocked": its account, by Nexon (the times: BLOCKED_FIRST and the table
# blocked_displays).
PCS_RETIRED = {"linux3", "richard-linux", "linux-B", "mini-5", "mini-4",   # (linux3, which was home-1-D, and richard-linux: no
               #   longer used, owner 2026-11-28; linux-B: mini-2, its account stopped by Google's recovery-phone checks; mini-5
               #   and mini-4: blocked)
               "mini-1-9", "mini-1-11", "mini-2-14", "mini-2-15", "mini-5-13", "mini-3-8", "mini-7-7", "mini-10-11",   # (mini-1.1,
               #   mini-1.2, mini-2.5, mini-2.6, mini-5.6, mini-3.3, mini-7.2, mini-10.2: defunct, owner 2026-12-22)
               "linux-B-6",   # (blocked)
               "richard-linux-7",   # (work-1.2 before richard-linux-8: blocked 2026-12-26)
               "mini-2-17",   # (mini-2.7: its account dead at Google's sign-in)
               "mini-3-6",   # (blocked)
               "mini-1-10",   # (mini-1.2: deleted the day it was built, 2026-12-22, before its sign-in)
               "mini-1-8", "mini-1-6", "mini-1-7",   # (mini-1.2, mini-1.1, mini-1.2: blocked)
               "mini-10-9",   # (mini-10.2: blocked)
               "mini-10-5",   # (mini-10.3: an account that didn't work)
               "mini-10-8", "mini-10-7",   # (mini-10.3: blocked; mini-10.2: deleted 2026-12-17)
               "mini-10",   # (its account retired; owner, 2026-12-13)
               "mini-4-8",   # (blocked)
               "mini-5-6", "linux-home-2-C", "mini-6-1-buyer",   # (owner, 2026-12-03 and 12-05)
               "mini-5-8",   # (blocked)
               "linux4", "mini-3-5", "linux-home-2", "linux-home-2-B",   # (owner, 2026-12-07; the last two's accounts moved to
               #   linux-F and linux-G)
               "mini-5-10",   # (its account retired; owner, 2026-12-10)
               "linux-B-7", "mini-2-11", "mini-2-12", "mini-2-13",   # (linux-B-7: blocked; all four deleted 2026-12-21)
               "mini-9-7",   # (built anew as mini-9-8)
               "mini-2-10",   # (mini-2.4: an account that didn't work, never signed in)
               "mini-2-9", "mini-2-8", "mini-8-5"}   # (blocked)
PC_ACCOUNTS = os.path.join(ROOT, "pc_accounts.json")   # {machine: its Google account}, on the server only (not in git): for a
                                                     # PC whose log hasn't named its account (pc_accounts)
_ACCOUNTS = [0, {}]   # (the last pc_log id read for accounts, {machine: account})

# A PC waiting for the owner's own sign-in (owner, 2026-11-29): its log's last owner-wait line (Google's check or its address
# page, a page only the owner can finish; account_recover_mac) with nothing after it saying the game is back or a new run
# began. Shown as "signin", ahead of what else it looks like (_pcs_make's status).
SIGNIN_WAIT = ("ALERT google_verify", "; waiting for the owner", "only the owner can give", "the owner enters it",
               "Google asks for more")   # (not a new VPN exit's first "waiting for the owner": the runner tries itself
#                                            first and mostly signs in alone a minute later; only when it handed over)
SIGNIN_DONE = ("Room %", "%back in the game%", "%account fix: signed in%", "Started 20%", "%account fix: PLAY%",
               "%account fix: done%")
# Nexon's emailed sign-in code asked CODE_STOP (3) times in a row: the runner stops trying and waits (account_recover_mac
# _code_page). Shown as "code", ahead of "signin", blue (owner, 2026-12-24). Over as a sign-in wait is (SIGNIN_DONE).
CODE_WAIT = ("ALERT nexon_code",)
PCS_SIGNIN_S = 3 * 3600   # an owner wait older than this isn't shown as one (the runner's own wait gives up after 2 h)


def _line_open(db, machine, since_id, seen, done):
    """(at, line) of this PC's newest pc_log line, from since_id on, that is LIKE one of seen, with none after it LIKE one of
    done; else None."""
    row = db.execute("SELECT id, at, line FROM pc_log WHERE machine = ? AND id >= ? AND ("
                     + " OR ".join("line LIKE ?" for _ in seen) + ") ORDER BY id DESC LIMIT 1",
                     (machine, since_id, *seen)).fetchone()
    if row is None:
        return None
    over = db.execute("SELECT 1 FROM pc_log WHERE machine = ? AND id > ? AND ("
                      + " OR ".join("line LIKE ?" for _ in done) + ") LIMIT 1", (machine, row[0], *done)).fetchone()
    return None if over else row[1:]


def pc_signin_wait(db, machine, since_id, waits=SIGNIN_WAIT):
    """(when, its line masked) of this PC's owner wait still open (pc_log from since_id on), or None. waits: CODE_WAIT for
    Nexon's emailed code."""
    row = _line_open(db, machine, since_id, [f"%{w}%" for w in waits], SIGNIN_DONE)
    return row and (row[0], _mask(row[1]))


# A PC waiting out the game's maintenance (owner, 2026-12-17): its log's last maintenance line (the launcher's own words,
# account_recover_mac.play; the login's wait after them, login.ensure_in_game; not the game's popup, which a banned IP or a
# bad connection shows too) with nothing after it saying it's in the game. A new run of the runner doesn't end it: its
# launcher says so again a minute later. The whole phrases, as a shop's title in the log may name a maintenance too.
MAINT_SEEN = ("%(the game is down for maintenance): trying again at%", "%(the game is down for maintenance): waiting%",
              "%the game is under maintenance (the launcher%")
MAINT_DONE = ("Room %", "%login: back in the game%", "%login: in the game after%")
PCS_MAINT_S = 75 * 60   # a maintenance line older than this isn't shown: the runner writes one each round, ~30 min apart


def _maint_next(at, line):
    """When the PC tries to get in again, from its login's own line (login.ensure_in_game), or None: trying now. "trying
    again at 07:40": that minute next after the line (its clock's hour is the PC's, so only the minute is taken); a runner
    from before 2026-12-17: 30 min after it."""
    t = datetime.fromisoformat(at.replace("Z", "+00:00"))
    m = re.search(r"trying again at \d{1,2}:(\d\d)", line)
    if m:
        n = (t - timedelta(minutes=1)).replace(minute=int(m.group(1)), second=0, microsecond=0)
        return (n if n >= t - timedelta(minutes=1) else n + timedelta(hours=1)).strftime(_TS)
    return (t + timedelta(minutes=30)).strftime(_TS) if "waiting 30 min" in line else None


def pc_maintenance(db, machine, since_id):
    """(when this PC last saw the game under maintenance, when it tries again or None: trying now) from pc_log's lines
    since_id on, not in the game since; or None."""
    row = _line_open(db, machine, since_id, MAINT_SEEN, MAINT_DONE)
    return row and (row[0], _maint_next(_utc(row[0]), row[1]))


def _resting(p, now):
    """True for a PC whose shift is over by the clock (a buyer/seller's, a Mini's 16 h one, its scraper set's)."""
    mine = p.get("shift") if p.get("trader") else p.get("rotation")
    if mine:
        return not mine["on"]
    return not p.get("trader") and p.get("set") in (1, 2) and p["set"] != scraper_shift(now)[0]


PCS_SCRAPING_S = 300   # a room read this recently: scraping; else the tab shows it as not scraping (owner, 2026-12-06)
PCS_IDLE_S = 300   # a live buyer/seller in its store or the FM with no move this long: idle, its own colour (owner, 2026-12-07)


def pc_accounts(db):
    """{machine: its Google account}: the newest one its log names ("... with Google as X", "the account X"), read on
    from where the last call stopped; pc_accounts.json for the rest."""
    top = db.execute("SELECT max(id) FROM pc_log").fetchone()[0] or 0
    for machine, line in db.execute("SELECT machine, line FROM pc_log WHERE id > ? AND line LIKE '%@%' ORDER BY id",
                                    (_ACCOUNTS[0],)):
        m = re.search(r"(?:Google as|the account) ([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", line)
        if m:
            _ACCOUNTS[1][machine] = m.group(1)
    _ACCOUNTS[0] = top
    try:
        with open(PC_ACCOUNTS, encoding="utf-8") as f:
            fixed = json.load(f)
    except (OSError, ValueError):
        fixed = {}
    got = {**fixed, **_ACCOUNTS[1]}
    if got != fixed:   # (kept: a PC's log is trimmed, and a restart reads only what's left of it)
        try:
            with open(PC_ACCOUNTS + ".new", "w", encoding="utf-8") as f:
                json.dump(got, f, indent=1)
            os.replace(PC_ACCOUNTS + ".new", PC_ACCOUNTS)
        except OSError:
            pass
    return got


def _first_since(db, table, col, ts, slack=5000):
    """An id at or before the first row of table whose col is at or after ts: a binary search on its ids (rows come
    about in time order; PCs upload late, so slack ids earlier), instead of reading every row's time."""
    lo, hi = db.execute(f"SELECT (SELECT min(id) FROM {table}), (SELECT max(id) FROM {table})").fetchone()
    if lo is None:
        return 0
    while lo < hi:
        mid = (lo + hi) // 2
        row = db.execute(f"SELECT julianday({col}) >= julianday(?) FROM {table} WHERE id >= ? ORDER BY id LIMIT 1",
                         (ts, mid)).fetchone()
        lo, hi = (lo, mid) if row and row[0] else (mid + 1, hi)
    return max(0, lo - slack)


def pcs_view():
    """The PCs tab's view (_pcs_make): the last copy at once, made again in the background when it's over a minute old (a cold
    read of the tables takes seconds)."""
    if _PCS[1] is None:   # (one first build, the others wait for it: after a deploy on 2026-12-05 every page load ran its
        with _PCS_LOCK:   #  own, 28 at once, and the tab was blank 6 min)
            if _PCS[1] is None:
                _pcs_make()
        return _PCS[1]
    if time.time() - _PCS[0] >= 60 and _PCS_LOCK.acquire(blocking=False):
        def again():
            try:
                _pcs_make()
            finally:
                _PCS_LOCK.release()
        threading.Thread(target=again, daemon=True).start()
    return _PCS[1]


COVERAGE_H = 1   # how far back /api/coverage reads the rooms' fresh visits: 3 days of them was ~150k crawls of ~1 KB a call
#                  (room visits are kept LIVE_KEEP_H only). Since 2026-12-13 only tools/staleness.py asks for it


def fresh_rooms(db, days=COVERAGE_H / 24):
    """[(channel, room, last fresh visit as UTC 'Z' time, None)]: every room's last finished visit in the last `days`
    that left it fresh (channel_age.fresh_sql: most of its shops read; finished crawls only, one that failed part-way
    doesn't make its room fresh) and wasn't on another channel. /api/coverage and the PCs tab both read
    this. (Times compared as times and sent in UTC: the PCs store them with their own offset.)"""
    # (from the window's first crawl by its id: the crawls have no index by start, and the whole table, 200+ MB, would be
    #  read each time)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return db.execute(
        "SELECT c.channel, c.room, strftime('%Y-%m-%dT%H:%M:%SZ', MAX(julianday(c.finished_at))), NULL "
        "FROM crawls c WHERE c.id >= ? AND c.channel IS NOT NULL AND c.room IS NOT NULL AND " + channel_age.fresh_sql("c") + " "
        "AND COALESCE(c.channel_confirmed, 1) != 0 "          # (a crawl known to be on another channel)
        "AND julianday(c.started_at) >= julianday('now') - ? GROUP BY c.channel, c.room",
        (_first_since(db, "crawls", "started_at", since), days)).fetchall()


# The uptime dots, saved instead of worked out again from 3 days of rows (owner, 2026-12-06): a dot is a PC's 5-minute slot
# with a shop read in it (a buyer/seller: any line of its log), added every PCS_DOTS_EVERY_S from the rows since the last
# update; the tab reads them.
PCS_DOT_S = 300
PCS_DOTS_DAYS = 3
PCS_DOTS_EVERY_S = 3 * 3600
_DOTS_AT = [0.0]


def pc_dots_update(force=False):
    """The new dots into ops.db's pc_dots, those older than PCS_DOTS_DAYS dropped. A scraper's aren't its log lines: the log
    keeps a PC's last PC_LOG_KEEP, about 2 hours of a scraper's; its shop reads are kept for good."""
    if not force and time.time() - _DOTS_AT[0] < PCS_DOTS_EVERY_S:
        return 0
    _DOTS_AT[0] = time.time()
    db = _central_ro()
    try:
        with ops_lock:
            odb = ops()
            odb.executescript("CREATE TABLE IF NOT EXISTS pc_dots (machine TEXT, slot INTEGER, PRIMARY KEY (machine, slot)) "
                              "WITHOUT ROWID; CREATE TABLE IF NOT EXISTS pc_dots_read (last_id INTEGER); "
                              "CREATE TABLE IF NOT EXISTS pc_dots_scans (last_id INTEGER)")
            last = {t: odb.execute(f"SELECT max(last_id) FROM {t}").fetchone()[0] for t in ("pc_dots_read", "pc_dots_scans")}
            traders = sorted({r[0] for r in odb.execute("SELECT DISTINCT machine FROM traders WHERE machine IS NOT NULL")})
        since = (datetime.now(timezone.utc) - timedelta(days=PCS_DOTS_DAYS)).strftime(_TS)
        dots, top = [], {}
        for tbl, col, table, where, args in (("pc_dots_scans", "scanned_at", "scans", "machine IS NOT NULL", ()),
                                             ("pc_dots_read", "at", "pc_log", f"machine IN ({','.join('?' * len(traders)) or 'NULL'})", traders)):
            start = last[tbl] if last[tbl] is not None else _first_since(db, table, col, since)
            top[tbl] = db.execute(f"SELECT max(id) FROM {table}").fetchone()[0] or 0
            dots += db.execute(f"SELECT DISTINCT machine, CAST(strftime('%s', {col}) AS INTEGER) / {PCS_DOT_S} FROM {table} "
                               f"WHERE id > ? AND id <= ? AND {where}", (start, top[tbl], *args)).fetchall()
    finally:
        db.close()
    with ops_lock:
        odb = ops()
        odb.executemany("INSERT OR IGNORE INTO pc_dots VALUES (?, ?)", [d for d in dots if d[1] is not None])
        odb.execute("DELETE FROM pc_dots WHERE slot < ?", ((time.time() - PCS_DOTS_DAYS * 86400) // PCS_DOT_S,))
        for tbl, n in top.items():
            odb.execute(f"DELETE FROM {tbl}")
            odb.execute(f"INSERT INTO {tbl} VALUES (?)", (n,))
        odb.commit()
    return len(dots)


def pc_dot_spans(odb):
    """{machine: [[from, to], ...]} epoch seconds, the saved dots joined where they touch (the page's uptime grid)."""
    out = {}
    try:
        rows = odb.execute("SELECT machine, slot FROM pc_dots ORDER BY machine, slot").fetchall()
    except sqlite3.OperationalError:   # (no dots saved yet)
        return out
    for machine, slot in rows:
        spans = out.setdefault(machine, [])
        a = slot * PCS_DOT_S
        if spans and spans[-1][1] == a:
            spans[-1][1] = a + PCS_DOT_S
        else:
            spans.append([a, a + PCS_DOT_S])
    return out


def mini_of(name):
    """The Mini PC a display's PCs-tab name belongs to ("mini-1.2" -> "mini-1"); None: not a Mini's scraper (a buyer/seller,
    WORK, a HOME PC). The Minis' scrapers have a band for each 16 h set on the tab (owner, 2026-12-12), WORK's among them."""
    m = re.fullmatch(r"(mini-\d+)(\.\d+)?", name or "")
    return m and m.group(1)


PCS_ROOMS_H = 3   # the PCs tab counts the rooms read in this many hours


def _pcs_make():
    """The PCs view: each PC heard from in the last 7 days, its name and account; a scraper's last room read (scraping when
    under PCS_SCRAPING_S); a buyer/seller's state (in its store, on the way to an order, waiting in the FM), its last order
    done and how long its store has been up; a PC waiting for the owner's sign-in; the saved uptime dots. No big table is
    read whole but pc_log: its index each time, all of it once after a start (pc_accounts)."""
    now = datetime.now(timezone.utc)
    week = (now - timedelta(days=7)).strftime(_TS)
    blocked = blocked_displays()
    db = _central_ro()
    odb = _ops_ro()
    try:
        pcs = {}
        for machine, last_id in db.execute("SELECT machine, max(id) FROM pc_log GROUP BY machine").fetchall():
            at = db.execute("SELECT at FROM pc_log WHERE id = ?", (last_id,)).fetchone()[0]
            if at >= week and machine not in PCS_RETIRED and machine not in blocked:
                name = PC_NAMES.get(machine, machine)
                rot = rotation_shift(machine, now)
                # (a PC on the Minis' 16 h shifts that isn't a Mini, WORK, in their bands too: owner, 2026-12-20)
                mini = mini_of(name) or next((pc for pc, ms in MINI_ROTATIONS.items() if machine in ms), None)
                pcs[machine] = {"machine": machine, "name": name, "log_at": at, "room_at": None, "set": scraper_set(machine),
                                "mini": mini, "slot": mini_slot(machine) if mini else None,
                                "rotation": rot and {"on": rot["on"], "until": rot["until"].strftime(_TS), "slot": rot["slot"]}}
        accounts = pc_accounts(db)
        for p in pcs.values():
            p["account"] = accounts.get(p["machine"])
        traders = {}
        try:
            for account, machine, store_open, store_since, at, setup, moved_at in odb.execute(
                    "SELECT account, machine, store_open, store_since, at, setup, moved_at FROM traders "
                    "WHERE julianday(at) >= julianday('now') - 1"):
                traders[machine] = (account, store_open, store_since, at, setup, moved_at)
            busy = {r[0] for r in odb.execute("SELECT DISTINCT claimed_by FROM buy_orders WHERE status = 'claimed'")}
            last_order = dict(odb.execute("SELECT claimed_by, max(done_at) FROM buy_orders WHERE status = 'done' "
                                          "AND result LIKE 'bought%' GROUP BY claimed_by"))
            last_trip = dict(odb.execute("SELECT claimed_by, max(done_at) FROM buy_orders WHERE status = 'done' "
                                         "GROUP BY claimed_by"))   # (bought or not: a trip is a move)
        except sqlite3.OperationalError:   # (ops.db can't be read now)
            busy, last_order, last_trip = set(), {}, {}
        recent = _first_since(db, "pc_log", "at", (now - timedelta(hours=3)).strftime(_TS))
        for machine, p in pcs.items():
            if machine in traders:
                account, store_open, store_since, at, setup, moved_at = traders[machine]
                p["trader"] = account
                shift = trade_shift(account, now)   # (its shift: when it logs out, or in, and its hours of every day)
                p["shift"] = shift and {"on": shift["on"], "until": shift["until"].strftime(_TS), "stage": shift["stage"],
                                        "alone": shift["alone"],   # (its lone hour, buying only: OWNER_DECISIONS 304)
                                        "hours": [[t.strftime(_TS) for t in span] for span in trade_hours(account, now)]}
                # (down once its beats stop (TRADER_LIVE_S); idle: in its store or the FM with no move for PCS_IDLE_S;
                #  owner, 2026-12-07)
                moved = max((_utc(t) for t in (moved_at, last_trip.get(machine)) if t), default=None)
                live = _secs(_utc(at), now.strftime(_TS)) <= TRADER_LIVE_S
                p["state"] = ("down" if not live else "order" if machine in busy else
                              "setup" if setup and not store_open else "store" if store_open else "fm")
                if p["state"] in ("store", "fm") and moved and _secs(moved, now.strftime(_TS)) >= PCS_IDLE_S:
                    p["state"] += "_idle"
                p["moved_at"], p["beat_at"] = moved, _utc(at)
                p["store_since"] = store_since if store_open and live else None
                p["order_at"] = _utc(last_order.get(machine))
            else:   # (a scraper: its newest room read, from its own log; the index walks back from its last line)
                r = db.execute("SELECT at FROM pc_log WHERE machine = ? AND id >= ? AND line LIKE 'Room %' ORDER BY id DESC "
                               "LIMIT 1", (machine, recent)).fetchone()
                p["room_at"] = r and r[0]
        # (a scraper's finished room visits in the last hour and the channel it holds; owner, 2026-12-06)
        hour = _first_since(db, "crawls", "started_at", (now - timedelta(hours=1)).strftime(_TS))
        rooms_1h = dict(db.execute("SELECT machine, COUNT(*) FROM crawls WHERE id >= ? AND finished_at IS NOT NULL AND "
                                   "julianday(started_at) >= julianday('now') - 1 / 24.0 GROUP BY machine", (hour,)))
        channel = {m: ch for ch, m, _ in live_claims(odb)}
        for machine, p in pcs.items():
            if machine not in traders:
                p["rooms_1h"], p["channel"] = rooms_1h.get(machine, 0), channel.get(machine)
        read = sorted(fresh_rooms(db, PCS_ROOMS_H / 24), key=lambda r: r[2])   # (oldest first)
        rooms = {"hours": PCS_ROOMS_H, "n": len(read)}
        # The most and the median stale channel, by the channel queue's own stamps (owner, 2026-12-06): the start of a channel's
        # last pass (channel_line), or of the pass on now for one a PC holds; "most" is the stalest free one
        held = {ch for ch, _, _ in live_claims(odb)}
        stamp = dict(odb.execute("SELECT channel, taken_at FROM channel_line"))
        stamp.update((ch, at) for ch, at in odb.execute("SELECT channel, claimed_at FROM channel_claims") if ch in held)
        free = sorted((at, ch) for ch, at in stamp.items() if ch not in held)
        if stamp:
            rooms.update(channels=len(stamp), median_at=sorted(stamp.values())[len(stamp) // 2])
        if free:
            rooms.update(most_at=free[0][0], most=f"channel {free[0][1]}")
        waits_from = _first_since(db, "pc_log", "at", (now - timedelta(seconds=PCS_SIGNIN_S)).strftime(_TS))
        for machine, p in pcs.items():
            p["signin_at"], p["signin_line"] = pc_signin_wait(db, machine, waits_from) or (None, None)
            p["code_at"], p["code_line"] = pc_signin_wait(db, machine, waits_from, CODE_WAIT) or (None, None)
            m = None if _resting(p, now) else pc_maintenance(db, machine, waits_from)   # (a resting one isn't trying)
            p["maint_at"], p["maint_next"] = m if m and _secs(_utc(m[0]), now.strftime(_TS)) < PCS_MAINT_S else (None, None)
        spans = pc_dot_spans(odb)
        gone = blocked_list(odb)
    finally:
        db.close()
        odb.close()
    for p in pcs.values():
        p["uptime"] = spans.get(p["machine"], [])
        p["follows"] = time.time() - SHIFT_ASKED.get(p["machine"], 0) < SHIFT_ASKED_S
        p["status"] = ("code" if p["code_at"] else "signin" if p["signin_at"] else "maint" if p["maint_at"] else p["state"] if p.get("trader")
                       else "scraping" if p["room_at"] and _secs(p["room_at"], now.strftime(_TS)) < PCS_SCRAPING_S else "off")
    order = {"code": 0, "signin": 0, "order": 1, "setup": 1, "store": 1, "store_idle": 1, "fm": 1, "fm_idle": 1, "down": 1,
             "maint": 2, "scraping": 2, "off": 3}   # (sign-ins, then the buyers/sellers, a closed one too: they stay together)
    turn, sched = trade_turn(now), trade_schedule()
    set_on, set_until = scraper_shift(now)
    trade_h = TRADE_SCHEDULES[sched]
    view = {"now": now.strftime(_TS), "scraping_s": PCS_SCRAPING_S, "idle_s": PCS_IDLE_S, "live_s": TRADER_LIVE_S,
            "dots_every_s": PCS_DOTS_EVERY_S, "rooms": rooms,
            "blocked": gone,   # (the list at the foot of the page: blocked_list)
            "shift": {"set": set_on, "until": set_until.strftime(_TS),
                      "auto": os.path.exists(SHIFTS_ON) or os.path.exists(SCRAPER_SHIFTS_ON)},
            # (the buyer/seller accounts' shifts and their next turn)
            "trade": turn and {"schedule": sched, "hours": trade_h, "rest_h": 3 * TRADE_STEP_H - trade_h, "every_h": TRADE_STEP_H,
                               "alone_h": 2 * TRADE_STEP_H - trade_h, "at": turn["at"].strftime(_TS),
                               "in": turn["in"], "out": turn["out"], "out_at": turn["out_at"].strftime(_TS)},
            "rotation": {"hours": 2 * ROTATION_H, "step_h": ROTATION_H, "on": sorted(mini_rotations_on() & set(MINI_ROTATIONS)),
                         "slots": [{"on": s["on"], "until": s["until"].strftime(_TS)}   # (each 16 h set by the clock)
                                   for s in (_two_of_three(j, ROTATION_H, now) for j in range(3))]},
            "pcs": sorted(pcs.values(), key=lambda p: (order[p["status"]], p["name"].lower()))}
    _PCS[:] = [time.time(), view]
    return view


SWAP_COOLDOWN_S = 3600   # owner (OWNER_DECISIONS 8): at least 1 hour between switches, counted from the last swap that
                         # closed (done, or failed for good); a live test's ("live test") swaps don't count or wait
SWAP_STALE_S = 30 * 60   # an open swap with no step from either side for this long is failed: both runners gone


def _cooldown_s(db):
    """Seconds until a new swap may start (0: now)."""
    row = db.execute("SELECT (julianday('now') - julianday(done_at)) * 86400.0 FROM swaps WHERE status != 'open' "
                     "AND done_at IS NOT NULL AND COALESCE(reason, '') != 'live test' ORDER BY id DESC LIMIT 1").fetchone()
    return 0 if row is None or row[0] is None else max(0, round(SWAP_COOLDOWN_S - row[0]))


def _expire_stale(db):
    """Fail the open swap if neither side has posted a step for SWAP_STALE_S (call with money_lock held)."""
    for (sid,) in db.execute("SELECT id FROM swaps WHERE status = 'open' AND (julianday('now') - julianday(MAX("
                             "created_at, COALESCE(receiver_at, created_at), COALESCE(giver_at, created_at)))) "
                             "* 86400.0 > ?", (SWAP_STALE_S,)).fetchall():
        db.execute(f"UPDATE swaps SET status = 'failed', result = ?, done_at = {UTC_NOW} WHERE id = ?",
                   (f"expired: no step from either side for {SWAP_STALE_S // 60} min", sid))
        _shop_follows_stock(db, sid)
    db.commit()


def _shops_now(db):
    """The current shops: {account: since} (owner, 2026-10-14: both accounts can be shops at once), from the latest
    money_shop row (an older row without shops: its account alone)."""
    row = db.execute("SELECT account, at, shops FROM money_shop ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return {}
    if row[2]:
        return json.loads(row[2])
    return {row[0]: row[1]} if row[0] else {}


def _set_shops(db, shops, why):
    """A new money_shop row: shops {account: since} (account: the first of them, for older clients)."""
    first = min(shops, key=lambda a: (shops[a], a)) if shops else None
    before = len(_shops_now(db))
    db.execute(f"INSERT INTO money_shop (account, at, why, shops) VALUES (?, {UTC_NOW}, ?, ?)",
               (first, why, json.dumps(shops)))
    if before >= 2 and len(shops) <= 1 and _max_shops(db) > 1:   # (back to one shop, it stays so: OWNER_DECISIONS 44)
        _set_max_shops(db, 1, f"back to {len(shops)} shop(s): {why}"[:300])
    if shops and _preshop_now(db)[0] is not None:   # (a shop now: the pre-shop's wait is over, whoever opened it)
        _set_preshop(db, None, f"a shop now ({', '.join(sorted(shops))}): {why}"[:300])


def _max_shops(db):
    """How many shops may stand: 1; 2 only on the owner's word (OWNER_DECISIONS 44)."""
    try:
        row = db.execute("SELECT n FROM money_maxshops ORDER BY id DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:   # (money.db can't be read now)
        return 1
    return int(row[0]) if row else 1


def _set_max_shops(db, n, why):
    db.execute(f"INSERT INTO money_maxshops (n, at, why) VALUES (?, {UTC_NOW}, ?)", (int(n), why))


def _preshop_now(db):
    """(the pre-shop account or None, since): the latest money_preshop row (OWNER_DECISIONS 43: three runners, no shop,
    the poorest at or under 100k holds the top 18 and takes the first store spot it sees while scraping)."""
    try:
        row = db.execute("SELECT account, at FROM money_preshop ORDER BY id DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:   # (money.db can't be read now)
        return None, None
    return (row[0], row[1]) if row else (None, None)


def _set_preshop(db, account, why):
    db.execute(f"INSERT INTO money_preshop (account, at, why) VALUES (?, {UTC_NOW}, ?)", (account, why))


def _now(db):
    return db.execute(f"SELECT {UTC_NOW}").fetchone()[0]


def _swap_row(db, where="", args=()):
    """The latest swap (as _swap) that `where` lets through, or None."""
    row = db.execute(f"SELECT {', '.join(SWAP_COLS)} FROM swaps {where} ORDER BY id DESC LIMIT 1", args).fetchone()
    return _swap(row) if row else None


def _shop_follows_stock(db, sid):
    """A failed swap whose giver had given everything: the receiver holds the stock now, and the shops follow as after a
    done swap (_shops_after; call with money_lock held). Failed earlier, the shops stay; what the receiver got is in its
    buy log round by round."""
    giver, both_shops, giver_step, receiver, info, reason = db.execute(
        "SELECT giver, both_shops, giver_step, receiver, info, reason FROM swaps WHERE id = ?", (sid,)).fetchone()
    if reason == "live test":
        return   # (a live test closed its swaps as failed: who is the shop is left to the owner)
    info = json.loads(info) if info else {}
    g = info.get("giver") or {}
    gave_all = re.match(r"^given \d+ all$", giver_step or "")
    if info.get("mode") in ("handover", "take") and g.get("receiver_came") is False:
        # (the receiver never got under the old store, which closed after its wait: the old shop is out, and the receiver
        # isn't one; it was made one once, a stopped account counted as a shop, 2026-10-16)
        if gave_all:
            cur = _shops_now(db)
            if cur.pop(giver, None) is not None:
                _set_shops(db, cur, f"swap {sid} (handover) failed: {giver}'s store closed, {receiver} never came")
        return
    manifest, given = g.get("manifest") or [], g.get("given") or []
    if gave_all or (manifest and len(given) >= len(manifest)):
        new = _shops_after(db, {"receiver": receiver, "giver": giver, "both_shops": both_shops}, info.get("mode"), info)
        if new is not None:
            _set_shops(db, new, f"swap {sid} failed after the giver gave everything")


def money_state(db):
    """{"now", "shop": the account holding the stock (None: none), "shop_at", "shop_why", "accounts": {account:
    {machine, role, mesos, note, at, age_s}}, "swap": the open swap or None, "last_swap": the latest swap,
    "cooldown_s": seconds until a new swap may start, "scraping": the machines scraping now (scraping_now)}."""
    shop = db.execute("SELECT account, at, why FROM money_shop ORDER BY id DESC LIMIT 1").fetchone()
    shops = _shops_now(db)
    accounts = {a: {"machine": m, "role": ro, "mesos": me, "note": n, "at": at, "age_s": round(age, 1)}
                for a, m, ro, me, n, at, age in db.execute(
                    "SELECT account, machine, role, mesos, note, at, (julianday('now') - julianday(at)) * 86400.0 "
                    "FROM money_accounts")}
    open_, last = _swap_row(db, "WHERE status = 'open'"), _swap_row(db)
    now = _now(db)
    pre, pre_at = _preshop_now(db)
    return {"now": now, "preshop": pre, "preshop_at": pre_at, "max_shops": _max_shops(db),
            "shop": shop[0] if shop else None, "shop_at": shop[1] if shop else None,
            "shop_why": shop[2] if shop else None, "accounts": accounts, "swap": open_,
            "last_swap": last, "cooldown_s": _cooldown_s(db),
            "shops": sorted(shops, key=lambda a: (shops[a], a)), "shops_at": shops, "worth": money_worth(accounts),
            "scraping": scraping_now()}


SCRAPING_S = 10 * 60   # a machine with a room crawl started this recently is scraping (money_swap.target_shops)


def scraping_now():
    """The machines of the latest 400 room crawls, if started in the last SCRAPING_S (sorted); None if it can't be read."""
    try:
        db = _central_ro()
        try:
            return sorted(m for (m,) in db.execute(
                "SELECT DISTINCT c.machine FROM crawls c "
                "WHERE c.id > (SELECT MAX(id) - 400 FROM crawls) AND julianday(c.started_at) >= julianday('now') - ? / 86400.0",
                (SCRAPING_S,)) if m)
        finally:
            db.close()
    except Exception:   # noqa: BLE001
        return None


_FEED_CACHE = {"mtime": None, "fair": {}}


def _feed_fair():
    """{item_id: what our store lists it at to begin with (pricing.store_fair)} from the published feed (cached until the
    file changes); {} without one."""
    return _feed_load()["fair"]


def _feed_load():
    """The published feed, read again only when its file changes: {"fair": {item_id: fair}, "rows": {item_id: row},
    "snapshot_ms"}; empty without one."""
    p = _feed_path()
    try:
        m = os.path.getmtime(p)
    except OSError:
        return {"fair": {}, "rows": {}, "snapshot_ms": None}
    if _FEED_CACHE["mtime"] != m:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        _FEED_CACHE["items"] = d["items"]
        _FEED_CACHE["rows"] = {int(r["item_id"]): r for r in d["items"] if r.get("item_id") is not None}
        _FEED_CACHE["fair"] = {i: float(pricing.store_fair(r) or 0.0) for i, r in _FEED_CACHE["rows"].items()}   # (our
        #  list price, the Buyers tab's and the stock's fair: owner, 2026-12-14, OWNER_DECISIONS 212)
        _FEED_CACHE["snapshot_ms"] = (d.get("meta") or {}).get("snapshot_ms")
        _FEED_CACHE["mtime"] = m
    return _FEED_CACHE


def with_prices(answer):
    """A claim's answer with its orders' items' rows of the published feed, "feed": {item_id: row}, and its
    "feed_snapshot_ms" (owner, 2026-12-06): the buyer checks the order, and the shop at the trip's end, on the price of
    now, not on its own copy, which an idle buyer pulls only as an order comes (order 1521, 2026-12-05: declined by 227
    mesos on a copy 17 min old). No feed here, or an error: the answer as it was (the buyer's own copy decides)."""
    try:
        f = _feed_load()
        rows = {str(o["item_id"]): f["rows"][int(o["item_id"])] for o in answer.get("orders") or []
                if o.get("item_id") is not None and int(o["item_id"]) in f["rows"]}
        if rows:
            answer.update(feed=rows, feed_snapshot_ms=f["snapshot_ms"])
    except Exception:   # noqa: BLE001  (the order goes out all the same)
        pass
    return answer


def money_worth(accounts):
    """Each money account's net worth and all together (owner, 2026-10-14): mesos = its heartbeat's (None: 0, flagged),
    stock = its machine's latest inventory record (store rows included) x our list price (_feed_fair). {"accounts": {A:
    {mesos, mesos_known, stock_value, stock_at, net_worth}}, "mesos", "stock_value", "net_worth", "listings"}; None if it
    can't be worked out."""
    try:
        fair = _feed_fair()
        db = _ops_ro()   # (the stock records live in ops.db)
        try:
            inv = {m: (t, json.loads(it)) for m, t, it in db.execute(
                "SELECT machine, taken_at, items FROM inventory i WHERE id = (SELECT MAX(id) FROM inventory j "
                "WHERE j.machine = i.machine AND (reason IS NULL OR reason NOT LIKE 'store rows%'))")}   # (a 'store rows' record: the store's list only)
        finally:
            db.close()
        out = {"accounts": {}}
        for a, v in accounts.items():
            taken, items = inv.get(v.get("machine"), (None, []))
            stock = sum(int(r.get("units") or 0) * fair.get(int(r["item_id"]), 0.0) for r in items
                        if r.get("item_id") is not None)
            mesos = v.get("mesos")
            out["accounts"][a] = {"mesos": int(mesos or 0), "mesos_known": mesos is not None,
                                  "stock_value": round(stock), "stock_at": taken,
                                  "net_worth": round(stock + int(mesos or 0))}
        for k in ("mesos", "stock_value", "net_worth"):
            out[k] = sum(x[k] for x in out["accounts"].values())
        try:   # the listings the stocks make together (money_swap.target_shops: enough for two shops?), store rows too;
            # None if the feed's items can't be read
            feed_items = _FEED_CACHE.get("items") or []   # (read with the fair above)
            rows = [[dict(r, where=None) for r in inv.get(v.get("machine"), (None, []))[1]] for v in accounts.values()]
            out["listings"] = (listable_count(rows[0], sum(rows[1:], []), feed_items)
                               if feed_items and len(rows) >= 2 else None)
        except Exception:   # noqa: BLE001
            out["listings"] = None
        return out
    except Exception:   # noqa: BLE001  (no feed / inventory table yet: no worth)
        return None


def money_beat(body):
    """A money account's heartbeat: {"account", "machine", "role", "mesos", "note"} -> money_state."""
    account = str(body.get("account") or "")
    if not account:
        raise ValueError("a heartbeat needs the account")
    with money_lock:
        _expire_stale(MONEY)
        MONEY.execute(f"INSERT OR REPLACE INTO money_accounts (account, machine, role, mesos, note, at) VALUES "
                   f"(?, ?, ?, ?, ?, {UTC_NOW})", (account, body.get("machine"), body.get("role"), body.get("mesos"),
                                                  body.get("note")))
        try:   # (who was doing what: a record only, never in the way of the heartbeat)
            act, detail = beat_activity(body.get("role"), body.get("note"))
            record_activity(MONEY, account, "account", body.get("machine"), act, detail,
                            datetime.now(timezone.utc).strftime(_TS), "beat", ACTIVITY_BEAT_GAP_S)
        except Exception as e:   # noqa: BLE001
            print(f"activity (beat) not recorded: {type(e).__name__}: {e}", flush=True)
        MONEY.commit()
        return money_state(MONEY)


def money_swap(body):
    """A swap asked for by the account that will hold the stock: {"account" (the receiver), "giver", "reason",
    "order"} -> {"swap", "created"}. One swap at a time: with one open, that one is returned (created False). Within
    SWAP_COOLDOWN_S of the last closed one: {"swap": None, "created": False, "cooldown_s": seconds left}."""
    receiver, giver = str(body.get("account") or ""), str(body.get("giver") or "")
    if not receiver or not giver or receiver == giver:
        raise ValueError("a swap needs two different accounts")
    with money_lock:
        _expire_stale(MONEY)
        open_ = _swap_row(MONEY, "WHERE status = 'open'")
        if open_:
            return {"swap": open_, "created": False}
        # ("owner": true: the owner ordered it: no wait for the hour, but it counts for the next one, unlike a live test)
        mode = body.get("mode") if body.get("mode") in SWAP_MODES else None   # (its plan: SWAP_MODES)
        wait = 0 if body.get("reason") == "live test" or body.get("owner") else _cooldown_s(MONEY)
        if wait and mode == "handover":   # (right after this receiver's own top-18 trade: one rotation, no hour between)
            last = MONEY.execute("SELECT receiver, status, info, (julianday('now') - julianday(done_at)) * 86400.0 FROM "
                                 "swaps WHERE status != 'open' ORDER BY id DESC LIMIT 1").fetchone()
            if (last and last[0] == receiver and last[1] == "done" and last[3] is not None
                    and last[3] < HANDOVER_AFTER_TOP18_S and (json.loads(last[2] or "{}").get("mode") == "top18")):
                wait = 0
        if wait and mode == "top18" and body.get("then") == "store":   # (the trade before a NEW store: nothing closes,
            wait = 0   # so no hour before it; the hour then counts from it; owner, 2026-10-16)
        if wait:
            return {"swap": None, "created": False, "cooldown_s": wait}
        if mode == "handover":   # (only from a shop to an account that isn't one: a state seconds old once asked one
            now_shops = _shops_now(MONEY)   # from a store that had just closed, and it opened again, 2026-10-16)
            if giver not in now_shops or receiver in now_shops:
                return {"swap": None, "created": False, "cooldown_s": 0,
                        "refused": f"handover {giver} -> {receiver}: {giver} isn't a shop" if giver not in now_shops
                        else f"handover {giver} -> {receiver}: {receiver} is a shop already"}
        cur = MONEY.execute(f"INSERT INTO swaps (created_at, receiver, giver, reason, order_json, receiver_step, receiver_at, both_shops, info) "
                         f"VALUES ({UTC_NOW}, ?, ?, ?, ?, 'requested', {UTC_NOW}, ?, ?)",
                         (receiver, giver, body.get("reason"), json.dumps(body["order"]) if body.get("order") else None,
                          1 if body.get("both_shops") else 0,
                          json.dumps({"mode": mode, **({"then": str(body["then"])[:60]} if body.get("then") else {})})
                          if mode else None))   # ("then": a top-18 trade's next step, "store" / "handover:<shop>")
        MONEY.commit()
        return {"swap": _swap_row(MONEY, "WHERE id = ?", (cur.lastrowid,)), "created": True}


SWAP_NX = True     # NX pieces count among the shop's items (owner, 2026-10-16); False: they are no candidates
HOLD_IDS = trade_items.HOLD_IDS   # held, never sold (owner, 2026-12-16: the two NX; 12-23: GFA 60%): never moved nor listed
                   # by a swap. (HOLD_COPIES, the Work Gloves variant, is held by the copy, not here)
SWAP_KEEP = 18     # the items a swap gives the shop (owner, 2026-10-15)


TOP_ACCOUNT = "AMWF"   # holds the 1st 18 (ranks 1-18), the other money account the 2nd 18 (19-36); owner, 2026-10-16


def _swap_candidates(receiver_stock, giver_stock, feed_items, first_side="receiver", with_store=False):
    """The two stocks (store.record_inventory rows: where, slot, name, item_id, units) merged into candidates, the most
    mesos first: a stackable item is one candidate (all its units, both sides', fair x units: whole stacks move, never
    split), a piece (NX, equipment) one candidate per unit (fair each). Held items (HOLD_IDS) are no candidates. An item
    the feed doesn't price is worth 0. A tie: first_side's own rows first (picked first, so they needn't move).
    with_store: a store's listed rows (where "store") count too (a shop's listings are its stock). -> (feed {item_id: row},
    cands [(value, item_id, [(side, row), ...])], stackables {item_id: [(side, row), ...]})."""
    feed = {int(r["item_id"]): r for r in feed_items if r.get("item_id") is not None}
    fair = lambda iid: float((feed.get(iid) or {}).get("fair") or 0.0)
    stackable = lambda iid: (feed.get(iid) or {}).get("kind") == "stackable"
    rows = [("receiver", r) for r in receiver_stock] + [("giver", r) for r in giver_stock]
    rows = [(side, r) for side, r in rows if (with_store or r.get("where") != "store") and int(r.get("units") or 0) > 0]
    cands = []
    by_item = {}
    for side, r in rows:
        if r.get("item_id") is not None and stackable(int(r["item_id"])):
            by_item.setdefault(int(r["item_id"]), []).append((side, r))
    for iid, rs in by_item.items():
        if iid in HOLD_IDS:
            continue
        cands.append((fair(iid) * sum(int(r["units"]) for _, r in rs), iid, rs))
    for side, r in rows:   # pieces: each row (one unit each; units > 1 counted as that many) its own candidate
        iid = int(r["item_id"]) if r.get("item_id") is not None else None
        if iid in by_item or iid in HOLD_IDS:
            continue
        if (feed.get(iid) or {}).get("kind") == "NX piece" and not SWAP_NX:
            continue
        for _ in range(int(r["units"])):
            cands.append((fair(iid), iid if iid is not None else -1, [(side, r)]))
    cands.sort(key=lambda c: (-c[0], 0 if all(sd == first_side for sd, _ in c[2]) else 1, c[1]))
    return feed, cands, by_item


def _store_pick(cands, feed, slots):
    """The first `slots` priced candidates one store lists, one of each NX item (OWNER_DECISIONS 16)."""
    chosen, nx_seen = [], set()
    for c in cands:
        if len(chosen) >= slots or c[0] <= 0:
            break
        if (feed.get(c[1]) or {}).get("kind") == "NX piece":
            if c[1] in nx_seen:
                continue
            nx_seen.add(c[1])
        chosen.append(c)
    return chosen


def listable_count(stock_a, stock_b, feed_items):
    """How many listings the two stocks make together, one of each NX item (money_swap's two-shops rule)."""
    feed, cands, _ = _swap_candidates(stock_a, stock_b, feed_items)
    return len(_store_pick(cands, feed, 10 ** 6))


def _listed(cands):
    """A plan's "listings": each candidate whole, both sides' units."""
    return [{"item_id": c[1], "name": c[2][0][1].get("name"), "units": sum(int(r["units"]) for _, r in c[2]),
             "value": round(c[0])} for c in cands]


def _top_for_rest(receiver_stock, top, feed):
    """The trade of a top-18 plan: every item of the giver's in `top` to the receiver, and every other row of the receiver's
    to the giver: of items in the feed, not held (HOLD_IDS), not in a store. (A second copy of an NX item in the top goes
    back too: only the picked one stays.)"""
    gives = [r for c in top for side, r in c[2] if side == "giver"]
    kept = {id(r) for c in top for side, r in c[2] if side == "receiver"}
    back = [r for r in receiver_stock if id(r) not in kept and r.get("where") != "store" and int(r.get("units") or 0) > 0
            and r.get("item_id") is not None and int(r["item_id"]) in feed and int(r["item_id"]) not in HOLD_IDS]
    return {"receiver_gives": back, "giver_gives": gives, "trade": bool(gives or back)}


def swap_plan(receiver_stock, giver_stock, feed_items, receiver, slots=SWAP_KEEP):
    """Who gives what in a swap that leaves two shops (OWNER_DECISIONS 17). Both stocks ranked (_swap_candidates):
    TOP_ACCOUNT's tier is the first `slots` (_store_pick: one of each NX item), the other account's the next `slots` (an NX
    item's 2nd copy can be there); every candidate goes, whole, to its tier's owner, from whichever side holds it. Outside
    both tiers nothing moves, except a stackable item split between the two sides: all of it to the other account. Held
    items (HOLD_IDS) never move. receiver: the receiver's account name. -> {"receiver_gives", "giver_gives", "trade"
    (anything to move), "listings" (the receiver's tier, its store)}."""
    top_side = "receiver" if receiver == TOP_ACCOUNT else "giver"
    feed, cands, by_item = _swap_candidates(receiver_stock, giver_stock, feed_items, top_side)
    first = _store_pick(cands, feed, slots)
    taken = {id(c) for c in first}
    other_side = "giver" if top_side == "receiver" else "receiver"   # (the 2nd tier: a tie, its owner's own rows first)
    rest = sorted((c for c in cands if id(c) not in taken),
                  key=lambda c: (-c[0], 0 if all(sd == other_side for sd, _ in c[2]) else 1, c[1]))
    second = _store_pick(rest, feed, slots)
    moving = {"receiver": [], "giver": []}
    seen = set()

    def move(side, r):
        if id(r) not in seen:
            seen.add(id(r))
            moving[side].append(r)
    for tier, owner in ((first, top_side), (second, other_side)):
        for c in tier:
            for side, r in c[2]:
                if side != owner:
                    move(side, r)
    in_tiers = {c[1] for c in first + second}
    for iid, rs in by_item.items():   # (outside the tiers: a scroll split between the two sides)
        if iid in HOLD_IDS or iid in in_tiers or len({side for side, _ in rs}) < 2:
            continue
        for side, r in rs:
            if side == top_side:
                move(side, r)
    mine = first if top_side == "receiver" else second
    return {"receiver_gives": moving["receiver"], "giver_gives": moving["giver"],
            "trade": bool(moving["receiver"] or moving["giver"]),
            "listings": [{"item_id": c[1], "name": c[2][0][1].get("name"),
                          "units": sum(int(r["units"]) for _, r in c[2]) if c[1] in by_item else 1,
                          "value": round(c[0])} for c in mine]}


NX_BIG = 100_000   # NX at or over this fair: listed only in slots left (owner, 2026-10-16; OWNER_DECISIONS 20)


def fill_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP):
    """A one-store swap: what the new shop lists and what (little) moves to it (OWNER_DECISIONS 19 and the 20 of 2026-10-16
    evening). It lists NX under NX_BIG (one of each), then scrolls (stackables; the receiver's part of a scroll split
    between the two counts), each group by mesos (fair x units). `slots` of them: no trade. Else, a store open now (either
    side lists: its rows in the stock) and the receiver's NX at NX_BIG or more make up the rest: no trade either. Else a
    trade: the giver's NX under NX_BIG, then its scrolls (held by it alone), until the receiver has `slots`; the
    receiver's NX at NX_BIG or more only in slots left. Held items never count or move. -> {"receiver_gives": [],
    "giver_gives", "trade": anything to move, "listings" (the receiver's, in that order)}."""
    feed, cands, _ = _swap_candidates(receiver_stock, giver_stock, feed_items, "receiver", with_store=True)
    cands = [c for c in cands if c[0] > 0]
    scroll = lambda c: (feed.get(c[1]) or {}).get("kind") == "stackable"
    big = lambda c: not scroll(c) and float((feed.get(c[1]) or {}).get("fair") or 0) >= NX_BIG
    small_nx = lambda c: not scroll(c) and not big(c)
    own = lambda c: all(side == "receiver" for side, _ in c[2])
    has = lambda c: any(side == "receiver" for side, _ in c[2])
    active = any(r.get("where") == "store" for r in list(receiver_stock) + list(giver_stock))
    nx_seen = set()

    def pick(test, limit, out):
        for c in cands:
            if len(out) >= limit:
                break
            if not test(c) or c in out:
                continue
            if not scroll(c):
                if c[1] in nx_seen:
                    continue
                nx_seen.add(c[1])
            out.append(c)
        return out
    base = pick(lambda c: own(c) and small_nx(c), slots, [])
    base = pick(lambda c: scroll(c) and has(c), slots, base)
    big_own = pick(lambda c: own(c) and big(c), slots, [])
    gives, added = [], []
    if len(base) < slots and not (active and len(base) + len(big_own) >= slots):
        added = pick(lambda c: not own(c) and small_nx(c), slots - len(base), [])
        added = pick(lambda c: scroll(c) and not has(c), slots - len(base), added)
        gives = [r for c in added for side, r in c[2] if side == "giver"]
    group = lambda c: 0 if small_nx(c) else 1
    chosen = sorted((base + added)[:slots], key=lambda c: (group(c), -c[0]))
    chosen += big_own[:slots - len(chosen)]
    moved = {id(c) for c in added}
    return {"receiver_gives": [], "giver_gives": gives, "trade": bool(gives),
            "listings": [{"item_id": c[1], "name": c[2][0][1].get("name"),
                          "units": sum(int(r["units"]) for side, r in c[2] if side == "receiver" or id(c) in moved),
                          "value": round(c[0])} for c in chosen]}


def top_scrolls_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP):
    """The owner's one-off swap of 2026-10-16: the `slots` most valuable scrolls of both stocks (stackables, fair x units,
    whole stacks, listed rows counted) all to the receiver; nothing else moves. Held items never count."""
    feed, cands, _ = _swap_candidates(receiver_stock, giver_stock, feed_items, "receiver", with_store=True)
    top = [c for c in cands if c[0] > 0 and (feed.get(c[1]) or {}).get("kind") == "stackable"][:slots]
    gives = [r for c in top for side, r in c[2] if side == "giver"]
    return {"receiver_gives": [], "giver_gives": gives, "trade": bool(gives), "listings": _listed(top)}


def top18_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP):
    """Two buyers, before the receiver becomes a shop (three money accounts, OWNER_DECISIONS 19): the top `slots` of the two
    stocks together to the receiver: NX under NX_BIG, one of each, by fair; then scrolls by fair x units (both sides' units
    of one scroll together, whole stacks); NX at NX_BIG or more only in slots left. In the same trade every other item of
    the receiver's goes to the giver (the scraping account), so the new shop holds just its 18 and the giver has the most to
    choose from for its next swap or store (_top_for_rest). Held items never count or move."""
    feed, cands, _ = _swap_candidates(receiver_stock, giver_stock, feed_items, "receiver")
    cands = [c for c in cands if c[0] > 0]
    scroll = lambda c: (feed.get(c[1]) or {}).get("kind") == "stackable"
    big = lambda c: not scroll(c) and float((feed.get(c[1]) or {}).get("fair") or 0) >= NX_BIG
    chosen, nx_seen = [], set()
    for group in ([c for c in cands if not scroll(c) and not big(c)], [c for c in cands if scroll(c)],
                  [c for c in cands if big(c)]):
        for c in group:
            if len(chosen) >= slots:
                break
            if not scroll(c):
                if c[1] in nx_seen:
                    continue
                nx_seen.add(c[1])
            chosen.append(c)
    return {**_top_for_rest(receiver_stock, chosen, feed), "listings": _listed(chosen)}


def handover_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP):
    """The spot handover (three money accounts, OWNER_DECISIONS 19): nothing moves (the old shop keeps its unsold
    stock), the old shop closes and the new one opens on its spot; the new shop's listings from its own stock."""
    return fill_plan(receiver_stock, [], feed_items, slots)


# ---- the three-runner chain (OWNER_DECISIONS 28, 44, 45): when a runner has at most half the shop's mesos and at most 50k,
# the poorer such runner R1 becomes the shop, in steps of two kinds, give18 and take (money_chain). The server opens each
# step as the one before is done (info "chain"); a failed step ends the chain. With no shop, the start chain (money_start):
# one give18 per other running account, the last one making the receiver the shop.


def liquidation_top(sides, feed_items, slots=SWAP_KEEP):
    """The top `slots` listings of several accounts' stock together by liquidation value (owner, 2026-10-17): a scroll is
    one candidate (all sides' units of it: whole stacks), worth units x fair; any other item one copy (one of each NX item
    per store), worth its fair. Held items (HOLD_IDS) and items the feed doesn't price don't count.
    sides: {side: [rows (store.record_inventory rows: where, name, item_id, units)]}. -> [(value, item_id,
    [(side, row), ...])], the most valuable first."""
    feed = {int(r["item_id"]): r for r in feed_items if r.get("item_id") is not None}
    fair = lambda iid: float((feed.get(iid) or {}).get("fair") or 0.0)
    by_item = {}
    for side, rows in sides.items():
        for r in rows:
            if r.get("item_id") is None or int(r.get("units") or 0) <= 0:
                continue
            iid = int(r["item_id"])
            if iid in HOLD_IDS or fair(iid) <= 0:
                continue
            by_item.setdefault(iid, []).append((side, r))
    cands = []
    for iid, rs in by_item.items():
        if feed[iid].get("kind") == "stackable":
            cands.append((fair(iid) * sum(int(r["units"]) for _, r in rs), iid, rs))
        else:   # (one copy listed, the receiver's first, so the fewest move)
            cands.append((fair(iid), iid, [min(rs, key=lambda x: x[0] != "receiver")]))
    cands.sort(key=lambda c: (-c[0], c[1]))
    return cands[:slots]


def give18_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP, shop_stock=()):
    """A give18 step: every item of the giver's in the top `slots` by liquidation value of the receiver's and giver's
    stock (and shop_stock, a third account's latest record: the start chain's step 1); the other way, every item of the
    receiver's NOT in that top (_top_for_rest; owner, 2026-10-18: a full Use tab had failed swap 68's second round)."""
    top = liquidation_top({"receiver": receiver_stock, "giver": giver_stock, "shop": shop_stock}, feed_items, slots)
    feed = {int(r["item_id"]) for r in feed_items if r.get("item_id") is not None}
    return {**_top_for_rest(receiver_stock, top, feed),
            "top": [{"item_id": c[1], "value": round(c[0])} for c in top], "listings": []}


def take_plan(receiver_stock, giver_stock, feed_items, slots=SWAP_KEEP):
    """A take step: the spot handover, nothing moves; the receiver opens on the giver's spot with the top `slots` of its own
    stock by liquidation value."""
    top = liquidation_top({"receiver": receiver_stock}, feed_items, slots)
    return {"receiver_gives": [], "giver_gives": [], "trade": False, "listings": _listed(top)}


SWAP_MODES = {"top_scrolls": top_scrolls_plan, "top18": top18_plan, "handover": handover_plan,
              "give18": give18_plan, "take": take_plan}
HANDOVER_AFTER_TOP18_S = 30 * 60   # a handover this soon after the same receiver's top-18 trade: one rotation, no wait


def _shops_after(db, sw, mode, info=None):
    """Who the shops are once swap sw is over with the receiver holding the stock (call with money_lock held), or
    None (no change). The two-account swaps: the receiver alone (+ the giver for both_shops); "handover" and "take": the
    giver out, the receiver in, any other shop stays; "top18" and "give18": no change, except two give18s. The
    start chain's last (info "opens"): the receiver is the one shop. The two-shop chain's first (info "r2_closes"): the
    giver is out."""
    now = _now(db)
    if mode == "give18" and (info or {}).get("opens"):
        return {sw["receiver"]: now}
    if mode == "give18" and (info or {}).get("r2_closes"):   # (two shops, OWNER_DECISIONS 44: the richer shop closed its
        cur = _shops_now(db)                                    #  store to give the runner the top 18: a runner now)
        cur.pop(sw["giver"], None)
        return cur
    if mode in ("top18", "give18"):
        return None
    if mode in ("handover", "take"):
        cur = _shops_now(db)
        cur.pop(sw["giver"], None)
        cur[sw["receiver"]] = now
        return cur
    return {sw["receiver"]: now, **({sw["giver"]: now} if sw["both_shops"] else {})}


def _add_plan(info, sw):
    """Once both sides of a swap have posted their stock (info[side]["stock"]): info["plan"], by the swap's mode
    (SWAP_MODES); without one, swap_plan for two stores (sw "both_shops"), else fill_plan. No plan: {"error": why} (the sides
    then use the old one-way swap, or fail one with a mode)."""
    rs, gs = (info.get(side, {}).get("stock") for side in ("receiver", "giver"))
    if rs is None or gs is None or "plan" in info:
        return
    try:
        with open(_feed_path(), encoding="utf-8") as fh:
            feed_items = json.load(fh)["items"]
        mode, extra = SWAP_MODES.get(info.get("mode")), {}
        if info.get("mode") == "give18":   # (a third account's stock counted too: "third", None: nobody's)
            extra["shop_stock"] = _latest_stock(info.get("third", info.get("shop")))
        plan = (mode(rs, gs, feed_items, **extra) if mode else swap_plan(rs, gs, feed_items, sw["receiver"])
                if sw.get("both_shops") else fill_plan(rs, gs, feed_items))
        info["plan"] = {**plan, "made_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    except Exception as e:   # noqa: BLE001  (no plan: the old one-way swap)
        info["plan"] = {"error": f"{type(e).__name__}: {e}"}


def money_step(body):
    """A swap side's step: {"swap_id", "account", "step", "info": {...} (kept as that side's), "status": "done" |
    "failed" (closes it; done: the receiver now holds the stock), "result"} -> {"swap"}. A closed swap is returned as
    it is (nothing changes)."""
    sid, account, step = int(body["swap_id"]), str(body.get("account") or ""), str(body.get("step") or "")
    status = body.get("status")
    if status not in (None, "done", "failed"):
        raise ValueError(f"bad status {status!r}")
    with money_lock:
        sw = _swap_row(MONEY, "WHERE id = ?", (sid,))
        if sw is None:
            raise ValueError(f"no swap {sid}")
        if sw["status"] != "open":
            return {"swap": sw}
        if account not in (sw["receiver"], sw["giver"]):
            raise ValueError(f"{account} isn't in swap {sid}")
        side = "receiver" if account == sw["receiver"] else "giver"
        info = sw["info"]
        if isinstance(body.get("info"), dict):
            info[side] = {**info.get(side, {}), **body["info"]}
            _add_plan(info, sw)
        MONEY.execute(f"UPDATE swaps SET {side}_step = ?, {side}_at = {UTC_NOW}, info = ? WHERE id = ?",
                   (step, json.dumps(info), sid))
        if status:
            MONEY.execute(f"UPDATE swaps SET status = ?, result = ?, done_at = {UTC_NOW} WHERE id = ?",
                       (status, str(body.get("result") or step)[:500], sid))
            if status == "done":
                mode = info.get("mode")
                new = _shops_after(MONEY, sw, mode, info)
                if new is not None:
                    _set_shops(MONEY, new, f"swap {sid}" + (" (both shops)" if sw["both_shops"] else
                                                            f" ({mode})" if mode else ""))
                if info.get("chain"):   # (the three-runner chain: its next step at once)
                    _chain_next(MONEY, sw, info)
            else:
                _shop_follows_stock(MONEY, sid)
        MONEY.commit()
        return {"swap": _swap_row(MONEY, "WHERE id = ?", (sid,))}


def _latest_stock(account):
    """An account's latest stock record (ops.db inventory: its machine's last record, its store's rows included), or []."""
    if not account or MONEY is None:
        return []
    row = MONEY.execute("SELECT machine FROM money_accounts WHERE account = ?", (str(account),)).fetchone()
    if not row or not row[0]:
        return []
    try:
        db = _ops_ro()
        try:
            r = db.execute("SELECT items FROM inventory WHERE machine = ? AND (reason IS NULL OR reason NOT LIKE 'store rows%') "
                           "ORDER BY id DESC LIMIT 1", (row[0],)).fetchone()   # (a 'store rows' record: the store's list only)
        finally:
            db.close()
        return json.loads(r[0]) if r and r[0] else []
    except Exception:   # noqa: BLE001  (no record: only the two sides' stock is ranked)
        return []


def _insert_swap(db, receiver, giver, reason, info):
    cur = db.execute(f"INSERT INTO swaps (created_at, receiver, giver, reason, order_json, receiver_step, receiver_at, "
                     f"both_shops, info) VALUES ({UTC_NOW}, ?, ?, ?, NULL, 'requested', {UTC_NOW}, 0, ?)",
                     (receiver, giver, reason, json.dumps(info)))
    return cur.lastrowid


def _start_chain(receiver, giver, reason, info):
    """A chain's first step opened (call with money_lock held); the chain's id (info "chain_id") is this swap's.
    -> {"swap", "created"}."""
    sid = _insert_swap(MONEY, receiver, giver, reason, info)
    MONEY.execute("UPDATE swaps SET info = ? WHERE id = ?", (json.dumps({**info, "chain_id": sid}), sid))
    MONEY.commit()
    return {"swap": _swap_row(MONEY, "WHERE id = ?", (sid,)), "created": True}


def _chain_next(db, sw, info):
    """The chain's next step as a new open swap (call with money_lock held, sw just done)."""
    nxt, rest = info["chain"][0], info["chain"][1:]
    base = (sw.get("reason") or "chain").split(" [step")[0]
    _insert_swap(db, nxt["receiver"], nxt["giver"], f"{base} [step {nxt['step']}: {nxt['mode']}]",
                 {"mode": nxt["mode"], "chain": rest, "chain_id": info.get("chain_id"), "chain_step": nxt["step"],
                  "r1": info.get("r1"), "r2": info.get("r2"), "shop": info.get("shop"),
                  **{k: nxt[k] for k in ("third", "opens", "start") if k in nxt}})


def money_chain(body):
    """The three-runner chain (OWNER_DECISIONS 28; its order OWNER_DECISIONS 45): {"r1", "r2" (None: one runner, the
    take alone), "shop", "reason", "r2_shop"} -> {"swap", "created"}: its first step opened, the rest to follow, each the
    moment the one before is done. One shop:
      1 give18  R2 -> R1: R1 takes the top 18 of R1's and R2's stock, gives R2 the rest
      2 take    shop -> R2: R2 opens on the shop's spot, holding it (the old shop closes: a runner with its stock)
      3 give18  shop -> R1: R1 takes the top 18 of its and the old shop's stock, gives it the rest
      4 take    R2 -> R1: R1 opens on that spot with the top 18 of all three (R2's store closes: a runner again)
    Every give18 ranks its two sides only ("third": None). Two shops (r2_shop, OWNER_DECISIONS 44): give18 R2 -> R1 (R2
    the richer shop, closing), then take shop -> R1. Refused (swap None, "refused") with the shop not the shop, or a
    runner a shop; with a swap open, that one is returned (created False)."""
    r1, r2, shop = (str(body.get(k) or "") for k in ("r1", "r2", "shop"))
    if not r1 or not shop or r1 == shop or r2 in (r1, shop):
        raise ValueError("a chain needs R1 and the shop, and R2 (optional) a third account")
    with money_lock:
        _expire_stale(MONEY)
        open_ = _swap_row(MONEY, "WHERE status = 'open'")
        if open_:
            return {"swap": open_, "created": False}
        now_shops = _shops_now(MONEY)
        r2_shop = bool(body.get("r2_shop"))   # (two shops, OWNER_DECISIONS 44: R2 the richer shop, closing its store)
        if shop not in now_shops or r1 in now_shops or (r2 and (r2 in now_shops) != r2_shop) \
                or (r2_shop and (not r2 or len(now_shops) != 2)):
            return {"swap": None, "created": False, "refused": f"chain: {shop} must be the shop, {r1} a runner and {r2} "
                                                             + ("the other shop" if r2_shop else "a runner")
                                                             + f" (shops now: {sorted(now_shops)})"}
        reason = str(body.get("reason") or "chain")[:300]
        if not r2:   # (one runner active: the handover alone)
            return _start_chain(r1, shop, f"{reason} [step 1: take]",
                                {"mode": "take", "chain": [], "chain_step": 1, "r1": r1, "r2": None, "shop": shop})
        if r2_shop:
            steps = [{"step": 2, "mode": "take", "receiver": r1, "giver": shop}]
        else:
            steps = [{"step": 2, "mode": "take", "receiver": r2, "giver": shop},
                     {"step": 3, "mode": "give18", "receiver": r1, "giver": shop, "third": None},
                     {"step": 4, "mode": "take", "receiver": r1, "giver": r2}]
        return _start_chain(r1, r2, f"{reason} [step 1: give18]",
                            {"mode": "give18", "chain": steps, "chain_step": 1, "r1": r1, "r2": r2, "shop": shop,
                             "third": None, "r2_closes": r2_shop})


def money_maxshops(body):
    """How many shops may stand (OWNER_DECISIONS 44): {"n": 1 | 2, "why"} -> money_state. Set to 2 only on the owner's
    word; back to 1 by itself when two shops become one (_set_shops)."""
    n = int(body.get("n") or 0)
    if n not in (1, 2):
        raise ValueError("max shops is 1 or 2")
    with money_lock:
        _set_max_shops(MONEY, n, str(body.get("why") or "set")[:300])
        MONEY.commit()
        return money_state(MONEY)


def money_preshop(body):
    """The pre-shop (OWNER_DECISIONS 43): {"account", "op": "set" | "clear", "why"} -> money_state. "set" is refused
    (state unchanged, "refused") while there's a shop; "clear" clears it only if it's that account's (account None:
    whoever's)."""
    op, account = body.get("op") or "set", body.get("account") or None
    if op not in ("set", "clear") or (op == "set" and not account):
        raise ValueError(f"bad op {op!r} (set needs the account)")
    with money_lock:
        out = {}
        if op == "set":
            if _shops_now(MONEY):
                out["refused"] = f"preshop: a shop already ({sorted(_shops_now(MONEY))})"
            else:
                _set_preshop(MONEY, account, str(body.get("why") or "set")[:300])
        elif _preshop_now(MONEY)[0] is not None and account in (None, _preshop_now(MONEY)[0]):
            _set_preshop(MONEY, None, str(body.get("why") or "cleared")[:300])
        MONEY.commit()
        return {**money_state(MONEY), **out}


def money_start(body):
    """No shop: the shop to be takes the top 18 from the other accounts first (OWNER_DECISIONS 28): {"account" (the poorest
    running: the shop to be), "givers" (the other running accounts, 1 or 2), "reason", "pre"} -> {"swap", "created"}. One
    give18 per giver, each giving its items in the top 18 of all three stocks (step 1 counts the other giver's latest stock
    record; step 2 needs no third stock: what the first giver kept wasn't in the top 18); the last step done makes the
    receiver the shop, or not with "pre" (OWNER_DECISIONS 43). Refused (swap None, "refused") with a shop already; with a
    swap open, that one is returned (created False)."""
    me = str(body.get("account") or "")
    givers = [str(g) for g in (body.get("givers") or []) if g]
    if not me or not givers or len(givers) > 2 or len({me, *givers}) != len(givers) + 1:
        raise ValueError("a start chain needs the receiver and one or two other givers")
    with money_lock:
        _expire_stale(MONEY)
        open_ = _swap_row(MONEY, "WHERE status = 'open'")
        if open_:
            return {"swap": open_, "created": False}
        now_shops = _shops_now(MONEY)
        if now_shops:
            return {"swap": None, "created": False, "refused": f"start: a shop already ({sorted(now_shops)})"}
        reason = str(body.get("reason") or "start")[:300]
        pre = bool(body.get("pre"))
        steps = [{"step": i + 1, "mode": "give18", "receiver": me, "giver": g, "start": True, "pre": pre,
                  "third": (givers[1] if i == 0 and len(givers) == 2 else None),
                  "opens": i == len(givers) - 1 and not pre}
                 for i, g in enumerate(givers)]
        if pre:   # (the pre-shop from now on, so no other account starts one meanwhile)
            _set_preshop(MONEY, me, reason)
        first = steps[0]
        return _start_chain(me, first["giver"], f"{reason} [step 1: give18]",
                            {"mode": "give18", "chain": steps[1:], "chain_step": 1, "start": True, "pre": pre,
                             "third": first["third"], "opens": first["opens"]})


def money_shop(body):
    """Who runs a store: {"account", "why", "op"} -> money_state. op "set" (the default: that account the only
    shop; account None: no shop), "add" (that account a shop too), "remove" (that account no longer a shop). "set" is
    refused while a swap is open (it decides who holds the stock)."""
    op = body.get("op") or "set"
    account = body.get("account") or None
    if op not in ("set", "add", "remove") or (op != "set" and not account):
        raise ValueError(f"bad op {op!r} (add and remove need the account)")
    with money_lock:
        if op == "set" and MONEY.execute("SELECT 1 FROM swaps WHERE status = 'open'").fetchone():
            raise ValueError("a swap is open")
        shops, now = _shops_now(MONEY), _now(MONEY)
        if op == "set":
            shops = {account: now} if account else {}
        elif op == "add":
            shops.setdefault(account, now)
        else:
            shops.pop(account, None)
        _set_shops(MONEY, shops, body.get("why") or f"{op} by hand")
        MONEY.commit()
        return money_state(MONEY)


# ---------- the PCs' logs, failure screenshots and notes (pc_share.py) ----------
PC_LOG_KEEP = 50_000          # lines kept per machine
_pc_log_cut = {}              # machine -> the last trim's cutoff id (0 after a restart: the first trim looks at all)
KEEP_LINES_SQL = " OR ".join(f"ltrim(line) LIKE '{p}%'" for p in ("BUY ", "WOULD BUY", "buy skipped:", "buy check:",
                                                                    "Started 20"))   # (a run's start: one of SIGNIN_DONE)
PC_LOG_WAIT_S = 10   # a log post that can't get write_lock this soon is turned away (None: 503); the PC sends the lines
# again with its next ones (pc_share: every 10 s, giving up at 20). Queued, every timed-out post still ran later and the PC
# had re-sent its lines meanwhile: about 1,000 waited behind the lock and uploads timed out for 43 min (2026-11-29)
PC_SHOTS = os.path.join(ROOT, "pcshots")
PC_SHOT_MAX = 5 * 1024 * 1024


def _machine(m):
    m = str(m or "")
    if not m or not m.replace("-", "").replace("_", "").isalnum():
        raise ValueError("bad machine name")
    return m


def post_pclog(body):
    """{"machine", "lines": [text, ...]} -> {"n"}: appended to that PC's log (the last PC_LOG_KEEP lines kept); None when
    write_lock stays busy PC_LOG_WAIT_S."""
    machine, lines = _machine(body.get("machine")), body.get("lines") or []
    if not isinstance(lines, list):
        raise ValueError("lines must be a list")
    if not write_lock.acquire(timeout=PC_LOG_WAIT_S):
        return None
    try:
        DB.executemany(f"INSERT INTO pc_log (machine, at, line) VALUES (?, {UTC_NOW}, ?)",
                       [(machine, str(l)[:2000]) for l in lines])
        # (the buyers' decision lines are kept past the trim: a few hundred a day, and the only record of what each PC
        # decided on each offer; tools/missed_triggers.py)
        cut = DB.execute("SELECT id FROM pc_log WHERE machine = ? ORDER BY id DESC LIMIT 1 OFFSET ?",
                         (machine, PC_LOG_KEEP)).fetchone()
        if cut is not None:
            DB.execute("DELETE FROM pc_log WHERE machine = ? AND id > ? AND id <= ? AND NOT (" + KEEP_LINES_SQL + ")",
                       (machine, _pc_log_cut.get(machine, 0), cut[0]))
        DB.commit()
        if cut is not None:
            _pc_log_cut[machine] = cut[0]
    finally:
        write_lock.release()
    if any(str(l).startswith(BLOCKED_LINE) for l in lines):
        note_blocked(machine)
    return {"n": len(lines)}


def order_shots(oid, claimed_by=None):
    """A buy order's screenshots (buyer.miss_shot, sent by the buyer PCs as failure shots), in the order they were taken:
    [{"machine", "account", "name"}]. Looked for with every buyer/seller, not only claimed_by: two go for an order worth a
    race, and the one that got to the room isn't always the one that claimed it (owner, 2026-12-27, order 8065: Brahma
    claimed it and was logged out at 7 PM in the middle of the trip, Counterfeits took the room's picture 4 s later, and the
    tab said there was none)."""
    out = []
    for m in {**TRADE_MACHINES, **({claimed_by: None} if claimed_by and claimed_by not in TRADE_MACHINES else {})}:
        try:
            names = os.listdir(os.path.join(PC_SHOTS, _machine(m)))
        except (OSError, ValueError):   # (no picture from it yet)
            continue
        out += [{"machine": m, "account": TRADE_MACHINES.get(m), "name": n} for n in names if f"_order{oid}_" in n]
    return sorted(out, key=lambda s: s["name"])


def store_pcshot(machine, name, data):
    """A failure screenshot from a PC: saved under pcshots/<machine>/<name>."""
    machine = _machine(machine)
    name = os.path.basename(str(name or ""))
    if not name or not name.lower().endswith((".jpg", ".jpeg", ".png")) or len(data) > PC_SHOT_MAX:
        raise ValueError("a screenshot needs a .jpg/.png name and at most 5 MB")
    d = os.path.join(PC_SHOTS, machine)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)
    return {"saved": name}


def post_note(body):
    """{"sender", "recipient", "text"} -> {"id"}: a note from one PC's Claude to another's (recipient "all": everyone)."""
    text = str(body.get("text") or "")
    if not text:
        raise ValueError("a note needs its text")
    with ops_lock:   # (ops.db: never behind the sales worker)
        db = ops()
        cur = db.execute(f"INSERT INTO notes (at, sender, recipient, text) VALUES ({UTC_NOW}, ?, ?, ?)",
                         (body.get("sender"), body.get("recipient") or "all", text[:20000]))
        db.commit()
    return {"id": cur.lastrowid}


def post_nx_trade(body):
    """{"machine", "labels": [{"item_id", "name", "untradable", "tag", "at"}]} -> {"stored": n}: NX items' labels
    (nx_trade.py: by a tooltip, a shop record's flags or a listing the game refused), each kept."""
    rows = []
    for r in body.get("labels") or []:
        rows.append((int(r["item_id"]), str(r.get("name") or "")[:200], 1 if r.get("untradable") else 0,
                     None if r.get("tag") is None else str(r["tag"])[:200], _machine(body.get("machine")),
                     str(r.get("at") or "")[:40]))
    with write_lock:
        DB.executemany(f"INSERT INTO nx_trade_reads (item_id, name, untradable, tag, machine, read_at, received_at) "
                       f"VALUES (?, ?, ?, ?, ?, ?, {UTC_NOW})", rows)
        DB.commit()
    return {"stored": len(rows)}


_UNTRADABLE = {"ids": None, "at": 0.0}
_LAST_READ = None   # (a Trades row's seconds since its room's visit before: buyers.room_last_read; ~350 rows a day)


def _last_read_cache():
    """room_last_read's cache of final values (rows over 15 min old), kept in ops' last_read too: read from the crawls again
    after a restart, they took 27 s for a 24 h window (owner, 2026-12-11)."""
    global _LAST_READ
    if _LAST_READ is None:
        with ops_lock:
            _LAST_READ = dict(ops().execute("SELECT key, s FROM last_read"))
    return _LAST_READ


def _last_read_keep(cache, before):
    """The values room_last_read added to the cache (after its first `before`) written to ops' last_read."""
    new = list(cache.items())[before:]
    if new:
        with ops_lock:
            db = ops()
            db.executemany("INSERT OR IGNORE INTO last_read (key, s) VALUES (?, ?)", new)
            db.commit()


_EQUIP_TABLE = {"mtime": None, "table": None}


def _equip_table():
    """equip_feed.json (the buyers' equipment table), parsed again only when the file changes (0.3 s a parse)."""
    p = os.path.join(ROOT, "equip_deviation_web", "equip_feed.json")
    try:
        m = os.path.getmtime(p)
    except OSError:
        return None
    if _EQUIP_TABLE["mtime"] != m:
        _EQUIP_TABLE.update(table=_load_json(p), mtime=m)
    return _EQUIP_TABLE["table"]


def _copy_group(iid, ck):
    """The equipment table's group of an item's copy key, or None."""
    return (((_equip_table() or {}).get("items") or {}).get(str(iid)) or {}).get(ck)


def nx_untradable():
    """{item_id} of the NX items a PC found untradable after a trade (nx_trade_reads; the buyer never buys them), read
    again every 10 min: the Buyers tab leaves out their no-order rows (buyers.never_bought)."""
    if _UNTRADABLE["ids"] is None or time.time() - _UNTRADABLE["at"] > 600:
        ids = _UNTRADABLE["ids"] or set()
        try:
            db = _central_ro()
            try:
                ids = {int(i) for i, u in db.execute(
                    "SELECT item_id, MAX(untradable) FROM nx_trade_reads GROUP BY item_id") if u}
            finally:
                db.close()
        except Exception:   # noqa: BLE001  (kept as it was; tried again in 10 min)
            pass
        _UNTRADABLE.update(ids=ids, at=time.time())
    return _UNTRADABLE["ids"]


def nx_trade_labels(db):
    """{item_id: {"untradable", "reads", "untradable_reads", "machines", "name", "tag"}}: one label per item; untradable
    if any PC's reading said so (an OCR slip can miss the line, never invent it)."""
    out = {}
    for item_id, name, untr, tag, machine in db.execute(
            "SELECT item_id, name, untradable, tag, machine FROM nx_trade_reads ORDER BY id"):
        o = out.setdefault(str(item_id), {"untradable": False, "reads": 0, "untradable_reads": 0, "machines": [],
                                          "name": name, "tag": None})
        o["reads"] += 1
        if untr:
            o["untradable"], o["untradable_reads"], o["tag"] = True, o["untradable_reads"] + 1, tag
        if machine not in o["machines"]:
            o["machines"].append(machine)
    return out


READY = threading.Event()   # cleared by main() until it has opened the big database: only EARLY requests are answered then
READY.set()   # (set when imported: tests and tools that serve the Handler themselves)
EARLY = ("/api/orders", "/api/orders/claim", "/api/orders/result", "/api/orders/closed", "/api/orders/pending",
         "/api/orders/cancelled", "/api/channels/claim",
         "/api/patrol/buyer", "/api/rooms/spots", "/api/traders/beat", "/api/traders/spot", "/api/traders", "/api/shift", "/api/shift/trade", "/api/feed", "/api/equip-feed", "/api/inventory",
         "/api/vpn/exits", "/api/buyers/report", "/api/buyers/todo", "/api/lows", "/api/storage", "/whispers", "/api/whispers")
# (they don't need DB: ops.db, files, memory, or central.db read-only. A store opened or relisted during a deploy timed
#  out on /api/feed while the big database opened: 2026-12-05 07:31 and the night of 12-05/06)


JSON_POSTS = {   # path: the function that takes the JSON body and gives the answer
    "/api/ingest": ingest, "/api/delete": delete_rows, "/api/correct": correct, "/api/orders": post_orders,
    "/api/lows": post_lows, "/api/orders/claim": claim_orders, "/api/orders/result": order_results,
    "/api/orders/closed": order_closes, "/api/channels/claim": claim_channel, "/api/patrol/buyer": buyer_patrol,
    "/api/inventory": post_inventory, "/api/rooms/spots": put_room_spots, "/api/vpn/exits": put_vpn_exits,
    "/api/vpn/plans": put_vpn_plans, "/api/shift/trade": set_trade_schedule, "/api/money/beat": money_beat,
    "/api/money/swap": money_swap, "/api/money/step": money_step, "/api/money/shop": money_shop,
    "/api/money/chain": money_chain, "/api/money/start": money_start, "/api/money/preshop": money_preshop,
    "/api/money/maxshops": money_maxshops, "/api/notes": post_note, "/api/nx_trade": post_nx_trade,
    "/api/traders/beat": trader_beat, "/api/traders/spot": claim_spot, "/api/reference": replace_reference,
}


class Handler(review_server.Handler):
    def from_pc(self):
        """True if the request carries the PCs' upload token; otherwise refuses it."""
        if TOKEN and self.headers.get("Authorization") == f"Bearer {TOKEN}":
            return True
        self.send({"error": "unauthorized"}, code=401)
        return False

    def send_pulled_file(self, path, missing):
        """A file every PC pulls every 5 minutes (the pricing feed, the equipment table): 304 with no body when the PC
        holds this copy already (its Last-Modified sent back as If-Modified-Since): both fetched whole each time were ~2 GB
        an hour out of the server (owner, 2026-12-09)."""
        if not self.from_pc():
            return
        try:
            with open(path, "rb") as fh:
                stamp = email.utils.formatdate(os.fstat(fh.fileno()).st_mtime, usegmt=True)
                if self.headers.get("If-Modified-Since") == stamp:
                    self.send_response(304)
                    self.send_header("Last-Modified", stamp)
                    self.end_headers()
                    return
                data = fh.read()
        except OSError:
            return self.send({"error": missing}, code=404)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Last-Modified", stamp)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in EARLY:
            READY.wait()
        if path == "/api/vpn/plan_name":   # (the owner, on the PCs tab: the site's password, not a PC's token)
            if not self.authorized():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                return self.send(name_vpn_plan(body if isinstance(body, dict) else {}))
            except ValueError as e:
                return self.send({"error": str(e)}, code=400)
        if path not in JSON_POSTS and path not in ("/api/files", "/api/pclog", "/api/pcshot", "/api/buyers/report", "/api/storage",
                                                   "/api/whispers"):
            return super().do_POST()
        if not self.from_pc():
            return
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            return self.send({"error": "too large"}, code=413)
        data = self.rfile.read(length)
        try:
            if path in JSON_POSTS:
                self.send(JSON_POSTS[path](json.loads(data)))
            elif path == "/api/files":
                machine = self.headers.get("X-Machine", "")
                if not machine.replace("-", "").replace("_", "").isalnum():
                    raise ValueError("bad machine name")
                self.send(store_files(machine, data))
            elif path == "/api/pclog":
                out = post_pclog(json.loads(data))
                self.send(out if out is not None else {"error": "busy"}, code=200 if out is not None else 503)
            elif path == "/api/pcshot":
                self.send(store_pcshot(self.headers.get("X-Machine"), self.headers.get("X-Name"), data))
            elif path == "/api/buyers/report":
                body = json.loads(data)
                with ops_lock:
                    got = buyers.report(ops(), body)
                self.send(got)
                keep_realized(body)
            elif path == "/api/storage":   # (storage.report: what an account has in storage, its steps; the Buyers tab)
                with ops_lock:
                    self.send(buyers.post_storage(ops(), json.loads(data)))
            else:   # /api/whispers (whispers.py: what other players whispered to a buyer/seller; the Whispers tab)
                body = json.loads(data)
                with ops_lock:
                    self.send(whispers.store(ops(), body))
        except (ValueError, KeyError, zipfile.BadZipFile, sqlite3.Error) as e:
            print(f"{path} refused: {type(e).__name__}: {e}", flush=True)   # the PC's log only shows "HTTP Error 400"
            self.send({"error": f"{type(e).__name__}: {e}"}, code=400)

    def mark_ours(self, d):
        mark_our_sales(d)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path not in EARLY:
            READY.wait()
        if url.path == "/api/reference":   # a new scraping PC's starting data (sync_client.py --bootstrap)
            if not self.from_pc():
                return
            tbl = parse_qs(url.query).get("table", [""])[0]
            if tbl not in REFERENCE_TABLES + ("item_kinds",):
                return self.send({"error": "bad table"}, code=400)
            db = _central_ro()
            try:   # (closed: one left open per request, audit 2026-10-09)
                cur = db.execute(f"SELECT * FROM {tbl}")
                body = {"table": tbl, "columns": [d[0] for d in cur.description], "rows": [list(r) for r in cur]}
            finally:
                db.close()
            return self.send(body)
        if url.path == "/api/status":   # for a new PC or display's setup: the machine names the server has rows from
            # (sync_client.bootstrap, linux/new_display.sh: a name taken refuses the setup, its rows would overwrite that
            # machine's). No scan counts (owner, 2026-12-06): they would read the whole scans table
            if not self.from_pc():
                return
            db = _central_ro()
            try:
                body = {"uploads": [dict(zip(("machine", "last_at", "rows", "files"), r))
                                    for r in db.execute("SELECT machine, last_at, rows, files FROM uploads")]}
            finally:
                db.close()
            return self.send(body)
        if url.path == "/api/known_shops":   # for the PCs: shops any PC read lately (known_shops; ?channel=c&hours=h
            # &shops=seller:shop,...): a PC doesn't open again a shop another PC has read
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            try:
                ch, hours = int(q["channel"][0]), float((q.get("hours") or ["24"])[0])
                pairs = [tuple(int(v) for v in p.split(":")) for p in (q.get("shops") or [""])[0].split(",") if p]
            except (KeyError, ValueError):
                return self.send({"error": "needs channel and shops=seller:shop,..."}, code=400)
            db = _central_ro()
            try:
                return self.send({"known": known_shops(db, ch, pairs, hours)})
            finally:
                db.close()
        if url.path == "/api/vpn/exits":   # for the PCs: each VPN exit's quality and the unreliable ones (vpn_quality)
            if not self.from_pc():
                return
            return self.send(vpn_exits())
        if url.path == "/api/rooms/spots":   # for the PCs: each room's free store spots, as last counted (room_spots)
            if not self.from_pc():
                return
            return self.send(room_spots())
        if url.path == "/api/coverage":   # for the PCs: when each channel's rooms were last crawled, by any PC
            # (tools/staleness.py; room_mover --next oldest goes by the channel queue now, claim_channel)
            if not self.from_pc():
                return
            db = _central_ro()
            try:
                rows = fresh_rooms(db)
                since = (datetime.now(timezone.utc) - timedelta(seconds=ACTIVE_S)).strftime("%Y-%m-%dT%H:%M:%SZ")
                active = db.execute(   # (from the window's first crawl by id, or it reads every crawl)
                    "SELECT c.channel, c.machine, strftime('%Y-%m-%dT%H:%M:%SZ', MAX(julianday(c.started_at))) FROM crawls c "
                    "WHERE c.id >= ? AND julianday(c.started_at) >= julianday('now') - ? / 86400.0 GROUP BY c.channel, c.machine",
                    (_first_since(db, "crawls", "started_at", since), ACTIVE_S)).fetchall()   # (for runners from before the channel queue)
                try:   # each PC's claimed channel (claim_channel) counts as active too (claims in ops.db)
                    odb = _ops_ro()
                    try:
                        active += [list(r) for r in live_claims(odb)]
                    finally:
                        odb.close()
                except sqlite3.OperationalError:
                    pass
            finally:
                db.close()
            return self.send({"now": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              "rooms": [list(r) for r in rows], "active": [list(r) for r in active]})
        if url.path == "/api/orders/cancelled":   # for a buyer on a trip: its orders whose shop closed at once
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            try:
                return self.send(cancelled_orders(q.get("ids", [""])[0], q.get("wait", ["0"])[0]))
            except ValueError as e:
                return self.send({"error": str(e)}, code=400)
        if url.path == "/api/orders/pending":   # for the money account (orders.py): how many orders wait, the oldest's time
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            # ?max_age_s=N: only the orders seen (?for= and raced ones: made) in the last N seconds count (owner,
            # 2026-10-12: the money account doesn't chase stale orders; they're closed as skipped when claimed)
            max_age = q.get("max_age_s", [None])[0]
            # ?account=A: A's own orders (for_account) count too; ?for=A: only those, listed (the shop: money_swap)
            account = q.get("account", [None])[0]
            only = q.get("for", [None])[0]
            # ?wait=S (orders.py's poll; owner, 2026-11-25): none waiting, the answer is held up to S seconds (at most 25)
            # and given the moment an order comes (orders_changed)
            hold = min(25.0, max(0.0, float(q.get("wait", ["0"])[0])))
            until = time.time() + hold
            while True:
                gen = ORDERS_GEN[0]
                db = _ops_ro()   # (the orders live in ops.db)
                try:
                    if only:
                        db.row_factory = sqlite3.Row
                        rows = [dict(r) for r in db.execute(
                            "SELECT * FROM buy_orders WHERE status = 'open' AND for_account = ? AND julianday(created_at) >= "
                            "julianday('now') - ? / 86400.0 ORDER BY id", (only, float(max_age or 1800)))]
                        return self.send({"orders": rows})
                    mine = "(for_account IS NULL OR for_account = ?)"
                    n_all, oldest = db.execute(f"SELECT COUNT(*), MIN(created_at) FROM buy_orders WHERE status = 'open' AND "
                                               f"{mine}", (account,)).fetchone()
                    n = n_all if max_age is None else db.execute(
                        f"SELECT COUNT(*) FROM buy_orders WHERE status = 'open' AND {mine} AND julianday(COALESCE(seen_at, created_at)) >= "
                        "julianday('now') - ? / 86400.0", (account, float(max_age))).fetchone()[0]
                    live = _live_traders(db)
                    if live:
                        # (buyer/seller accounts live: only the orders that go to this account now count: route_order)
                        cols = ("id", "created_at", "for_account", "price", "bundle_size", "units", "item_id", "channel", "room",
                                "expected_profit", "raced_by", "passed_by")
                        age = "" if max_age is None else (" AND julianday(COALESCE(seen_at, created_at)) >= julianday('now') - "
                                                          "? / 86400.0")   # (its hour from its last sighting)
                        rs = with_rooms(db, [dict(zip(cols, r)) for r in db.execute(
                            f"SELECT {', '.join(cols)} FROM buy_orders WHERE status = 'open' AND {mine}{age}",
                            (account,) + (() if max_age is None else (float(max_age),)))], live)
                        n = sum(1 for r in rs if _goes_to(r, live, account))
                        n += len(_hot_claims(db, account, live, float(max_age or 180))) if account else 0
                    # ?race=1&machine=M (two buyers, no shop): an order another machine has claimed counts too while it can
                    # still be raced for (claim_orders' race rule: not done, young enough, not claimed or raced by M yet),
                    # or the slower buyer's poll drops to 0 the moment the other claims and it never goes (order 334, 2026-10-14)
                    machine = q.get("machine", [None])[0]
                    if q.get("race", [None])[0] == "1" and machine and max_age is not None:
                        # (the old two-money-account race, money_swap: every open order counts for it, not only the
                        #  ones routed to it, but never a kind it holds back; owner, 2026-12-04)
                        held = _held_by(db, account) if live else set()
                        rows = db.execute(
                            f"SELECT item_id, status FROM buy_orders WHERE {mine} AND julianday(created_at) >= julianday('now') "
                            "- ? / 86400.0 AND (status = 'open' OR (status = 'claimed' AND claimed_by != ? AND (raced_by IS "
                            "NULL OR NOT EXISTS (SELECT 1 FROM json_each(raced_by) WHERE value = ?))))",
                            (account, float(max_age), machine, machine)).fetchall()
                        rows = [r for r in rows if not held or item_group(r[0]) not in held]
                        n = (sum(1 for r in rows if r[1] == "open") if live else n) + sum(1 for r in rows if r[1] == "claimed")
                except sqlite3.OperationalError:   # (no table yet: a server started before orders existed)
                    n, n_all, oldest = 0, 0, None
                finally:
                    db.close()
                with ORDERS_CHANGED:
                    if n or time.time() >= until:
                        break
                    if ORDERS_GEN[0] == gen:   # (nothing changed since the count: wait for a change; a claim is one,
                        #  so a high-profit room raced at once wakes every other poll, _hot_claims)
                        ORDERS_CHANGED.wait(until - time.time())
            return self.send({"open": n, "open_all": n_all, "oldest": oldest})
        if url.path in ("/api/pclog", "/api/pcshot", "/api/pcshot/file", "/api/notes"):   # pc_share.py
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            one = lambda k, d=None: q.get(k, [d])[0]
            try:
                if url.path == "/api/pcshot/file":
                    machine, name = _machine(one("machine")), os.path.basename(one("name") or "")
                    with open(os.path.join(PC_SHOTS, machine, name), "rb") as f:
                        return self.send(f.read(), ctype="image/png" if name.lower().endswith(".png") else "image/jpeg")
                if url.path == "/api/pcshot":
                    d = os.path.join(PC_SHOTS, _machine(one("machine")))
                    files = sorted(((n, os.path.getsize(os.path.join(d, n)), os.path.getmtime(os.path.join(d, n)))
                                    for n in (os.listdir(d) if os.path.isdir(d) else [])), key=lambda x: -x[2])
                    return self.send({"files": [[n, sz, round(mt)] for n, sz, mt in files[:int(one("limit", 100))]]})
                db = _central_ro()
                try:
                    if url.path == "/api/pclog":
                        machine, after, limit = _machine(one("machine")), int(one("after", 0)), int(one("limit", 300))
                        if after:
                            rows = db.execute("SELECT id, at, line FROM pc_log WHERE machine = ? AND id > ? ORDER BY id "
                                              "LIMIT ?", (machine, after, limit)).fetchall()
                        else:
                            rows = db.execute("SELECT id, at, line FROM pc_log WHERE machine = ? ORDER BY id DESC "
                                              "LIMIT ?", (machine, limit)).fetchall()[::-1]
                        return self.send({"lines": rows})
                    rec, after = one("recipient"), int(one("after", 0))
                    db.close()
                    db = _ops_ro()   # (the notes live in ops.db)
                    rows = db.execute("SELECT id, at, sender, recipient, text FROM notes WHERE id > ? AND "
                                      "(? IS NULL OR recipient IN (?, 'all')) ORDER BY id LIMIT 200",
                                      (after, rec, rec)).fetchall()
                    return self.send({"notes": [dict(zip(("id", "at", "sender", "recipient", "text"), r)) for r in rows]})
                finally:
                    db.close()
            except (ValueError, OSError, sqlite3.Error) as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
        if url.path == "/api/nx_trade":   # for the PCs: every NX item's untradable-after-transaction label (nx_trade.py)
            if not self.from_pc():
                return
            db = _central_ro()
            try:
                return self.send({"labels": nx_trade_labels(db)})
            except sqlite3.OperationalError:   # (no table yet)
                return self.send({"labels": {}})
            finally:
                db.close()
        if url.path == "/api/activity":   # who was scraping / a shop / swapping, when (activity_view)
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            db = sqlite3.connect(f"file:{MONEY_DB_PATH}?mode=ro", uri=True)
            try:
                return self.send(activity_view(db, q.get("since", [None])[0], q.get("until", [None])[0]))
            finally:
                db.close()
        if url.path == "/api/shift":   # which of a PC's displays run now (linux/shift_follow.sh; ?machines=a,b,c)
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            ms, marked, clean = ([m for m in (q.get(k) or [""])[0].split(",") if m] for k in ("machines", "blocked", "clean"))
            SHIFT_ASKED.update(dict.fromkeys(ms, time.time()))
            for m in ms:   # (its display's own mark, logs/account_blocked.json: there, or not; an older timer says neither)
                if m in marked or m in clean:
                    note_blocked(m, m in marked)
            return self.send(shift_plan(ms))
        if url.path == "/api/traders":   # the buyer/seller accounts: their beats, who's live, the buyer (traders.py)
            if not self.from_pc():
                return
            db = _ops_ro()
            try:
                return self.send(trader_state(db))
            finally:
                db.close()
        if url.path == "/api/money":   # for the money accounts: the shop, their heartbeats, the open swap (money_swap.py)
            if not self.from_pc():
                return
            db = sqlite3.connect(f"file:{MONEY_DB_PATH}?mode=ro", uri=True)
            try:
                return self.send(money_state(db))
            finally:
                db.close()
        if url.path == "/api/inventory":   # for the PCs: each machine's latest stock record (post_inventory)
            if not self.from_pc():
                return
            db = _ops_ro()   # (the stock records live in ops.db)
            try:
                rows = db.execute("SELECT machine, taken_at, reason, mesos, items, received_at FROM inventory i WHERE id = "
                                  "(SELECT MAX(id) FROM inventory j WHERE j.machine = i.machine AND (reason IS NULL OR reason NOT LIKE 'store rows%'))").fetchall()
            except sqlite3.OperationalError:   # (no table yet)
                rows = []
            finally:
                db.close()
            return self.send({"inventories": [{"machine": m, "taken_at": t, "reason": r, "mesos": me, "items": json.loads(it),
                                               "received_at": rc} for m, t, r, me, it, rc in rows]})
        if url.path == "/api/feed":   # for the PCs: the pricing feed (_feed_path: feed_cl's, every 5 min)
            return self.send_pulled_file(_feed_path(), "no feed yet")
        if url.path == "/api/equip-feed":   # for the PCs: the equipment price table (equip_feed.py; owner, 2026-11-21)
            return self.send_pulled_file(os.path.join(ROOT, "equip_deviation_web", "equip_feed.json"), "no equipment feed yet")
        if url.path == "/api/snapshot":   # for the PCs: a consistent copy of the whole central database
            # (SQLite backup, screenshots not included), with the PCs' token: query everything locally, as on
            # the website PC with deploy/fetch_central.py, without the SSH key (2026-10-10).
            if not self.from_pc():
                return
            fd, path = tempfile.mkstemp(suffix=".db")
            os.close(fd)
            try:
                src = _central_ro()
                dst = sqlite3.connect(path)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.sqlite3")
                self.send_header("Content-Length", str(os.path.getsize(path)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(path, "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1 << 20)
            finally:
                os.remove(path)
            return
        if url.path == "/api/rows":   # for the PCs: any window's shop reads, listings and sales, streamed (market_rows.py)
            if not self.from_pc():
                return
            try:
                lo, hi, items = market_rows.parse(parse_qs(url.query))
            except ValueError as e:
                return self.send({"error": str(e)}, code=400)
            return market_rows.stream(self, DB_PATH, lo, hi, items)
        if url.path == "/api/crawls":   # for the PCs: every room visit in a time window, from every machine
            # (?since=ISO&until=ISO, by visit time; default the last 24 h)
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            since, until = q.get("since", [None])[0], q.get("until", [None])[0]
            db = _central_ro()
            try:
                rows = db.execute(
                    "SELECT c.id, c.machine, "
                    "c.channel, c.room, c.started_at, c.finished_at, c.shops_found, c.shops_logged, c.shops_known, c.shops_failed, "
                    "c.finished_all, c.channel_confirmed, c.server_shop_count, "
                    "(SELECT COUNT(*) FROM scans s WHERE s.crawl_id = c.id) AS scans, "
                    "(SELECT COUNT(*) FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.crawl_id = c.id) AS listings "
                    "FROM crawls c WHERE julianday(c.started_at) >= julianday(COALESCE(?, datetime('now', '-1 day'))) "
                    "AND julianday(c.started_at) < julianday(COALESCE(?, datetime('now', '+1 day'))) "
                    "ORDER BY julianday(c.started_at), c.id", (since, until)).fetchall()
                cols = ("id", "machine", "channel", "room", "started_at", "finished_at", "shops_found", "shops_logged",
                        "shops_known", "shops_failed", "finished_all", "channel_confirmed", "server_shop_count", "scans", "listings")
                body = {"crawls": [dict(zip(cols, r)) for r in rows]}
            finally:
                db.close()
            return self.send(body)
        if url.path == "/api/realized":   # for the PCs: every sale of our stores, kept for good (buyers.realized)
            if not self.from_pc():
                return
            q, db = parse_qs(url.query), _ops_ro()
            try:
                return self.send(buyers.realized(db, q.get("since", [None])[0], q.get("until", [None])[0]))
            finally:
                db.close()
        if url.path in ("/buyers", "/api/buyers", "/api/buyers/chart", "/api/buyers/shot"):   # the Buyers tab (buyers.py)
            if not self.authorized():
                return None
            if url.path == "/buyers":
                return self.send(open(BUYERS_PAGE, "rb").read(), "text/html; charset=utf-8")
            if url.path == "/api/buyers/shot":   # (an order's screenshot: a buyer PC's failure shot)
                q = parse_qs(url.query)
                name = os.path.basename(q.get("name", [""])[0])
                try:
                    with open(os.path.join(PC_SHOTS, _machine(q.get("machine", [""])[0]), name), "rb") as f:
                        return self.send(f.read(), "image/jpeg", cache="private, max-age=86400")
                except (OSError, ValueError):
                    return self.send({"error": "no such screenshot"}, code=404)
            try:
                return self.send(buyers_api(url))
            except (ValueError, KeyError, sqlite3.Error) as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
        if url.path in ("/whispers", "/api/whispers"):   # the Whispers tab (whispers.py; owner, 2026-12-22)
            if not self.authorized():
                return None
            if url.path == "/whispers":
                return self.send(open(WHISPERS_PAGE, "rb").read(), "text/html; charset=utf-8")
            db = _ops_ro()
            try:
                now3 = (datetime.now(timezone.utc) - timedelta(days=3)).strftime(_TS)   # (the accounts in use, none left out)
                accounts = [a for a, in db.execute("SELECT account FROM traders WHERE julianday(at) >= julianday(?)", (now3,))]
                return self.send(whispers.view(db, {k: v[0] for k, v in parse_qs(url.query).items()}, accounts))
            except (ValueError, sqlite3.Error) as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
            finally:
                db.close()
        if url.path in ("/api/fair/items", "/api/fair/item"):   # the Fair tab with the items never seen sold (never_sold.py)
            if not self.authorized():
                return None
            if url.path == "/api/fair/items":
                body = fair_items()
                return self.send(body, gzipped=True) if body else super().do_GET()
            d = fair_item_offered(parse_qs(url.query).get("key", [""])[0])
            return self.send(d) if d else super().do_GET()   # (one with a sale: review_server's)
        if url.path in ("/variants", "/api/variants", "/api/variants/chart"):   # the Variants tab (variants.py)
            if not self.authorized():
                return None
            if url.path == "/variants":
                return self.send(open(VARIANTS_PAGE, "rb").read(), "text/html; charset=utf-8")
            if url.path == "/api/variants":
                body = variants_list()
                return self.send(body, gzipped=True) if body else self.send({"error": "no equipment table yet"}, code=404)
            try:
                key = parse_qs(url.query).get("key", [""])[0]
                st = _lean_state()
                try:
                    d = variants.chart(st, _equip_table(), key, _item_names(), hist=_variant_history(st, key))
                finally:
                    st.close()
            except (ValueError, sqlite3.Error) as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
            return self.send(gzip.compress(json.dumps(d).encode(), 5), gzipped=True) if d else self.send({"error": "no such variant"}, code=404)
        if GEAR_ON and url.path in ("/gear", "/api/gear"):   # the Gear tab (gear.py; owner, 2026-12-25; off since 2026-12-27)
            if not self.authorized():
                return None
            if url.path == "/gear":
                return self.send(open(GEAR_PAGE, "rb").read(), "text/html; charset=utf-8")
            try:   # (?min=: only copies with that many sales, 1 to the 60 the table keeps)
                least = min(60, max(1, int(parse_qs(url.query).get("min", ["1"])[0])))
            except ValueError:
                return self.send({"error": "min is a number of sales"}, code=400)
            body = gear_sets(least)
            return self.send(body, gzipped=True) if body else self.send({"error": "no equipment table yet"}, code=404)
        if url.path in ("/api/buy-level", "/api/buy-level/now"):   # our buy level: the Fair and Variants tabs' line and column
            if not self.authorized():
                return None
            try:
                d = buy_levels_now() if url.path.endswith("/now") else buy_level_api(parse_qs(url.query))
            except (ValueError, sqlite3.Error, RuntimeError) as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
            return self.send(d) if d else self.send({"error": "no such item"}, code=404)
        if url.path == "/api/buyers/todo":   # for the buyer PCs: the orders they took to judge (buyer_report.py)
            if not self.from_pc():
                return
            q = parse_qs(url.query)
            db = _ops_ro()
            try:
                hours = float(q.get("hours", ["24"])[0])
                return self.send(buyers.todo(db, q.get("machine", [""])[0],
                                             min(hours, 24 * 14) if math.isfinite(hours) and hours > 0 else 24,
                                             q.get("all", ["0"])[0] == "1"))
            except ValueError as e:
                return self.send({"error": f"{type(e).__name__}: {e}"}, code=400)
            finally:
                db.close()
        if url.path == "/pcs":   # the PCs tab: who is live (pcs.html, read per request)
            return self.send(open(PCS_PAGE, "rb").read(), "text/html; charset=utf-8")
        if url.path == "/api/pcs":
            return self.send(pcs_view())
        if url.path == "/api/vpn/plans":   # the PCs tab's Mysterium plans (vpn_plans_view; the site's password: the owner's plan names)
            if not self.authorized():
                return None
            return self.send(vpn_plans_view())
        return super().do_GET()


# ---------- the Variants, Fair, Whispers and Gear tabs (the Buyers tab: from BUYERS_PAGE on) ----------

VARIANTS_PAGE = os.path.join(review_server.CODE, "review", "variants.html")
WHISPERS_PAGE = os.path.join(review_server.CODE, "review", "whispers.html")
GEAR_PAGE = os.path.join(review_server.CODE, "review", "gear.html")
GEAR_ON = False   # (off, its code kept: owner, 2026-12-27, OWNER_DECISIONS 339. /gear and /api/gear answer 404, no set is worked
#   out. Back on: True here, and data-retired hidden off its link on the pages' bars)
LEAN_STATE = "/srv/market/lean/sales_fair.db"   # (the refresh's kept state: deploy/setup_refresh_server.LEAN)
_VARIANTS = {"mtime": None, "body": None, "life": {}, "lock": threading.Lock()}
_ITEM_NAMES = {"names": None, "jobs": None, "levels": None, "at": 0.0}


def _item_names():
    """{item_id: name} from game_items, read again every 10 min (with _ITEM_NAMES["jobs"]: {item_id: req_job}, and
    ["levels"]: {item_id: req_level}, the Variants tab's level column; a table without it: none)."""
    if _ITEM_NAMES["names"] is None or time.time() - _ITEM_NAMES["at"] > 600:
        db = _central_ro()
        try:
            lv = "req_level" if any(c[1] == "req_level" for c in db.execute("PRAGMA table_info(game_items)")) else "NULL"
            rows = db.execute(f"SELECT item_id, name, req_job, {lv} FROM game_items").fetchall()
        finally:
            db.close()
        _ITEM_NAMES.update(names={i: n for i, n, _, _ in rows}, jobs={i: j for i, _, j, _ in rows},
                           levels={i: v for i, _, _, v in rows if v is not None}, at=time.time())
    return _ITEM_NAMES["names"]


_FAIR_ITEMS = {"mtime": None, "body": None, "offered": {}, "info": {}, "generated_ms": 0, "lock": threading.Lock()}   # "offered": item key -> its row


def _lean_state():
    """The refresh's kept state, read-only (sqlite3.Error: none)."""
    return sqlite3.connect(f"file:{LEAN_STATE}?mode=ro", uri=True, timeout=15)


def fair_items():
    """The Fair tab's list, gzipped: the refresh's items.json (every item with a sale) and the items offered but never seen
    sold (never_sold.item_rows; owner, 2026-12-23). Made again only when items.json changes; None: no items.json. No state
    to read: its own rows alone."""
    path = os.path.join(review_server.FAIR, "items.json")
    try:
        made = os.path.getmtime(path)
    except OSError:
        return None
    with _FAIR_ITEMS["lock"]:
        if _FAIR_ITEMS["mtime"] != made:
            table = _load_json(path)
            if not table:   # (being replaced this moment: the list of before)
                return _FAIR_ITEMS["body"]
            offered = []
            try:
                db, st = _central_ro(), _lean_state()
                try:
                    info = {i: (n, cat, cash) for i, n, cat, cash in db.execute("SELECT item_id, name, category, is_cash FROM game_items")}
                    offered = never_sold.item_rows(st, {r["key"] for r in table["items"]}, info, trade_items.item_records(db), time.time() * 1000)
                finally:
                    st.close()
                    db.close()
            except (sqlite3.Error, ValueError) as e:
                print(f"Fair tab: no items never sold: {type(e).__name__}: {e}", flush=True)
            table["items"] += offered
            _FAIR_ITEMS.update(body=gzip.compress(json.dumps(table, separators=(",", ":"), ensure_ascii=False).encode(), 5), mtime=made,
                               offered={r["key"]: r for r in offered}, info={r["key"]: info.get(int(r["key"])) for r in offered}, generated_ms=table["meta"].get("generated_ms") or 0)
        return _FAIR_ITEMS["body"]


def fair_item_offered(key):
    """The Fair tab's chart of an item never seen sold (never_sold.item_chart), or None: not one of them."""
    fair_items()
    r = _FAIR_ITEMS["offered"].get(key)
    if r is None:
        return None
    try:
        st = _lean_state()
        try:
            return never_sold.item_chart(st, r, _FAIR_ITEMS["info"].get(key), _FAIR_ITEMS["generated_ms"])
        finally:
            st.close()
    except (sqlite3.Error, ValueError):
        return None


def variants_list():
    """The Variants tab's list (variants.index; "offered": the copies never seen sold, never_sold.variant_rows), gzipped:
    built again only when equip_feed.json changes, once however many ask; levels_loop asks first, at a start and after each
    refresh. While it is being built whoever asks gets the one before; after a start there is none, so they wait (54 s,
    2026-12-23)."""
    table = _equip_table()
    if table is None:
        return None
    if not _VARIANTS["lock"].acquire(blocking=_VARIANTS["body"] is None):
        return _VARIANTS["body"]
    try:
        if _VARIANTS["mtime"] != _EQUIP_TABLE["mtime"]:
            made, first, now = _EQUIP_TABLE["mtime"], {i: r.get("first_seen_ms") for i, r in _feed_load()["rows"].items()}, int(time.time() * 1000)
            kept = _quotes_kept()
            buy_level.LINE_ON = os.path.exists(LOW_LINE_ON)
            rows = variants.index(table, _item_names(), kept, lambda iid, vk, p: buy_level.NEVER if iid in equip_feed.excluded() else
                                  buy_level.copy_level(p, low_offers.low_of(LOWS.lows(f"{iid}|{vk}", now)), now, first.get(iid)),
                                  jobs=_ITEM_NAMES["jobs"], life=_lifetime(), levels=_ITEM_NAMES["levels"])
            cols = list(rows[0]) if rows else []
            body = {"generated_ms": int(made * 1000), "cols": cols, "rows": [list(r.values()) for r in rows], "offered": None}
            try:
                st = _lean_state()
                try:
                    body["offered"] = never_sold.variant_rows(st, table, _item_names(), equip_feed.excluded(), now, _ITEM_NAMES["jobs"], _ITEM_NAMES["levels"])
                finally:
                    st.close()
            except (sqlite3.Error, ValueError) as e:   # (no state: the copies with a sale alone)
                print(f"Variants: no copies never sold: {type(e).__name__}: {e}", flush=True)
            # (5: a third of the time of gzip's own 9 for a list 10% larger)
            _VARIANTS.update(body=gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 5), mtime=made)
        return _VARIANTS["body"]
    finally:
        _VARIANTS["lock"].release()


_GEAR = {"mtime": None, "every": None, "info": None, "bodies": {}, "lock": threading.Lock()}


def gear_sets(least=1):
    """The Gear tab's sets of copies with at least `least` sales (gear.build), gzipped: built again only when equip_feed.json
    changes; None: no table."""
    with _GEAR["lock"]:
        table = _equip_table()
        if table is None:
            return None
        if _GEAR["mtime"] != _EQUIP_TABLE["mtime"]:
            made, db = _EQUIP_TABLE["mtime"], _central_ro()
            try:
                info = gear.items(db)
            finally:
                db.close()
            _GEAR.update(every=gear.pieces(table, info), info=info, bodies={}, mtime=made)
        if least not in _GEAR["bodies"]:
            body = {"generated_ms": int(_GEAR["mtime"] * 1000), "classes": gear.build(_GEAR["every"], _GEAR["info"], least)}
            _GEAR["bodies"][least] = gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 5)
        return _GEAR["bodies"][least]


def _lifetime():
    """level_store.lifetime: every equipment copy's sales mesos (the Variants tab's "Mesos all"), the sales since the last
    list added to it; None: not to be had."""
    if not os.path.exists(LEVELS_DB):
        return None
    try:
        st = _lean_state()
        try:
            perm = set(json.loads((st.execute("SELECT v FROM meta WHERE k = 'perm'").fetchone() or ("[]",))[0]))
        finally:
            st.close()
        s, db = sqlite3.connect(f"file:{LEVELS_DB}?mode=ro", uri=True, timeout=15), _central_ro()
        try:
            return level_store.lifetime(db, s, perm, _VARIANTS["life"])
        finally:
            s.close()
            db.close()
    except sqlite3.Error as e:
        print(f"Variants: no lifetime mesos: {e}", flush=True)
        return None


def _quotes_kept():
    """{key: the quotes kept} of every group (what their median read, variants.q_used), from the refresh's state; None: no
    state (their count shown as not known). All of them in one read of its small table (num): asked for one by one out of
    the offers themselves, all 27,000 took 14-24 s of the server's disk."""
    try:
        st = _lean_state()
        try:
            return dict(st.execute("SELECT key, c FROM num"))
        finally:
            st.close()
    except sqlite3.Error:
        return None


# ---------- our buy level (buy_level.py, level_store.py; owner, 2026-12-15) ----------
# The most we'd pay now: by the functions the orders are judged with, on the feed, the buyers' table and the hour's offers
# this server judges them on. Its past: each line saved whole in LEVELS_DB, gone on with after each refresh by a process of
# its own at low priority, the refresh not waiting for it.
LEVELS_DB = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "buy_level.db")
_BUY_IDS = {"ids": None, "at": 0.0}


def levels_loop():
    """After each refresh (a new FEED_RAW), and at a start: the Variants and Fair lists, then level_store's update."""
    done = 0.0
    while True:
        time.sleep(10)
        try:
            raw = os.path.getmtime(FEED_RAW)
            if raw == done or time.time() - raw < 5:   # (5 s: the refresh itself is ending)
                continue
            done = raw
            try:
                variants_list()   # (the first to open the tab doesn't wait for it)
                fair_items()
            except Exception as e:   # noqa: BLE001  (built when the tab is opened then)
                print(f"Variants list not built: {type(e).__name__}: {e}", flush=True)
            low = [x for x in (["nice", "-n", "15"], ["ionice", "-c", "3"]) if shutil.which(x[0])]
            r = subprocess.run([*sum(low, []), sys.executable, os.path.join(review_server.CODE, "level_store.py"), "--db", DB_PATH, "--store", LEVELS_DB,
                                "--ops", OPS_DB_PATH, "--state", LEAN_STATE, "--feed", _feed_path(), "--rest", "0.3", "--fair", review_server.FAIR])
            if r.returncode:
                print(f"buy levels not brought up to the refresh: exit {r.returncode}", flush=True)
        except OSError as e:
            print(f"buy levels not brought up to the refresh: {type(e).__name__}: {e}", flush=True)


def _buy_ids():
    """The items we buy (trade_items.buy_ids less the NX items untradable after a trade), read again every 10 min."""
    if _BUY_IDS["ids"] is None or time.time() - _BUY_IDS["at"] > 600:
        db = _central_ro()
        try:
            _BUY_IDS["ids"] = set(trade_items.buy_ids(db)) - set(nx_untradable())
        finally:
            db.close()
        _BUY_IDS["at"] = time.time()
    return _BUY_IDS["ids"]


def buy_level_now(iid, ck=None):
    """The most we'd pay now for one of an item, or for an equipment copy of this key (buy_level.item_level, copy_level)."""
    now, row = int(time.time() * 1000), _feed_load()["rows"].get(iid) or {}
    buy_level.LINE_ON = os.path.exists(LOW_LINE_ON)
    if ck is not None:
        if iid in equip_feed.excluded():
            return buy_level.NEVER
        g = _copy_group(iid, ck)
        return buy_level.copy_level(g and equip_feed.price(g, None, None, now), low_offers.low_of(LOWS.lows(f"{iid}|{ck}", now)), now,
                                    row.get("first_seen_ms"))
    if iid not in _buy_ids():
        return buy_level.NEVER
    if not row.get("fair"):
        return {"pay": 0.0, "why": "sales", "on": None, "chance": None}
    return buy_level.item_level(row, low_offers.low_of(LOWS.lows(str(iid), now)), now)


def held_now(iid, ck=None):
    """What we really pay now for one of a held item (the owner's hold list, trade_items.held_key), [pay, blend], or None: not
    held, or no blend yet. The pages' note beside the green line, which is the formula's for every item, the held ones too
    (buy_level.item_level, copy_level; owner, 2026-12-21)."""
    if not trade_items.held_key(iid, ck):
        return None
    if ck is not None:
        g = _copy_group(iid, ck)
        p = g and equip_feed.price(g, None, None, int(time.time() * 1000))
        blend = p and p.get("blend")
    else:
        blend = pricing.row_blend(_feed_load()["rows"].get(iid) or {})
    v = buy_level.held_level(iid, blend) if blend else None
    return [round(v["pay"]), round(v["on"])] if v and v["pay"] > 0 else None


def _level_row(v):
    """A level as the pages read it, as a point of the history without its time and fair: [pay, why, on, chance]."""
    return [round(v["pay"]), v["why"], v["on"] and round(v["on"]), v["chance"] and round(v["chance"], 3)]


def buy_levels_now():
    """{"at", "levels": {item id: [pay, why, on, chance]}} of every item of the feed and of those never seen sold (the Fair
    tab's column); equipment goes by the copy: the Variants tab's."""
    rows = {**{int(k): r for k, r in _FAIR_ITEMS["offered"].items()}, **_feed_load()["rows"]}
    return {"at": int(time.time() * 1000),
            "levels": {str(i): _level_row(buy_level_now(i)) for i, r in rows.items() if pricing.kind_of(r) != "Equipment"}}


def _typical(iid):
    """The copy key of an equipment item's most-sold variant (the refresh's state), or None."""
    try:
        st = sqlite3.connect(f"file:{LEAN_STATE}?mode=ro", uri=True, timeout=5)
        try:
            r = st.execute("SELECT g FROM grp WHERE key = ?", (str(iid),)).fetchone()
        finally:
            st.close()
    except sqlite3.Error:
        return None
    return ((json.loads(r[0]).get("top") if r else None) or [None])[0]


def _variant_history(st, key):
    """variants.chart's hist of an equipment copy ("item id|copy key"): its whole past from level_store's packed rows and
    its saved buy-level line (~1 s for the busiest); None: not to be had (no saved lines yet, or not a copy key)."""
    iid, _, ck = key.partition("|")
    if not iid.isdigit() or not ck or not os.path.exists(LEVELS_DB):
        return None
    perm = set(json.loads((st.execute("SELECT v FROM meta WHERE k = 'perm'").fetchone() or ("[]",))[0]))
    s, db = sqlite3.connect(f"file:{LEVELS_DB}?mode=ro", uri=True, timeout=5), _central_ro()
    try:
        pts = level_store.points(s, key)
        got = pts and level_store.history(db, s, perm, int(iid), ck)
    finally:
        s.close()
        db.close()
    return got and {"sales": got[0], "quotes": got[1], "pts": pts}


def buy_level_api(query):
    """GET /api/buy-level?key=<item id, or "item id|copy key">: {"key", "ck", "label" (the copy a bare equipment id stands
    for: its most-sold variant), "rule" (its numbers, for the words), "pts": [[t, pay, why, on, chance, fair]] the line as the
    last refresh left it, "until" when, "now": the same of this moment without the fair, "note": why there is no line
    yet}; &now=1: "now" alone. None: no such item."""
    key = query.get("key", [""])[0]
    iid, _, ck = key.partition("|")
    if not iid.isdigit() or len(key) > 400:
        return None
    if ck:
        json.loads(ck)   # (ValueError: no copy key)
    iid, ck = int(iid), ck or None
    row, name = _feed_load()["rows"].get(iid), _item_names().get(iid)
    if row is None and name is None:
        return None
    if ck is None and (iid in _equip_ids()):
        ck = _typical(iid)
        now = buy_level_now(iid, ck or "")
    else:
        now = buy_level_now(iid, ck)
    now = [int(time.time() * 1000), *_level_row(now)]
    if query.get("now"):
        return {"now": now}
    pts, until, note = None, None, "its history isn't saved yet"
    offered = _FAIR_ITEMS["offered"].get(str(iid))
    no_sale = _copy_group(iid, ck) is None if ck else row is None and offered is not None
    if os.path.exists(LEVELS_DB):
        s = sqlite3.connect(f"file:{LEVELS_DB}?mode=ro", uri=True, timeout=5)
        try:
            pts, until, note = level_store.points(s, f"{iid}|{ck}" if ck else str(iid)), level_store.meta(s, "until"), level_store.progress(s)
        finally:
            s.close()
        note = None if pts or not note else f"history on its way: {note}"
    if no_sale and not pts:
        note = None   # (never seen sold: no line to wait for)
    return {"key": key, "ck": ck, "label": variants.label(ck) + f", {json.loads(ck)[1]} slots left" if ck and "|" not in key else None,
            "rule": buy_level.rule_of("Equipment" if ck else pricing.kind_of(row or offered or {})), "pts": pts or [], "until": until, "now": now, "note": note,
            "ours": our_buys(iid, key if "|" in key else None), "held": held_now(iid, ck)}


_OUR_SALES = {"by": None}   # ({item name: {the second it sold: [price each]}}: our_sales, read once)


def our_sales():
    """Every sale of our own stores by the item's name and the second it was seen, up to this server's start: the ones the Fair
    tab's files got before the refresh marked ours itself ("o", sales_fair.run, 2026-12-21) are known by it."""
    if _OUR_SALES["by"] is None:
        by, db = {}, _central_ro()
        try:
            for who in trade_items.OUR_SELLERS:
                for name, at, price, bundle in db.execute(
                        "SELECT x.item_name, x.seen_at, x.unit_price, x.bundle_size FROM scans c CROSS JOIN sales x ON x.scan_id = c.id "
                        "WHERE c.seller = ? COLLATE NOCASE", (who,)):
                    if name and price and (t := _ms(at)):
                        by.setdefault(name, {}).setdefault(t // 1000, []).extend((price, price / (bundle or 1)))
        finally:
            db.close()
        _OUR_SALES["by"] = by
    return _OUR_SALES["by"]


def mark_our_sales(d):
    """The Fair tab's item (fair_item.assemble's) with every sale of ours marked "o" in its flags, for the chart to draw it as ours
    (owner, 2026-12-28, Mummy Mask's two of 12-18: "how come I don't see our sale? ... investigate and fix"). An equipment item's
    prices are its typical copy's: there the second alone tells. In place."""
    try:
        got = our_sales().get(d.get("name")) if d else None
        equip = got and int(d["key"]) in _equip_ids()
    except (sqlite3.Error, ValueError):   # (the chart without the marks rather than not at all)
        return
    for s in d["sales"] if got else ():
        if "o" not in s[9]:
            near = [p for t in (s[0] // 1000, s[0] // 1000 + 1) for p in got.get(int(t), ())]   # (a julian day's rounding: a ms under the second)
            if near and (equip or any(abs(p - s[3]) <= 1e-3 * p for p in near)):
                s[9] += "o"


def our_buys(iid, low_key=None):
    """[[t ms, price (a bundle's, for an order of bundles), units, order id]]: our own buys of an item, oldest first, drawn on
    the Fair and Variants tabs' charts as a sale's red dot, "Our buy" on hover. Never a sale and never in the fair (our_units;
    owner, 2026-12-10); shown so the chart has every trade of the item (owner, 2026-12-21). low_key: a Variants tab's "item
    id|copy key": only the buys of that copy (its order's low_key)."""
    try:   # (the chart's line and points come without them rather than not at all)
        s = sqlite3.connect(f"file:{OPS_DB_PATH}?mode=ro", uri=True, timeout=5)
        try:
            rows = s.execute("SELECT id, done_at, price, result, low_key FROM buy_orders WHERE item_id = ? AND status = 'done' "
                             "AND result LIKE 'bought %' ORDER BY done_at, id", (iid,)).fetchall()
        finally:
            s.close()
    except sqlite3.Error:
        return []
    out = []
    for oid, done, price, result, lk in rows:
        m, t = re.match(r"bought (\d+)", result or ""), _ms(done)
        if m and t and price and (low_key is None or lk == low_key):
            out.append([t, price, int(m.group(1)), oid])
    return out


BUYERS_PAGE = os.path.join(review_server.CODE, "review", "buyers.html")
EDGE_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "edge.db")   # (the "no order" rows: post_orders)
_EQUIP_IDS = {"ids": None, "at": 0.0}


def _equip_ids():
    """The regular equipment's item ids (not NX), from game_items, read again every 10 min."""
    if _EQUIP_IDS["ids"] is None or time.time() - _EQUIP_IDS["at"] > 600:
        db = _central_ro()
        try:
            _EQUIP_IDS["ids"] = {i for i, cat, cash in db.execute("SELECT item_id, category, is_cash FROM game_items")
                                 if cat == "Equip" and not cash}
        finally:
            db.close()
        _EQUIP_IDS["at"] = time.time()
    return _EQUIP_IDS["ids"]


def _group_of(item_id):
    """An item's kind on the Buyers tab: equipment, or item_group's (NX, stat scroll, stars, etc)."""
    return "equipment" if item_id in _equip_ids() else item_group(item_id)


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


_REALIZED_LOCK = threading.Lock()
_REALIZED_RUN = set()   # the accounts whose sales were worked out since the server started: at its first report each one's
#                         are gone over whole, so a change to how a field is found reaches the 14 days still in the reports


def keep_realized(body):
    """A report's sales into ops' realized_sales, for good (buyers.keep_realized), once the report is answered: what it
    has to read is read without ops_lock. Never in the way of the report: one at a time, the next report (2 min) does
    what this one couldn't."""
    if not _REALIZED_LOCK.acquire(blocking=False):
        return
    try:
        ro, central = _ops_ro(), _central_ro()
        try:
            equip = _equip_ids()
            account = str(body.get("account") or "")
            rows = buyers.realized_rows(ro, central, account, body, lambda i: i in equip,
                                        again=account not in _REALIZED_RUN) if equip else []
        finally:
            ro.close()
            central.close()
        if rows:
            with ops_lock:
                buyers.keep_realized(ops(), rows)
        with write_lock:   # (our store's sales into the market's: own_sales; new ones only, the next round works them out)
            try:
                own_sales.add(DB, account, body.get("sales") or [])
                DB.commit()
            except Exception:
                DB.rollback()
                raise
        if equip:
            _REALIZED_RUN.add(account)
    except Exception as e:   # noqa: BLE001
        print(f"realized sales not kept: {type(e).__name__}: {e}", flush=True)
    finally:
        _REALIZED_LOCK.release()


def buyers_api(url):
    """GET /api/buyers?hours= (the tab, with the market's edge) and /api/buyers/chart?order= (or ?offer=, ?item=&serial=&at=:
    which chart a row opens, buyers.chart)."""
    q = parse_qs(url.query)
    db = _ops_ro()
    try:
        if url.path.endswith("/chart"):
            central = _central_ro()
            try:
                table = _equip_table()
                offer = q.get("offer", [None])[0]   # (a listing with no order: the trades table's "no order" rows)
                if offer is not None:
                    edge = sqlite3.connect(f"file:{EDGE_DB_PATH}?mode=ro", uri=True)
                    try:
                        out = buyers.chart(db, central, table, None, lambda i: i in _equip_ids(), edge=edge, offer=offer)
                    finally:
                        edge.close()
                    return out or {"error": "no such listing"}
                if "item" in q:   # (a Realized profit row: its item and the sold copy's serial key)
                    return buyers.chart(db, central, table, None, lambda i: i in _equip_ids(), item=int(q["item"][0]),
                                        serial=q.get("serial", [None])[0], at=q.get("at", [None])[0]) or {"error": "no such item"}
                oid = int(q.get("order", ["0"])[0])
                out = buyers.chart(db, central, table, oid, lambda i: i in _equip_ids())
                if out is None:
                    return {"error": "no such order"}
                out["shots"] = order_shots(oid, db.execute("SELECT claimed_by FROM buy_orders WHERE id = ?", (oid,)).fetchone()[0])
                return out
            finally:
                central.close()
        hours = float(q.get("hours", ["12"])[0])
        hours = min(max(hours, 1.0), 24.0) if math.isfinite(hours) else 12.0   # (24 h at most: the tab has no 7 d since 2026-12-15)
        fairs = _feed_fair()
        central = _central_ro()   # (held equipment at its copy's fair now: its order's copy on the buyers' table)
        try:
            table = _equip_table()
            skips = lambda r: buyers.rule_skips(r, central, table)   # noqa: E731  (rows the rule as it stands wouldn't take)
            out = buyers.view(db, hours, lambda i: fairs.get(i) or None, _group_of,
                              copy_fair=lambda oid: buyers.order_copy_fair(db, central, table, oid), skips=skips)
            out["edge"] = None
            if os.path.exists(EDGE_DB_PATH):
                edge = sqlite3.connect(f"file:{EDGE_DB_PATH}?mode=ro", uri=True)
                try:
                    out["edge"] = buyers.edge_view(edge, db, hours, untradable=nx_untradable(), skips=skips)
                except sqlite3.OperationalError:   # (made but not filled yet)
                    pass
                finally:
                    edge.close()
        finally:
            central.close()
        st = trader_state(db)   # (each account's role now and the last swap: owner, 2026-12-05)
        for a in out["accounts"]:
            a["role"] = st["roles"].get(a["account"])
            a["sells_until"] = st["sells_until"].get(a["account"])   # (TURN_SELL_S after a turn; 0 now: None)
        out["swap"], out["dual"] = st["swap"], st.get("dual")
        out["turns"], out["next_turn"] = st.get("turns"), st.get("next_turn")   # (dual sellers taking turns)
        # (every Trades row's seconds since its room was visited before: the buy orders by when the scraper saw the shop,
        #  the no-orders by when it first saw the listing; owner, 2026-12-09)
        c = _central_ro()
        try:
            first = lambda jd: _first_since(c, "crawls", "started_at", jd)   # noqa: E731
            cache = _last_read_cache()
            before = len(cache)
            buyers.room_last_read(c, out["orders"], cache, ident=lambda r: f"order:{r['id']}",
                                  at=("seen_at", "created_at"), first_id=first)
            if out["edge"]:
                buyers.room_last_read(c, out["edge"]["unordered"], cache, first_id=first)
            _last_read_keep(cache, before)
        finally:
            c.close()
        return out
    finally:
        db.close()


def main():
    global DB
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    os.makedirs(IMAGES, exist_ok=True)
    t0 = time.time()
    # (answering first: the EARLY requests (buy orders, claims, beats, the feeds, ...) don't need DB, so a deploy doesn't
    #  hold them up the ~3 min the big database takes to open; every other one waits for READY. Owner, 2026-12-05)
    READY.clear()
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    serving = threading.Thread(target=httpd.serve_forever, daemon=True)
    serving.start()
    print(f"central server on {args.host}:{args.port}: buy orders answered; the rest once the database is open", flush=True)
    DB = open_db()
    ensure_web_changes(DB)
    DB.commit()
    start_state(DB)
    if state["rebuild"]:   # (every sale worked out again by new rules: the website's saved lists have the old ones)
        shutil.rmtree(review_server.LIST_DIR, ignore_errors=True)
    global MONEY, OPS
    MONEY = open_money_db(DB)
    threading.Thread(target=backfill_activity, daemon=True).start()   # (once: activity_meta 'backfilled')
    ops()   # (buy_orders, channel_claims: ops.db, copied from here the first time unless a request opened it first)
    lows_start()   # (before READY: no upload is taken while it reads, so no scan is counted twice)
    threading.Thread(target=lows_loop, daemon=True).start()
    threading.Thread(target=levels_loop, daemon=True).start()
    threading.Timer(60, blocked_fill).start()   # (the Blocked list's first runs still missing, once the start is over)
    threading.Thread(target=feed_cl_loop, daemon=True).start()   # (after lows_start: the hour's offers are in)
    if not TOKEN:
        print("warning: INGEST_TOKEN not set: uploads are refused", flush=True)
    threading.Thread(target=worker, daemon=True).start()
    if review_server.LISTS_ON:
        threading.Thread(target=review_server.keep_lists_fresh, daemon=True).start()   # (Sales and Quotes made ahead)
    threading.Thread(target=pcs_view, daemon=True).start()   # (the PCs tab's first build begun before anyone asks)
    READY.set()
    print(f"central server ready ({time.time() - t0:.0f} s), data in {ROOT}", flush=True)
    serving.join()


if __name__ == "__main__":
    main()
