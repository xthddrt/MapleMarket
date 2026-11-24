"""The Fair price tab's frozen history (owner, 2026-11-23: "each time you do one it saves the entire everything done. and
each next refresh should be at most say 24h of latest data from previous refresh and all the new data").

export_fair.py works one group of items at a time (item_id % N_SHARDS): a group's rows are its frozen rows, read from
this store, and its live rows, made at each export. Every row of the harness's tables (harness/data.py _sales_frame /
_quote_frame, as export_fair.py sets them: every reading, scrolled and time-limited copies kept) is made from itself
alone (its listing's or its sale's own key; FAT_FINGER off), so a group's frozen and live rows are, row for row, that
group's part of the whole build's tables, and every item comes out as from the whole build, in a fraction of the memory.

  frozen quotes  the readings of the quote events' frozen chunks (deepdive/quotes/quote_book.py's store: readings that
                 never change, never built again there), each chunk's once, as it appears; a reading that store takes out
                 of its chunk later (quote_book._reopen: its scan built again, live) is left out here too, when read
  frozen sales   the sales seen before the cut (T_END - SALES_OVERLAP_H at the export that froze them), with a checksum
                 of every column read of the sales before it and of the game's items, checked at each export
  live           the quote store's live part and the sales from the cut on, made at each export
Anything that doesn't match (the quote store built whole again, a sale before the cut changed, the screen-era ids moved,
another double count, another version) starts the store again, a chunk at a time (memory).

    import fair_store
    live = fair_store.update()       # the store brought up to date; the live rows and the keys table
    sales, quotes = fair_store.group(live, g)   # group g's whole tables (frozen + live)
"""
import os
import pickle
import sqlite3
import sys
import time
import zlib

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
for _p in (os.path.join(HERE, "harness"), RESEARCH, os.path.join(RESEARCH, "deepdive", "quotes"),
           os.path.join(RESEARCH, "deepdive", "item_identity")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import mm_paths  # noqa: E402
import data as H  # noqa: E402
import quote_book  # noqa: E402

VERSION = 3   # (3: the UNREAD columns not stored, 2026-11-24)
N_SHARDS = 64            # groups of items (item_id % N_SHARDS): ~1/64 of the history in memory per worker
SALES_OVERLAP_H = 12.0   # the sales of the last 12 h are made again at each export (owner, 2026-11-24; 24 h from 11-23; quote_book.OVERLAP_H)
MERGE_PIECES = 16        # a group's files merged into one when it has more (one more file per export)
DIR = os.path.join(os.path.dirname(H.CACHE), "fair_store")
INDEX = os.path.join(DIR, "index.pkl")
QK = H.QK                # the key columns of a listing (item_key's)


def _sig():
    """What the rows are made with: a store made otherwise starts again."""
    return {"version": VERSION, "events": H.EVENTS_VERSION, "db": os.path.realpath(mm_paths.DB), "lean": mm_paths.LEAN,
            "keep": (H.KEEP_NOSTATS, H.KEEP_SCROLLED, H.KEEP_TIMED), "fat_finger": H.FAT_FINGER, "shards": N_SHARDS}


def _crc(text):
    return zlib.crc32(text.encode("utf-8", "surrogatepass"))


def _sales_fp(db, cut):
    """A checksum of the sales seen before cut (every column the rows read, and their listing's server columns) and of
    the game's items (the keys read their stats and types)."""
    db.create_function("crc", 1, _crc, deterministic=True)
    scols = [c for c in ("id", "kind", "quantity", "quantity_assumed", "unit_price", "bundle_size", "item_name", "item_id",
                         "category", "item_type", "is_cash", "stats", "stats_checked", "channel", "room", "listing_id",
                         "sold_after", "seen_at") if c in {r[1] for r in db.execute("PRAGMA table_info(sales)")}]
    lcols = [c for c in ("upgrades", "expires_at") if c in {r[1] for r in db.execute("PRAGMA table_info(listings)")}]
    expr = " || '|' || ".join([f"quote(s.{c})" for c in scols] + [f"quote(l.{c})" for c in lcols])
    gcols = [r[1] for r in db.execute("PRAGMA table_info(game_items)")]
    gexpr = " || '|' || ".join(f"quote({c})" for c in gcols)
    return (list(db.execute(f"SELECT COUNT(*), SUM(crc({expr})) FROM sales s LEFT JOIN listings l ON l.id = s.listing_id "
                            "WHERE julianday(s.seen_at) < ?", (cut,)).fetchone())
            + list(db.execute(f"SELECT COUNT(*), SUM(crc({gexpr})) FROM game_items").fetchone()))


def _keyed_sales(db, since=None, until=None):
    """item_key.keyed's sales (flags=False) seen in [since, until)."""
    import load
    import eligibility
    s = load.sales_df(db, since=since, until=until).rename(columns={"unit_price": "price_raw"})
    s = eligibility.add_key(s)
    s["exact_qty"] = s.kind.isin(["sold", "partial"])
    return s.sort_values("id", kind="stable").reset_index(drop=True)


def _keyed_listings(db, ids):
    """item_key.keyed's key columns (QK) of these listings."""
    import load
    import eligibility
    q = load.quotes_df(db, quality=True, ids=ids).rename(columns={"price": "price_raw"})
    gt = pd.read_sql_query("SELECT item_id, item_type FROM game_items", db)
    gt["item_id"] = pd.to_numeric(gt.item_id)
    q["item_type"] = q.item_id.map(gt.drop_duplicates("item_id").set_index("item_id").item_type)
    return eligibility.add_key(q)[QK]


def _chunk_rows(qs, ci):
    """The quote store's chunk ci as _quote_frame reads it (its readings left out since: _reopen), with scan_id and
    unread (outcome unreadable_next: export_fair.py ends such an offer at its reading)."""
    p = pd.read_pickle(os.path.join(quote_book.chunk_dir(), qs["chunks"][ci]))
    if ci in qs["drop"]:
        p = p[~p.scan_id.isin(qs["drop"][ci])]
    return _reading_rows(p)


def _reading_rows(p):
    ev = p[H.QE_COLS + ["scan_id"]].copy()
    ev["unread"] = (p.outcome.values == "unreadable_next")
    return ev.reset_index(drop=True)


def _quote_rows(db, ev, ids, perm):
    """(quotes rows, their keys' rows) of these readings."""
    qk = _keyed_listings(db, ev.listing_id.tolist())
    q, k = H._quote_frame(ev, qk, ids, perm, extra=("scan_id", "unread"))
    return q, k


def _qcode(quote_ids):
    """Each quote id ("<session>:<position>") as one number (session x 100000 + position)."""
    a = pd.Series(np.asarray(quote_ids, dtype=object)).str.split(":", n=1, expand=True)
    pos = a[1].astype(np.int64).values
    assert (pos < 100000).all()
    return a[0].astype(np.int64).values * 100000 + pos


def _last(code, t, lid):
    """Each quote's last reading's listing: (codes ascending, their listing ids, the reading's time)."""
    o = np.lexsort((t, code))
    code, t, lid = code[o], t[o], lid[o]
    k = np.r_[code[1:] != code[:-1], True]
    return code[k], lid[k], t[k]


def _last_add(last, ev):
    """last (as _last makes it) with readings ev (quote_id, t, listing_id) added."""
    c = _qcode(ev.quote_id.values)
    if last is None:
        return _last(c, ev.t.values.astype(float), ev.listing_id.values.astype(np.int64))
    return _last(np.r_[last[0], c], np.r_[last[2], ev.t.values.astype(float)],
                 np.r_[last[1], ev.listing_id.values.astype(np.int64)])


def _shard(item_id):
    return np.asarray(item_id, np.int64) % N_SHARDS


class _Keys:
    """Each key's first row of the whole build's (key, item_id, category, is_cash) rows (H._keys_frame: the sales
    first, then the readings): every row of a key carries the same item and, checked here, the same category and cash
    flag, so which of them is first doesn't matter; a key seen with two is refused (the whole build's order would decide)."""

    def __init__(self, rows=None):
        self.rows = {} if rows is None else rows     # key -> (item_id, category, is_cash, from a sale)

    def add(self, k, sale):
        for key, iid, cat, cash in zip(k.key.tolist(), k.item_id.tolist(), k.category.tolist(), k.is_cash.tolist()):
            was = self.rows.get(key)
            cash = None if cash != cash else cash
            if was is None:
                self.rows[key] = (iid, cat, cash, sale)
            elif (was[1], was[2]) != (cat, cash):
                raise RuntimeError(f"key {key}: rows with category / cash {was[1:3]} and {(cat, cash)}: the whole build's "
                                   "keys would depend on which comes first (research/fairprice/fair_store.py)")

    def frame(self, extra=None):
        k = _Keys(dict(self.rows))
        for part, sale in extra or ():
            k.add(part, sale)
        rows = sorted(k.rows.items(), key=lambda kv: (not kv[1][3],))   # (sales first, as _keys_frame's concat)
        k1 = pd.DataFrame({"key": [r[0] for r in rows], "item_id": [r[1][0] for r in rows],
                           "category": [r[1][1] for r in rows], "is_cash": [r[1][2] for r in rows]})
        k1["is_cash"] = k1.is_cash.astype(float)
        return H._keys_frame(k1)


# (columns the harness's tables carry that export_fair.py never reads: not stored, owner 2026-11-24 "remove all the excess")
UNREAD = ["seen", "category", "is_cash", "segment", "main_delta", "qty_bundles", "shop_session", "liftable"]


def _write_pieces(df, what, tag, pieces, sub=""):
    """df's rows, by group, as new files [<sub>/]<group>-<tag>-<what>.pkl (without the UNREAD columns)."""
    if not len(df):
        return
    df = df.drop(columns=UNREAD, errors="ignore")
    sh = _shard(df.item_id.values)
    for g in np.unique(sh).tolist():
        name = os.path.join(sub, f"{g:02d}-{tag}-{what}.pkl")
        df[sh == g].reset_index(drop=True).to_pickle(os.path.join(DIR, name))
        pieces.setdefault(g, []).append(name)


def _read_piece(name, qs):
    p = pd.read_pickle(os.path.join(DIR, name))
    if "_c" in p and qs["drop"]:   # (readings the quote store built again since: _reopen)
        out = np.zeros(len(p), bool)
        for c, scans in qs["drop"].items():
            out |= (p._c.values == c) & np.isin(p.scan_id.values, scans)
        if out.any():
            p = p[~out]
    return p


def _merge(g, idx, qs):
    """A group's files as one (sales and quotes each), when it has many."""
    names = idx["pieces"].get(g, [])
    if len(names) <= MERGE_PIECES:
        return
    tag = time.time_ns()
    new = []
    for what in ("sales", "quotes"):
        mine = [n for n in names if n.endswith(f"-{what}.pkl")]
        if mine:
            df = pd.concat([pd.read_pickle(os.path.join(DIR, n)) for n in mine], ignore_index=True)
            name = f"{g:02d}-{tag}-{what}.pkl"
            df.to_pickle(os.path.join(DIR, name))
            new.append(name)
    idx["pieces"][g] = new


def _save(idx):
    tmp = f"{INDEX}.tmp{os.getpid()}"
    with open(tmp, "wb") as fh:
        pickle.dump(idx, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, INDEX)


def _cleanup(idx):
    keep = {n for v in idx["pieces"].values() for n in v} | {os.path.basename(INDEX)}
    for name in os.listdir(DIR):
        if name not in keep and not name.startswith(os.path.basename(INDEX) + ".tmp") and \
                os.path.isfile(os.path.join(DIR, name)):
            os.remove(os.path.join(DIR, name))


class Live:
    """What update() returns: the whole keys table; each group's files, frozen and live (the live rows are written by
    group too: a forked worker reading the parent's rows copies the memory pages they're on, ~300 MB a worker,
    2026-11-23); the quote store's index (its drops, read with the frozen rows); each quote's last reading's listing,
    over every reading of it (q2l)."""

    def __init__(self, keys, qs, pieces, last, n_sales, n_quotes, empty, perm):
        self.keys, self.qs, self.pieces, self.last, self.perm = keys, qs, pieces, last, perm   # (perm: H.permanent_items)
        self.n_sales, self.n_quotes, self.empty = n_sales, n_quotes, empty   # (empty: the two tables' columns)

    def q2l(self, quote_ids):
        """Each quote's last reading's listing (as quote_book's table, drop_duplicates(keep="last")): over every
        reading of it, whatever item each was read as (50 quotes on 2026-11-23 had readings of two items)."""
        code, lid, _ = self.last
        c = _qcode(quote_ids)
        i = np.searchsorted(code, c)
        assert (code[np.minimum(i, len(code) - 1)] == c).all()
        return pd.Series(lid[i], index=np.asarray(quote_ids, dtype=object))


def update(log=print):
    """The store brought up to this snapshot (the quote store's new chunks and the sales now before the cut frozen), and
    the live rows. Returns a Live."""
    t0 = time.time()
    H.check_quote_events()
    qs = quote_book._read_store()
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    try:
        perm = H.permanent_items()   # (export_fair.py reads it back: Live.perm)
        ids = H.same_item_ids(counts=H.name_id_counts(db))
        dup = sorted(int(i) for i in mm_paths.duplicate_sales(mm_paths.DB))
        if len(dup) != H.N_DOUBLE_COUNT:
            H._alert("double_count", f"{len(dup)} sale(s) counted twice (expected {H.N_DOUBLE_COUNT}): {dup}; dropped")
        idx = None
        if os.path.exists(INDEX):
            with open(INDEX, "rb") as fh:
                idx = pickle.load(fh)
        why = None
        if idx is None:
            why = "no store yet"
        elif idx["sig"] != _sig():
            why = "made otherwise"
        elif idx["chunks"] != qs["chunks"][:len(idx["chunks"])]:
            why = "the quote events were built whole again"
        elif idx["ids"] != ids:
            why = f"the screen-era ids moved ({idx['ids']} -> {ids})"
        elif idx["dup"] != dup:
            why = "other double-counted sales"
        elif _sales_fp(db, idx["sales_cut"]) != idx["sales_fp"]:
            why = "a sale before the cut changed (or the game's items)"
        if why is not None:
            log(f"fair store: made again ({why})")
            os.makedirs(DIR, exist_ok=True)
            idx = {"sig": _sig(), "chunks": [], "sales_cut": None, "sales_fp": None, "ids": ids, "dup": dup,
                   "keys": {}, "pieces": {}, "last": None}
        keys = _Keys(idx["keys"])
        tag = time.time_ns()
        n_q = n_s = 0
        # the quote store's chunks not taken yet, one at a time
        for ci in range(len(idx["chunks"]), len(qs["chunks"])):
            rows = _chunk_rows(qs, ci)
            idx["last"] = _last_add(idx["last"], rows)   # (every reading: also those of no item, or another group's)
            q, k = _quote_rows(db, rows, ids, perm)
            del rows
            q["_c"] = np.int32(ci)
            keys.add(k, False)
            _write_pieces(q, "quotes", f"{tag}{ci}", idx["pieces"])
            idx["chunks"].append(qs["chunks"][ci])
            n_q += len(q)
            del q, k
        # the sales now before the cut, a day at a time
        cut = H.T_END - SALES_OVERLAP_H / 24
        lo = idx["sales_cut"]
        if lo is None or cut > lo:
            first = db.execute("SELECT MIN(julianday(seen_at)) FROM sales").fetchone()[0] if lo is None else lo
            a = first
            while first is not None and a < cut:
                b = min(cut, a + 1.0)
                s = _keyed_sales(db, since=None if lo is None and a == first else a, until=b)
                sf, k = H._sales_frame(s, ids, perm, dup)
                keys.add(k, True)
                _write_pieces(sf, "sales", f"{tag}{int(a * 100)}", idx["pieces"])
                n_s += len(sf)
                a = b
            idx["sales_cut"], idx["sales_fp"] = cut, _sales_fp(db, cut)
        idx["keys"] = keys.rows
        for g in list(idx["pieces"]):
            _merge(g, idx, qs)
        _save(idx)
        _cleanup(idx)
        # the live rows
        live = _reading_rows(pd.read_pickle(os.path.join(quote_book.chunk_dir(), qs["live"])))
        last = _last_add(idx["last"], live)
        lq, lk = _quote_rows(db, live, ids, perm)
        del live
        s = _keyed_sales(db, since=idx["sales_cut"])
        ls, sk = H._sales_frame(s, ids, perm, dup)
        del s
        kf = keys.frame([(sk, True), (lk, False)])
        pieces = {g: list(v) for g, v in idx["pieces"].items()}
        os.makedirs(os.path.join(DIR, "live"), exist_ok=True)
        for name in os.listdir(os.path.join(DIR, "live")):
            os.remove(os.path.join(DIR, "live", name))
        _write_pieces(ls, "sales", "live", pieces, sub="live")
        _write_pieces(lq.assign(_c=np.int32(-1)), "quotes", "live", pieces, sub="live")
        n_ls, n_lq, empty = len(ls), len(lq), (ls.iloc[:0].drop(columns=UNREAD, errors="ignore"),
                                               lq.iloc[:0].drop(columns=UNREAD, errors="ignore").assign(_c=np.int32(-1)))
        del ls, lq
        log(f"fair store: {n_q:,} readings and {n_s:,} sales frozen now; live {n_lq:,} readings, {n_ls:,} sales "
            f"({time.time() - t0:.0f} s)")
        return Live(kf, qs, pieces, last, n_ls, n_lq, empty, perm)
    finally:
        db.close()


def group(live, g):
    """Group g's whole sales and quotes tables (as _build's, with the quotes' unread and scan_id columns)."""
    s = [_read_piece(n, live.qs) for n in live.pieces.get(g, []) if n.endswith("-sales.pkl")]
    q = [_read_piece(n, live.qs) for n in live.pieces.get(g, []) if n.endswith("-quotes.pkl")]
    sales = pd.concat(s or [live.empty[0]], ignore_index=True).sort_values(["t_known", "sale_id"]).reset_index(drop=True)
    quotes = pd.concat(q or [live.empty[1]], ignore_index=True).sort_values(["t", "obs_id"]).reset_index(drop=True)
    return sales, quotes.drop(columns=["_c"])
