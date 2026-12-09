"""/api/rows (market_rows.py) and tools/fetch_rows.py (owner, 2026-12-09: "can we not build the server so it is robust in
that way so we don't have to pull all each time", "dont limit me"): any window and any items, streamed; a local
database that mirrors the server's window for its items however often it is fetched, after reads are deleted on the
server and its sales numbered again; a stream cut off keeps whole reads only; the keep-alive lines; the token. A made-up
central database in a temp folder, the server on 127.0.0.1.

    python tests/test_market_rows.py      ends with FAILURES: n
"""
import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request

TMP = tempfile.mkdtemp(prefix="mm_rows_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import central_server as cs  # noqa: E402
import fetch_rows  # noqa: E402
import market_rows  # noqa: E402
import sales  # noqa: E402

checks = []
cs.TOKEN = "t"
cs.DB = db = cs.open_db()
sales.ensure_table(db)
db.execute("CREATE TABLE IF NOT EXISTS game_items (item_id INTEGER, name TEXT, category TEXT, item_type TEXT, is_cash INTEGER, "
           "req_level INTEGER, nx_price INTEGER, nx_period_days INTEGER)")
db.execute("INSERT INTO game_items (item_id, name) VALUES (100, 'Apple'), (200, 'Orange')")
db.execute("INSERT INTO item_kinds (item_name, has_stats) VALUES ('Apple', 0)")
T0 = 1_796_536_800_000   # 2026-12-06 00:00 CST
H = 3_600_000


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone(dt.timedelta(hours=-6))).isoformat()


def scan(sid, at, seller_id, shop_id, items):
    """A shop read and its listings: items [(listing id, item id, sold)]."""
    db.execute("INSERT INTO scans (id, scanned_at, seller, seller_id, shop_id) VALUES (?, ?, 's', ?, ?)", (sid, iso(at), seller_id, shop_id))
    for pos, (lid, item, sold) in enumerate(items):
        db.execute("INSERT INTO listings (id, scan_id, position, item_id, quantity, bundle_size, price, sold) "
                   "VALUES (?, ?, ?, ?, 1, 1, ?, ?)", (lid, sid, pos, item, 1000 + lid, sold))


def sale(sid_, scan_id, lid, item):
    db.execute("INSERT INTO sales (id, kind, quantity, item_id, scan_id, listing_id, unit_price) VALUES (?, 'sold', 1, ?, ?, ?, 5)",
               (sid_, item, scan_id, lid))


# day 1: shop A read three times (a first read, then two more), shop B once; a read the next day
scan(1, T0 + 1 * H, 7, 70, [(1, 100, 0), (2, 200, 0)])
scan(2, T0 + 2 * H, 7, 70, [(3, 100, 1), (4, 200, 0)])
scan(3, T0 + 3 * H, 7, 70, [(5, 200, 0)])
scan(4, T0 + 3 * H, 8, 80, [(6, 100, 0)])        # (the same read time as 3: ties)
scan(5, T0 + 30 * H, 9, 90, [(7, 100, 0)])
sale(1, 2, 3, 100)
db.commit()

srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
CFG = {"machine": "t", "server": base, "token": "t"}


def raw(q, token="t", gz=False):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    if gz:
        h["Accept-Encoding"] = "gzip"
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/api/rows" + q, headers=h), timeout=30) as r:
            return r.status, r.headers.get("Content-Encoding"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, None, e.read()


checks.append(("no token: 401", raw(f"?from={T0}&to={T0 + H}", token=None)[0], 401))
checks.append(("a wrong token: 401", raw(f"?from={T0}&to={T0 + H}", token="x")[0], 401))
checks.append(("no from: 400", raw(f"?to={T0}")[0], 400))
checks.append(("to not after from: 400", raw(f"?from={T0}&to={T0}")[0], 400))

code, enc, body = raw(f"?from={T0}&to={T0 + 24 * H}")
lines = [json.loads(x) for x in body.decode().splitlines() if x.strip()]
head = lines[0]
fr = head["columns"]["scan"].index("first_read")
checks.append(("plain (no gzip asked): JSON lines, head first, end last", (code, enc, head["rows"], lines[-1]),
               (200, None, 1, {"end": 1, "scans": 4, "listings": 6, "sales": 1})))
checks.append(("each read followed by its listings and sales, in read-time order, ties by id",
               [x[0] + (str(x[1]) if x[0] == "scan" else "") for x in lines[1:-1]],
               ["scan1", "listing", "listing", "scan2", "listing", "listing", "sale", "scan3", "listing", "scan4", "listing"]))
checks.append(("first_read: a shop's first read only", [x[1 + fr] for x in lines[1:-1] if x[0] == "scan"], [1, 0, 0, 1]))
checks.append(("the head names the sales rules version (none stored here)", "sales_rules" in head, True))
code, enc, body = raw(f"?from={T0}&to={T0 + 24 * H}", gz=True)
import gzip  # noqa: E402
checks.append(("gzip asked: gzipped, the same lines", (code, enc, gzip.decompress(body).decode().splitlines()[-1]),
               (200, "gzip", json.dumps(lines[-1], separators=(",", ":")))))

# --- the local database
LOCAL = os.path.join(TMP, "local.db")
logs = []


def fetch(lo, hi, items=None, path=LOCAL):
    return fetch_rows.fetch(CFG, path, lo, hi, items, timeout=30, log=logs.append)


def local(sql, path=LOCAL):
    c = sqlite3.connect(path)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def state(path=LOCAL):
    return (local("SELECT id, first_read FROM scans ORDER BY id", path),
            local("SELECT id, scan_id, item_id FROM listings ORDER BY scan_id, position", path),
            local("SELECT id, scan_id, item_id FROM sales ORDER BY scan_id, id", path))


end, err, _ = fetch(T0, T0 + 24 * H)
s1 = state()
checks.append(("day 1 fetched: the reads, listings and sales as on the server",
               (end, s1), ({"end": 1, "scans": 4, "listings": 6, "sales": 1},
                           ([(1, 1), (2, 0), (3, 0), (4, 1)], [(1, 1, 100), (2, 1, 200), (3, 2, 100), (4, 2, 200), (5, 3, 200), (6, 4, 100)],
                            [(1, 2, 100)]))))
checks.append(("game_items and item_kinds with it", (local("SELECT item_id FROM game_items ORDER BY 1"), local("SELECT item_name FROM item_kinds")),
               ([(100,), (200,)], [("Apple",)])))
fetch(T0, T0 + 24 * H)
fetch(T0 + 2 * H, T0 + 48 * H)   # (overlapping)
checks.append(("fetched again and overlapping: nothing twice, the next day's read added",
               state(), (s1[0] + [(5, 1)], s1[1] + [(7, 5, 100)], s1[2])))

# the server changes: read 3 deleted, every sale numbered again (a rebuild: ids from 1 again, one more sale), a new read
db.execute("DELETE FROM listings WHERE scan_id = 3")
db.execute("DELETE FROM scans WHERE id = 3")
db.execute("DELETE FROM sales")
sale(1, 4, 6, 100)
sale(2, 2, 3, 100)
scan(6, T0 + 4 * H, 7, 70, [(8, 100, 0)])
db.commit()
fetch(T0, T0 + 24 * H)
checks.append(("after a read deleted and the sales numbered again: the window as the server has it; the next day's read kept",
               state(), ([(1, 1), (2, 0), (4, 1), (5, 1), (6, 0)],
                         [(1, 1, 100), (2, 1, 200), (3, 2, 100), (4, 2, 200), (6, 4, 100), (7, 5, 100), (8, 6, 100)],
                         [(2, 2, 100), (1, 4, 100)])))

# one item only, into a fresh database; then into the full one after the item left a read on the server
ONE = os.path.join(TMP, "one.db")
end, err, _ = fetch(T0, T0 + 24 * H, [200], ONE)
checks.append(("items=[200]: its listings and the reads holding them only", (end, state(ONE)),
               ({"end": 1, "scans": 2, "listings": 2, "sales": 0}, ([(1, 1), (2, 0)], [(2, 1, 200), (4, 2, 200)], []))))
db.execute("DELETE FROM listings WHERE id = 4")
db.commit()
fetch(T0, T0 + 24 * H, [200])
checks.append(("items=[200] again after it left read 2: its row out there, the other items' rows and the read kept",
               state(), ([(1, 1), (2, 0), (4, 1), (5, 1), (6, 0)],
                         [(1, 1, 100), (2, 1, 200), (3, 2, 100), (6, 4, 100), (7, 5, 100), (8, 6, 100)],
                         [(2, 2, 100), (1, 4, 100)])))
checks.append(("every item picked in Python past SQL_ITEMS: the same answer",
               (lambda keep: (setattr(market_rows, "SQL_ITEMS", 0), raw(f"?from={T0}&to={T0 + 24 * H}&items=100")[2],
                              setattr(market_rows, "SQL_ITEMS", keep))[1])(market_rows.SQL_ITEMS),
               raw(f"?from={T0}&to={T0 + 24 * H}&items=100")[2]))

# keep-alive: many batches with nothing to send, an empty line each (SEND_S and IDLE_S 0: the head out at the first
# batch, then an empty line at each of the 4 others)
market_rows.BATCH, market_rows.SEND_S, market_rows.IDLE_S = 1, 0.0, 0.0
code, enc, body = raw(f"?from={T0}&to={T0 + 48 * H}&items=999", gz=True)
txt = gzip.decompress(body).decode().splitlines()
checks.append(("nothing to send for a while: empty lines, then the end", (txt.count(""), json.loads(txt[-1])),
               (4, {"end": 1, "scans": 0, "listings": 0, "sales": 0})))
CUT = os.path.join(TMP, "cut.db")
end, err, _ = fetch(T0, T0 + 48 * H, [999], CUT)
checks.append(("the client skips them", (end, err), ({"end": 1, "scans": 0, "listings": 0, "sales": 0}, None)))
market_rows.BATCH, market_rows.SEND_S, market_rows.IDLE_S = 400, 2.0, 10.0

# a stream cut off after a few rows (an error on the server): the reads that came whole kept, the one cut not
real = market_rows.rows


def broken(*a, **k):
    for i, line in enumerate(real(*a, **k)):
        if i == 6:   # (head, scan1, 2 listings, scan2, its first listing: cut inside read 2)
            raise RuntimeError("disk gone")
        yield line


market_rows.rows = broken
fetch_rows.COMMIT_EVERY = 1
os.remove(CUT)
end, err, _ = fetch(T0, T0 + 24 * H, None, CUT)
market_rows.rows = real
checks.append(("cut off: no end, the error kept, read 1 whole and read 2 not there",
               (end, err, state(CUT), local("SELECT ended, error FROM fetches", CUT)),
               (None, "RuntimeError: disk gone", ([(1, 1)], [(1, 1, 100), (2, 1, 200)], []), [(0, "RuntimeError: disk gone")])))
end, err, _ = fetch(T0, T0 + 24 * H, None, CUT)
checks.append(("run again: whole", (end["scans"], state(CUT)[0]), (4, [(1, 1), (2, 0), (4, 1), (6, 0)])) if end else
              ("run again: whole", end, "an end"))
checks.append(("the fetches log: two runs, the second ended", local("SELECT ended FROM fetches ORDER BY rowid", CUT), [(0,), (1,)]))
checks.append(("times: -7d back from --to; an ISO time with no zone in this PC's",
               (fetch_rows.when("-7d", T0), fetch_rows.when("-90m", T0),
                fetch_rows.when("2026-12-06T00:00", 0) == int(dt.datetime(2026, 12, 6).astimezone().timestamp() * 1000)),
               (T0 - 7 * 24 * H, T0 - 90 * 60_000, True)))
checks.append(("the server's own reads untouched", db.execute("SELECT count(*) FROM scans").fetchone()[0], 5))

srv.shutdown()
fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"\n      got  {got!r}\n      want {want!r}")
print(f"FAILURES: {fails}")
