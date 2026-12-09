"""The market's rows for any time window and any items, streamed (owner, 2026-12-09: "can we not just pull the data from
the server for just those items and just that time period? ... can we not build the server so it is robust in that way
so we don't have to pull all each time"; "i want it to have the ability to do alot of items if not all at any time
period long or short. so dont limit me in how you build it"). The central server answers

    GET /api/rows?from=<ms>&to=<ms>[&items=2070005,2040517]          (the PCs' token; tools/fetch_rows.py reads it)

with every shop read (scans) whose read time is in [from, to), each followed by its listings and by the sales it saw,
as JSON lines (gzipped when the request takes gzip):

  {"rows": 1, "from": ms, "to": ms, "items": [...] | null, "sales_rules": the server's sales rules version (a sale's id
   and rows can change when the rules do: sales.rebuild), "columns": {"scan": [...], "listing": [...], "sale": [...]}}
  ["scan", ...]       every column of scans, then first_read: 1 when no earlier scan of the same shop (seller id and shop
                      id) is in the database, as sales_fair.new_quotes counts a shop's first read (a scan without the
                      ids: a shop of its own). The unsold listings of a first read are the fair formula's quotes
  ["listing", ...]    every column of listings, the scan's
  ["sale", ...]       every column of sales, the scan's (the sales that read saw)
  {"end": 1, "scans": n, "listings": n, "sales": n}      the last line: a stream without it was cut off
  (an empty line now and then: a long window with few rows of the items asked keeps the connection busy)

items: only the listings and sales of those items, and only the scans holding one of them; none: everything. No limit
on the window or on the items. The rows are read BATCH scans at a time, each batch in its own short reads (no read
transaction held for the whole answer, which would keep the database's write-ahead log from being folded back while a
long answer is sent), and sent as they are read (every 64 KB, or 2 s after a row waits): the server holds a batch, not
the answer. A row written while an answer
is sent is in it if its scan comes after the batch being read then.

    python market_rows.py      its self-check
"""
import json
import math
import sqlite3
import threading
import time
import zlib

BATCH = 400                              # scans a batch (under SQLite's 999 bound variables of old builds)
SQL_ITEMS = 500                          # up to this many items: the listings and sales picked in SQL, else in Python
SEND_KB, SEND_S, IDLE_S = 64, 2.0, 10.0   # a write each 64 KB or 2 s; an empty line after 10 s with nothing to send
JD_MS = 86_400_000
_SENDING = threading.BoundedSemaphore(2)   # (answers read at once; a third waits its turn: the server is small)


def jd(ms):
    """ms since 1970 as a julian day (scans' read time is compared as julianday(scanned_at): idx_scans_visit)."""
    return ms / JD_MS + 2440587.5


def parse(query):
    """(from ms, to ms, items or None) from the request's query (parse_qs); ValueError for a bad one."""
    def one(name):
        v = query.get(name, [""])[0].strip()
        if not v:
            raise ValueError(f"{name} is required: ms since 1970")
        x = float(v)
        if not math.isfinite(x):
            raise ValueError(f"{name}: not a number")
        return int(x)
    lo, hi = one("from"), one("to")
    if hi <= lo:
        raise ValueError("to must be after from")
    raw = query.get("items", [""])[0].strip()
    items = sorted({int(x) for x in raw.split(",") if x.strip()}) if raw else None
    return lo, hi, items or None


def scan_ids(db, lo, hi):
    """The window's scan ids in read-time order, BATCH at a time: each batch read whole (no statement left open between
    batches), the next after the last one's (read time, id)."""
    a, b = jd(lo), jd(hi)
    last = None
    while True:
        if last is None:
            rows = db.execute("SELECT julianday(scanned_at), id FROM scans WHERE julianday(scanned_at) >= ? AND "
                              "julianday(scanned_at) < ? ORDER BY julianday(scanned_at), id LIMIT ?", (a, b, BATCH)).fetchall()
        else:   # (the ties of the last read time first, then the later ones: both by the read-time index)
            rows = db.execute("SELECT julianday(scanned_at), id FROM scans WHERE julianday(scanned_at) = ? AND id > ? "
                              "ORDER BY id LIMIT ?", (last[0], last[1], BATCH)).fetchall()
            if len(rows) < BATCH:
                rows += db.execute("SELECT julianday(scanned_at), id FROM scans WHERE julianday(scanned_at) > ? AND "
                                   "julianday(scanned_at) < ? ORDER BY julianday(scanned_at), id LIMIT ?",
                                   (last[0], b, BATCH - len(rows))).fetchall()
        if not rows:
            return
        last = rows[-1]
        yield [r[1] for r in rows]
        if len(rows) < BATCH:
            return


def columns(db):
    """{"scan", "listing", "sale"}: the column names each row carries, in order."""
    cols = lambda t: [r[1] for r in db.execute(f"PRAGMA table_info({t})")]   # noqa: E731
    return {"scan": cols("scans") + ["first_read"], "listing": cols("listings"), "sale": cols("sales")}


def rows(db, lo, hi, items=None):
    """The answer's lines as Python values: the head, then ["scan" | "listing" | "sale", ...] rows, then the end; None
    after each batch (a tick: stream() keeps the connection busy on it)."""
    want = set(items) if items else None
    try:
        rules = db.execute("SELECT version FROM sales_rules").fetchone()
    except sqlite3.Error:
        rules = None
    yield {"rows": 1, "from": lo, "to": hi, "items": items, "sales_rules": rules[0] if rules else None, "columns": columns(db)}
    n = {"scans": 0, "listings": 0, "sales": 0}
    in_sql = want is not None and len(want) <= SQL_ITEMS
    pick = f" AND item_id IN ({','.join('?' * len(want))})" if in_sql else ""
    extra = sorted(want) if in_sql else []
    for ids in scan_ids(db, lo, hi):
        marks = ",".join("?" * len(ids))
        ls, ss = {}, {}
        for r in db.execute(f"SELECT * FROM listings WHERE scan_id IN ({marks}){pick} ORDER BY scan_id, position, id", ids + extra):
            if in_sql or want is None or r[_LIST_ITEM[0]] in want:
                ls.setdefault(r[_LIST_SCAN[0]], []).append(r)
        for r in db.execute(f"SELECT * FROM sales WHERE scan_id IN ({marks}){pick} ORDER BY id", ids + extra):
            if in_sql or want is None or r[_SALE_ITEM[0]] in want:
                ss.setdefault(r[_SALE_SCAN[0]], []).append(r)
        keep = ids if want is None else [i for i in ids if i in ls or i in ss]
        if keep:
            km = ",".join("?" * len(keep))
            scans = {r[0]: r for r in db.execute(
                f"SELECT c.*, NOT EXISTS (SELECT 1 FROM scans p WHERE p.seller_id = c.seller_id AND p.shop_id = c.shop_id "
                f"AND p.id < c.id) FROM scans c WHERE c.id IN ({km})", keep)}
            for i in keep:
                sc = scans.get(i)
                if sc is None:   # (deleted between the batch's reads)
                    continue
                yield ["scan", *sc]
                n["scans"] += 1
                for r in ls.get(i, ()):
                    yield ["listing", *r]
                    n["listings"] += 1
                for r in ss.get(i, ()):
                    yield ["sale", *r]
                    n["sales"] += 1
        yield None
    yield {"end": 1, **n}


# (the item and scan columns' places, set from the database's own column order by bind())
_LIST_ITEM, _LIST_SCAN, _SALE_ITEM, _SALE_SCAN = [None], [None], [None], [None]


def bind(db):
    c = columns(db)
    _LIST_ITEM[0], _LIST_SCAN[0] = c["listing"].index("item_id"), c["listing"].index("scan_id")
    _SALE_ITEM[0], _SALE_SCAN[0] = c["sale"].index("item_id"), c["sale"].index("scan_id")


def stream(handler, db_path, lo, hi, items):
    """The answer written to an HTTP handler as it is read: JSON lines, gzipped when the request takes gzip. No
    Content-Length (the connection closes at its end); an error after the head: an {"error"} line and no end line."""
    gz = "gzip" in handler.headers.get("Accept-Encoding", "")
    with _SENDING:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            bind(db)
            handler.send_response(200)
            handler.send_header("Content-Type", "application/x-ndjson")
            if gz:
                handler.send_header("Content-Encoding", "gzip")
            handler.send_header("Cache-Control", "no-store")
            handler.send_header("Connection", "close")
            handler.end_headers()
            handler.close_connection = True
            z = zlib.compressobj(5, zlib.DEFLATED, 31) if gz else None
            buf, size = [], 0
            sent = waiting = time.monotonic()

            def write(data, last=False):
                nonlocal sent
                if z:
                    data = z.compress(data) + (z.flush() if last else z.flush(zlib.Z_SYNC_FLUSH))
                if data:
                    handler.wfile.write(data)
                sent = time.monotonic()

            def put(b):
                nonlocal size, waiting
                if not buf:
                    waiting = time.monotonic()
                buf.append(b)
                size += len(b)
                if size >= SEND_KB << 10:
                    flush()

            def flush():
                nonlocal size
                data = b"".join(buf)
                buf.clear()
                size = 0
                write(data)
            try:
                try:
                    for line in rows(db, lo, hi, items):
                        if line is None:   # (a batch read: what waits goes out after SEND_S, an empty line after IDLE_S)
                            now = time.monotonic()
                            if buf and now - waiting >= SEND_S:
                                flush()
                            elif not buf and now - sent >= IDLE_S:
                                write(b"\n")
                            continue
                        put(json.dumps(line, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")
                except (BrokenPipeError, ConnectionResetError):
                    raise
                except Exception as e:   # noqa: BLE001  (the head is out: the error as a line, no end line)
                    put(json.dumps({"error": f"{type(e).__name__}: {e}"}).encode() + b"\n")
                data = b"".join(buf)
                buf.clear()
                write(data, last=True)
                handler.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return
        finally:
            db.close()


def self_check():
    import schema
    db = sqlite3.connect(":memory:")
    schema.ensure(db)
    for t in ("scans", "listings", "sales"):
        assert db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0
    day = JD_MS
    t0 = 1_796_536_800_000                       # 2026-12-06 00:00 CST
    iso = lambda ms: __import__("datetime").datetime.fromtimestamp(ms / 1000, __import__("datetime").timezone.utc).isoformat()   # noqa: E731
    # three reads of one shop, one of another; the second shop's read at the window's end is out ([from, to))
    for sid, (t, seller_id, shop_id) in enumerate([(t0 + 1000, 7, 70), (t0 + 2000, 7, 70), (t0 + 3000, 8, 80), (t0 + day, 9, 90)], 1):
        db.execute("INSERT INTO scans (id, scanned_at, seller, seller_id, shop_id) VALUES (?, ?, 's', ?, ?)", (sid, iso(t), seller_id, shop_id))
    for lid, (sid, item, sold) in enumerate([(1, 100, 0), (1, 200, 0), (2, 100, 1), (3, 200, 0), (4, 100, 0)], 1):
        db.execute("INSERT INTO listings (id, scan_id, position, item_id, price, sold) VALUES (?, ?, ?, ?, 10, ?)", (lid, sid, lid, item, sold))
    db.execute("INSERT INTO sales (id, kind, item_id, scan_id, listing_id, quantity, unit_price) VALUES (1, 'sold_on_first_sight', 100, 2, 3, 1, 10)")
    bind(db)
    out = [x for x in rows(db, t0, t0 + day) if x is not None]
    head, end, body = out[0], out[-1], out[1:-1]
    fr = head["columns"]["scan"].index("first_read")
    assert end == {"end": 1, "scans": 3, "listings": 4, "sales": 1}, end
    assert [r[0] for r in body] == ["scan", "listing", "listing", "scan", "listing", "sale", "scan", "listing"], body
    assert [r[1 + fr] for r in body if r[0] == "scan"] == [1, 0, 1]   # (the shop's second read is not a first read)
    only = [x for x in rows(db, t0, t0 + day, [100]) if x is not None]
    global SQL_ITEMS
    keep_sql, SQL_ITEMS = SQL_ITEMS, 0   # (the items picked in Python: the same answer)
    assert [x for x in rows(db, t0, t0 + day, [100]) if x is not None] == only
    SQL_ITEMS = keep_sql
    assert only[-1] == {"end": 1, "scans": 2, "listings": 2, "sales": 1}, only[-1]
    assert [x for x in rows(db, t0 + day, t0 + 2 * day, [300]) if x is not None][1:] == [{"end": 1, "scans": 0, "listings": 0, "sales": 0}]
    global BATCH
    keep, BATCH = BATCH, 1   # (one scan a batch: the ties and the order across batches)
    db.execute("UPDATE scans SET scanned_at = ? WHERE id = 3", (iso(t0 + 2000),))
    assert [r[1] for r in rows(db, t0, t0 + day) if isinstance(r, list) and r[0] == "scan"] == [1, 2, 3]
    BATCH = keep
    for bad in ({}, {"from": ["1"]}, {"from": ["5"], "to": ["5"]}, {"from": ["x"], "to": ["9"]}, {"from": ["nan"], "to": ["9"]}):
        try:
            parse(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert parse({"from": ["1"], "to": ["9"], "items": ["5, 3,5"]}) == (1, 9, [3, 5])
    print("market_rows self-check ok")


if __name__ == "__main__":
    self_check()
