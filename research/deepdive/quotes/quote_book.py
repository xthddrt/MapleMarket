"""Quote (order book) reconstruction for the Maple Market backtest.

Read-only on the research snapshot. Builds, from the scans and their listing rows:

  quote_events(db)  one row per OBSERVATION of an unsold listing row (a "quote observation"):
                    when, where, who, what, price each, items available, whether it is liftable at
                    that instant, and what the NEXT look at the same shop showed for it (outcome).
  quotes(events)    one row per QUOTE: a (shop session, slot) pair = one listing row of one shop
                    listing; first seen, last seen unsold, number of looks, terminal outcome.
  book_at(events, item_key, t)   the order book for an item as KNOWN at time t (no look-ahead).
  link_sales(db, events)         each recorded sale -> the quote observation it consumed (if any).

Identity of a quote across scans
--------------------------------
sales.py already chains each usable scan to the seller's previous usable scan
(sales.previous_scan: same room preferred, misread seller names matched) and starts a new
session whenever anything about the shop changed (title, room, item order, names, prices,
bundle sizes, quantity up, a sold row back). So inside one session the slot (position) is a
stable identity: quote_id = "<session_id>:<position>". The scan's successor ("next look") is the
scan whose sales.previous_scan is this scan.

Across sessions (a relist) the same seller often lists the same item again. Those rows are
matched one for one to the previous look's unsold rows by item name (sales._same_text) and bundle
size (and stats when both readings have checked stats), the same price first: lineage_id carries
the economic quote across relists (relisted at the same price, or repriced).

Outcome of a quote observation at the shop's next look
------------------------------------------------------
  still_listed         same session, row unsold, same quantity
  partial              same session, quantity went down (a "partial" sale)
  sold                 same session, row greyed (a "sold" sale)
  relisted_same_price  new session; the item is listed again at the same price
  repriced_down / repriced_up   new session; same item, other price
  relisted_then_sold   new session; the item is a greyed (sold) row at the same price
                       (sales.py: a sold_on_first_sight sale with a known sold_after)
  withdrawn            new session; the item is not in the shop any more (taken off, or sold
                       and then the shop relisted: indistinguishable)
  shop_gone            no later usable look at this seller; a later complete crawl of the room
                       no longer had the shop (closed; possibly sold out)
  shop_not_opened      (a crawl without the game server's shop list only) no later usable look; a
                       later crawl found a shop at its spot but could not open/read it (full, ...)
  unreadable_next      the seller's later scans were all unusable (incomplete / excluded)
  censored             nothing later ended it before the snapshot: no later complete crawl of the
                       room, or every later one still had the shop (not opened again: read before)

When a reading's shop is still there (valid_until; owner, 2026-11-22: "ok apply the fix")
--------------------------------------------------------------------------------------------
A shop read in the last 24 h isn't opened again (room_crawler.KNOWN_HOURS, since 2026-11-15): the
crawl only sees it in the game server's list of the room's shops (crawls.server_shops: seller id
and shop number, a new number each time a seller opens a shop). So a reading stays valid while
the room's complete crawls still list that shop, and ends at the first of: the shop's next look,
the first complete crawl that no longer lists it (_Rooms.gone_at). A crawl without a list (the
screen era, before 2026-11-15): it had the shop only if it read the seller. Until 2026-11-22 a
skipped shop counted as "not opened" and its readings ended at the room's next crawl (half of a
day's readings, the live book 45,680 asks instead of ~97,000), and any later look at the seller,
in whatever room, days later, moved that end to the look.

Liftable at the observation instant (liftable = 1)
--------------------------------------------------
The scraper is standing in the shop at scanned_at: a buyer there could buy the row at that
moment. Required: usable scan (excluded IS NULL AND complete IS NOT 0, crawl channel not shown
wrong), unsold row with >= 1 bundle, name read exactly (name_checked = 1), price read exactly
(price_checked = 1), game item known (item_id not NULL, item_id_checked = 1), price each below
the game's meso cap. Equipment carries stats: flagged (equip_with_stats), since one name covers
copies of very different value. Carried-forward readings (current_offers' last_visit_unopened)
are never observations here: only the scan itself is.

Times are julian days (julianday() of the ISO text, which carries its UTC offset).
"""
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(os.path.dirname(HERE))
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402  (REPO, the snapshot, MM_WORK / MM_DB / MM_TAG)

REPO = mm_paths.REPO
DB_URI = mm_paths.ro_uri()
OUT_DIR = mm_paths.work_dir(HERE, "quotes")   # the quote events' store (+ the csv exports) go here


def _sfx(tag=None):
    tag = mm_paths.TAG if tag is None else tag
    return "." + tag if tag else ""


def store_path(tag=None):
    """The quote events' store (review 2.4: one place; MM_TAG's suffix for another snapshot's): a small index of the
    frozen chunks and the live part (chunk_dir), stamped with its snapshot (mm_paths.stamp_pickle). Read the table with
    read_events(); readers check the stamp with mm_paths.check_stamp(store_path(), mm_paths.fingerprint()). (Until
    2026-11-23 the whole table was one file, quote_events.pkl, written whole at every build.)"""
    return os.path.join(OUT_DIR, "quote_events.store.pkl" + _sfx(tag))


def chunk_dir(tag=None):
    return os.path.join(OUT_DIR, "quote_events.chunks" + _sfx(tag))


sys.path.insert(0, REPO)
import sales  # noqa: E402  (stdlib only; we call its read-only previous_scan / _same_text)

T_END = mm_paths.last_scan_jd()     # last scan of the snapshot, read from it (was 2461324.2639930556 for the 2026-10-10 12:20 snapshot)
TEST_START = T_END - 0.5            # last 12 h
MESO_CAP = 2_147_483_647            # the game's int32 meso limit: a price above it can't be paid
USABLE = "s.excluded IS NULL AND s.complete IS NOT 0"
# MM_LEAN=1 (the server's refresh): quote_events keeps only the columns harness/data.py and backtest/engine.py read
LEAN_COLS = ("listing_id", "scan_id", "t", "channel", "room", "who", "session_id", "position", "item_name", "item_id",
             "category", "is_cash", "bundle_size", "price_bundle", "price_each", "qty_items", "qty_bundles", "liftable",
             "next_t", "valid_until", "outcome", "next_listing_id")


def connect(uri=DB_URI):
    return sqlite3.connect(uri, uri=True)


def _norm(text):
    return sales._norm(text)


# ---------------------------------------------------------------- scans and their chain
def load_scans(db):
    have = {r[1] for r in db.execute("PRAGMA table_info(scans)")}   # (a snapshot from before the server's ids: none)
    ids = ", ".join(f"s.{c}" if c in have else f"NULL AS {c}" for c in ("seller_id", "shop_id"))
    return pd.read_sql(f"""
        SELECT s.id AS scan_id, julianday(s.scanned_at) AS t, s.scanned_at, julianday(s.started_at) AS t_start,
               s.machine, s.channel, s.room, s.seller, lower(s.seller) AS who, s.shop_title,
               s.sign_x, s.sign_y, s.session_id, s.session_note, s.crawl_id, c.channel_confirmed,
               ({USABLE}) AS usable, {ids}
        FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id""", db)


def predecessors(db, scans, workers=1):
    """{scan_id: the scan sales.previous_scan chains it to (None: first visit)} for usable scans.
    Exactly the chaining the server used to work out sessions and sales. workers > 1: in that many processes, each
    reading DB_URI (db must be a connection to it); the same dict, in the same order."""
    db.row_factory = None
    usable_ids = scans.loc[scans.usable == 1, "scan_id"].tolist()
    if workers > 1 and len(usable_ids) >= 4 * workers:
        from concurrent.futures import ProcessPoolExecutor
        n = 4 * workers   # (dealt round-robin: later scans have more history to search, contiguous parts were uneven)
        with ProcessPoolExecutor(workers) as ex:
            parts = list(ex.map(_pred_part, [usable_ids[j::n] for j in range(n)]))
        got = {}
        for part in parts:
            got.update(part)
        return {sid: got[sid] for sid in usable_ids}   # (the serial dict's order)
    return _pred_of(db, usable_ids)


def _pred_of(db, ids):
    pred = {}
    for sid in ids:
        row = sales._scan(db, "id = ?", (sid,))
        prev, _ = sales.previous_scan(db, row)
        pred[sid] = prev["id"] if prev is not None else None
    return pred


def _pred_part(ids):
    """A worker's part of predecessors: its own connection to the snapshot (DB_URI)."""
    db = connect()
    db.row_factory = None
    try:
        return _pred_of(db, ids)
    finally:
        db.close()


def _split(ids, n):
    """ids in n contiguous parts (in order; none empty)."""
    k, r = divmod(len(ids), n)
    out, i = [], 0
    for j in range(n):
        m = k + (1 if j < r else 0)
        if m:
            out.append(ids[i:i + m])
        i += m
    return out


def successors(scans, pred):
    """{scan_id: next look at the same shop} (the earliest scan whose predecessor it is)."""
    t = scans.set_index("scan_id").t.to_dict()
    succ = {}
    for s, p in pred.items():
        if p is None:
            continue
        if p not in succ or (t[s], s) < (t[succ[p]], succ[p]):
            succ[p] = s
    return succ


# ---------------------------------------------------------------- listing rows
ROWS_SQL = """
        SELECT l.id AS listing_id, l.scan_id, l.position, l.item_name, l.item_id, l.item_id_checked,
               l.name_checked, l.price_checked, l.quantity, l.bundle_size, l.price, l.sold,
               l.stats, l.stats_checked, g.category, g.is_cash
        FROM listings l LEFT JOIN game_items g ON g.item_id = +l.item_id"""


def load_rows(db):
    return pd.read_sql(ROWS_SQL, db)


class _Row(tuple):
    """One listing row, read by column name like the dict it stands for (r["price"]), in a quarter of the memory."""
    __slots__ = ()
    FIELDS = {}

    def __getitem__(self, k):
        return tuple.__getitem__(self, _Row.FIELDS[k])


class _ScanRows:
    """{scan_id: its rows in position order} for the usable scans, read from the database when asked for (each scan is
    asked for twice: as itself and as its predecessor's next look) instead of all held at once (memory). Each row is
    a _Row with load_rows' columns and values as load_rows gives them (a numeric column with a NULL anywhere: floats,
    NULL = NaN); equal texts are one shared string. Iterates like the dict: (scan_id, rows), scan_ids ascending."""

    def __init__(self, db, scan_ids, num=None):
        self.db = db
        cur = db.execute(ROWS_SQL + " LIMIT 0")
        cols = [d[0] for d in cur.description]
        _Row.FIELDS = {c: i for i, c in enumerate(cols)}
        if num is None:
            # the columns read_sql makes float: numbers with a NULL somewhere (in any row: load_rows reads every row)
            agg = db.execute("SELECT " + ", ".join(f"MAX({c} IS NULL), MAX(typeof({c}) IN ('integer', 'real'))"
                                                   for c in cols) + f" FROM ({ROWS_SQL})").fetchone()
            num = [i for i in range(len(cols)) if agg[2 * i] and agg[2 * i + 1]]
        self.num = num
        self.text = [_Row.FIELDS[c] for c in ("item_name", "stats", "category")]
        self.pool = {}
        have = {r[0] for r in db.execute("SELECT DISTINCT scan_id FROM listings")}
        self.ids = sorted(i for i in scan_ids if i in have)
        self.sql = ROWS_SQL + " WHERE l.scan_id = ? ORDER BY l.position"   # (positions are unique within a scan)

    def get(self, sid, default=None):
        rows = []
        nan, pool = float("nan"), self.pool
        for t in self.db.execute(self.sql, (sid,)):
            t = list(t)
            for i in self.num:
                t[i] = nan if t[i] is None else float(t[i])
            for i in self.text:
                if t[i] is not None:
                    t[i] = pool.setdefault(t[i], t[i])
            rows.append(_Row(t))
        return rows if rows else default

    def items(self):
        for sid in self.ids:
            yield sid, self.get(sid)


def item_key(item_id, item_id_checked, name_checked, item_name):
    """The game id when it is sure, else the normalised name (flagged by the 'name:' prefix)."""
    if item_id is not None and not pd.isna(item_id) and item_id_checked == 1 and name_checked == 1:
        return str(int(item_id))
    return "name:" + _norm(item_name)


def _same_item(a, b):
    if a["bundle_size"] != b["bundle_size"]:
        return False
    if not sales._same_text(a["item_name"], b["item_name"], bool(a["name_checked"]) and bool(b["name_checked"])):
        return False
    if a["stats"] and b["stats"] and a["stats_checked"] and b["stats_checked"]:
        import json
        sa, sb = json.loads(a["stats"]), json.loads(b["stats"])
        if any(sa[k] != sb[k] for k in sa.keys() & sb.keys() if k != "_unread"):
            return False
    return True


def _match_relist(prev_rows, next_rows):
    """One-for-one match of prev unsold rows to next rows (new session). Returns
    {prev listing_id: (next listing_id, outcome)}; same price first, then sold same price, then other price."""
    out, used = {}, set()
    passes = (("relisted_same_price", lambda p, n: not n["sold"] and n["price"] == p["price"]),
              ("relisted_then_sold", lambda p, n: n["sold"] and n["price"] == p["price"]),
              ("repriced", lambda p, n: not n["sold"]))
    for outcome, ok in passes:
        for p in prev_rows:
            if p["listing_id"] in out:
                continue
            for n in next_rows:
                if n["listing_id"] in used or not ok(p, n) or not _same_item(p, n):
                    continue
                o = outcome
                if outcome == "repriced":
                    o = "repriced_down" if n["price"] < p["price"] else "repriced_up"
                out[p["listing_id"]] = (n["listing_id"], o)
                used.add(n["listing_id"])
                break
    return out


class _Rooms:
    """The rooms' complete crawls (channel not shown wrong) and whether each still had a shop (see the top, "When a
    reading's shop is still there")."""

    def __init__(self, db, scans):
        have = {r[1] for r in db.execute("PRAGMA table_info(crawls)")}
        v = pd.read_sql(f"SELECT id, channel, room, julianday(started_at) AS t, "
                        f"{'server_shops' if 'server_shops' in have else 'NULL AS server_shops'} FROM crawls "
                        "WHERE finished_all = 1 AND channel_confirmed IS NOT 0 ORDER BY julianday(started_at), id", db)
        self.listed = {}    # crawl id -> ({(seller id, shop number)}, {seller ids listed without a shop number: 11-15's first lists})
        for cid, js in zip(v.id.tolist(), v.server_shops.tolist()):
            if js is not None:
                shops = json.loads(js)
                self.listed[cid] = ({(int(x["owner_id"]), int(x["shop_id"])) for x in shops if x.get("shop_id") is not None},
                                    {int(x["owner_id"]) for x in shops if x.get("shop_id") is None})
        self.visits = {k: (g.t.values, g.id.tolist()) for k, g in v.groupby(["channel", "room"])}   # (in time order)
        m = scans.crawl_id.notna() & scans.who.notna()
        self.read = set(zip(scans.crawl_id[m].astype(int).tolist(), scans.who[m].tolist()))   # (crawl, seller) read, usable or not

    def gone_at(self, sc, before=np.inf, next_crawl=None):
        """(start, crawl id) of the room's first complete crawl after the reading sc, and before `before`, that no longer
        had its shop; None: every one still had it (next_crawl: the crawl of the shop's next look, which had it)."""
        v = self.visits.get((sc.channel, sc.room))
        if v is None:
            return None
        ts, ids = v
        known = not (pd.isna(sc.seller_id) or pd.isna(sc.shop_id))
        for i in range(int(np.searchsorted(ts, sc.t, side="right")), len(ts)):
            if not ts[i] < before:
                break
            shops = self.listed.get(ids[i]) if known else None
            if shops is not None:
                here = (int(sc.seller_id), int(sc.shop_id)) in shops[0] or int(sc.seller_id) in shops[1]
            else:
                here = ids[i] == next_crawl or (ids[i], sc.who) in self.read
            if not here:
                return float(ts[i]), ids[i]
        return None


# ---------------------------------------------------------------- the quote event table
_CHUNK = 65536                      # rows per chunk while the table is built (memory)


def _flush(recs, done):
    """This chunk's values -> arrays, typed by pandas' own inference (pd.Series); the lists are emptied."""
    for k, v in recs.items():
        if v:
            done.setdefault(k, []).append(pd.Series(v).values)
            v.clear()


def _combine(parts):
    """The chunks' arrays as one column, typed as pandas types the whole list: ints and floats -> float64; a chunk
    of only None in a numeric column -> NaN; anything else from the values themselves."""
    if len(parts) == 1:
        return parts[0]
    kinds = {a.dtype.kind for a in parts}
    if kinds <= {"i", "f"} or kinds == {"O"}:
        return np.concatenate(parts)
    if "O" in kinds and kinds - {"O"} <= {"i", "f"} and all(x is None for a in parts if a.dtype.kind == "O" for x in a):
        return np.concatenate([np.full(len(a), np.nan) if a.dtype.kind == "O" else a for a in parts])
    return pd.Series([x for a in parts for x in a.tolist()]).values
def _events_of(ids, by_scan, S, succ, unusable, rooms, failed_spots):
    """The quote observations of these scans (ascending ids, each with rows): {column: [chunk arrays]} as _flush makes
    them. quote_events' loop, run whole or (MM_WORKERS) on contiguous parts of the scans in worker processes."""
    recs, done = {}, {}             # column -> this chunk's values / the finished chunks' arrays (memory)
    for sid in ids:
        srows = by_scan.get(sid)
        sc = S[sid]
        nxt = succ.get(sid)
        nsc = S[nxt] if nxt is not None else None
        same_session = nsc is not None and nsc.session_id == sc.session_id
        nrows = by_scan.get(nxt, []) if nxt is not None else []
        relist = {}
        if nsc is not None and not same_session:
            relist = _match_relist([r for r in srows if not r["sold"]], nrows)
        nby_pos = {r["position"]: r for r in nrows}
        no_next_outcome = None
        # valid_until: when this reading stops being the latest knowledge of the shop, known at that
        # moment (no look-ahead): its next look, or the start of the room's first complete crawl that
        # no longer had the shop, whichever is first (the top: "When a reading's shop is still there").
        # NaN: nothing later ended it (censored / unreadable).
        valid_until = nsc.t if nsc is not None else np.nan
        if nsc is not None:   # (the shop left the room before this look: its readings ended then, wherever the seller is next)
            gone = rooms.gone_at(sc, nsc.t, None if pd.isna(nsc.crawl_id) else int(nsc.crawl_id))
            if gone is not None:
                valid_until = gone[0]
        else:
            later_bad = unusable.get(sc.who)
            bad = later_bad[later_bad > sc.t] if later_bad is not None else ()
            gone = rooms.gone_at(sc, bad[0] if len(bad) else np.inf)   # (before the seller's next, unusable, scan)
            if gone is not None:
                no_next_outcome = "shop_gone"
                valid_until = gone[0]
                f = failed_spots.get((sc.channel, sc.room))
                # (a crawl with the game's shop list: the shop isn't in it, whatever stands at its spot)
                if gone[1] not in rooms.listed and f is not None and sc.sign_x is not None and not pd.isna(sc.sign_x):
                    near = f[(f.t > sc.t) & ((f.x - sc.sign_x).abs() <= 30) & ((f.y - sc.sign_y).abs() <= 30)]
                    if len(near):
                        no_next_outcome = "shop_not_opened"
            else:
                no_next_outcome = "unreadable_next" if len(bad) else "censored"
        unsold_in_scan = sum(1 for r in srows if not r["sold"])
        for r in srows:
            if r["sold"]:
                continue
            bundle = r["bundle_size"] or 1
            pe = r["price"] / bundle
            out, nlid, nqty = no_next_outcome, None, None
            if nsc is not None:
                if same_session:
                    n = nby_pos.get(r["position"])
                    nlid = n["listing_id"] if n is not None else None
                    if n is None:
                        out = "unmatched"            # should not happen inside a session
                    elif n["sold"]:
                        out, nqty = "sold", 0
                    elif n["quantity"] < r["quantity"]:
                        out, nqty = "partial", n["quantity"]
                    else:
                        out, nqty = "still_listed", n["quantity"]
                else:
                    m = relist.get(r["listing_id"])
                    if m is None:
                        out = "withdrawn"
                    else:
                        nlid, out = m
                        n = next(x for x in nrows if x["listing_id"] == nlid)
                        nqty = 0 if n["sold"] else n["quantity"]
            reasons = []
            if r["name_checked"] != 1:
                reasons.append("name_unverified")
            if r["price_checked"] != 1:
                reasons.append("price_unverified")
            if r["item_id"] is None or pd.isna(r["item_id"]) or r["item_id_checked"] != 1:
                reasons.append("item_id_unsure")
            if r["quantity"] < bundle:
                reasons.append("no_full_bundle")
            if r["price"] > MESO_CAP:
                reasons.append("over_meso_cap")
            if sc.channel_confirmed == 0:
                reasons.append("channel_wrong")
            rec = {
                "listing_id": r["listing_id"], "scan_id": sid, "t": sc.t, "scanned_at": sc.scanned_at,
                "machine": sc.machine, "channel": sc.channel, "room": sc.room, "seller": sc.seller, "who": sc.who,
                "sign_x": sc.sign_x, "sign_y": sc.sign_y,
                "session_id": int(sc.session_id) if not pd.isna(sc.session_id) else sid,
                "position": r["position"],
                "item_key": item_key(r["item_id"], r["item_id_checked"], r["name_checked"], r["item_name"]),
                "item_name": r["item_name"], "item_id": r["item_id"], "category": r["category"],
                "is_cash": r["is_cash"],
                "equip_with_stats": int(r["category"] == "Equip" and bool(r["stats"])),
                "stats": r["stats"], "stats_checked": r["stats_checked"],
                "bundle_size": bundle, "price_bundle": r["price"], "price_each": pe,
                "qty_items": r["quantity"], "qty_bundles": r["quantity"] // bundle,
                "unsold_rows_in_shop": unsold_in_scan,
                "liftable": int(not reasons), "not_liftable_why": ",".join(reasons) or None,
                "next_scan_id": nxt, "next_t": nsc.t if nsc is not None else np.nan,
                "valid_until": valid_until,
                "next_same_session": int(bool(same_session)) if nsc is not None else None,
                "next_moved": int(nsc is not None and (nsc.channel, nsc.room) != (sc.channel, sc.room)),
                "outcome": out, "next_listing_id": nlid, "next_qty_items": nqty,
            }
            if not recs:
                recs = {k: [] for k in rec if not mm_paths.LEAN or k in LEAN_COLS}
            for k, v in recs.items():
                v.append(rec[k])
            if len(recs["listing_id"]) >= _CHUNK:
                _flush(recs, done)
    _flush(recs, done)
    return done


_CTX = {}   # a worker's context for _events_part (set once by _init_events)


def _init_events(scans, succ, num):
    db = connect()
    by_scan = _ScanRows(db, (), num=num)
    unusable = scans[scans.usable == 0].groupby("who").t.apply(np.sort).to_dict()
    cs = pd.read_sql("SELECT cs.crawl_id, cs.x, cs.y, cs.outcome, julianday(c.started_at) AS t, c.channel, c.room "
                     "FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id WHERE cs.outcome != 'logged'", db)
    _CTX.update(by_scan=by_scan, S={r.scan_id: r for r in scans.itertuples(index=False)}, succ=succ,
                unusable=unusable, rooms=_Rooms(db, scans),
                failed_spots={k: g for k, g in cs.groupby(["channel", "room"])})


def _events_part(ids):
    return _events_of(ids, **_CTX)


def _events_parallel(by_scan, scans, succ, workers):
    """_events_of over all of by_scan's scans in worker processes (contiguous parts, in order): the same columns."""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(workers, initializer=_init_events, initargs=(scans, succ, by_scan.num)) as ex:
        parts = list(ex.map(_events_part, _split(by_scan.ids, 4 * workers)))
    done = {}
    for part in parts:
        for k, arrays in part.items():
            done.setdefault(k, []).extend(arrays)
    return done


def quote_events(db=None, pred=None, workers=1):
    """One row per unsold listing row in a usable scan (see module docstring for columns' meaning). workers > 1: the
    predecessors and the per-scan loop in that many processes, each with its own read-only connection to the same
    snapshot (DB_URI; only when db is None or DB_URI's: the result is the same, row for row)."""
    ev = _quote_events(db, pred, workers)[0]
    return ev if mm_paths.LEAN else _derived(ev)


def _quote_events(db=None, pred=None, workers=1):
    """quote_events without read_events' derived columns, and what the store and the next incremental build start from:
    (ev, pred, the rows' float columns, scans, succ)."""
    own = db is None
    db = db or connect()
    scans = load_scans(db)
    if pred is None:
        pred = predecessors(db, scans, workers=workers if own else 1)
    if not own:
        workers = 1
    succ = successors(scans, pred)
    # (each scan as a plain tuple read by attribute: a pandas row per scan read ~16 times per listing row was half the
    # build's time; the same values, as Python scalars)
    S = {r.scan_id: r for r in scans.itertuples(index=False)}
    usable_ids = set(scans.loc[scans.usable == 1, "scan_id"].tolist())
    by_scan = _ScanRows(db, usable_ids)   # load_rows' rows of the usable scans, read per scan

    # later unusable scans of a seller (to tell "unreadable" from "gone")
    unusable = scans[scans.usable == 0].groupby("who").t.apply(np.sort).to_dict()
    rooms = _Rooms(db, scans)
    cs = pd.read_sql("SELECT cs.crawl_id, cs.x, cs.y, cs.outcome, julianday(c.started_at) AS t, c.channel, c.room "
                     "FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id WHERE cs.outcome != 'logged'", db)
    failed_spots = {k: g for k, g in cs.groupby(["channel", "room"])}

    if workers > 1 and len(by_scan.ids) >= 4 * workers:
        done = _events_parallel(by_scan, scans, succ, workers)
    else:
        done = _events_of(by_scan.ids, by_scan, S, succ, unusable, rooms, failed_spots)
    num = by_scan.num
    del by_scan
    ev = _frame(done)
    if own:
        db.close()
    return _finish(ev), pred, num, scans, succ


def _frame(done):
    """_events_of's chunks as one table, column by column, typed as pd.DataFrame(recs) would type them."""
    if not done:
        return pd.DataFrame.from_records([])
    n = sum(len(a) for a in done["listing_id"])
    ev = pd.DataFrame(index=pd.RangeIndex(n))
    for k in list(done):
        ev[k] = _combine(done.pop(k))
    return ev


RELIST = ("relisted_same_price", "repriced_down", "repriced_up")   # (a quote's last reading, linked to the next quote)


def _sort(ev):
    """ev in (quote_id, t) order, a column at a time (= ev.sort_values(["quote_id", "t"]).reset_index(drop=True))."""
    try:
        from pandas.core.sorting import lexsort_indexer
    except ImportError:
        return ev.sort_values(["quote_id", "t"]).reset_index(drop=True)
    order = lexsort_indexer([ev["quote_id"].values, ev["t"].values], orders=True, na_position="last")
    for c in list(ev.columns):
        ev[c] = ev[c].values[order]
    return ev


def _finish(ev, links=None, roots=None):
    """quote_id, the (quote_id, t) order and lineage_id. The table may be the live part only (the frozen chunks' readings
    not in it): links {listing id: [(quote id, its lineage)]}: the frozen quotes relisted as that live listing; roots
    {quote id: lineage}: the quotes with frozen readings that go on in the live part. The same lineage as over the
    whole table (each quote's lineage rests only on older quotes, which are frozen before it is)."""
    pool = {}                       # (one string per quote, shared by its readings: memory)
    ev["quote_id"] = [pool.setdefault(q, q) for q in (f"{a}:{b}" for a, b in zip(ev.session_id.tolist(),
                                                                                    ev.position.tolist()))]
    del pool
    ev = _sort(ev)
    # lineage: follow relisted/repriced links to the earliest quote of the chain
    links, roots = links or {}, roots or {}
    nxt_quote = {}
    lid2q = dict(zip(ev.listing_id, ev.quote_id))
    for lid, o, nlid in zip(ev.listing_id, ev.outcome, ev.next_listing_id):
        if o in RELIST and nlid in lid2q:
            nxt_quote[lid2q[lid]] = lid2q[nlid]
    parent = {}
    for a, b in nxt_quote.items():  # (in quote_id order: the first a of each b is the least)
        parent.setdefault(b, a)
    froot = {}
    for nlid, got in links.items():
        b = lid2q.get(nlid)
        if b is not None:
            for a, lin in got:      # (a frozen quote: its lineage is final)
                froot[a] = lin
                if b not in parent or a < parent[b]:
                    parent[b] = a
    def root(q):
        if q in roots:
            return roots[q]
        seen = set()
        while q in parent and q not in seen:
            seen.add(q)
            q = parent[q]
            if q in froot:
                return froot[q]
            if q in roots:
                return roots[q]
        return q
    ev["lineage_id"] = [root(q) for q in ev.quote_id]
    return ev


def _derived(ev):
    """The columns read_events adds (not under MM_LEAN), from the whole table in (quote_id, t) order: obs_n, gap_h,
    in_test, before lineage_id, as the whole build had them."""
    lin = ev.pop("lineage_id")
    ev["obs_n"] = ev.groupby("quote_id").cumcount()
    ev["gap_h"] = (ev.next_t - ev.t) * 24
    ev["in_test"] = (ev.t >= TEST_START).astype(int)
    ev["lineage_id"] = lin
    return ev


# ---------------------------------------------------------------- the store and the incremental build (the refresh)
# Owner, 2026-10-15: "it should just continue from where it left off ... and maybe a little overlap to be safe"; owner,
# 2026-11-23: "each time you do one it saves the entire everything done. and each next refresh should be at most say 24h
# of latest data from previous refresh and all the new data". A scan's readings depend only on the scan, its next look
# (succ) and, with no next look, the later crawls of its room; its predecessor only on what was scanned before it
# (sales.previous_scan). So with the data before a cutoff C (the build's snapshot less OVERLAP_H) unchanged, a scan before
# C whose next look is also before C (with none: whose readings all ended before C) has its readings for good. Each build
# ends by moving those readings to a frozen chunk (_commit), never read by a build again: the next build checks that
# nothing before C changed (_part_fp; any change builds it all) and builds every scan not frozen again (nothing new can
# settle a scan before C), reading neither the chunks nor the live part. read_events() puts the chunks and the live part
# together: the table a whole build makes, row for row (checked on the 2026-11-22 and -23 snapshots, every column).
# (The scans from before the game's shop lists with no next look stay live: their "shop_not_opened" reads every later
# crawl of the room, 239,832 readings, as before.)
OVERLAP_H = 24.0     # (owner, 2026-11-23; 4 h until then: no scan arrived more than 2 h after newer ones on 10-13..15)
INC_VERSION = 3      # (3: the frozen store, crawls in the checksum, 2026-11-23; a build of another version is built whole)
STORE_VERSION = 2
CHUNK_ROWS = 500_000  # (a frozen chunk is written this many readings at a time: the whole build's copy of them, memory)
_SCAN_FP_SKIP = ("image_path", "title_image", "seller_image",   # (where its screenshots are: not read here)
                 "session_note")   # (the server's sales redo writes it on old scans, 13 in 15 min on 10-15; read only by
                                   # sales.py's recording, not by the readings nor previous_scan; session_id is checked)
_ROW_FP = ("id", "scan_id", "position", "item_name", "item_id", "item_id_checked", "name_checked", "price_checked",
           "quantity", "bundle_size", "price", "sold", "stats", "stats_checked")   # (ROWS_SQL's listing columns)


def state_path():
    return store_path() + ".state"


def _crc(text):
    import zlib
    return zlib.crc32(text.encode("utf-8", "surrogatepass"))


_FP_KNOWN = None   # (cut, _part_fp at it) this process has checked or taken on trust: save_state adds only the rows since


def _part_counts(db, cut):
    """[scans, their listing rows] before cut: _part_fp's two counts, without its checksums."""
    return [db.execute("SELECT COUNT(*) FROM scans s WHERE julianday(s.scanned_at) < ?", (cut,)).fetchone()[0],
            db.execute("SELECT COUNT(*) FROM listings l JOIN scans s ON s.id = l.scan_id WHERE julianday(s.scanned_at) < ?",
                       (cut,)).fetchone()[0]]


def _whole_copy_since(path):
    """True unless deploy/fetch_central.py's --delta has kept the snapshot since `path` was written: it takes only rows
    the server added and checks nothing older changed, or copies the whole file and marks when (central.db.whole).
    No mark at all: the whole file is copied at every fetch, anything may have changed."""
    whole = os.path.join(mm_paths.REPO, "central", "central.db.whole")
    return not os.path.exists(whole) or not os.path.exists(path) or os.path.getmtime(whole) > os.path.getmtime(path)


def _part_fp(db, cut, since=None):
    """A checksum of everything before cut that the readings and predecessors read: each scan's columns (with whether
    its crawl's channel was shown wrong, and its finished_all), each listing row of those scans, the crawls started
    before cut (the rooms' complete crawls end readings), the game items' categories. Sums of a CRC of each row: any row
    added, removed or changed changes it. since: only the rows from then on (the sums of two stretches add up to the
    whole's: _fp_add). (A crawl's channel_confirmed only as "shown wrong" (= 0), all the readings read of it: the server
    marks old crawls 2, "confirmed", later on, which built everything again at 2026-11-23 21:58.)"""
    db.create_function("crc", 1, _crc, deterministic=True)
    lo = (-1e18 if since is None else since, cut)
    scols = [r[1] for r in db.execute("PRAGMA table_info(scans)") if r[1] not in _SCAN_FP_SKIP]
    # (the seller's name in any letter case: the server rewrites old scans' names to the shop's usual spelling,
    # 'CHINATOWN' -> 'Chinatown', 10 in 37 minutes on 10-15; every match ignores case, and read_events gives every
    # reading the current spelling)
    s_expr = " || '|' || ".join([f"quote(lower(s.{c}))" if c == "seller" else f"quote(s.{c})" for c in scols]
                                + ["quote(c.channel_confirmed IS 0)", "quote(c.finished_all)"])
    l_expr = " || '|' || ".join(f"quote(l.{c})" for c in _ROW_FP)
    ccols = {r[1] for r in db.execute("PRAGMA table_info(crawls)")}
    c_expr = " || '|' || ".join(["quote(c.id)", "quote(c.channel)", "quote(c.room)", "quote(c.started_at)",
                                 "quote(c.finished_all)", "quote(c.channel_confirmed IS 0)"]
                                + (["quote(c.server_shops)"] if "server_shops" in ccols else []))
    return (list(db.execute(f"SELECT COUNT(*), SUM(crc({s_expr})) FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id "
                            "WHERE julianday(s.scanned_at) >= ? AND julianday(s.scanned_at) < ?", lo).fetchone())
            + list(db.execute(f"SELECT COUNT(*), SUM(crc({l_expr})) FROM listings l JOIN scans s ON s.id = l.scan_id "
                              "WHERE julianday(s.scanned_at) >= ? AND julianday(s.scanned_at) < ?", lo).fetchone())
            + list(db.execute(f"SELECT COUNT(*), SUM(crc({c_expr})) FROM crawls c "
                              "WHERE julianday(c.started_at) >= ? AND julianday(c.started_at) < ?", lo).fetchone())
            + list(db.execute("SELECT COUNT(*), SUM(crc(quote(item_id) || '|' || quote(category) || '|' || "
                              "quote(is_cash))) FROM game_items").fetchone()))


def _fp_add(a, b):
    """The checksum of two stretches together: the scans', listings' and crawls' counts and sums added (b's game items:
    now's)."""
    return [(x or 0) + (y or 0) if (x is not None or y is not None) else None for x, y in zip(a[:6], b[:6])] + list(b[6:])


def save_state(pred, num, gen, db=None):
    """What the next incremental build starts from, next to the store (written after it): the checksum of everything
    before this build's cutoff, the predecessors, the rows' float columns, the store's generation."""
    import pickle
    own = db is None
    db = db or connect()
    try:
        cut = T_END - OVERLAP_H / 24
        # (the checksum to the last build's cut is known, _FP_KNOWN: only the rows since are read; all 3.3 M rows
        #  took 16 s here and 16 s more at the next build's check, of its 80 s, 2026-11-22)
        fp = (_fp_add(_FP_KNOWN[1], _part_fp(db, cut, since=_FP_KNOWN[0])) if _FP_KNOWN is not None and _FP_KNOWN[0] <= cut
              else _part_fp(db, cut))
        st = {"version": INC_VERSION, "lean": mm_paths.LEAN, "db": os.path.realpath(mm_paths.DB), "t_end": T_END,
              "cut": cut, "fp": fp, "pred": pred, "num": num, "gen": gen}
    finally:
        if own:
            db.close()
    tmp = f"{state_path()}.tmp{os.getpid()}"
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(st, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, state_path())
    except BaseException:   # (no <state>.tmp<pid> left behind)
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _read_store(tag=None):
    """The store's index (None: no build yet): {"gen", "chunks", "sides", "live", "fz_scan", "fz_chunk", "no_next", "drop", "links", "roots", "cols", ...}."""
    import pickle
    p = store_path(tag)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as fh:
        st = pickle.load(fh)
    return st if st.get("version") == STORE_VERSION else None


def _listed_since(db):
    """When the game's shop lists start (the first crawl with one); inf without."""
    if "server_shops" not in {r[1] for r in db.execute("PRAGMA table_info(crawls)")}:
        return float("inf")
    t = db.execute("SELECT MIN(julianday(started_at)) FROM crawls WHERE server_shops IS NOT NULL").fetchone()[0]
    return float("inf") if t is None else t


def _settled(ev, scans, succ, cut, listed):
    """The scans of ev whose readings are final with nothing before cut changing: the scan before cut and its next look
    too, or, with none, every reading of it ended before cut (none still up) and the scan from the game's shop lists on."""
    t_of = dict(zip(scans.scan_id.tolist(), scans.t.tolist()))
    g = pd.DataFrame({"scan_id": ev.scan_id.values, "open": ev.valid_until.isna().values,
                      "end": ev.valid_until.values}).groupby("scan_id").agg(open=("open", "any"), end=("end", "max"))
    return [s for s, o, e in zip(g.index.tolist(), g.open.tolist(), g.end.tolist())
            if t_of[s] < cut and (t_of[succ[s]] < cut if s in succ else (not o and e < cut and t_of[s] >= listed))]


def _commit(ev, scans, succ, cut, prev, db):
    """Writes this build: the readings of the scans settled before cut as a new frozen chunk (and its side file: the few
    columns a later reopening reads, _reopen), the rest as the live part, and the store's index over them and the
    earlier chunks (prev: the index this build went on from, as _reopen left it; None: a whole build). Files first, the
    index last, in one rename: a reader sees one build or the other. Returns the index."""
    import pickle
    import time
    d = chunk_dir()
    os.makedirs(d, exist_ok=True)
    gen = time.time_ns()
    settled = _settled(ev, scans, succ, cut, _listed_since(db))
    no_next = [s for s in settled if s not in succ]
    m = ev.scan_id.isin(settled).values
    idx = np.flatnonzero(m)
    chunks, sides = (list(prev["chunks"]), list(prev["sides"])) if prev else ([], [])
    fz_scan, fz_chunk = [prev["fz_scan"]] if prev else [], [prev["fz_chunk"]] if prev else []
    ci_of = {}
    for i, a in enumerate(range(0, len(idx), CHUNK_ROWS)):
        part = ev.take(idx[a:a + CHUNK_ROWS]).reset_index(drop=True)
        name, side = f"c{gen}-{i}.pkl", f"s{gen}-{i}.pkl"
        part.to_pickle(os.path.join(d, name))
        # (what reopening a scan of it reads: the readings of its scans with no next look, and its relisted quotes)
        k = part.scan_id.isin(no_next).values | part.outcome.isin(RELIST).values
        part.loc[k, ["scan_id", "listing_id", "quote_id", "lineage_id", "outcome", "next_listing_id"]].reset_index(
            drop=True).to_pickle(os.path.join(d, side))
        chunks.append(name)
        sides.append(side)
        for s in part.scan_id.unique().tolist():
            ci_of[s] = len(chunks) - 1
        del part
    fz_scan.append(np.asarray(list(ci_of), np.int64))
    fz_chunk.append(np.asarray(list(ci_of.values()), np.int32))
    # What the next build's live part needs of the readings frozen now (_finish): the quotes relisted as a live listing,
    # and the lineage of the quotes whose readings go on live
    lv = ~m
    live_lids = set(ev.listing_id.values[lv].tolist())
    live_q = set(ev.quote_id.values[lv].tolist())
    links = {k: v for k, v in (prev["links"] if prev else {}).items() if k in live_lids}
    roots = {q: v for q, v in (prev["roots"] if prev else {}).items() if q in live_q}
    for a, lin, o, nlid in zip(ev.quote_id.values[idx], ev.lineage_id.values[idx], ev.outcome.values[idx],
                               ev.next_listing_id.values[idx]):
        if o in RELIST and nlid in live_lids:
            links.setdefault(nlid, []).append((a, lin))
        if a in live_q:
            roots[a] = lin
    live = f"live{gen}.pkl"
    ev.take(np.flatnonzero(lv)).reset_index(drop=True).to_pickle(os.path.join(d, live))
    st = {"version": STORE_VERSION, "gen": gen, "chunks": chunks, "sides": sides, "live": live,
          "fz_scan": np.concatenate(fz_scan), "fz_chunk": np.concatenate(fz_chunk),
          "no_next": np.union1d(prev["no_next"] if prev else np.zeros(0, np.int64), np.asarray(no_next, np.int64)),
          "drop": dict(prev["drop"]) if prev else {}, "links": links, "roots": roots, "cols": list(ev.columns),
          "lean": mm_paths.LEAN, "cut": cut, "t_end": T_END,
          "n_frozen": (prev["n_frozen"] if prev else 0) + len(idx), "n_live": int(lv.sum())}
    tmp = f"{store_path()}.tmp{os.getpid()}"
    with open(tmp, "wb") as fh:
        pickle.dump(st, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, store_path())
    return st


def _reopen(store, succ, log=print):
    """The store with the frozen scans that had no next look and have one now taken out of it, to be built again (a seller
    seen back days later, after the shop was seen gone: 50,781 readings of 2026-11-22's frozen ones had their next look by
    the 23rd, the longest 139 h later). Their readings in the chunks are left out from now on (store["drop"]), and what
    the live part's lineage needs of the frozen ones is added: the lineage of their quotes (roots) and the frozen quotes
    relisted as one of their listings (links). Reads only the chunks' side files, and only when there are such scans.
    Returns (store, the number of scans reopened)."""
    reopen = np.intersect1d(store["no_next"], np.asarray(list(succ), np.int64))
    if not len(reopen):
        return store, 0
    st = dict(store)
    d = chunk_dir()
    sd = pd.concat([pd.read_pickle(os.path.join(d, n)).assign(_c=i) for i, n in enumerate(st["sides"])], ignore_index=True)

    def dropped(drop):
        out = np.zeros(len(sd), bool)
        for c, v in drop.items():
            out |= (sd._c.values == c) & np.isin(sd.scan_id.values, v)
        return out
    was = dropped(st["drop"])
    k = np.isin(st["fz_scan"], reopen)
    drop = {c: set(v.tolist()) for c, v in st["drop"].items()}
    for s, c in zip(st["fz_scan"][k].tolist(), st["fz_chunk"][k].tolist()):
        drop.setdefault(c, set()).add(s)
    st["drop"] = {c: np.asarray(sorted(v), np.int64) for c, v in drop.items()}
    st["fz_scan"], st["fz_chunk"] = st["fz_scan"][~k], st["fz_chunk"][~k]
    st["no_next"] = np.setdiff1d(st["no_next"], reopen)
    rk = np.isin(sd.scan_id.values, reopen) & ~was          # the reopened scans' readings (each scan's whole, as frozen)
    roots = dict(st["roots"])
    roots.update(zip(sd.quote_id.values[rk].tolist(), sd.lineage_id.values[rk].tolist()))
    lids = set(sd.listing_id.values[rk].tolist())
    links = {a: list(v) for a, v in st["links"].items()}
    keep = ~dropped(st["drop"])
    for a, lin, o, nlid in zip(sd.quote_id.values[keep], sd.lineage_id.values[keep], sd.outcome.values[keep],
                               sd.next_listing_id.values[keep]):
        if o in RELIST and nlid in lids:
            links.setdefault(nlid, []).append((a, lin))
    st["roots"], st["links"] = roots, links
    st["n_frozen"] -= int(rk.sum())
    log(f"reopened: {len(reopen):,} frozen scans have a next look now (a seller back after the shop was gone): "
        f"{int(rk.sum()):,} readings built again")
    return st, len(reopen)


def _cleanup(st):
    """The files no build refers to any more: the chunks and live parts of earlier builds, and the whole table of the
    builds before the store (quote_events.pkl, its stamp and state)."""
    keep = set(st["chunks"]) | set(st["sides"]) | {st["live"]}
    d = chunk_dir()
    for name in os.listdir(d):
        if name not in keep:
            os.remove(os.path.join(d, name))
    old = os.path.join(OUT_DIR, "quote_events.pkl" + _sfx())
    for p in (old, old + ".stamp.json", old + ".state"):
        if os.path.exists(p):
            os.remove(p)


def read_events(columns=None, tag=None):
    """The quote events (the module docstring's table): the frozen chunks and the live part as one table, row for row
    the whole build's, in (quote_id, t) order, with obs_n / gap_h / in_test (not under MM_LEAN) and each reading's seller
    as spelled now. columns: only those (less memory)."""
    st = _read_store(tag)
    if st is None:
        raise FileNotFoundError(f"{store_path(tag)}: no quote events built for this snapshot yet (python "
                                "research/deepdive/quotes/quote_book.py --pkl-only)")
    cols, derived = st["cols"], ([] if st["lean"] else ["obs_n", "gap_h", "in_test"])
    want = [c for c in cols[:-1] + derived + cols[-1:] if columns is None or c in columns]
    need = set(want) | {"quote_id", "t"}
    if "seller" in need:
        need.add("scan_id")
    if set(derived) & need:
        need.add("next_t")
    need = [c for c in cols if c in need]
    d = chunk_dir(tag)
    parts = []
    for i, name in enumerate(st["chunks"] + [st["live"]]):
        p = pd.read_pickle(os.path.join(d, name))
        if i in st["drop"]:   # (the readings of its scans built again since: _reopen)
            p = p[~p.scan_id.isin(st["drop"][i])]
        if len(p) or not parts:
            parts.append({c: p[c].values for c in need})
        del p
    ev = pd.DataFrame(index=pd.RangeIndex(sum(len(p["t"]) for p in parts)))
    for c in need:   # (each column typed as the whole build's _combine types it)
        ev[c] = _combine([p.pop(c) for p in parts])
    if "seller" in need:
        db = connect()
        try:
            now = dict(db.execute("SELECT id, seller FROM scans"))
        finally:
            db.close()
        ev["seller"] = [now[i] for i in ev.scan_id.tolist()]
    ev = _sort(ev)
    if set(derived) & set(want):
        if "lineage_id" not in ev:
            ev["lineage_id"] = None
        ev = _derived(ev)
    return ev[want]


def quote_events_incremental(workers=1, log=print):
    """(ev, pred, num, scans, succ, store) as _quote_events would make them, but ev only the readings of the scans not
    frozen (the live part, built again), from the last build's store and state; store: its index as this build goes on
    from it (_reopen); (None, why) when it can't be done that way (then build it all)."""
    import pickle
    sp, store = state_path(), _read_store()
    if store is None or not os.path.exists(sp):
        return None, "no previous build"
    with open(sp, "rb") as fh:
        st = pickle.load(fh)
    if (st.get("version"), st.get("lean"), st.get("db")) != (INC_VERSION, mm_paths.LEAN, os.path.realpath(mm_paths.DB)):
        return None, "the previous build is of another kind"
    if st.get("gen") != store["gen"]:
        return None, "the store and its state are of different builds"
    cut = st["cut"]
    if not cut <= T_END:
        return None, "the snapshot ends before the previous build's"
    db = connect()
    db.row_factory = None
    try:
        # Nothing before the cutoff may have changed. The fetch has checked that no older row did (_whole_copy_since)
        # and no row was added before the cutoff (the counts): then the checksum is as it was. Else it is worked out.
        global _FP_KNOWN
        if _whole_copy_since(sp) or _part_counts(db, cut) != [st["fp"][0], st["fp"][2]]:
            if _part_fp(db, cut) != st["fp"]:
                return None, "the data before the cutoff changed (a late upload or a correction)"
        _FP_KNOWN = (cut, st["fp"])
        scans = load_scans(db)
        usable = scans[scans.usable == 1]
        if not set(store["fz_scan"].tolist()) <= set(usable.scan_id.tolist()):
            return None, "a frozen scan isn't usable any more"
        by_scan = _ScanRows(db, usable.scan_id.tolist())
        if by_scan.num != st["num"]:
            return None, "the rows' column types changed"
        old = usable.t.values < cut
        pred_old = st["pred"]
        if not all(s in pred_old for s in usable.scan_id.values[old]):
            return None, "a scan before the cutoff isn't in the previous build"
        new_ids = usable.scan_id.values[~old].tolist()
        pred_new = _pred_parallel(new_ids, workers) if workers > 1 and len(new_ids) >= 4 * workers else \
            _pred_of(db, new_ids)
        pred = {s: (pred_old[s] if o else pred_new[s]) for s, o in zip(usable.scan_id.tolist(), old.tolist())}
        succ = successors(scans, pred)
        store, _ = _reopen(store, succ, log)
        frozen = set(store["fz_scan"].tolist())
        redo = [s for s in by_scan.ids if s not in frozen]
        by_scan.ids = redo
        if workers > 1 and len(redo) >= 4 * workers:
            done = _events_parallel(by_scan, scans, succ, workers)
        else:
            S = {r.scan_id: r for r in scans.itertuples(index=False)}
            unusable = scans[scans.usable == 0].groupby("who").t.apply(np.sort).to_dict()
            cs = pd.read_sql("SELECT cs.crawl_id, cs.x, cs.y, cs.outcome, julianday(c.started_at) AS t, c.channel, "
                             "c.room FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id WHERE cs.outcome != 'logged'", db)
            done = _events_of(redo, by_scan, S, succ, unusable, _Rooms(db, scans),
                              {k: g for k, g in cs.groupby(["channel", "room"])})
        new = _frame(done)
        log(f"incremental: {store['n_frozen']:,} readings frozen (not read); built {len(new):,} again from {len(redo):,} "
            f"scans ({len(new_ids):,} from the cutoff on, {len(pred_new):,} predecessors)")
        if len(new) and list(new.columns) != store["cols"][:-2]:
            return None, "the columns changed"
        return (_finish(new, store["links"], store["roots"]), pred, by_scan.num, scans, succ, store), ""
    finally:
        db.close()


def _pred_parallel(ids, workers):
    from concurrent.futures import ProcessPoolExecutor
    n = 4 * workers
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_pred_part, [ids[j::n] for j in range(n)]))
    got = {}
    for part in parts:
        got.update(part)
    return {sid: got[sid] for sid in ids}


def quotes(ev):
    """One row per quote (session, slot): its life as seen."""
    g = ev.sort_values("t").groupby("quote_id")
    q = g.agg(item_key=("item_key", "first"), item_name=("item_name", "first"), seller=("seller", "first"),
              channel=("channel", "first"), room=("room", "first"), lineage_id=("lineage_id", "first"),
              price_each=("price_each", "first"), bundle_size=("bundle_size", "first"),
              first_seen=("t", "min"), last_seen=("t", "max"), n_obs=("t", "size"),
              qty_first=("qty_items", "first"), qty_last=("qty_items", "last"),
              liftable_any=("liftable", "max"), equip_with_stats=("equip_with_stats", "max"),
              terminal=("outcome", "last"), terminal_next_t=("next_t", "last"))
    q["seen_h"] = (q.last_seen - q.first_seen) * 24
    q["sold_some"] = g.outcome.apply(lambda o: o.isin(["partial", "sold", "relisted_then_sold"]).any())
    return q.reset_index()


def book_at(ev, t, item_key=None, max_age_h=3.0, liftable_only=False, exclude_quotes=()):
    """The book as known at time t: for each shop, the latest usable look at or before t that was
    not superseded by t (valid_until > t: its next look, or the complete room crawl that found
    the shop gone, is later than t); its unsold rows. No look-ahead: valid_until is only used to
    drop readings already superseded AT t. max_age_h drops readings older than that (stale; a room
    is revisited every ~2.5 h, so 3 h keeps about one visit). exclude_quotes: quote_ids or
    lineage_ids we already bought (they are not in anyone's book any more)."""
    e = ev[(ev.t <= t) & ~(ev.valid_until <= t)]
    if item_key is not None:
        e = e[e.item_key == item_key]
    if max_age_h is not None:
        e = e[(t - e.t) * 24 <= max_age_h]
    if liftable_only:
        e = e[e.liftable == 1]
    if len(exclude_quotes):
        ex = set(exclude_quotes)
        e = e[~e.quote_id.isin(ex) & ~e.lineage_id.isin(ex)]
    return e.assign(age_h=(t - e.t) * 24).sort_values("price_each")


def link_sales(db, ev):
    """Each sale -> the quote observation it consumed: sold/partial via prev_listing_id (the
    previous look's row); sold_on_first_sight via a relisted_then_sold match (next_listing_id)."""
    s = pd.read_sql("SELECT id AS sale_id, kind, quantity, quantity_assumed, unit_price, bundle_size, "
                    "listing_id, prev_listing_id, julianday(sold_after) AS t_after, julianday(seen_at) AS t_seen, "
                    "item_name, item_id FROM sales", db)
    by_prev = dict(zip(ev.listing_id, ev.quote_id))
    by_next = {nl: q for nl, q, o in zip(ev.next_listing_id, ev.quote_id, ev.outcome) if o == "relisted_then_sold"}
    s["quote_id"] = [by_prev.get(p) if k in ("sold", "partial") else by_next.get(l)
                     for k, p, l in zip(s.kind, s.prev_listing_id, s.listing_id)]
    return s


def displaced_sales(sales_linked, ev, lifts):
    """Sales that could not have happened because WE bought the quote first.
    lifts: iterable of (quote_id, t_lift, items_bought, items_available_at_lift). A later sale of
    that quote (or of its relisted lineage) consumed items that are now ours: it is removed from
    the demand stream used to fill our resale listings, and it is never our fill (its price is our
    cost, below our ask). After the lift the seller has (available - bought) items, so later
    recorded sales of the lineage beyond that are displaced (the latest ones, since the earliest
    are the most likely to have been the ones left). Returns {sale_id: items to remove}."""
    lin = dict(zip(ev.quote_id, ev.lineage_id))
    sl = sales_linked.assign(lineage=sales_linked.quote_id.map(lambda q: lin.get(q, q)))
    out = {}
    for quote_id, t_lift, bought, available in lifts:
        later = sl[(sl.lineage == lin.get(quote_id, quote_id)) & (sl.t_seen > t_lift)].sort_values("t_seen")
        keep = max(0, available - bought)        # items the seller still had to sell
        for sid, qty in zip(later.sale_id, later.quantity):
            from_kept = min(qty, keep)
            keep -= from_kept
            if qty - from_kept > 0:
                out[sid] = out.get(sid, 0) + (qty - from_kept)
    return out


def _check():
    """gone_at: a shop the game still lists stays, one it no longer lists is gone at that crawl; a crawl without a list had
    the shop only if it read the seller."""
    from types import SimpleNamespace as N
    r = object.__new__(_Rooms)
    r.visits = {(1, 1): (np.array([10.0, 11.0, 12.0, 13.0]), [1, 2, 3, 4])}
    r.listed = {1: ({(7, 70)}, set()), 2: ({(7, 70)}, set()), 3: ({(7, 71)}, set())}   # (crawl 3: the seller's new shop; crawl 4: no list)
    r.read = {(4, "a")}
    sc = N(channel=1, room=1, t=9.5, seller_id=7, shop_id=70, who="a")
    assert r.gone_at(sc) == (12.0, 3)                        # not opened again twice (still listed), gone at the third crawl
    assert r.gone_at(sc, before=11.5) is None                # ... which is after its next look
    assert r.gone_at(N(channel=1, room=1, t=12.5, seller_id=7, shop_id=71, who="a")) is None        # crawl 4 read the seller
    assert r.gone_at(N(channel=1, room=1, t=12.5, seller_id=7, shop_id=71, who="b")) == (13.0, 4)   # ... and not this one
    assert r.gone_at(N(channel=1, room=1, t=9.5, seller_id=np.nan, shop_id=np.nan, who="b"), next_crawl=1) == (11.0, 2)   # no ids: by the read
    assert r.gone_at(N(channel=2, room=1, t=9.5, seller_id=7, shop_id=70, who="a")) is None          # a room with no complete crawl


if __name__ == "__main__":
    import time
    _check()
    out_dir = OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    fp = mm_paths.fingerprint(mm_paths.DB)      # the snapshot this table is built from (MM_LEAN included)
    db = connect()
    built, prev = None, None
    if "--incremental" in sys.argv:   # (the refresh: from the last build, only what isn't frozen; see OVERLAP_H)
        # (MM_WORKERS processes, default 4: the same table; ~3.3 GB was free beside the game on desk1, 2026-10-13)
        built, why = quote_events_incremental(int(os.environ.get("MM_WORKERS", "4")))
        if built is None:
            print(f"incremental build not possible ({why}): building it all", flush=True)
        else:
            *built, prev = built
    if built is None:
        # (a whole build: one process unless MM_WORKERS says more; four took 1.5 GB each and passed the refresh's 5.6 GB
        #  cap, 2026-11-23 22:01; one: 345 s, 3.2 GB)
        built = _quote_events(None, workers=int(os.environ.get("MM_WORKERS", "1")))
    print(f"quote observations: {len(built[0]):,} built in {time.time() - t0:.0f} s")
    ev, pred, num, scans, succ = built
    if mm_paths.fingerprint(mm_paths.DB) != fp:
        raise RuntimeError(f"{mm_paths.DB} changed while quote_events was built")
    st = _commit(ev, scans, succ, T_END - OVERLAP_H / 24, prev, db)   # (the next build's cutoff: save_state's)
    del ev, scans
    mm_paths.stamp_pickle(store_path(), fp)
    save_state(pred, num, st["gen"], db)
    _cleanup(st)
    print(f"saved {store_path()} (stamped): {st['n_frozen']:,} readings frozen in {len(st['chunks'])} chunks, "
          f"{st['n_live']:,} live")
    if "--pkl-only" not in sys.argv:   # (the server's refresh: the csv exports are for reading by eye only)
        # (for reading by eye; no seller names in them; MM_TAG: <name>_<tag>.csv.gz, not the current snapshot's)
        sfx = "_" + mm_paths.TAG if mm_paths.TAG else ""
        names = ["seller", "who"]
        ev = read_events()
        for name, frame in (("quote_events", ev.drop(columns=["stats"])), ("quotes", quotes(ev)),
                            ("sales_linked", link_sales(db, ev))):
            frame.drop(columns=[c for c in names if c in frame.columns]).to_csv(
                os.path.join(out_dir, f"{name}{sfx}.csv.gz"), index=False)
    print("saved", out_dir)
