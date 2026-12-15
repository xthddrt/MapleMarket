"""The market's sales and quotes on this PC, without the 7 GB database (owner, 2026-12-14: "when i want to do backtest or
anything to just pull the sales and quotes data themselves instead of all the other useless things").

    .venv/bin/python tools/market_tape.py pull [--last N]      # the whole of it from the server (~310 MB, ~9 minutes;
                                                               #  ~2 GB on disk, 12-14)
    .venv/bin/python tools/market_tape.py --check               # offline self-check

pull   one read-only pass over the server's central.db (one read transaction, the server's python at low CPU and disk
       priority, nothing written there), streamed gzipped to central/tape/: every shop read (scans), every listing read
       (listings: the quotes, sold or not), every sale (sales), and the game_items / nx_trade_reads tables (meta.db).
       Each column a .npy (integers in the smallest type that holds them, NULL = the type's minimum; times in unix
       seconds, NaN = NULL); short texts (seller, kind, ...) as codes (.npy, -1 = NULL) + their values (.json); stats and
       serials as one utf-8 blob a column (.bin + .off.npy). The new copy replaces the old one only once complete.
       --last N: only each big table's newest N rows (a quick try).
Avoid the server's refresh runs at about :20 and :50.

In research code:
    import market_tape as T          (sys.path: <repo>/tools)
    s = T.sales()                    # extract.py's sales: item, group, t (julian day), lp (log10 price each), m, ...
    q = T.quotes()                   # extract.py's quotes: unsold listings of each shop session's first read, ours out
    L = T.load("listings")           # any table: {column: array (memory-mapped)}
    T.values("scans", "seller")      # a coded column's values; T.texts("listings", "stats", rows) a blob column's
    T.meta()                         # sqlite3 connection to meta.db (game_items, nx_trade_reads)
"""
import hashlib
import json
import math
import mmap
import os
import shlex
import shutil
import sqlite3
import struct
import subprocess
import sys
import time
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.environ.get("MM_TAPE") or os.path.join(ROOT, "central", "tape")
HOST = os.environ.get("MM_SERVER_HOST", "maplestory-market.com")
KEY = os.path.expanduser(os.environ.get("MM_SSH_KEY") or os.path.join("~", ".ssh", "maple-lightsail.pem"))
SERVER_DB = "/srv/market/data/central.db"

# (name, source column, type): q int64, i int32, d float, t a time -> unix seconds, c short text (coded), b long text (blob)
TABLES = {
    "scans": [("id", "id", "q"), ("t", "scanned_at", "t"), ("started", "started_at", "t"), ("channel", "channel", "i"),
              ("room", "room", "i"), ("seller", "seller", "c"), ("seller_id", "seller_id", "q"), ("shop_id", "shop_id", "q"),
              ("session_id", "session_id", "q"), ("excluded", "excluded", "c"), ("complete", "complete", "i"),
              ("crawl_id", "crawl_id", "q"), ("machine", "machine", "c"), ("source", "source", "c")],
    "listings": [("id", "id", "q"), ("scan_id", "scan_id", "q"), ("position", "position", "i"), ("item_id", "item_id", "q"),
                 ("quantity", "quantity", "q"), ("listed_quantity", "listed_quantity", "q"),
                 ("bundle_size", "bundle_size", "q"), ("price", "price", "q"), ("sold", "sold", "i"),
                 ("reused_from", "reused_from", "q"), ("upgrades", "upgrades", "i"), ("expires_at", "expires_at", "t"),
                 ("tag", "tag", "c"), ("stats", "stats", "b"), ("serial", "serial", "b")],
    "sales": [("id", "id", "q"), ("kind", "kind", "c"), ("item_id", "item_id", "q"), ("quantity", "quantity", "q"),
              ("quantity_assumed", "quantity_assumed", "i"), ("listed_quantity", "listed_quantity", "q"),
              ("unit_price", "unit_price", "q"), ("bundle_size", "bundle_size", "q"), ("mesos", "mesos", "q"),
              ("seller", "seller", "c"), ("channel", "channel", "i"), ("room", "room", "i"), ("t", "seen_at", "t"),
              ("sold_after", "sold_after", "t"), ("session_first_seen", "session_first_seen", "t"),
              ("session_id", "session_id", "q"), ("scan_id", "scan_id", "q"), ("prev_scan_id", "prev_scan_id", "q"),
              ("listing_id", "listing_id", "q"), ("prev_listing_id", "prev_listing_id", "q"), ("crawl_id", "crawl_id", "q"),
              ("upgrades", "upgrades", "i"), ("nx_price", "nx_price", "q"), ("nx_period_days", "nx_period_days", "q"),
              ("source", "source", "c"), ("stats", "stats", "b"), ("serial", "serial", "b")],
}
SMALL = ("game_items", "nx_trade_reads")
I64, I32 = -2 ** 63, -2 ** 31

REMOTE = r'''
import array, json, sqlite3, struct, sys, zlib
a = json.loads(sys.argv[1])
db = sqlite3.connect("file:%s?mode=ro" % a["db"], uri=True, isolation_level=None)
db.execute("BEGIN")                                   # (one read transaction: every table as of the same moment)
z = zlib.compressobj(3, zlib.DEFLATED, 31)
out = sys.stdout.buffer
def frame(b):
    out.write(z.compress(struct.pack("<Q", len(b)) + b))
def js(o):
    frame(json.dumps(o, separators=(",", ":")).encode())
NAN = float("nan")
for t in a["small"]:
    sql = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()
    if sql:
        js({"small": t, "sql": sql[0], "rows": db.execute("SELECT * FROM %s" % t).fetchall()})
for t, spec in a["tables"].items():
    have = {r[1] for r in db.execute("PRAGMA table_info(%s)" % t)}
    ex = []
    for name, src, ty in spec:
        e = src if src in have else "NULL"
        ex.append("(julianday(%s) - 2440587.5) * 86400.0" % e if ty == "t" and e != "NULL" else e)
    top = db.execute("SELECT MAX(rowid) FROM %s" % t).fetchone()[0] or 0
    lo = top - a["last"] if a["last"] else -1
    js({"table": t, "max_id": top, "missing": [s for _, s, _ in spec if s not in have]})
    cur = db.execute("SELECT %s FROM %s WHERE rowid > ? ORDER BY rowid" % (", ".join(ex), t), (lo,))
    while True:
        rows = cur.fetchmany(50000)
        if not rows:
            break
        js({"batch": t, "n": len(rows)})
        for j, (name, src, ty) in enumerate(spec):
            col = [r[j] for r in rows]
            if ty in "qi":
                frame(array.array(ty, [int(v) if isinstance(v, (int, float)) else (-2 ** 63 if ty == "q" else -2 ** 31) for v in col]).tobytes())
            elif ty in "td":
                frame(array.array("d", [float(v) if isinstance(v, (int, float)) else NAN for v in col]).tobytes())
            else:
                frame(json.dumps([v if v is None or isinstance(v, str) else str(v) for v in col], separators=(",", ":")).encode())
js({"end": True})
out.write(z.flush())
'''


class _Frames:
    """The gzipped stream of length-prefixed frames, as it arrives."""
    def __init__(self, f):
        self.f, self.z, self.buf = f, zlib.decompressobj(31), bytearray()
        self.got = 0

    def next(self):
        while True:
            if len(self.buf) >= 8:
                n = struct.unpack_from("<Q", self.buf)[0]
                if len(self.buf) >= 8 + n:
                    b = bytes(self.buf[8:8 + n])
                    del self.buf[:8 + n]
                    return b
            chunk = self.f.read(1 << 20)
            if not chunk:
                raise EOFError("the stream ended early")
            self.got += len(chunk)
            self.buf += self.z.decompress(chunk)


def _shrink(a, null):
    """The smallest integer type that holds the values; NULL its minimum."""
    v = a[a != null]
    for dt in (np.int8, np.int16, np.int32, np.int64):
        i = np.iinfo(dt)
        if not len(v) or (v.min() > i.min and v.max() <= i.max):
            b = a.astype(dt)
            b[a == null] = i.min
            return b
    return a


class _Table:
    def __init__(self, folder, spec):
        os.makedirs(folder)
        self.folder, self.spec, self.n = folder, spec, 0
        self.raw = {name: open(os.path.join(folder, name + ".raw"), "wb") for name, _, ty in spec if ty != "b"}
        self.blob = {name: open(os.path.join(folder, name + ".bin"), "wb") for name, _, ty in spec if ty == "b"}
        self.lens = {name: open(os.path.join(folder, name + ".len"), "wb") for name, _, ty in spec if ty == "b"}
        self.codes = {name: {} for name, _, ty in spec if ty == "c"}

    def add(self, name, ty, b):
        if ty in "qitd":
            self.raw[name].write(b)
        elif ty == "c":
            m = self.codes[name]
            self.raw[name].write(np.array([-1 if v is None else m.setdefault(v, len(m)) for v in json.loads(b)], np.int32).tobytes())
        else:
            enc = [(v or "").encode() for v in json.loads(b)]
            self.blob[name].write(b"".join(enc))
            self.lens[name].write(np.array([len(e) for e in enc], np.int64).tobytes())

    def close(self):
        for f in (*self.raw.values(), *self.blob.values(), *self.lens.values()):
            f.close()
        for name, _, ty in self.spec:
            p = os.path.join(self.folder, name)
            if ty == "b":
                off = np.zeros(self.n + 1, np.int64)
                np.cumsum(np.fromfile(p + ".len", np.int64), out=off[1:])
                np.save(p + ".off.npy", off)
                os.remove(p + ".len")
                continue
            a = np.fromfile(p + ".raw", {"q": np.int64, "i": np.int32, "t": np.float64, "d": np.float64, "c": np.int32}[ty])
            assert len(a) == self.n, (name, len(a), self.n)
            if ty in "qi":
                a = _shrink(a, I64 if ty == "q" else I32)
            elif ty == "c":   # (codes keep -1 for NULL)
                top = int(a.max()) if len(a) else 0
                a = a.astype(np.int8 if top < 127 else np.int16 if top < 32767 else np.int32)
                with open(p + ".json", "w") as f:
                    json.dump(list(self.codes[name]), f)
            np.save(p + ".npy", a)
            os.remove(p + ".raw")


def pull(last=0, dest=DEST, local_db=None):
    """local_db: run the reading side here on that database (the self-check), not on the server."""
    tmp = dest + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    t0 = time.time()
    args = json.dumps({"db": local_db or SERVER_DB, "small": SMALL, "tables": TABLES, "last": last})
    argv = ([sys.executable, "-", args] if local_db else
            ["ssh", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=20", f"ubuntu@{HOST}",
             "sudo -u market nice -n 19 ionice -c2 -n7 python3 - " + shlex.quote(args)])
    p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(REMOTE.encode())
    p.stdin.close()
    fr, tab, man = _Frames(p.stdout), None, {"pulled_at": None, "tables": {}}
    meta = sqlite3.connect(os.path.join(tmp, "meta.db"))
    while True:
        h = json.loads(fr.next())
        if "small" in h:
            meta.execute(h["sql"])
            if h["rows"]:
                meta.executemany(f"INSERT INTO {h['small']} VALUES ({','.join('?' * len(h['rows'][0]))})", h["rows"])
            meta.commit()
            man["tables"][h["small"]] = {"rows": len(h["rows"])}
        elif "table" in h:
            if tab:
                tab.close()
            t = h["table"]
            tab = _Table(os.path.join(tmp, t), TABLES[t])
            man["tables"][t] = {"max_id": h["max_id"], "missing": h["missing"]}
            print(f"{t}: reading (newest id {h['max_id']:,}) ...", flush=True)
        elif "batch" in h:
            spec = TABLES[h["batch"]]
            for name, _, ty in spec:
                tab.add(name, ty, fr.next())
            tab.n += h["n"]
            man["tables"][h["batch"]]["rows"] = tab.n
        elif h.get("end"):
            break
    if tab:
        tab.close()
    meta.close()
    if p.wait() != 0:
        raise SystemExit(f"the server's side ended with {p.returncode}; the old copy kept")
    man["pulled_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    man["last"] = last
    with open(os.path.join(tmp, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(dest) for f in fs)
    print(f"done in {time.time() - t0:.0f} s: {fr.got / 1e6:.0f} MB downloaded, {size / 1e6:.0f} MB in {dest}; "
          + ", ".join(f"{t} {v['rows']:,}" for t, v in man["tables"].items()))


# ---- reading it ----

def manifest(folder=DEST):
    with open(os.path.join(folder, "manifest.json")) as f:
        return json.load(f)


def load(table, cols=None, folder=DEST):
    """{column: array} of a table's numeric and coded columns, memory-mapped (NULL: the type's minimum, NaN, or -1)."""
    d = os.path.join(folder, table)
    return {name: np.load(os.path.join(d, name + ".npy"), mmap_mode="r")
            for name, _, ty in TABLES[table] if ty != "b" and (cols is None or name in cols)}


def values(table, col, folder=DEST):
    with open(os.path.join(folder, table, col + ".json")) as f:
        return json.load(f)


def texts(table, col, rows, folder=DEST):
    """A blob column's texts at these row positions ('' for NULL)."""
    p = os.path.join(folder, table, col)
    off = np.load(p + ".off.npy", mmap_mode="r")
    blob = np.memmap(p + ".bin", np.uint8, "r") if os.path.getsize(p + ".bin") else np.zeros(0, np.uint8)
    return [bytes(blob[off[i]:off[i + 1]]).decode() for i in rows]


def meta(folder=DEST):
    return sqlite3.connect(f"file:{os.path.join(folder, 'meta.db')}?mode=ro", uri=True)


def num(a):
    """A column as float64, NULL as NaN."""
    a = np.asarray(a)
    if a.dtype.kind == "f":
        return a.astype(np.float64)
    out = a.astype(np.float64)
    out[a == np.iinfo(a.dtype).min] = np.nan
    return out


def jd(unix_s):
    return np.asarray(unix_s) / 86400.0 + 2440587.5


def _is_equip(item, folder):
    """extract.py's equipment: game_items category Equip, not cash."""
    with meta(folder) as db:
        eq = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) = 0")}
    u, inv = np.unique(item, return_inverse=True)
    return np.array([int(i) in eq for i in u], bool)[inv]


def _equip_groups(table, rows, item, folder):
    """extract.variant per row: blake2b-64 of item|equip_feed.copy_key (0: no key). Each distinct stats text parsed once,
    read straight from the blob (millions of equipment rows: no list of texts in memory)."""
    sys.path.insert(0, ROOT)
    import equip_feed as ef
    p = os.path.join(folder, table, "stats")
    off = np.load(p + ".off.npy", mmap_mode="r")
    rows = np.asarray(rows)
    lo, hi = np.asarray(off[rows]).tolist(), np.asarray(off[rows + 1]).tolist()
    f = open(p + ".bin", "rb")
    mv = memoryview(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)) if os.path.getsize(p + ".bin") else memoryview(b"")
    key_of_text, key_id, pair_id = {}, {}, {}
    pid = np.empty(len(rows), np.int64)
    for j, (it, a, b) in enumerate(zip(np.asarray(item).tolist(), lo, hi)):
        h = hash(mv[a:b])                      # (64-bit; a clash among a few million texts: negligible)
        k = key_of_text.get(h)
        if k is None:
            ck = ef.copy_key(bytes(mv[a:b]).decode()) if b > a else None
            k = key_of_text[h] = key_id.setdefault(ck, len(key_id))
        pid[j] = pair_id.setdefault((it, k), len(pair_id))
    mv.release()
    f.close()
    ck_of = {i: c for c, i in key_id.items()}
    g = np.array([0 if ck_of[k] is None else int.from_bytes(hashlib.blake2b(f"{it}|{ck_of[k]}".encode(), digest_size=8)
                                                            .digest(), "little", signed=True) for it, k in pair_id], np.int64)
    return g[pid] if len(pid) else np.zeros(0, np.int64)


def _each(item, price, bundle):
    """extract.py's price each: a set of stars or bullets one unit, else the price over the bundle."""
    sys.path.insert(0, ROOT)
    import trade_items
    rech = np.isin(item // 10000, trade_items.RECHARGE)
    return np.where(rech, price, price / np.maximum(bundle, 1)).astype(np.float64)


def sales(folder=DEST):
    """Every sale as extract.py / fair_table.py take it: {item, equip (bool), group (equipment: its copy group, else the
    item; 0 = an equipment sale without readable slots), t (julian day), lp (log10 price each), m (mesos, else the price
    each), id, seller (codes; values("sales", "seller"))}."""
    s = load("sales", ("id", "item_id", "unit_price", "bundle_size", "mesos", "t", "seller"), folder)
    item, price, bundle = num(s["item_id"]), num(s["unit_price"]), num(s["bundle_size"])
    pe = _each(np.nan_to_num(item).astype(np.int64), price, np.nan_to_num(bundle, nan=1.0))
    rows = np.flatnonzero((item > 0) & ~np.isnan(s["t"]) & (pe > 0))
    item, pe = item[rows].astype(np.int64), pe[rows]
    eq = _is_equip(item, folder)
    group = item.copy()
    group[eq] = _equip_groups("sales", rows[eq], item[eq], folder)
    mesos = num(s["mesos"])[rows]
    return {"id": np.asarray(s["id"])[rows], "item": item, "equip": eq, "group": group, "t": jd(s["t"][rows]),
            "lp": np.log10(pe), "m": np.where(mesos > 0, mesos, pe), "seller": np.asarray(s["seller"])[rows]}


def quotes(folder=DEST):
    """Every quote as extract.py takes it: the unsold listings (price over 0) of the FIRST read of each shop session (a
    read with no session its own), our own stores' left out: {item, equip, group, t (julian day of the read), lp, id,
    scan_id}."""
    sys.path.insert(0, ROOT)
    import trade_items
    sc = load("scans", ("id", "t", "session_id", "seller"), folder)
    sid, sess = np.asarray(sc["id"], np.int64), num(sc["session_id"])
    null = np.isnan(sess)
    o = np.lexsort((sid, sess))
    first = np.zeros(len(sid), bool)
    s_sorted = sess[o]
    head = np.ones(len(o), bool)
    head[1:] = s_sorted[1:] != s_sorted[:-1]
    first[o[head]] = True
    first |= null
    ours = {x.lower() for x in trade_items.OUR_SELLERS}
    names = values("scans", "seller", folder)
    bad = np.array([n is not None and n.lower() in ours for n in names] + [False], bool)   # (code -1: the last)
    first &= ~bad[np.asarray(sc["seller"], np.int64)]
    L = load("listings", ("id", "scan_id", "item_id", "price", "bundle_size", "sold"), folder)
    pos = np.searchsorted(sid, np.asarray(L["scan_id"], np.int64))
    pos = np.minimum(pos, len(sid) - 1)
    item, price = np.asarray(L["item_id"]), np.asarray(L["price"])   # (NULL: the type's minimum, under 0)
    ok = (sid[pos] == L["scan_id"]) & first[pos] & (np.asarray(L["sold"]) == 0) & (price > 0) & (item > 0)
    rows = np.flatnonzero(ok)
    del ok
    item = item[rows].astype(np.int64)
    pe = _each(item, price[rows].astype(np.float64), np.nan_to_num(num(np.asarray(L["bundle_size"])[rows]), nan=1.0))
    eq = _is_equip(item, folder)
    group = item.copy()
    group[eq] = _equip_groups("listings", rows[eq], item[eq], folder)
    return {"id": np.asarray(L["id"])[rows], "scan_id": np.asarray(L["scan_id"])[rows], "item": item, "equip": eq,
            "group": group, "t": jd(sc["t"][pos[rows]]), "lp": np.log10(pe)}


def self_check():
    """A tiny database through the whole path (the reading side run here, not over SSH): NULLs, types, codes, blobs,
    first reads of a session, our stores and sold listings left out of the quotes, equipment groups."""
    import tempfile
    d = tempfile.mkdtemp(prefix="mm_tape_")
    db = sqlite3.connect(os.path.join(d, "c.db"))
    db.executescript("""
        CREATE TABLE game_items (item_id INTEGER, category TEXT, is_cash INTEGER, name TEXT);
        INSERT INTO game_items VALUES (2040001, 'Use', 0, 'Scroll'), (1302000, 'Equip', 0, 'Sword');
        CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, seller TEXT, session_id INTEGER, channel INTEGER);
        INSERT INTO scans VALUES (1, '2026-12-01T00:00:00Z', 'Zed', 7, 1), (2, '2026-12-01T01:00:00Z', 'Zed', 7, 1),
                                 (3, '2026-12-01T02:00:00Z', 'Thrifty', NULL, 2), (4, '2026-12-01T03:00:00-06:00', NULL, NULL, NULL);
        CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, item_id INTEGER, price INTEGER, bundle_size INTEGER,
                               sold INTEGER, stats TEXT);
        INSERT INTO listings VALUES (1, 1, 2040001, 100000, 1, 0, NULL), (2, 1, 2040001, 90000, 1, 1, NULL),
            (3, 2, 2040001, 80000, 1, 0, NULL), (4, 3, 2040001, 70000, 1, 0, NULL),
            (5, 4, 1302000, 5000000, 1, 0, '{"Remaining Enhancements": {"value": 7}, "Weapon Attack": {"value": 20}}'),
            (6, 4, NULL, NULL, NULL, 0, NULL);
        CREATE TABLE sales (id INTEGER PRIMARY KEY, item_id INTEGER, unit_price INTEGER, bundle_size INTEGER, mesos INTEGER,
                            seen_at TEXT, seller TEXT);
        INSERT INTO sales VALUES (1, 2040001, 200000, 2, NULL, '2026-12-01T00:30:00Z', 'Zed'), (2, NULL, 5, 1, 5, NULL, 'Yan');
    """)
    db.commit()
    pull(dest=os.path.join(d, "tape"), local_db=os.path.join(d, "c.db"))
    f = os.path.join(d, "tape")
    L, sc = load("listings", folder=f), load("scans", folder=f)
    q, s = quotes(f), sales(f)
    sys.path.insert(0, ROOT)
    import equip_feed as ef
    want_g = int.from_bytes(hashlib.blake2b(f"1302000|{ef.copy_key(texts('listings', 'stats', [4], f)[0])}".encode(),
                                            digest_size=8).digest(), "little", signed=True)
    checks = [
        ("ints shrunk, NULL the type's minimum", (L["price"].dtype == np.int32, int(L["price"][5]), int(L["item_id"][5])),
         (True, -2 ** 31, -2 ** 31)),
        ("times in unix seconds, the zone read", (sc["t"][0], sc["t"][3]), (1796083200.0, 1796115600.0)),
        ("codes: the seller's values, -1 for NULL", (values("scans", "seller", f), sc["seller"].tolist()),
         (["Zed", "Thrifty"], [0, 0, 1, -1])),
        ("quotes: a session's first read only, not sold, not ours, a price", q["id"].tolist(), [1, 5]),
        ("an equipment quote's group", (q["equip"].tolist(), int(q["group"][1])), ([False, True], want_g)),
        ("sales: price each over the bundle, mesos else the price each", (s["id"].tolist(), 10 ** s["lp"][0], s["m"][0]),
         ([1], 100000.0, 100000.0)),
    ]
    bad = 0
    for name, got, want in checks:
        ok = got == want if not isinstance(want, tuple) or not isinstance(want[0], float) else np.allclose(got, want)
        bad += not ok
        print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
    shutil.rmtree(d)
    print("FAILURES:", bad)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check":
        self_check()
    elif len(sys.argv) > 1 and sys.argv[1] == "pull":
        pull(int(sys.argv[sys.argv.index("--last") + 1]) if "--last" in sys.argv else 0)
    else:
        print(__doc__)
