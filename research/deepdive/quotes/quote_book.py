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
OUT_DIR = mm_paths.work_dir(HERE, "quotes")   # quote_events.pkl (+ the csv exports) go here


def quote_events_path(tag=None):
    """The one place quote_events.pkl lives (review 2.4): OUT_DIR/quote_events.pkl, with MM_TAG's suffix
    (quote_events.pkl.<tag>) for another snapshot's table. Written by this module's main with a stamp of its
    snapshot (mm_paths.stamp_pickle); readers check it with mm_paths.check_stamp(path, mm_paths.fingerprint())."""
    tag = mm_paths.TAG if tag is None else tag
    return os.path.join(OUT_DIR, "quote_events.pkl" + ("." + tag if tag else ""))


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
    return _quote_events(db, pred, workers)[0]


def _quote_events(db=None, pred=None, workers=1):
    """quote_events, and what an incremental build next time starts from: (ev, pred, the rows' float columns)."""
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
    return _finish(ev), pred, num


def _frame(done):
    """_events_of's chunks as one table, column by column, typed as pd.DataFrame(recs) would type them."""
    if not done:
        return pd.DataFrame.from_records([])
    n = sum(len(a) for a in done["listing_id"])
    ev = pd.DataFrame(index=pd.RangeIndex(n))
    for k in list(done):
        ev[k] = _combine(done.pop(k))
    return ev


def _finish(ev):
    """The columns made from the whole table: quote_id, the (quote_id, t) order, obs_n / gap_h / in_test, lineage_id."""
    pool = {}                       # (one string per quote, shared by its readings: memory)
    ev["quote_id"] = [pool.setdefault(q, q) for q in (f"{a}:{b}" for a, b in zip(ev.session_id.tolist(),
                                                                                    ev.position.tolist()))]
    del pool
    try:                            # = ev.sort_values(["quote_id", "t"]).reset_index(drop=True), a column at a time
        from pandas.core.sorting import lexsort_indexer
    except ImportError:
        ev = ev.sort_values(["quote_id", "t"]).reset_index(drop=True)
    else:
        order = lexsort_indexer([ev["quote_id"].values, ev["t"].values], orders=True, na_position="last")
        for c in list(ev.columns):
            ev[c] = ev[c].values[order]
    if not mm_paths.LEAN:
        ev["obs_n"] = ev.groupby("quote_id").cumcount()
        ev["gap_h"] = (ev.next_t - ev.t) * 24
        ev["in_test"] = (ev.t >= TEST_START).astype(int)
    # lineage: follow relisted/repriced links to the earliest quote of the chain
    nxt_quote = {}
    lid2q = dict(zip(ev.listing_id, ev.quote_id))
    for lid, o, nlid in zip(ev.listing_id, ev.outcome, ev.next_listing_id):
        if o in ("relisted_same_price", "repriced_down", "repriced_up") and nlid in lid2q:
            nxt_quote[lid2q[lid]] = lid2q[nlid]
    parent = {}
    for a, b in nxt_quote.items():
        parent.setdefault(b, a)
    def root(q):
        seen = set()
        while q in parent and q not in seen:
            seen.add(q)
            q = parent[q]
        return q
    ev["lineage_id"] = [root(q) for q in ev.quote_id]
    return ev


# ---------------------------------------------------------------- the incremental build (the 15-minute feed)
# Owner, 2026-10-15: "it should just continue from where it left off - 4 hours vs recalculating everything ... we only
# need to calculate what previously wasn't. and maybe a little overlap to be safe". A scan's readings depend only on
# the scan, its next look (succ) and, with no next look, the later crawls of its room; its predecessor only on what was
# scanned before it (sales.previous_scan). So with the data before a cutoff C (the last build's snapshot less
# OVERLAP_H) unchanged, a scan before C whose next look is also before C keeps its readings, and its predecessor; the
# rest (every scan from C on, every seller's last look, every scan whose next look is from C on) is built again. Any
# change before C (a late upload, a review correction, an exclusion: _part_fp) or anything else that doesn't match
# builds it all, as before. Checked equal to the whole build: the 00:55 build then the 01:32 snapshot of 10-15, 1,759,691
# readings, every column and dtype the same (37 s, the whole build 139 s).
OVERLAP_H = 4.0      # (no scan arrived more than 2 h after newer ones on 10-13..15; 44 of 81,138 1-2 h late)
INC_VERSION = 2      # (2: a reading's end by the game's shop list, 2026-11-22; a build of 1 is built again whole)
_SCAN_FP_SKIP = ("image_path", "title_image", "seller_image",   # (where its screenshots are: not read here)
                 "session_note")   # (the server's sales redo writes it on old scans, 13 in 15 min on 10-15; read only by
                                   # sales.py's recording, not by the readings nor previous_scan; session_id is checked)
_ROW_FP = ("id", "scan_id", "position", "item_name", "item_id", "item_id_checked", "name_checked", "price_checked",
           "quantity", "bundle_size", "price", "sold", "stats", "stats_checked")   # (ROWS_SQL's listing columns)


def state_path():
    return quote_events_path() + ".state"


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
    """A checksum of everything before cut that the readings and predecessors read: each scan's columns (with its
    crawl's channel_confirmed / finished_all), each listing row of those scans, the game items' categories. Sums of a
    CRC of each row: any row added, removed or changed changes it. since: only the rows from then on (the sums of two
    stretches add up to the whole's: _fp_add)."""
    db.create_function("crc", 1, _crc, deterministic=True)
    lo = (-1e18 if since is None else since, cut)
    scols = [r[1] for r in db.execute("PRAGMA table_info(scans)") if r[1] not in _SCAN_FP_SKIP]
    # (the seller's name in any letter case: the server rewrites old scans' names to the shop's usual spelling,
    # 'CHINATOWN' -> 'Chinatown', 10 in 37 minutes on 10-15; every match ignores case, and quote_events_incremental
    # copies the current spelling onto the readings it keeps)
    s_expr = " || '|' || ".join([f"quote(lower(s.{c}))" if c == "seller" else f"quote(s.{c})" for c in scols]
                                + ["quote(c.channel_confirmed)", "quote(c.finished_all)"])
    l_expr = " || '|' || ".join(f"quote(l.{c})" for c in _ROW_FP)
    return (list(db.execute(f"SELECT COUNT(*), SUM(crc({s_expr})) FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id "
                            "WHERE julianday(s.scanned_at) >= ? AND julianday(s.scanned_at) < ?", lo).fetchone())
            + list(db.execute(f"SELECT COUNT(*), SUM(crc({l_expr})) FROM listings l JOIN scans s ON s.id = l.scan_id "
                              "WHERE julianday(s.scanned_at) >= ? AND julianday(s.scanned_at) < ?", lo).fetchone())
            + list(db.execute("SELECT COUNT(*), SUM(crc(quote(item_id) || '|' || quote(category) || '|' || "
                              "quote(is_cash))) FROM game_items").fetchone()))


def _fp_add(a, b):
    """The checksum of two stretches together: the scans' and listings' counts and sums added (b's game items: now's)."""
    return [(x or 0) + (y or 0) if (x is not None or y is not None) else None for x, y in zip(a[:4], b[:4])] + list(b[4:])


def save_state(pred, num, db=None):
    """What the next incremental build starts from, next to quote_events.pkl (written after it)."""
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
              "cut": cut, "fp": fp, "pred": pred, "num": num}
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


def quote_events_incremental(workers=1, log=print):
    """(ev, pred, num) as _quote_events would make them, from the last build (quote_events.pkl and its state) and only
    what's new since its cutoff; (None, why) when it can't be done that way (then build it all)."""
    import pickle
    path, sp = quote_events_path(), state_path()
    if not (os.path.exists(path) and os.path.exists(sp)):
        return None, "no previous build"
    with open(sp, "rb") as fh:
        st = pickle.load(fh)
    if (st.get("version"), st.get("lean"), st.get("db")) != (INC_VERSION, mm_paths.LEAN, os.path.realpath(mm_paths.DB)):
        return None, "the previous build is of another kind"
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
        t_of = dict(zip(scans.scan_id.tolist(), scans.t.tolist()))
        prev = pd.read_pickle(path)
        # Built again: the scans from the cutoff on; those whose next look is; and of those with no next look, the ones
        # that can still change. A scan with no next look was built again at every build (70,569 of 82,001 scans, 552,013
        # readings, 2026-11-22), but since a reading ends at the first crawl that no longer lists its shop, one whose
        # readings all ended before the cutoff is final until a next look comes: only those with a reading still open,
        # or ended from the cutoff on (a late crawl or scan could move that), are built again. And the scans from before
        # the game's shop lists: their "shop_not_opened" reads every later crawl of the room (239,832 readings in all).
        ends = pd.DataFrame({"scan_id": prev.scan_id.values, "open": prev.valid_until.isna().values,
                             "end": prev.valid_until.values}).groupby("scan_id").agg(open=("open", "any"), end=("end", "max"))
        unsettled = set(ends.index[(ends.open | (ends.end >= cut)).values].tolist())
        built = set(ends.index.tolist())
        listed = db.execute("SELECT MIN(julianday(started_at)) FROM crawls WHERE server_shops IS NOT NULL").fetchone()[0] \
            if "server_shops" in {r[1] for r in db.execute("PRAGMA table_info(crawls)")} else None
        listed = float("inf") if listed is None else listed
        redo = [s for s in by_scan.ids if t_of[s] >= cut or (t_of[succ[s]] >= cut if s in succ else
                                                              (s in unsettled or s not in built or t_of[s] < listed))]
        derived = [c for c in ("quote_id", "lineage_id", "obs_n", "gap_h", "in_test") if c in prev.columns]
        # (only the readings of usable scans before the cutoff that aren't built again: a scan from the cutoff on that
        # was usable last time and isn't now, excluded since, has no readings any more; 10-15 02:42)
        redo_set = set(redo)
        keep_ids = {s for s in by_scan.ids if s not in redo_set}
        keep = prev[prev.scan_id.isin(keep_ids)].drop(columns=derived)
        if "seller" in keep.columns:   # (the spelling as it is now: see _part_fp)
            now = dict(zip(scans.scan_id.tolist(), scans.seller.tolist()))
            keep["seller"] = [now[i] for i in keep.scan_id.tolist()]
        if len(keep) and keep.t.max() >= cut:
            return None, "the previous build has readings after its cutoff it should not keep"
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
        log(f"incremental: kept {len(keep):,} readings of {len(prev):,}; built {len(new):,} again from {len(redo):,} "
            f"scans ({len(new_ids):,} from the cutoff on, {len(pred_new):,} predecessors)")
        if len(new) and list(new.columns) != list(keep.columns):
            return None, "the columns changed"
        for c in keep.columns:   # (as the whole build types the column: a part's own typing can differ, e.g. None)
            if len(new) and new[c].dtype != keep[c].dtype:
                if keep[c].dtype.kind == "f" and new[c].dtype.kind in "iO":
                    new[c] = pd.to_numeric(new[c], errors="raise").astype(keep[c].dtype)
                elif keep[c].dtype.kind == "O":
                    new[c] = new[c].astype(object)
                else:
                    return None, f"column {c}: {new[c].dtype} here, {keep[c].dtype} before"
        ev = pd.concat([keep, new], ignore_index=True) if len(new) else keep.reset_index(drop=True)
        return (_finish(ev), pred, by_scan.num), ""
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
    # (MM_WORKERS processes, default 4: the same table; ~3.3 GB was free beside the game on desk1, 2026-10-13)
    workers = int(os.environ.get("MM_WORKERS", "4"))
    built = None
    if "--incremental" in sys.argv:   # (the 15-minute feed: from the last build, only what's new; see OVERLAP_H)
        built, why = quote_events_incremental(workers)
        if built is None:
            print(f"incremental build not possible ({why}): building it all", flush=True)
    if built is None:
        built = _quote_events(None, workers=workers)
    ev, pred, num = built
    print(f"quote observations: {len(ev):,} in {time.time() - t0:.0f} s")
    if mm_paths.fingerprint(mm_paths.DB) != fp:
        raise RuntimeError(f"{mm_paths.DB} changed while quote_events was built")
    path = quote_events_path()                  # MM_TAG: quote_events.pkl.<tag> (was always the untagged file)
    tmp = f"{path}.tmp{os.getpid()}"
    try:
        ev.to_pickle(tmp)
        os.replace(tmp, path)                   # a reader never sees half a file
    except BaseException:                       # (no <path>.tmp<pid> left behind)
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    mm_paths.stamp_pickle(path, fp)
    save_state(pred, num, db)
    print("saved", path, "(stamped)")
    if "--pkl-only" not in sys.argv:   # (the server's refresh: the csv exports are for reading by eye only)
        # (for reading by eye; no seller names in them; MM_TAG: <name>_<tag>.csv.gz, not the current snapshot's)
        sfx = "_" + mm_paths.TAG if mm_paths.TAG else ""
        names = ["seller", "who"]
        for name, frame in (("quote_events", ev.drop(columns=["stats"])), ("quotes", quotes(ev)),
                            ("sales_linked", link_sales(db, ev))):
            frame.drop(columns=[c for c in names if c in frame.columns]).to_csv(
                os.path.join(out_dir, f"{name}{sfx}.csv.gz"), index=False)
    print("saved", out_dir)
