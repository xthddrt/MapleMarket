"""Where the research code finds the repository, the research snapshot and its working files (one place, so
the code runs from any checkout: this PC's, or /srv/market/research on the central server).

    MM_REPO  the repository root (sales.py; central/ for this PC's copies). Default: the folder above research/
             (this file's location).
    MM_WORK  one folder for every working file: research.db (the frozen snapshot), the caches (quotes/,
             harness/, backtest/), scalp_web, the refresh's log and lock. Default: unset, which keeps everything
             where it always was (central/research.db, each cache next to its code, central/scalp_web).
    MM_DB    the snapshot to read. Default: MM_WORK/research.db when MM_WORK is set, else REPO/central/research.db.
    MM_TAG   another snapshot's cache suffix (as before: prepared.pkl.<tag>, harness/cache_<tag>/...).
    MM_LEAN  1 (the server's refresh): the caches keep only the columns the Scalp export reads (less memory; the
             results are the same). Default: unset, everything as before.

Every module imports this with research/ on sys.path (each adds it from its own location).

Snapshot identity (code review 1.7 and 2.3):
    fingerprint(db)            what a cache was built from: the snapshot's real path, last scan, row counts and
                               max ids, a few content sums, the corrections/exclusions, MM_LEAN and a keying
                               version. Two snapshots with the same fingerprint give the same caches.
    stamp_pickle(path, fp)     record it next to a cache (<path>.stamp.json), after the cache is written;
    check_stamp(path, fp)      True only when that record exists, equals fp and the cache is the file stamped
                               (else rebuild, or raise); stamp_diff(path, fp) says what differs.
    duplicate_sales(db)        the sale ids counted twice (one shop listing compared twice, from a misread seller
                               name), found by content, not by id: sale ids are renumbered between snapshots.
"""
import json
import os
import sqlite3
import urllib.parse

RESEARCH = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("MM_REPO") or os.path.dirname(RESEARCH)
WORK = os.path.abspath(os.environ["MM_WORK"]) if os.environ.get("MM_WORK") else None
TAG = os.environ.get("MM_TAG", "")
LEAN = os.environ.get("MM_LEAN") == "1"
DB = os.environ.get("MM_DB") or (os.path.join(WORK, "research.db") if WORK else os.path.join(REPO, "central", "research.db"))


def ro_uri(path=None):
    """The read-only SQLite URI of a snapshot (default: DB)."""
    return f"file:{urllib.parse.quote(path or DB)}?mode=ro"


def last_scan_jd(path=None):
    """The snapshot's last scan, julian days (T_END everywhere)."""
    db = sqlite3.connect(ro_uri(path), uri=True)
    try:
        return db.execute("SELECT MAX(julianday(scanned_at)) FROM scans").fetchone()[0]
    finally:
        db.close()


def work_dir(default, name):
    """A module's working folder: MM_WORK/<name> when MM_WORK is set, else `default` (its folder until now)."""
    return os.path.join(WORK, name) if WORK else default


# ---------------------------------------------------------------- snapshot identity (review 2.3)

FP_VERSION = 2        # the fingerprint's own format; bump when its fields change (every stamp then mismatches)
                      # (2: content sums of item_id / bundle_size / sold_after / seen_at / kind / prev_listing_id /
                      # scans.complete: in-place edits that write no correction)
KEYING = "v2"         # the item keying the caches are built on (engine._rekey: key = item_id). A module whose
                      # keying changes passes its own string, or this is bumped, so old caches stop matching.


def _db_path(db):
    """The file behind a path, a 'file:' URI, an open connection or None (DB)."""
    if db is None:
        return DB
    if isinstance(db, sqlite3.Connection):
        for _, name, file in db.execute("PRAGMA database_list"):
            if name == "main":
                return file
        raise ValueError("connection has no main database")
    db = os.fspath(db)
    if db.startswith("file:"):
        p = db[5:].split("?", 1)[0]
        if p.startswith("//"):                      # file://host/path (host empty or localhost)
            p = "/" + p[2:].split("/", 1)[1]
        return urllib.parse.unquote(p)
    return db


def _open(db):
    """(connection, close_it): read-only unless an open connection was passed."""
    if isinstance(db, sqlite3.Connection):
        return db, False
    path = _db_path(db)
    if not os.path.exists(path):                    # mode=ro would fail with a vaguer message
        raise FileNotFoundError(f"snapshot not found: {path}")
    return sqlite3.connect(ro_uri(path), uri=True), True


def _has_table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


_CONTENT_SUMS = (   # (fingerprint field, table, the column it reads, SQL); julianday sums resolve about 1 s
    ("listings_item_sum", "listings", "item_id", "TOTAL(item_id)"),
    ("listings_bundle_sum", "listings", "bundle_size", "TOTAL(bundle_size)"),
    ("scans_complete_sum", "scans", "complete", "TOTAL(complete)"),
    ("sales_bundle_sum", "sales", "bundle_size", "TOTAL(bundle_size)"),
    ("sales_after_sum", "sales", "sold_after", "TOTAL(julianday(sold_after))"),
    ("sales_seen_sum", "sales", "seen_at", "TOTAL(julianday(seen_at))"),
    ("sales_prev_listing_sum", "sales", "prev_listing_id", "TOTAL(prev_listing_id)"),
    ("sales_listing_sum", "sales", "listing_id", "TOTAL(listing_id)"),
    ("sales_sold_n", "sales", "kind", "TOTAL(kind = 'sold')"),
    ("sales_partial_n", "sales", "kind", "TOTAL(kind = 'partial')"),
    ("sales_first_sight_n", "sales", "kind", "TOTAL(kind IN ('sold_on_first_sight', 'partial_on_first_sight'))"),
)


def _columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def fingerprint(db=None, keying=KEYING, lean=None):
    """The identity of a snapshot, as a JSON-able dict (equal dicts = the same data for every cache).

    db: a path, a 'file:' URI, an open sqlite3 connection, or None (DB). lean: default MM_LEAN.
    Counts and max ids catch added rows; the content sums catch rows changed in place (central_server.correct()
    edits listings/sales without adding a scan); corrections/exclusions are counted too. The file's mtime is
    deliberately not used (a copy of the same snapshot is the same data); its real path is."""
    con, close = _open(db)
    try:
        one = lambda sql: list(con.execute(sql).fetchone())   # noqa: E731
        fp = {"fp_version": FP_VERSION,
              "realpath": os.path.realpath(_db_path(db)),
              "lean": bool(LEAN if lean is None else lean),
              "keying": str(keying)}
        # One pass over each table (review 2026-11-22: a SELECT per sum read listings 3 times, sales 9 and scans twice,
        # 2.4 s with the file in memory and 53 s when it wasn't, at every step of the refresh): the same sums, together.
        # content sums of the other columns the caches read (review follow-up: an upsert or recomputation that
        # writes no correction row still changes the fingerprint). A column an older snapshot lacks gives None.
        cols = {t: _columns(con, t) for t in ("listings", "scans", "sales")}
        base = {"scans": [("last_scan", "MAX(scanned_at)"), ("last_scan_jd", "MAX(julianday(scanned_at))"), ("scans_n", "COUNT(*)"),
                          ("scans_max_id", "MAX(id)"), ("scans_excluded_n", "COUNT(excluded)")],
                "listings": [("listings_n", "COUNT(*)"), ("listings_max_id", "MAX(id)"), ("listings_sold_n", "TOTAL(sold)"),
                             ("listings_price_sum", "TOTAL(price)"), ("listings_qty_sum", "TOTAL(quantity)")],
                "sales": [("sales_n", "COUNT(*)"), ("sales_max_id", "MAX(id)"), ("sales_qty_sum", "TOTAL(quantity)"),
                          ("sales_price_sum", "TOTAL(unit_price)"), ("sales_item_sum", "TOTAL(item_id)")]}
        for table in ("scans", "listings", "sales"):
            exprs = base[table] + [(name, expr) for name, t, col, expr in _CONTENT_SUMS if t == table and col in cols[table]]
            for (name, _), v in zip(exprs, one(f"SELECT {', '.join(e for _, e in exprs)} FROM {table}")):
                fp[name] = v
        for name, table, col, expr in _CONTENT_SUMS:
            fp.setdefault(name, None)
        for t, extra in (("corrections", ", MAX(at)"), ("auto_exclusions", ""), ("deleted", "")):
            if _has_table(con, t):
                r = one(f"SELECT COUNT(*){extra} FROM {t}")
                fp[t + "_n"] = r[0]
                if extra:
                    fp[t + "_max_at"] = r[1]
            else:
                fp[t + "_n"] = None
                if extra:
                    fp[t + "_max_at"] = None
        return fp
    finally:
        if close:
            con.close()


def _stamp_path(obj_path):
    return os.fspath(obj_path) + ".stamp.json"


def _file_id(obj_path):
    """Which file was stamped (size + mtime), so a cache rewritten without a new stamp is not taken as fresh.
    None for a directory cache (work_v3/cache): only its fingerprint is checked."""
    if os.path.isdir(obj_path):
        return None
    st = os.stat(obj_path)
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}


def stamp_pickle(obj_path, fp):
    """Record fp next to a cache just written (<obj_path>.stamp.json, written atomically). Call it after the
    cache file is complete (and after any os.replace of it)."""
    if not os.path.exists(obj_path):
        raise FileNotFoundError(f"no cache to stamp: {obj_path}")
    rec = {"fingerprint": fp, "file": _file_id(obj_path)}
    sp = _stamp_path(obj_path)
    tmp = sp + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    os.replace(tmp, sp)
    return sp


def stamp_diff(obj_path, fp):
    """What differs between a cache's stamp and fp: {} when it matches, None when there is no cache or no stamp,
    else {field: (stamped, now)} (field 'file' when the cache was rewritten after it was stamped)."""
    sp = _stamp_path(obj_path)
    if not (os.path.exists(obj_path) and os.path.exists(sp)):
        return None
    try:
        with open(sp) as f:
            rec = json.load(f)
        old = rec["fingerprint"]
    except (OSError, ValueError, KeyError, TypeError):
        return {"stamp": ("unreadable", sp)}
    fp = json.loads(json.dumps(fp))                 # compare as stored (tuples -> lists, etc.)
    diff = {k: (old.get(k), fp.get(k)) for k in sorted(set(old) | set(fp)) if old.get(k) != fp.get(k)}
    now = _file_id(obj_path)
    if rec.get("file") != now:
        diff["file"] = (rec.get("file"), now)
    return diff


GROWS = ("scans_n", "scans_max_id", "listings_n", "listings_max_id", "sales_n", "sales_max_id")   # (and the sums over them)
KEPT = ("corrections_n", "corrections_max_at", "auto_exclusions_n", "deleted_n", "scans_excluded_n")


def earlier_state(obj_path, fp):
    """True when the cache was made from an EARLIER STATE of the snapshot fp is of: the same file, kind and keying, every
    count and last id no larger, and nothing corrected, removed or excluded since (KEPT equal). The tables only grow (no
    row of scans, listings or sales differed between two copies an hour apart, 2026-11-22; deploy/fetch_central.py
    --delta checks it at every fetch), so what the cache says of its rows still holds; rows added since aren't in it.
    For a cache keyed by row id that a reader may use a few hours old (the equipment model's factors)."""
    d = stamp_diff(obj_path, fp)
    if d is None or "file" in d or "stamp" in d:
        return False
    if d == {}:
        return True
    grown = all(k in GROWS or k.endswith("_sum") or k.startswith("sales_") or k in ("last_scan", "last_scan_jd",
                                                                                   "listings_sold_n") for k in d)
    return grown and not any(k in d for k in KEPT) and all(
        d[k][0] is not None and d[k][1] is not None and d[k][0] <= d[k][1] for k in GROWS if k in d)


def check_stamp(obj_path, fp):
    """True only when the cache exists, has a stamp equal to fp, and is the file that was stamped. A cache
    without a stamp (every cache written before this existed, e.g. the *.s1 ones) is False: rebuild it from its
    snapshot (MM_DB/MM_TAG), which reproduces it."""
    return stamp_diff(obj_path, fp) == {}


# ---------------------------------------------------------------- double-counted sales (review 1.7)

DUP_MATCH = ("item_id", "item_name", "quantity", "unit_price", "bundle_size")   # must equal the kept twin's


def duplicate_sales(db=None, expect=None):
    """The ids of sales counted twice, to drop: among sales sharing a non-null prev_listing_id (the same shop
    listing compared twice, after a misread seller name continued the session), keep the earliest by
    (julianday(seen_at), id) and return the others, sorted.

    Raises AssertionError when a dropped row does not match its kept twin on DUP_MATCH (not a plain repeat:
    look at it), or when expect (the number the caller knows of) is given and differs. Only sold/partial sales
    have a prev_listing_id; first-sight sales are never returned. Known: research_s1.db 46676/46677 (Bronze Ore x10
    @309, Topaz Ore x2 @349), the 2026-10-10 research.db 26087/26088 (the same two, renumbered)."""
    con, close = _open(db)
    try:
        cols = ", ".join(DUP_MATCH)
        rows = con.execute(
            f"SELECT id, prev_listing_id, julianday(seen_at), kind, {cols} FROM sales "
            "WHERE prev_listing_id IN (SELECT prev_listing_id FROM sales WHERE prev_listing_id IS NOT NULL "
            "                          GROUP BY prev_listing_id HAVING COUNT(*) > 1)").fetchall()
    finally:
        if close:
            con.close()
    groups = {}
    for r in rows:
        groups.setdefault(r[1], []).append(r)
    drop = []
    for pl, g in groups.items():
        g.sort(key=lambda r: (r[2] is None, r[2] or 0.0, r[0]))
        kept = g[0]
        for r in g[1:]:
            bad = [c for c, a, b in zip(DUP_MATCH, kept[4:], r[4:]) if a != b]
            if bad:                                 # (raise, not assert: must hold under python -O too)
                raise AssertionError(f"sale {r[0]} repeats prev_listing_id {pl} of sale {kept[0]} but differs on "
                                     f"{bad}: {dict(zip(DUP_MATCH, r[4:]))} vs {dict(zip(DUP_MATCH, kept[4:]))}")
            if r[3] not in ("sold", "partial"):
                raise AssertionError(f"sale {r[0]} ({r[3]}) has a prev_listing_id")
            drop.append(r[0])
    drop.sort()
    if expect is not None and len(drop) != expect:
        raise AssertionError(f"expected {expect} double-counted sales, found {len(drop)}: {drop}")
    return drop
