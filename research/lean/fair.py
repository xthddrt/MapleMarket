"""The Fair price tab, kept up from where the last refresh left it (owner, 2026-11-24: "froze every fair from when we
last did it and only update with new data ... literally minimize all calculations and memory usage and time it takes").

What research/fairprice/export_fair.py publishes, item for item (tools/lean_compare.py checks it against that), made
from the database itself in one process: no copy of the database, no quote store, no fair store, no pandas.

Each run reads only the rows after the last run's cut C (the newest scan then, less OVERLAP_H: what a late upload can
still change) and the shops whose readings had not ended by C, and goes on from what it kept:

  state.db   pred        each usable scan's previous look at the same shop (sales.previous_scan), for the next look
             crawl       the rooms' complete crawls and the shops the game listed in each (when a reading's shop is gone)
             open_scan   the scans whose readings had not ended by C
             item        each item's fair line at C (level, trend, sigma), its sales so far, its row of the table
  <out>/items.json, item/<key>.json   the table, and each item's rows after C (written again at every run)
  <out>/hist/<key>.jsonl              each item's rows up to C, a line a run, only ever added to

    assemble(out, key)   an item's whole series, as export_fair.py's item/<key>.json (review_server.py's /api/fair/item)

A reading's end (quote_book.py, "When a reading's shop is still there"): its shop's next look, or the start of the
room's first complete crawl that no longer lists the shop, whichever is first. Everything of a scan's readings that
this tab shows follows from the scan: when it ends, and whether its seller's later scans were all unreadable.

If anything before C changed (a late upload, a correction: _frozen_fp), it is all built again from the start, a
stretch of days at a time (the same code, the same memory).
"""
import difflib
import json
import math
import os
import sqlite3
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import fairmodel as M  # noqa: E402
import sales as SALES  # noqa: E402  (the server's own chaining of a shop's visits)
import trade_items  # noqa: E402

VERSION = 3   # (2: the smoother's snap, fairmodel.SNAP, 2026-11-24; 3: A within S / 1.5 .. S x 1.5, fairmodel.ASK_BAND,
              #  2026-11-30: every line drawn again)
OVERLAP_H = 2.0       # (owner, 2026-11-29: "the refresh which uses last 12 hours ... is overkill". Every PC uploads its scans
                      #  in order; in the 2 weeks to 11-29 99.9% arrived within 30 min of the newest scan, crawls end in
                      #  seconds, sales come ~10 min after their scan. The only later ones, 91 scans in 5 episodes 5-8 h
                      #  behind (a stopped runner's last unsent scans, sent at its next start), each build it all now)
STEP_MIN = 10.0       # minutes between points of the fair line (export_fair.py --step-min)
SLICE_DAYS = 1.0      # a build from the start works through the history this many days at a time (memory)
TICKS_KEPT = 200      # an item's last ticks kept (the fair a day ago, for the table's 24 h change)
JD_UNIX = 2440587.5
DAY_MS = 86_400_000
USABLE = "s.excluded IS NULL AND s.complete IS NOT 0"
RECHARGE = (207, 233)
KIND = {"sold": "s", "partial": "p", "sold_on_first_sight": "f", "partial_on_first_sight": "pf"}
FAIR_MODEL = ("simple, every item (owner 2026-10-17; equipment: readings without stats included; since 2026-11-21 only copies priced from 3+ identical sales, each brought to the item's clean normal copy by the equipment model); S the weighted median of the item's sales, each sale once, a sale weighing half as much as the one H sales newer, H = max(5, a tenth of the last 24 h's sales); raw 0.8 S + 0.2 A, every item, A kept within S / 1.5 .. S x 1.5 (owner 2026-11-30); smoothed with ALPHA 0.25 (owner 2026-11-19), jumping straight to raw when raw is 50%+ from the expected fair (owner 2026-11-24); sigma the item's own, both sides (half the 16th-84th percentile gap of its last 50 sales' misses; owner 2026-11-15), its group's only under 10 sales (causal: each hour from the 3 days of the group's sales before it)")


def _rss():
    """This process's memory now, MB (Linux; 0 elsewhere): the steps' own lines in the log."""
    try:
        with open("/proc/self/statm") as fh:
            return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") >> 20
    except (OSError, ValueError, IndexError):
        return 0


def trim():
    """Freed memory given back to the system (glibc keeps it for later otherwise: the next step's peak came on top)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


class Clock:
    """log(what) with the seconds since the last one and the memory now."""

    def __init__(self, log):
        self.log, self.t = log, time.time()

    def __call__(self, what):
        trim()
        now = time.time()
        self.log(f"    {what}: {now - self.t:.1f} s, {_rss()} MB")
        self.t = now


def ms(jd):
    return None if jd is None or not math.isfinite(jd) else int(round((float(jd) - JD_UNIX) * DAY_MS))


def rnd(x, sig=4):
    """export_web.rnd: x to sig significant digits (whole mesos at and above 10^sig), None for NaN."""
    if x is None:
        return None
    x = float(x)
    if not math.isfinite(x):
        return None
    if x == 0:
        return 0
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(x)))))
    v = round(x, d)
    return int(v) if d == 0 or v == int(v) else v


def kind_of(category, is_cash):
    if is_cash is None or is_cash:   # (an item the game's table doesn't have: export_fair.py's NaN is true)
        return "NX"
    return "equipment" if category == "Equip" else "stackable"


# ---------------------------------------------------------------- state
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS pred (scan INTEGER PRIMARY KEY, pred INTEGER, t REAL);
CREATE INDEX IF NOT EXISTS pred_pred ON pred(pred);
CREATE TABLE IF NOT EXISTS crawl (id INTEGER PRIMARY KEY, ch INTEGER, rm INTEGER, t REAL, shops BLOB, owners BLOB);
CREATE INDEX IF NOT EXISTS crawl_room ON crawl(ch, rm, t);
CREATE INDEX IF NOT EXISTS crawl_t ON crawl(t);   -- (each run's DELETE ... WHERE t > the cut: read the whole table)
CREATE TABLE IF NOT EXISTS open_scan (scan INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS item (key INTEGER PRIMARY KEY, info TEXT, tab BLOB, line BLOB, ticks BLOB);
"""


def open_state(folder):
    os.makedirs(folder, exist_ok=True)
    st = sqlite3.connect(os.path.join(folder, "state.db"), isolation_level=None)
    st.executescript("PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;" + SCHEMA)
    return st


def meta(st, k, default=None):
    r = st.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return default if r is None else json.loads(r[0])


def set_meta(st, k, v):
    st.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, json.dumps(v)))


def _in(db, ids):
    """A cursor's WHERE ... IN source for any number of ids (json_each on a read-only connection too)."""
    return json.dumps([int(i) for i in ids])


# ---------------------------------------------------------------- what the rows are made with
SAME_IDS_FULL_S = 86400   # the kept counts of same_item_ids checked against a whole count this often


def same_item_ids(db, st=None, kept_ok=False, last_listing=None, log=print):
    """harness/data.py same_item_ids: {screen-era id: the server's id} of a name several game items share. With st and
    kept_ok (nothing before the last cut changed: the frozen check), from the counts kept by the last run and the listings
    added since (owner, 2026-11-29: "keep improving": the whole count read 544 MB a run); a whole count otherwise, and
    once a day against the kept ones (a difference is logged; the whole count is kept). The kept counts are used only when
    the central server's log of listings changed or taken out (central_server.SID_CHANGES) has nothing new since they were
    kept: a listing a PC sends again with another name, id or price source is counted again whole."""
    shared = sorted(r[0] for r in db.execute("SELECT name FROM game_items GROUP BY name HAVING count(*) > 1"))
    sql = ("SELECT item_name, item_id, COALESCE(raw_price LIKE '%(server data)', 0), count(*) FROM listings WHERE item_id IS NOT NULL "
           "AND item_name IN (SELECT value FROM json_each(?)) {} GROUP BY 1, 2, 3")
    kept = meta(st, "sid") if st is not None else None
    now = time.time()
    counts = None
    have = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger')")}
    seq = None
    if {"sid_changes", "sid_listings_upd", "sid_listings_del"} <= have:
        seq = (db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'sid_changes'").fetchone() or (0,))[0]
    if (kept_ok and kept and kept["shared"] == shared and last_listing is not None and seq is not None
            and kept.get("log") == seq):
        counts = {k: v for k, v in kept["n"].items()}
        for name, iid, server, n in db.execute(sql.format("AND id > ? AND id <= ?"), (json.dumps(shared), kept["last"], last_listing)):
            k = f"{name}\t{iid}\t{server}"
            counts[k] = counts.get(k, 0) + n
    if counts is None or now - (kept or {}).get("full_at", 0) >= SAME_IDS_FULL_S:
        whole = {f"{name}\t{iid}\t{server}": n for name, iid, server, n in db.execute(
            sql.format("AND id <= ?" if last_listing is not None else ""),
            (json.dumps(shared),) + ((last_listing,) if last_listing is not None else ()))}
        if counts is not None and counts != whole:
            log(f"  same_item_ids: the kept counts differed from a whole count ({len(set(counts.items()) ^ set(whole.items()))} "
                "entries); the whole count kept")
        counts, kept = whole, {"full_at": now}
    if st is not None and last_listing is not None:
        set_meta(st, "sid", {"shared": shared, "last": last_listing, "n": counts, "full_at": kept.get("full_at", now), "log": seq})
    seen, n_srv = {}, {}
    for k, n in counts.items():
        name, iid, server = k.split("\t")
        iid, server = int(iid), int(server)
        seen.setdefault(name, (set(), set()))[0 if server else 1].add(iid)
        n_srv[name] = n_srv.get(name, 0) + (n if server else 0)
    every_server = set().union(*(a for a, _ in seen.values())) if seen else set()
    return {int(old): int(next(iter(srv))) for name, (srv, scr) in seen.items()
            if len(srv) == 1 and n_srv[name] >= 20 for old in scr - every_server}


def permanent_items(db, st, last_listing):
    """harness/data.py permanent_items, the listings after last_listing added to the ones kept."""
    perm = set(meta(st, "perm", []))
    new = {r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE id > ? AND listed_quantity IS NOT NULL "
                                    "AND expires_at IS NULL AND item_id IS NOT NULL", (last_listing,))}
    return perm | new, new - perm


def groups_of(db):
    return {int(i): g for i, g in trade_items.tradeable_ids(db).items()}


# ---------------------------------------------------------------- the scans' chain and the rooms' crawls
class _QuickMatcher(difflib.SequenceMatcher):
    """ratio(), but difflib's two quick upper bounds first: one under LEAST is returned as it is. sales.previous_scan only
    asks whether two names' ratio reaches SIMILAR or SIMILAR_SELLER (both at least LEAST), so its answers are the same; a
    seller new to a room is compared with every other seller there, and the full ratio was half the time of chaining a
    scan (611,000 of them for 14,600 scans, 2026-11-24). Not changed in sales.py itself: the central server works every
    sale out again when that file changes at all."""
    LEAST = 0.8

    def ratio(self):
        for bound in (self.real_quick_ratio, self.quick_ratio):
            r = bound()
            if r < self.LEAST:
                return r
        return difflib.SequenceMatcher.ratio(self)


class _QuickDifflib:
    SequenceMatcher = _QuickMatcher


def update_pred(db, st, since, log):
    """pred: every usable scan after `since` (julian day; None: all) chained again (sales.previous_scan); the rows of
    scans after it that are gone or not usable any more taken out."""
    t0 = time.time()
    lo = -1e18 if since is None else since
    rows = db.execute(f"SELECT s.id, julianday(s.scanned_at), ({USABLE}) FROM scans s WHERE julianday(s.scanned_at) > ?",
                      (lo,)).fetchall()
    st.execute("BEGIN")
    st.execute("DELETE FROM pred WHERE t > ?", (lo,))
    n = 0
    assert min(SALES.SIMILAR, SALES.SIMILAR_SELLER) >= _QuickMatcher.LEAST
    real, SALES.difflib = SALES.difflib, _QuickDifflib
    try:
        for sid, t, usable in rows:
            if usable:
                prev, _ = SALES.previous_scan(db, SALES._scan(db, "id = ?", (sid,)))
                st.execute("INSERT OR REPLACE INTO pred VALUES (?, ?, ?)", (sid, prev["id"] if prev is not None else None, t))
                n += 1
    finally:
        SALES.difflib = real
    st.execute("COMMIT")
    db.row_factory = None
    log(f"  chained {n:,} scans to their previous look ({time.time() - t0:.1f} s)")


def update_crawls(db, st, since, next_since=None):
    """crawl: the complete crawls (channel not shown wrong) started after `since` read again. The crawls have no index
    by their start (every run read the whole table, 215 MB): a crawl's row comes in when it starts, under a new id, so
    those started after `since` are the ones from the first id kept by the last run (the first of those started after
    this `since`), and this run keeps the first of those started after `next_since` for the next."""
    lo = -1e18 if since is None else since
    first = meta(st, "crawl_from", 0) if since is not None and meta(st, "crawl_since") == since else 0
    st.execute("BEGIN")
    st.execute("DELETE FROM crawl WHERE t > ?", (lo,))
    if next_since is not None:
        nxt = db.execute("SELECT MIN(id) FROM crawls WHERE id >= ? AND julianday(started_at) > ?", (first, next_since)).fetchone()[0]
        if nxt is None:
            nxt = (db.execute("SELECT MAX(id) FROM crawls").fetchone()[0] or 0) + 1
        set_meta(st, "crawl_from", nxt)
        set_meta(st, "crawl_since", next_since)
    for cid, ch, rm, t, js in db.execute(
            "SELECT id, channel, room, julianday(started_at), server_shops FROM crawls WHERE id >= ? AND finished_all = 1 AND "
            "channel_confirmed IS NOT 0 AND julianday(started_at) > ?", (first, lo)):
        shops = owners = None
        if js is not None:
            got = json.loads(js)
            shops = np.array(sorted((int(x["owner_id"]) << 32) | int(x["shop_id"]) for x in got if x.get("shop_id") is not None),
                             np.int64).tobytes()
            owners = np.array(sorted(int(x["owner_id"]) for x in got if x.get("shop_id") is None), np.int64).tobytes()
        st.execute("INSERT OR REPLACE INTO crawl VALUES (?, ?, ?, ?, ?, ?)", (cid, ch, rm, t, shops, owners))
    st.execute("COMMIT")


class Rooms:
    """quote_book._Rooms.gone_at over the crawl table, a room's crawls read when first asked for."""

    def __init__(self, db, st):
        self.db, self.st, self.rooms, self.read = db, st, {}, {}

    def _room(self, ch, rm, since):
        got = self.rooms.get((ch, rm))
        if got is None or got[0] > since:
            rows = self.st.execute("SELECT t, id, shops, owners FROM crawl WHERE ch IS ? AND rm IS ? AND t > ? ORDER BY t, id",
                                   (ch, rm, since)).fetchall()
            got = (since, np.array([r[0] for r in rows], float), [r[1] for r in rows],
                   [None if r[2] is None else (frozenset(np.frombuffer(r[2], np.int64).tolist()),
                                               frozenset(np.frombuffer(r[3], np.int64).tolist())) for r in rows])
            self.rooms[(ch, rm)] = got
        return got

    def _was_read(self, crawl, who):
        k = (crawl, who)
        if k not in self.read:
            self.read[k] = self.db.execute("SELECT 1 FROM scans WHERE crawl_id = ? AND lower(seller) = ? LIMIT 1",
                                           (crawl, who)).fetchone() is not None
        return self.read[k]

    def gone_at(self, t, ch, rm, who, seller_id, shop_id, before=np.inf, next_crawl=None):
        """The start of the room's first complete crawl after the reading (t), and before `before`, that no longer had
        its shop; None: every one still had it (next_crawl: the crawl of the shop's next look, which had it)."""
        if ch is None or rm is None:
            return None
        _, ts, ids, listed = self._room(ch, rm, t)
        known = seller_id is not None and shop_id is not None
        for i in range(int(np.searchsorted(ts, t, side="right")), len(ts)):
            if not ts[i] < before:
                break
            shops = listed[i] if known else None
            if shops is not None:
                here = ((int(seller_id) << 32) | int(shop_id)) in shops[0] or int(seller_id) in shops[1]
            else:
                here = ids[i] == next_crawl or (who is not None and self._was_read(ids[i], who))
            if not here:
                return float(ts[i])
        return None


def scan_ends(db, st, scans):
    """{scan id: (valid_until or NaN, unread)} of these usable scans, {id: (t, ch, rm, who, session, crawl, seller_id,
    shop_id)} in time order: quote_book._events_of's valid_until, and whether the seller's later scans were all
    unreadable (its outcome unreadable_next)."""
    rooms = Rooms(db, st)
    out = {}
    for sid, (t, ch, rm, who, _, _, seller_id, shop_id) in scans.items():
        nxt = st.execute("SELECT scan, t FROM pred WHERE pred = ? ORDER BY t, scan LIMIT 1", (sid,)).fetchone()
        if nxt is not None:
            n_crawl = scans[nxt[0]][5] if nxt[0] in scans else db.execute("SELECT crawl_id FROM scans WHERE id = ?",
                                                                          (nxt[0],)).fetchone()[0]
            gone = rooms.gone_at(t, ch, rm, who, seller_id, shop_id, nxt[1], n_crawl)
            out[sid] = (gone if gone is not None else nxt[1], False)
            continue
        bad = None
        if who is not None:
            bad = db.execute(f"SELECT MIN(julianday(s.scanned_at)) FROM scans s WHERE s.seller = ? COLLATE NOCASE AND "
                             f"julianday(s.scanned_at) > ? AND NOT ({USABLE})", (who, t)).fetchone()[0]
        gone = rooms.gone_at(t, ch, rm, who, seller_id, shop_id, np.inf if bad is None else bad)
        out[sid] = (gone, False) if gone is not None else (np.nan, bad is not None)
    return out


# ---------------------------------------------------------------- a run's rows
class Rows:
    """The readings and sales a run works on, as arrays in (item, time, id) order, and each item's slice of them."""

    def __init__(self, cols, n):
        self.c = cols
        self.n = n
        item = cols["item"]
        cuts = np.flatnonzero(item[1:] != item[:-1]) + 1 if n else np.zeros(0, int)
        self.at = {int(item[a]): (int(a), int(b)) for a, b in zip(np.r_[0, cuts], np.r_[cuts, n])} if n else {}

    def of(self, item):
        a, b = self.at.get(item, (0, 0))
        return {k: v[a:b] for k, v in self.c.items()}


class _Cols:
    """A table's columns filled a row at a time (numbers packed: a tuple a row took five times the memory)."""
    CODE = {np.int64: "q", float: "d", bool: "b"}

    def __init__(self, spec, rows=()):
        from array import array
        self.spec = spec
        self.c = [array(self.CODE[t]) if t in self.CODE else [] for _, t in spec]
        for r in rows:
            self.add(r)

    def add(self, row):
        for c, v in zip(self.c, row):
            c.append(v)

    def rows(self, order):
        cols = {k: (np.frombuffer(c, dtype=t) if t in self.CODE and len(c) else np.array(c, dtype=t))
                for (k, t), c in zip(self.spec, self.c)}
        n = len(self.c[0])
        o = np.lexsort(tuple(cols[k] for k in reversed(order)))
        return Rows({k: v[o] for k, v in cols.items()}, n)


READ_SPEC = (("lid", np.int64), ("item", np.int64), ("t", float), ("vu", float), ("unread", bool), ("pe", float),
             ("qty", float), ("bundle", float), ("ch", float), ("rm", float), ("code", np.int64), ("exp", object),
             ("scan", np.int64), ("orig", np.int64), ("cid", np.int64))
SALE_SPEC = (("sid", np.int64), ("item", np.int64), ("t", float), ("after", float), ("kind", object), ("pe", float),
             ("qty", float), ("assumed", np.int64), ("bundle", float), ("ch", float), ("rm", float), ("exp", object),
             ("orig", np.int64))
NAN = float("nan")


def load_readings(db, scan_ids, scans, ends, ids, eq, more, log):
    """The unsold rows of these scans as harness/data.py's _quote_frame keeps them: an item, a price each above 0 (a set
    of stars or bullets: one unit at its full price). more: rows already made (an item drawn again: _history)."""
    cols, bad = more, 0
    cur = db.execute("SELECT l.id, l.scan_id, l.position, l.item_id, l.price, l.bundle_size, l.quantity, l.expires_at "
                     "FROM listings l WHERE l.scan_id IN (SELECT value FROM json_each(?)) AND NOT l.sold", (_in(db, scan_ids),))
    n_more = len(cols.c[0])
    for lid, sid, pos, item, price, bundle, qty, exp in cur:
        if item is None or price is None or bundle is None:
            continue
        if item // 10000 in RECHARGE:
            pe, qty, bundle = float(price), 1, 1
        else:
            bundle = bundle or 1
            pe = price / bundle
        if not pe > 0:
            continue
        if qty is None:
            bad += 1
            continue
        t, ch, rm, _, session, _, _, _ = scans[sid]
        vu, unread = ends[sid]
        assert pos < 100000
        cols.add((lid, ids.get(item, item), t, vu, unread, pe, qty, bundle, NAN if ch is None else ch,
                  NAN if rm is None else rm, (sid if session is None else int(session)) * 100000 + pos, exp, sid, item, 0))
    if bad:
        log(f"  {bad} unsold rows with no quantity left out")
    if len(cols.c[0]):   # each listing's copy (the equipment model's), all at once; a row read back from a history file
        from array import array   # keeps the copy it had, or has one now (its item has its normal copy only now)
        was = np.frombuffer(cols.c[-1], np.int64)
        now = eq.cids(np.frombuffer(cols.c[0], np.int64)).astype(np.int64)
        cols.c[-1] = array("q", np.where(was == 0, now, was).tobytes())
    return cols.rows(("item", "t", "lid"))


def load_sales(db, since, upto, ids, dup, more, log):
    """The sales seen after `since` and up to `upto` (julian days) as harness/data.py's _sales_frame keeps them. more:
    rows already made (an item drawn again: _history)."""
    cols, bad = more, 0
    # (a sale's seen_at is its scan's scanned_at, sales.py: found by the scans' julian day index, not by reading every sale)
    for sid, kind, qty, assumed, price, bundle, item, ch, rm, after, seen, exp in db.execute(
            "SELECT x.id, x.kind, x.quantity, x.quantity_assumed, x.unit_price, x.bundle_size, x.item_id, x.channel, x.room, "
            "julianday(x.sold_after), julianday(x.seen_at), (SELECT expires_at FROM listings WHERE listings.id = x.listing_id) "
            "FROM scans c CROSS JOIN sales x ON x.scan_id = c.id "
            "WHERE julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ?", (-1e18 if since is None else since, upto)):
        if sid in dup or item is None or price is None or bundle is None:
            continue
        if item // 10000 in RECHARGE:
            pe, qty, bundle = float(price), 1, 1
        else:
            pe = price / bundle if bundle else NAN
        if not pe > 0:
            continue
        if qty is None or ch is None or rm is None:
            bad += 1
            continue
        cols.add((sid, ids.get(item, item), seen, NAN if after is None else after, kind, pe, qty, int(assumed or 0), bundle,
                  ch, rm, exp, item))
    if bad:
        log(f"  {bad} sales with no quantity or place left out")
    return cols.rows(("item", "t", "sid"))


def duplicate_sales(db):
    """mm_paths.duplicate_sales: the sales counted twice (the same shop listing compared twice), less each one's first."""
    # (one read of the sales: every one of a listing's after its first, by time, none last, then id)
    return {r[0] for r in db.execute(
        "SELECT id FROM (SELECT id, ROW_NUMBER() OVER (PARTITION BY prev_listing_id ORDER BY julianday(seen_at) IS NULL, "
        "julianday(seen_at), id) AS k FROM sales WHERE prev_listing_id IS NOT NULL) WHERE k > 1")}




# ---------------------------------------------------------------- the equipment model's part
class NoEquip:
    """No equipment model: equipment items drawn as read, without copy details (export_fair.py without factors).
    The model's part (equip.Equip): a sale's or a listed copy's factor (its fair / the item's clean normal price then, if
    priced from 3+ identical sales) and label ((factor or None, its stats in words), if the copy is known); cid: the copy
    a listing is a reading of (0: none known)."""
    ready = False

    def prepare(self, scan_ids): pass
    def load(self, sale_ids, copy_ids): pass    # (what a step will ask for)
    def cids(self, lids): return np.zeros(len(lids), np.int64)   # (each listing's copy)
    def sale_factor(self, sid): return None
    def copy_factor(self, cid): return None
    def sale_label(self, sid): return None
    def copy_label(self, cid): return None
    def typical(self, item): return None


class PickleEquip(NoEquip):
    """export_equip_deviation.py's central/equip_fair.pkl (the whole pass over the snapshot; tools/lean_compare.py)."""
    ready = True

    def __init__(self, path):
        import pickle
        with open(path, "rb") as fh:
            d = pickle.load(fh)
        self.s, self.l, (self.sl, self.ll, self.typ) = d["sale"], d["listing"], d["labels"]

    def cids(self, lids): return np.asarray(lids, np.int64)
    def sale_factor(self, sid): return self.s.get(sid, (None,))[0]
    def copy_factor(self, cid): return self.l.get(cid, (None,))[0]
    def sale_label(self, sid): return self.sl.get(sid)
    def copy_label(self, cid): return self.ll.get(cid)
    def typical(self, item): return self.typ.get(item)


# ---------------------------------------------------------------- one item's rows
def _grid(t0, lo, hi, t1):
    """np.arange(t0, t1, STEP_MIN minutes)'s points in (lo, hi] (its own arithmetic: start + i * ((start + step) - start))."""
    step = STEP_MIN / 1440.0
    n = int(math.ceil((t1 - t0) / step))
    if n <= 0:
        return np.zeros(0)
    delta = (t0 + step) - t0
    a = max(0, int(math.floor((lo - t0) / step)) - 2) if math.isfinite(lo) else 0
    b = min(n, int(math.floor((hi - t0) / step)) + 3) if math.isfinite(hi) else n
    if b <= a:
        return np.zeros(0)
    g = t0 + np.arange(a, b) * delta
    first = [t0, t0 + step][a:2][:len(g)]
    g[:len(first)] = first
    return g[(g > lo) & (g <= hi)]


def _lab(x):
    return (rnd(x[0], 4) if x[0] is not None else None, x[1]) if x else (None, None)


def _item_rows(item, w, r, s, fin, eq, q2l, cut_old, cut_new, t_end, last):
    """export_fair.py's one(): (the item's rows up to cut_new for its history file or None, its rows after it, its row
    of the table). r: its readings (the scans after cut_old and the ones still up then), fin: which are of a scan
    ended before cut_new; s: its sales after cut_old."""
    info = w["info"]
    lo = -np.inf if cut_old is None else cut_old
    upto = t_end if last else cut_new
    timed_r = np.array([e is not None for e in r["exp"]], bool) & w["is_perm"]
    timed_s = np.array([e is not None for e in s["exp"]], bool) & w["is_perm"]
    q = {k: v[~timed_r] for k, v in r.items()}
    qfin = fin[~timed_r]
    ss = {k: v[~timed_s] for k, v in s.items()}
    firsts = [v for v in (info["t_first"], ss["t"].min() if len(ss["t"]) else None, q["t"].min() if len(q["t"]) else None)
              if v is not None]
    info["t_first"] = t_first = float(min(firsts)) if firsts else None
    has_line = "tk" in w and len(w["tk"])
    equip = info["kind"] == "equipment" and eq.ready

    def f_at(times):
        if not has_line:
            return np.full(len(times), np.nan)
        return M.smoothed_at(w["tk"], w["La"], w["Ta"], np.asarray(times, float))
    # the fair line's points after cut_old: every STEP_MIN minutes from the item's first sight, each sale and a second after
    fair, sg_last = [], np.nan
    if has_line and t_first is not None:
        t1 = (t_end + 1e-6) if last else np.inf
        te = w["ts"][(w["ts"] >= t_first) & (w["ts"] < t1) & (w["ts"] > lo - 2 * M.ONE_SECOND)]
        tt = np.unique(np.r_[_grid(t_first, lo, np.inf if last else cut_new, t1 if last else cut_new + 1.0), te, te + M.ONE_SECOND])
        tt = tt[tt > lo] if last else tt[(tt > lo) & (tt <= cut_new)]
        f = f_at(tt)
        j = np.searchsorted(w["tk"], tt, side="left") - 1
        sg = np.where(np.isfinite(f) & (j >= 0), w["Sa"][np.maximum(j, 0)], np.nan)
        k = np.isfinite(f) & np.isfinite(sg)
        fair = [[ms(t), rnd(10 ** fl), rnd(10 ** (fl - sv)), rnd(10 ** (fl + sv)), t <= cut_new]
                for t, fl, sv in zip(tt[k].tolist(), f[k].tolist(), sg[k].tolist())]
        if k.any():
            sg_last = float(sg[k][-1])
    info["has_fair"] = bool(info["has_fair"] or fair)
    # the sales after cut_old
    sf = 10 ** f_at(ss["t"])
    sales = [[ms(t), ms(a) if a == a else None, KIND.get(kd, kd), rnd(pe, 6), int(n), int(b), int(ch), int(rm), rnd(fv, 6),
              "a" if qa == 1 else ""]
             for t, a, kd, pe, n, b, ch, rm, fv, qa in zip(ss["t"].tolist(), ss["after"].tolist(), ss["kind"].tolist(), ss["pe"].tolist(),
                                                           ss["qty"].tolist(), ss["bundle"].tolist(), ss["ch"].tolist(), ss["rm"].tolist(),
                                                           sf.tolist(), ss["assumed"].tolist())]
    s_old = ss["t"] <= cut_new
    # the readings: each one's point (by time), and each one's row of its offer (when its scan has ended)
    new = q["t"] > lo
    r6 = {}   # (a price each rounded once: its point and its offer's row; the same prices come up again and again)
    for pe in set(q["pe"].tolist()):
        r6[pe] = rnd(pe, 6)
    qrows = [[ms(t), r6[pe], int(n)] for t, pe, n in zip(q["t"][new].tolist(), q["pe"][new].tolist(), q["qty"][new].tolist())]
    q_old = q["t"][new] <= cut_new
    vt = np.where(np.isnan(q["vu"]) & q["unread"], q["t"], q["vu"])   # (its shop seen again but unreadable: last seen then)
    orows = [[int(c), ms(t), ms(z) if z == z else None, r6[pe], int(n), int(b), int(ch), int(rm)]
             for c, t, z, pe, n, b, ch, rm in zip(q["code"].tolist(), q["t"].tolist(), vt.tolist(), q["pe"].tolist(), q["qty"].tolist(),
                                                  q["bundle"].tolist(), q["ch"].tolist(), q["rm"].tolist())]
    # the time-limited copies of an item also seen permanent: listed apart
    tq = [[int(c), ms(t), rnd(pe, 6), int(n), str(x), int(ch), int(rm)]
          for c, t, pe, n, x, ch, rm in zip(r["code"][timed_r].tolist(), r["t"][timed_r].tolist(), r["pe"][timed_r].tolist(),
                                            r["qty"][timed_r].tolist(), r["exp"][timed_r].tolist(), r["ch"][timed_r].tolist(),
                                            r["rm"][timed_r].tolist())]
    tfin = fin[timed_r]
    tsl = [[ms(t), "sale", rnd(pe, 6), int(n), str(x), int(ch), int(rm)]
           for t, pe, n, x, ch, rm in zip(s["t"][timed_s].tolist(), s["pe"][timed_s].tolist(), s["qty"][timed_s].tolist(),
                                          s["exp"][timed_s].tolist(), s["ch"][timed_s].tolist(), s["rm"][timed_s].tolist())]
    ts_old = s["t"][timed_s] <= cut_new
    e_q = e_s = e_o = None
    if equip:   # each copy's factor and stats in words (an offer's: its latest reading's listing's), and whether it is priced
        lab = {c: _lab(eq.copy_label(c)) + (int(eq.copy_factor(c) is not None),) for c in set(q["qcid"].tolist())}
        e_o = [lab[c] for c in q["qcid"].tolist()]
        e_q = [lab[c] for c in q["qcid"][new].tolist()]
        e_s = [_lab(eq.sale_label(i)) + (int(eq.sale_factor(i) is not None),) for i in ss["sid"].tolist()]
        info["has_eq"] = bool(info["has_eq"] or any(x[1] is not None for x in e_q) or any(x[1] is not None for x in e_s))

    def part(pick_f, pick_s, pick_q, pick_o, pick_tq, pick_ts, kept=False):
        d = {"q": [x for x, k in zip(qrows, pick_q) if k], "f": [x[:4] for x in fair if pick_f(x)],
             "s": [x for x, k in zip(sales, pick_s) if k], "o": [x for x, k in zip(orows, pick_o) if k],
             "tq": [x for x, k in zip(tq, pick_tq) if k], "ts": [x for x, k in zip(tsl, pick_ts) if k]}
        if equip:
            d["eq"] = [x for x, k in zip(e_q, pick_q) if k]
            d["es"] = [x for x, k in zip(e_s, pick_s) if k]
            d["eo"] = [x for x, k in zip(e_o, pick_o) if k]
            if kept:   # (what drawing the item again reads back: _history)
                d["xo"] = [[int(a), int(b), float(c)] for a, b, c, k in zip(q["lid"].tolist(), q["cid"].tolist(), q["pe"].tolist(), pick_o) if k]
                d["xs"] = [[int(a), float(b)] for a, b, k in zip(ss["sid"].tolist(), ss["pe"].tolist(), pick_s) if k]
        return {k: v for k, v in d.items() if v}
    hist = part(lambda x: x[4], s_old, q_old, qfin, tfin, ts_old, True)
    info["timed_sales"] += int(ts_old.sum())
    if tfin.any():
        info["timed_codes"] = sorted(set(info["timed_codes"]) | set(r["code"][timed_r][tfin].tolist()))
    if not last:
        return hist or None, None, None
    recent = part(lambda x: not x[4], ~s_old, ~q_old, ~qfin, ~tfin, ~ts_old)
    recent["fair_src"] = "simple" if info["has_fair"] else None
    if equip and (info["has_eq"] or eq.typical(item) is not None):
        recent["typical"] = eq.typical(item)
        recent["has_eq"] = True
    # the item's row in the table
    T = t_end
    tab = w["tab"]
    f_now = float(10 ** f_at([T])[0]) if info["has_fair"] else np.nan
    f_24 = float(10 ** f_at([T - 1])[0]) if info["has_fair"] else np.nan
    d1 = tab[tab[:, 0] >= T - 1]
    live = np.isnan(vt) | (vt >= T - 1e-9)
    lcode = q["code"][live]
    last_of = np.r_[lcode[1:] != lcode[:-1], True] if len(lcode) else np.zeros(0, bool)
    if len(lcode):   # (each offer's latest reading still up: the readings are in time order, an offer's not side by side)
        o = np.lexsort((np.arange(len(lcode)), lcode))
        last_of = np.zeros(len(lcode), bool)
        last_of[o[np.r_[lcode[o][1:] != lcode[o][:-1], True]]] = True
    listed = int(q["qty"][live][last_of].sum()) if len(lcode) else 0
    ask_now = rnd(q["pe"][live].min(), 6) if live.any() else None
    if recent.get("has_eq") and live.any():
        ce = [pe / f for pe, f in zip(q["pe"][live].tolist(), (eq.copy_factor(c) for c in q["qcid"][live].tolist())) if f and f > 0]
        ask_now = rnd(min(ce), 6) if ce else None
    span = min(7.0, max(1.0, float(T - tab[0, 0]))) if len(tab) else 7.0
    per_day = float(tab[tab[:, 0] >= T - span, 2].sum()) / span if len(tab) else 0.0
    has = info["has_fair"]
    n_timed = info["timed_sales"] + int((~ts_old).sum()) + len(set(info["timed_codes"]) | set(r["code"][timed_r].tolist()))
    row = {"key": str(item), "name": info["name"], "category": info["category"], "kind": info["kind"],
           "fair": rnd(f_now, 6), "lo": rnd(f_now * 10 ** -sg_last, 6) if has else None,
           "hi": rnd(f_now * 10 ** sg_last, 6) if has else None,
           "sigma_pct": rnd(100 * (10 ** sg_last - 1), 3) if has else None,
           "chg_24h": rnd(100 * (f_now / f_24 - 1), 3) if has and np.isfinite(f_24) and f_24 > 0 else None,
           "sales": int(len(tab)), "sales_24h": int(len(d1)), "units_24h": int(d1[:, 2].sum()),
           "mesos_24h": int((d1[:, 1] * d1[:, 2]).sum()),
           "med_24h": rnd(float(np.median(d1[:, 1])), 6) if len(d1) else None,
           "last_sale": ms(tab[-1, 0]) if len(tab) else None, "last_price": rnd(tab[-1, 1], 6) if len(tab) else None,
           "offers_now": int(len(set(lcode.tolist()))), "ask_now": ask_now, "listed_now": listed,
           "listed_days": rnd(listed / per_day, 4) if per_day > 0 else None,
           "first_seen": ms(t_first if t_first is not None else T), "timed": n_timed}
    return hist or None, recent, row


# ---------------------------------------------------------------- one stretch of time
def _blob(a):
    return np.ascontiguousarray(a, float).tobytes()


def _unblob(b, cols):
    return np.frombuffer(b, float).reshape(-1, cols) if b else np.zeros((0, cols))


def _line_rows(r, s, is_perm, equip_item, eq, q2l):
    """An item's fair-line events (export_fair.py _group_events / clean_equivalent): the permanent copies' sales and
    readings; an equipment item's only those priced from 3+ identical sales, each as its clean normal copy.
    Returns (sale mask, price each, log10 price, reading mask, log10 price)."""
    s_ok = ~(np.array([e is not None for e in s["exp"]], bool) & is_perm)
    q_ok = ~(np.array([e is not None for e in r["exp"]], bool) & is_perm)
    s_pe, s_lp, q_lp = s["pe"].copy(), np.log10(s["pe"]), np.log10(r["pe"])
    if equip_item and eq.ready:
        f = np.array([eq.sale_factor(i) or np.nan for i in s["sid"].tolist()], float)
        s_ok &= np.isfinite(f) & (f > 0)
        s_pe[s_ok] = s_pe[s_ok] / f[s_ok]
        s_lp[s_ok] = s_lp[s_ok] - np.log10(f[s_ok])
        f = np.array([eq.copy_factor(c) or np.nan for c in r["qcid"].tolist()], float)
        q_ok &= np.isfinite(f) & (f > 0)
        q_lp[q_ok] = q_lp[q_ok] - np.log10(f[q_ok])
    return s_ok, s_pe, s_lp, q_ok, q_lp


def _history(out, item, rd, sl):
    """An equipment item's kept rows read back from its history file into rd and sl (the columns load_readings and
    load_sales fill). Its line is drawn again from them when the equipment model changes its copies' factors (its normal
    copy moved). The times come back exactly (SQLite's julian days are whole milliseconds), the prices from the exact
    ones kept beside the rows."""
    jd = lambda t: (t + 210866760000000) / 86400000.0   # noqa: E731
    letter = {v: k for k, v in KIND.items()}
    try:
        fh = open(os.path.join(out, "hist", f"{item}.jsonl"), encoding="utf-8")
    except OSError:
        return
    with fh:
        for line in fh:
            d = json.loads(line)
            for (code, t, t1, _, n, b, ch, rm), (lid, cid, pe) in zip(d.get("o", ()), d.get("xo", ())):
                rd.add((lid, item, jd(t), NAN if t1 is None else jd(t1), False, pe, n, b, ch, rm, code, None, -1, item, cid))
            for code, t, pe, n, x, ch, rm in d.get("tq", ()):
                rd.add((0, item, jd(t), jd(t), False, pe, n, 1, ch, rm, code, x, -1, item, 0))
            for (t, after, kd, _, n, b, ch, rm, _, fl), (sid, pe) in zip(d.get("s", ()), d.get("xs", ())):
                sl.add((sid, item, jd(t), NAN if after is None else jd(after), letter.get(kd, kd), pe, n, int(fl == "a"), b, ch, rm,
                        None, item))
            for t, _, pe, n, x, ch, rm in d.get("ts", ()):
                sl.add((0, item, jd(t), NAN, "sold", pe, n, 0, 1, ch, rm, x, item))


def step(db, st, out, eq, cut_old, cut_new, t_end, last, ctx, run, log, redraw=()):
    """The rows after cut_old up to t_end (last) or cut_new (a stretch of a build from the start): every item's line
    taken on from cut_old, its rows up to cut_new added to its history file, and (last) its recent file and the table.
    ctx: (groups, game items, same_item_ids, permanent items, double-counted sales). redraw: items drawn again from
    their start (_history). Returns the number of items."""
    groups, gi, ids, perm, dup = ctx
    kc_old = None if cut_old is None else int(round(cut_old / M.TICK))
    kc_new = int(round(cut_new / M.TICK))
    upto = t_end if last else cut_new
    k_end = M.tick_range(0.0, t_end)[1] if last else kc_new
    lo = -1e18 if cut_old is None else cut_old
    # the scans: those after the cut, and the earlier ones whose readings had not ended by it
    sel = ("SELECT s.id, julianday(s.scanned_at), s.channel, s.room, lower(s.seller), s.session_id, s.crawl_id, s.seller_id, "
           f"s.shop_id FROM scans s WHERE {USABLE} AND ")
    scans = {r[0]: r[1:] for r in db.execute(sel + "julianday(s.scanned_at) > ? AND julianday(s.scanned_at) <= ?", (lo, upto))}
    was_open = [r[0] for r in st.execute("SELECT scan FROM open_scan")]
    for r in db.execute(sel + "s.id IN (SELECT value FROM json_each(?))", (_in(db, was_open),)):
        scans[r[0]] = r[1:]
    scans = dict(sorted(scans.items(), key=lambda kv: kv[1][0]))   # (in time order: a room's crawls are read once)
    tick = Clock(log)
    ends = scan_ends(db, st, scans)
    tick("when each scan's readings ended")
    final = {s for s, (vu, _) in ends.items() if vu < cut_new}        # (NaN: not ended)
    have = {r[0]: r[1:] for r in st.execute("SELECT key, info, tab, line, ticks FROM item")}
    more_r, more_s = _Cols(READ_SPEC), _Cols(SALE_SPEC)
    redraw = {i for i in redraw if i in have}
    for item in sorted(redraw):
        _history(out, item, more_r, more_s)
        del have[item]
    final.add(-1)   # (a row read back from a history file: of a scan ended long since)
    eq.prepare([s for s, v in scans.items() if v[0] <= getattr(eq, "covered_from", np.inf)])
    rd = load_readings(db, list(scans), scans, ends, ids, eq, more_r, log)
    tick("readings")
    sl = load_sales(db, cut_old, upto, ids, dup, more_s, log)
    del more_r, more_s
    tick("sales")
    # each offer's latest reading's copy (the listing of fair_store.Live.q2l), over every item it was read as: a column
    if rd.n:
        o = np.lexsort((rd.c["lid"], rd.c["t"], rd.c["code"]))
        code_s = rd.c["code"][o]
        last_of = np.flatnonzero(np.r_[code_s[1:] != code_s[:-1], True])
        qcid = np.empty(rd.n, np.int64)
        qcid[o] = np.repeat(rd.c["cid"][o][last_of], np.diff(np.r_[-1, last_of]))
        rd.c["qcid"] = qcid
        del o, code_s, last_of, qcid
    else:
        rd.c["qcid"] = np.zeros(0, np.int64)
    eq.load(sl.c["sid"], rd.c["qcid"])
    is_final = np.array([s in final for s in rd.c["scan"].tolist()], bool)
    q2l = None
    log(f"  {len(scans):,} scans ({len(was_open):,} still up from before, {len(final) - 1:,} ended now), {rd.n:,} readings, "
        f"{sl.n:,} sales" + (f"; {len(redraw)} items drawn again" if redraw else ""))
    items = sorted(set(have) | set(rd.at) | set(sl.at))
    work, per_group = {}, {}
    h0 = None if kc_old is None else np.floor(((kc_old + 1) * M.TICK) / M.SG_STEP) - 1
    g_from = -np.inf if h0 is None else h0 * M.SG_STEP - M.GROUP_DAYS - 1.0
    whole_groups = set()   # (the groups of the items drawn again: their sigma from the group's start)
    # pass 1: every item's level and trend on the new ticks, and its new sales' misses
    for item in items:
        info_js, tab_b, line_b, ticks_b = have.pop(item, (None, None, None, None))
        info = json.loads(info_js) if info_js else None
        r, s = rd.of(item), sl.of(item)
        if info is None:
            orig = [int(x) for x in np.r_[s["orig"], r["orig"]][:1]]
            name, cat, cash = gi.get(item, gi.get(orig[0], (None, None, None)) if orig else (None, None, None))
            info = {"name": name, "category": cat, "is_cash": cash, "kind": kind_of(cat, cash), "t_first": None,
                    "has_fair": False, "has_eq": False, "timed_sales": 0, "timed_codes": [], "kc": None, "L": None, "T": None,
                    "cur": None, "k0": None, "hist_len": 0}
        group = groups.get(item, "other " + info["kind"])
        is_perm = item in perm
        s_ok, s_pe, s_lp, q_ok, q_lp = _line_rows(r, s, is_perm, info["category"] == "Equip" and info["is_cash"] != 1, eq, q2l)
        line = _unblob(line_b, 4)
        ts, lp = np.r_[line[:, 0], s["t"][s_ok]], np.r_[line[:, 1], s_lp[s_ok]]
        mesos = np.r_[line[:, 2], s_pe[s_ok] * s["qty"][s_ok]]
        old = _unblob(ticks_b, 3)
        tab_ok = ~(np.array([e is not None for e in s["exp"]], bool) & is_perm)
        w = {"info": info, "group": group, "is_perm": is_perm, "ts": ts, "lp": lp, "mesos": mesos, "miss": line[:, 3], "old": old,
             "ticks": np.zeros(0), "L": np.zeros(0), "T": np.zeros(0),
             "tab": np.r_[_unblob(tab_b, 3), np.c_[s["t"][tab_ok], s["pe"][tab_ok], s["qty"][tab_ok]]]}
        if len(ts):
            if info["k0"] is None:
                info["k0"] = M.tick_range(ts[0], 0.0)[0]
            if info["kc"] is not None and info["kc"] != kc_old:
                raise RuntimeError(f"item {item}: its line is kept to tick {info['kc']}, not {kc_old}")
            if item in redraw:
                whole_groups.add(group)
            ka = info["k0"] if info["kc"] is None else info["kc"] + 1
            if ka <= k_end:
                w["ticks"] = np.arange(ka, k_end + 1) * M.TICK
                qv = np.where(np.isnan(r["vu"][q_ok]), np.inf, r["vu"][q_ok])
                raw = M.raw_fair(ts, lp, r["t"][q_ok], q_lp[q_ok], qv, r["code"][q_ok], w["ticks"], group)
                w["L"], w["T"] = M.smooth(raw, info["L"], info["T"] or 0.0)
            ka_old = info["kc"] - len(old) + 1 if info["kc"] is not None else 0
            w["tk"] = np.r_[np.arange(ka_old, ka_old + len(old)) * M.TICK, w["ticks"]]
            w["La"], w["Ta"] = np.r_[old[:, 0], w["L"]], np.r_[old[:, 1], w["T"]]
            n0 = len(line)
            w["miss"] = np.r_[line[:, 3], M.smoothed_at(w["tk"], w["La"], w["Ta"], ts[n0:]) - lp[n0:]] if len(w["tk"]) else \
                np.r_[line[:, 3], np.full(len(ts) - n0, np.nan)]
            ok = np.isfinite(w["miss"])
            if ok.any():
                per_group.setdefault(group, []).append((ts[ok], w["miss"][ok], mesos[ok]))
        work[item] = w
    del have
    tick("the lines' new ticks")
    tabs = {}
    for g, parts in per_group.items():
        gts, gms, gws = (np.concatenate([p[i] for p in parts]) for i in range(3))
        if g not in whole_groups:
            k = gts >= g_from
            gts, gms, gws = gts[k], gms[k], gws[k]
        if not len(gts):
            continue
        o = np.argsort(gts, kind="stable")
        tabs[g] = M.group_table(gts[o], gms[o], gws[o],
                                np.floor(gts[o][0] / M.SG_STEP) if h0 is None or g in whole_groups else h0, upto)
    del per_group

    # pass 2: sigma, then each item's rows
    os.makedirs(os.path.join(out, "item"), exist_ok=True)
    os.makedirs(os.path.join(out, "hist"), exist_ok=True)
    gen = int(time.time() * 1000)
    rows_out = []
    st.execute("BEGIN")
    for item in items:
        w = work.pop(item)
        info = w["info"]
        sig = curs = np.zeros(0)
        if len(w["ticks"]):
            sig, curs = M.sigma_ticks(w["ts"], w["miss"], w["ticks"], M.group_sigma(tabs.get(w["group"]), w["ticks"]), info["cur"])
        w["Sa"] = np.r_[w["old"][:, 2], sig]
        hist, recent, row = _item_rows(item, w, rd.of(item), sl.of(item), is_final[slice(*rd.at.get(item, (0, 0)))], eq, q2l,
                                       None if item in redraw else cut_old, cut_new, t_end, last)
        # its history file: this run's line added (anything after what the last finished run wrote is cut off first)
        path = os.path.join(out, "hist", f"{item}.jsonl")
        if item in redraw:   # (written beside it, switched in once this run is kept: _switch)
            with open(path + ".new", "wb") as fh:
                if hist is not None:
                    hist["r"] = run
                    fh.write(json.dumps(hist, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")
                info["hist_len"] = fh.tell()
        elif hist is not None or (os.path.exists(path) and os.path.getsize(path) != info["hist_len"]):
            with open(path, "ab") as fh:
                fh.truncate(info["hist_len"])
                if hist is not None:
                    hist["r"] = run
                    fh.write(json.dumps(hist, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")
                info["hist_len"] = fh.tell()
        if last:
            recent.update(generated_ms=gen, key=str(item), name=info["name"], r=run)
            tmp = os.path.join(out, "item", f"{item}.json.tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(recent, separators=(",", ":"), ensure_ascii=False))
            os.replace(tmp, os.path.join(out, "item", f"{item}.json"))
            rows_out.append(row)
        # what the next run goes on from: the line at cut_new, the sales up to it
        keep = w["old"]
        if len(w["ticks"]):
            n = kc_new - int(round(w["ticks"][0] / M.TICK)) + 1   # the new ticks up to the cut
            if n > 0:
                info["kc"], info["L"], info["T"], info["cur"] = kc_new, float(w["L"][n - 1]), float(w["T"][n - 1]), float(curs[n - 1])
                keep = np.c_[w["La"], w["Ta"], w["Sa"]][:len(w["old"]) + n][-TICKS_KEPT:]
        k = w["ts"] <= cut_new
        st.execute("INSERT OR REPLACE INTO item VALUES (?, ?, ?, ?, ?)",
                   (item, json.dumps(info), _blob(w["tab"][w["tab"][:, 0] <= cut_new]),
                    _blob(np.c_[w["ts"], w["lp"], w["mesos"], w["miss"]][k]), _blob(keep)))
    tick("the items' rows and files")
    st.execute("DELETE FROM open_scan")
    st.executemany("INSERT INTO open_scan VALUES (?)", [(s,) for s, v in scans.items() if s not in final and v[0] <= cut_new])
    set_meta(st, "cut", cut_new)
    set_meta(st, "run", run)
    st.execute("COMMIT")
    if last:
        rows_out.sort(key=lambda r: r["key"])
        # (each item's group and sub-kinds, trade_items.item_records; owner, 2026-11-28: "stars are stars and nx is nx ...
        #  add to each item's records what subcategory it is")
        recs = trade_items.item_records(db)
        for r in rows_out:
            rec = recs.get(int(r["key"])) if str(r["key"]).isdigit() else None
            r["group"], r["tags"] = (rec["group"], rec["tags"]) if rec else ("Unknown", [])
        meta_out = {"generated_ms": gen, "snapshot_ms": ms(t_end), "fair_model": FAIR_MODEL,
                    "first_ms": min((r["first_seen"] for r in rows_out), default=ms(t_end)),
                    "n_priced": sum(r["fair"] is not None for r in rows_out)}
        tmp = os.path.join(out, "items.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"meta": meta_out, "items": rows_out}, separators=(",", ":"), ensure_ascii=False))
        os.replace(tmp, os.path.join(out, "items.json"))
    _switch(st, out)
    return len(items)


def _switch(st, out):
    """The history files written beside the old ones (an item drawn again) switched in, when they are the ones the kept
    state knows (a run that died before keeping its state: thrown away)."""
    d = os.path.join(out, "hist")
    for name in os.listdir(d) if os.path.isdir(d) else ():
        if name.endswith(".jsonl.new"):
            r = st.execute("SELECT info FROM item WHERE key = ?", (name.split(".")[0],)).fetchone()
            if r is not None and json.loads(r[0])["hist_len"] == os.path.getsize(os.path.join(d, name)):
                os.replace(os.path.join(d, name), os.path.join(d, name[:-4]))
            else:
                os.remove(os.path.join(d, name))


# ---------------------------------------------------------------- a run
def _frozen_fp(db, cut):
    """What a late upload or a correction before `cut` changes (deploy/fetch_central.py's rule: the tables only grow; a
    scan left out or put in another session, a sale worked out again, a crawl finished later all show in these sums;
    a listing changes after its scan only by a correction or a removal, and those are written down in their own tables).
    The sales' ids too: the server takes a sale out and works it out again under a new id, and the equipment model's kept
    rows are by sale id."""
    return _frozen_fps(db, [cut])[0]


def _frozen_fps(db, cuts):
    """_frozen_fp of each cut, from one read of each table (a run needs the last cut's and the new one's: one moment of
    the database, so the same as two reads; each table read in its own order, not through the julian day index)."""
    def per_cut(table, jd, aggs):
        cols = ", ".join(f"{fn}(CASE WHEN {jd} <= ? THEN {x} END)" for _ in cuts for fn, x in aggs)
        row = db.execute(f"SELECT {cols} FROM {table}", [c for c in cuts for _ in aggs]).fetchone()
        return [list(row[i * len(aggs):(i + 1) * len(aggs)]) for i in range(len(cuts))]
    sc = per_cut("scans", "julianday(scanned_at)", [("COUNT", "1"), ("COUNT", "excluded"), ("TOTAL", "complete"),
                                                    ("TOTAL", "session_id"), ("TOTAL", "crawl_id"), ("TOTAL", "room")])
    sa = per_cut("sales", "julianday(seen_at)", [("COUNT", "1"), ("TOTAL", "unit_price"), ("TOTAL", "quantity"),
                                                 ("TOTAL", "listing_id"), ("TOTAL", "id")])
    cr = per_cut("crawls", "julianday(started_at)", [("COUNT", "1"), ("TOTAL", "finished_all"), ("TOTAL", "channel_confirmed IS 0"),
                                                     ("TOTAL", "server_shop_count"), ("TOTAL", "room")])
    gi, other = _small(db)
    return [[sc[i], sa[i], cr[i], gi, other] for i in range(len(cuts))]


def _small(db):
    gi = list(db.execute("SELECT COUNT(*), TOTAL(is_cash), TOTAL(item_id), TOTAL(length(category)), TOTAL(length(name)) "
                         "FROM game_items").fetchone())
    other = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("corrections", "deleted", "auto_exclusions")]
    return [gi, other]


# The central server's log of what can change the frozen past (central_server.FP_CHANGES: each changed scan, sale or crawl
# row's time, before and after): with it a run asks "any change up to my cut since the last run?" instead of reading the
# three tables whole (owner, 2026-11-29: "keep improving": 800 MB a run). Read whole as before when the log can't say:
# no log or a trigger missing, nothing kept from a run before, or rows of it trimmed before this run read them.
FP_TRIGGERS = {f"fp_{t}_{w}" for t in ("scans", "sales", "crawls") for w in ("ins", "upd", "del")}


def _fp_log(db):
    """(the log's newest id, its oldest id kept) or None: no log, or one of its triggers missing."""
    have = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger')")}
    if "fp_changes" not in have or not FP_TRIGGERS <= have:
        return None
    top = db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'fp_changes'").fetchone()
    return (top[0] if top else 0), db.execute("SELECT MIN(id) FROM fp_changes").fetchone()[0]


def _tail_fp(db, cut, last_scan):
    """The scans after `cut` that a run has chained (those up to row last_scan): one left out or read again since, and the
    scans after it are chained again."""
    return _tail_fps(db, [(cut, last_scan)])[0]


def _tail_fps(db, at):
    """_tail_fp of each (cut, last_scan), from one read of the scans after the earliest cut (the julian day index)."""
    aggs = [("COUNT", "1"), ("TOTAL", "id"), ("COUNT", "excluded"), ("TOTAL", "complete"), ("TOTAL", "session_id")]
    cols = ", ".join(f"{fn}(CASE WHEN julianday(scanned_at) > ? AND id <= ? THEN {x} END)" for _ in at for fn, x in aggs)
    row = db.execute(f"SELECT {cols} FROM scans WHERE julianday(scanned_at) > ?",
                     [v for c, last in at for _ in aggs for v in (c, last)] + [min(c for c, _ in at)]).fetchone()
    return [list(row[i * len(aggs):(i + 1) * len(aggs)]) for i in range(len(at))]


def run(db_path, state, out, eq=None, log=print, whole=False, pred_seed=None):
    """The Fair price tab brought up to the database's newest scan. Returns {"t_end", "cut", "items", "whole"}.
    eq: the equipment model: None (equipment drawn as read), "lean" (equip.Equip, kept up in the same state) or an
    object with NoEquip's lookups. whole: from the start, whatever is kept. pred_seed: {scan: previous look} already
    worked out (quote_book's state; a build from the start chains every scan, minutes)."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, isolation_level=None)
    st = open_state(state)
    try:
        db.execute("BEGIN")   # (one read transaction: every table as of the same moment, while the server goes on writing)
        if eq == "lean":
            import equip
            eq = equip.Equip(db, st, log)
        return run_on(db, st, out, eq or NoEquip(), log, whole, pred_seed)
    finally:
        db.close()
        st.close()


FAIR_META = "k NOT LIKE 'e!_%' ESCAPE '!'"   # (the equipment model keeps its own under e_)
PAST_CHANGED = "the rows before the last cut changed (a late upload or a correction)"
HELD_FILE = "held.json"   # (in the Fair tab's folder; the PCs tab shows it)


class Held(Exception):
    """A build from the start nobody asked for (owner, 2026-12-02: "there should never be any full rebuilds without my
    approval"): the run stops before doing anything and the tabs stay as they were, until a run with whole=True."""


def held(st):
    """What waits for the owner: {"late": [rows changed before the cut, left out], "waiting": {why, since} or None}."""
    return meta(st, "held", {"late": [], "waiting": None})


def write_held(st, out, h):
    set_meta(st, "held", h)
    path = os.path.join(out, HELD_FILE)
    if h["late"] or h["waiting"]:
        os.makedirs(out, exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(h, f)
        os.replace(path + ".tmp", path)
    elif os.path.exists(path):
        os.remove(path)


def _late(db, cut, log_from, log_to, last_scan):
    """What a run leaves out, described for the owner's call (owner, 2026-12-03: "make that notification more descriptive
    ... so i can have a quick assessment of its worth a refit. or why it happened"): the rows changed up to `cut` since the
    last run (the server's log; None when it couldn't say), their time span (ms; from None: every row), how many hours after
    their own time they changed (mean, most); the scans that came in late: how many, their sales, the share of all scans
    in their span, the machines that sent them (scans, span, hours late at most), and the items most in them."""
    rows = lo = hi = late_avg = late_max = None
    if log_from is not None and log_to is not None:
        rows, lo, hi, late_avg, late_max = db.execute(
            "SELECT COUNT(*), MIN(jd), MAX(jd), AVG(at - jd), MAX(at - jd) FROM fp_changes WHERE id > ? AND id <= ? AND jd <= ?",
            (log_from, log_to, cut)).fetchone()
    late = "FROM scans s WHERE s.id > ? AND julianday(s.scanned_at) <= ?"
    args = (last_scan or 0, cut)
    scans, s_lo, s_hi = db.execute(f"SELECT COUNT(*), MIN(julianday(s.scanned_at)), MAX(julianday(s.scanned_at)) {late}",
                                   args).fetchone()
    items = [[n, k] for n, k in db.execute(
        f"SELECT l.item_name, COUNT(*) FROM listings l WHERE l.scan_id IN (SELECT s.id {late}) AND l.item_name IS NOT NULL "
        "GROUP BY l.item_name ORDER BY COUNT(*) DESC, l.item_name LIMIT 12", args)]
    sales = period = 0
    machines = []
    if scans:
        sales = db.execute(f"SELECT COUNT(*) FROM sales WHERE scan_id IN (SELECT s.id {late})", args).fetchone()[0]
        period = db.execute("SELECT COUNT(*) FROM scans WHERE julianday(scanned_at) BETWEEN ? AND ?", (s_lo, s_hi)).fetchone()[0]
        try:   # (the central database's origin: which machine sent each row; not in every test database)
            machines = [[m, k, ms(a), ms(z)] for m, k, a, z in db.execute(
                f"SELECT o.machine, COUNT(*), MIN(julianday(s.scanned_at)), MAX(julianday(s.scanned_at)) {late.replace('FROM scans s', 'FROM scans s JOIN origin o ON o.tbl = ? AND o.central_id = s.id')} "
                "GROUP BY o.machine ORDER BY COUNT(*) DESC", ("scans",) + args)]
        except sqlite3.OperationalError:
            machines = []
    hours = lambda d: None if d is None else round(d * 24, 1)
    return {"noticed": int(time.time() * 1000), "rows": rows, "from": ms(lo) if lo is not None and lo > 0 else None,
            "to": ms(hi) if hi is not None and hi > 0 else None, "late_h": hours(late_avg), "late_h_max": hours(late_max),
            "scans": scans, "sales": sales, "period_scans": period, "machines": machines,
            "items": [n for n, _ in items], "item_counts": items}


SMALL_NAMES = ("corrections", "deleted rows", "auto exclusions")


def _tables_changed(old, new):
    """What changed in the small tables the prices read (_small), as phrases; [] when nothing did."""
    if old is None or new is None or old == new:
        return []
    out = []
    (gi_old, other_old), (gi_new, other_new) = old, new
    if gi_old != gi_new:
        out.append(f"the game's item list ({gi_old[0]:,} -> {gi_new[0]:,} items" +
                   (", the same count but other contents" if gi_old[0] == gi_new[0] else "") + ")")
    out += [f"{name} {a:,} -> {b:,}" for name, a, b in zip(SMALL_NAMES, other_old, other_new) if a != b]
    return out


def run_on(db, st, out, eq, log=print, whole=False, pred_seed=None):
    """run() on an open read transaction of the database and the open state."""
    t0 = time.time()
    _switch(st, out)
    t_end = db.execute("SELECT MAX(julianday(scanned_at)) FROM scans").fetchone()[0]
    cut_new = int(math.floor((t_end - OVERLAP_H / 24) / M.TICK)) * M.TICK
    last_listing = db.execute("SELECT MAX(id) FROM listings").fetchone()[0] or 0
    last_scan_now = db.execute("SELECT MAX(id) FROM scans").fetchone()[0] or 0
    perm, new_perm = permanent_items(db, st, meta(st, "last_listing", 0))
    cut_old = meta(st, "cut")
    # this run's checks, each table read once: the last cut's (is what is kept still so) and the new cut's (kept for the
    # next run), both of this one moment of the database
    small, log_at, log_from = _small(db), _fp_log(db), meta(st, "fp_log")
    if (cut_old is not None and log_at is not None and log_from is not None and meta(st, "fp_small") is not None
            and log_from <= log_at[0] and (log_at[0] == log_from or (log_at[1] is not None and log_at[1] <= log_from + 1))):
        fp_new = None   # (from the log: nothing kept for the whole-table check, which the next run won't need)
        past_changed = small != meta(st, "fp_small") or db.execute(
            "SELECT 1 FROM fp_changes WHERE id > ? AND id <= ? AND jd <= ? LIMIT 1", (log_from, log_at[0], cut_old)).fetchone() is not None
    else:
        fp_old, fp_new = _frozen_fps(db, [cut_old, cut_new]) if cut_old is not None else (None, _frozen_fp(db, cut_new))
        past_changed = cut_old is not None and fp_old != meta(st, "fp")
    ids = same_item_ids(db, st, cut_old is not None and not past_changed and meta(st, "version") == VERSION, last_listing, log)
    why = None
    if whole:
        why = "asked for"
    elif cut_old is None:
        why = "nothing kept yet"
    elif meta(st, "version") != VERSION:
        why = "kept by another version"
    elif not cut_old <= cut_new:
        why = "the database ends before what is kept"
    elif {str(k): v for k, v in ids.items()} != meta(st, "ids"):
        why = "the screen-era ids moved"
    elif meta(st, "eq_ready") != eq.ready:
        why = "the equipment model came or went"
    elif past_changed:
        why = PAST_CHANGED
    else:
        # an item seen permanent for the first time: only if its kept rows have time-limited copies (they were its
        # line until now, and are another product from now on) is anything kept wrong; found by the game's name of it
        # (the listings' index)
        for (item,) in st.execute("SELECT key FROM item WHERE key IN (SELECT value FROM json_each(?))", (json.dumps(sorted(new_perm)),)):
            name = db.execute("SELECT name FROM game_items WHERE item_id = ?", (item,)).fetchone()
            if name and db.execute("SELECT 1 FROM listings WHERE item_name = ? AND item_id = ? AND expires_at IS NOT NULL "
                                   "AND id <= ? LIMIT 1", (name[0], item, meta(st, "last_listing", 0))).fetchone():
                why = f"item {item}, with time-limited copies kept, is now also seen permanent"
                break
    # (only a run asked for, or one with nothing kept, builds from the start; owner, 2026-12-02: "there should never be
    #  any full rebuilds without my approval". Rows changed before the cut stay left out, listed for the owner)
    if why is not None and why not in ("asked for", "nothing kept yet"):
        if why != PAST_CHANGED:
            raise Held(why)
        from_log = fp_new is None   # (the log said what changed; else the tables' sums did, which can't count rows)
        h, late = held(st), _late(db, cut_old, log_from if from_log else None, log_at[0] if from_log else None, meta(st, "last_scan"))
        late["tables"] = _tables_changed(meta(st, "fp_small"), small)   # (game_items, corrections, deletions, exclusions)
        h["late"] = (h["late"] + [late])[-50:]
        write_held(st, out, h)
        log(f"fair: {why}: left out, not built from the start without the owner ({h['late'][-1]})")
        why = None
    redraw = set(meta(st, "redraw", []))
    tail_new = None
    tick = Clock(log)
    tick("checked what is kept")
    if hasattr(eq, "update"):   # the equipment model first: its factors for this run's rows, and the items to draw again
        changed = eq.update(ms(t_end), whole=why is not None)
        tick("equipment model")
        if changed is None and why is None:
            why = "the equipment model was built from the start"
        redraw |= changed or set()
        set_meta(st, "redraw", sorted(redraw))
    if why is not None:
        log(f"fair: built from the start ({why})")
        st.executescript(f"DELETE FROM meta WHERE {FAIR_META}; DELETE FROM pred; DELETE FROM crawl; DELETE FROM open_scan; "
                         "DELETE FROM item;")
        for sub in ("hist", "item"):
            d = os.path.join(out, sub)
            for name in (os.listdir(d) if os.path.isdir(d) else ()):
                os.remove(os.path.join(d, name))
        cut_old, redraw = None, set()
        perm, _ = permanent_items(db, st, 0)
    if cut_old is None and pred_seed is not None:
        ts = dict(db.execute(f"SELECT s.id, julianday(s.scanned_at) FROM scans s WHERE {USABLE}"))
        st.execute("BEGIN")
        st.executemany("INSERT OR REPLACE INTO pred VALUES (?, ?, ?)", [(s, p, ts[s]) for s, p in pred_seed.items() if s in ts])
        st.execute("COMMIT")
        update_pred(db, st, max((ts[s] for s in pred_seed if s in ts), default=None), log)
    elif cut_old is None:
        update_pred(db, st, None, log)
    else:   # the scans added since the last run (and any after the earliest of them: it may be their previous look)
        since, last_scan = cut_old, meta(st, "last_scan")
        if last_scan is not None:
            tail_old, tail_new = _tail_fps(db, [(cut_old, last_scan), (cut_new, last_scan_now)])
        if last_scan is not None and tail_old == meta(st, "tail_fp"):
            first_new = db.execute("SELECT MIN(julianday(scanned_at)) FROM scans WHERE id > ?", (last_scan,)).fetchone()[0]
            since = max(cut_old, (first_new if first_new is not None else t_end) - 1e-9)
        update_pred(db, st, since, log)
    tick("scans chained")
    # (from the overlap before the last cut, not a day: a crawl ends in seconds and its rows go up in order, as the scans;
    #  one changed before that shows in the frozen check)
    update_crawls(db, st, None if cut_old is None else cut_old - OVERLAP_H / 24, cut_new - OVERLAP_H / 24)
    tick("crawls")
    gi = {int(i): (name, cat, cash) for i, name, cat, cash in db.execute(
        "SELECT item_id, name, category, is_cash FROM game_items WHERE item_id IS NOT NULL ORDER BY rowid DESC")}
    ctx = (groups_of(db), gi, ids, perm, duplicate_sales(db))
    run_no = meta(st, "run", 0)
    if cut_old is None:   # from the start: a stretch of days at a time
        first = db.execute("SELECT MIN(julianday(scanned_at)) FROM scans").fetchone()[0]
        k = int(math.floor((first + SLICE_DAYS) / M.TICK))
        while k * M.TICK < cut_new:
            run_no += 1
            step(db, st, out, eq, cut_old, k * M.TICK, t_end, False, ctx, run_no, log)
            cut_old = k * M.TICK
            k += int(round(SLICE_DAYS / M.TICK))
    n = step(db, st, out, eq, cut_old, cut_new, t_end, True, ctx, run_no + 1, log, redraw)
    st.execute("BEGIN")
    for k, v in (("version", VERSION), ("ids", {str(k): v for k, v in ids.items()}), ("perm", sorted(perm)),
                 ("last_listing", last_listing), ("fp", fp_new), ("fp_log", None if log_at is None else log_at[0]),
                 ("fp_small", small), ("eq_ready", eq.ready), ("t_end", t_end),
                 ("last_scan", last_scan_now), ("tail_fp", tail_new if tail_new is not None else _tail_fp(db, cut_new, last_scan_now)),
                 ("redraw", [])):
        set_meta(st, k, v)
    st.execute("COMMIT")
    if why is not None:   # (built from the start: nothing left out or waiting any more)
        write_held(st, out, {"late": [], "waiting": None})
    log(f"fair: {n:,} items to {ms(t_end)} (cut {ms(cut_new)}) in {time.time() - t0:.1f} s")
    return {"t_end": t_end, "cut": cut_new, "items": n, "whole": why}


# ---------------------------------------------------------------- an item's whole series (the website)
from fair_item import assemble, line_since  # noqa: E402,F401  (repo root: review_server.py serves /api/fair/item with it)
