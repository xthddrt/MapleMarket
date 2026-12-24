"""Our buy level's whole history, of every item and equipment variant we buy, kept up by the 15-minute refresh (owner,
2026-12-15: "green line should span for all items and variants and fair tab across its entire history not just 7 days";
"include the updating of this buy line with each 15 min refresh ... as computationally efficient as possible to not slow
down the refresh"; "anytime this buy order logic updates we have to update our refresh with it too (no backfill unless i
say so but atleast going forward)").
A line is buy_level.replay's points. Once, every line was worked out from its first sale by the rules of that day (make);
since then each update only goes on from its end, by the rules of the moment: the rules are pricing.py's and equip_feed.py's
own functions, so a change of them is in the next update by itself, and the past stays as it was drawn. The whole past
again by today's rules: --again, on the owner's word only.
buy_level.db, beside the database; nothing else reads it and nothing in it is a rule:
  lv, at, old   each line: its newest points and the replay's state at its end (lv), what it has read and when it is to be
                looked at next (at), its older points (old). Only a thing that could ever be bought has one (worth);
                few: the sales of the others, how many and the dearest
  li, sa        every offer and sale packed by item, by the 100,000 listings (or sales) they came in with: in the database
                one busy item's offers are spread over 7 GB (the Blue Sauna Robe's week took two minutes to read)

    python level_store.py --db central.db --store buy_level.db --ops ops.db --state sales_fair.db --feed feed_cl.json [--rest 0.5] [--again]
Run by the server after each refresh, in a process of its own at low priority (central_server.levels_loop): the refresh
doesn't wait for it. Standard library only."""
import argparse
import bisect
import collections
import fcntl
import hashlib
import json
import math
import os
import pickle
import sqlite3
import sys
import time
import zlib

import buy_level as B
import equip_feed as EF
import fair_formula as F
import low_offers
import own_sales
import pricing as P
import trade_items

CHUNK = 100_000    # listings (and sales) packed at a time
VERSION = "1"      # the packed rows' shape: another one fills the file anew
FLOOR = "floor"    # the key of the NX pieces' least fair (the palette coupon's / 5), a line like the others
NEW_MOST = 300     # points in a line's newest part before they join the older ones
STATE = "1"        # the replay state's shape (buy_level.Item, Copy): another one is worked out again from the first sale, the
#                    points drawn so far staying as they are
# Once (meta "late"): the lines of every item our ledgers' old sales came into on 2026-12-16 at 07:21 CST (own_sales.py, 3,290
# at once), worked out again from there on: each had been put last, as if just sold, and not at its own time, so an old price
# bent the line (the name tag ring's, 4.8M for 7.5M). The points before it stay.
LATE = 1797427260000
# Once (meta "thin"): the lines of the equipment copies of 1 or 2 identical sales, bought at 1/3 or 2/3 of the bid since
# buy_level.SHARE_FROM (OWNER_DECISIONS 302, 2026-12-19; 3 sales were needed before, so they had none: "few"), made from
# their first sale like any new line, the rule of its time at each moment (no level under 3 sales before it), so the
# Variants tab draws their fair and bid lines (owner: "for bid line and fair line we should show them both for equipment
# variants now that we are trading them if they even have 1 sale identical"). THIN_S: the seconds of it an update, the
# rest at the next (the next update doesn't wait on this one)
THIN_S = 300
# Once (meta "held"): the lines of the owner's 3 held items (trade_items.held_key: the ring, the scepter, the Work Gloves copy),
# drawn by their hold rule (buy_level.held_level, why "held") from 2026-12-19 12:09 UTC on, worked out again from their first
# "held" point by the formula, as any item's line: the line is the formula's for every item, the held ones too (owner,
# 2026-12-21: "lets just keep the buy trigger line to be the generalized logic we have for all items. which is the formula.
# so even the held items list will show that line", then "so redraw the lines for the 3 held items"). The points before
# stay (the formula's already)
HERE = os.path.dirname(os.path.abspath(__file__))
RULES = ("pricing.py", "equip_feed.py", "fair_formula.py", "low_offers.py", "trade_items.py", "buy_level.py")
SCHEMA = """CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS li (item INTEGER, upto INTEGER, b BLOB);
CREATE INDEX IF NOT EXISTS li_item ON li(item, upto);
CREATE TABLE IF NOT EXISTS sa (item INTEGER, upto INTEGER, b BLOB);
CREATE INDEX IF NOT EXISTS sa_item ON sa(item, upto);
CREATE TABLE IF NOT EXISTS lv (key TEXT PRIMARY KEY, shape TEXT, state BLOB, new TEXT);
CREATE TABLE IF NOT EXISTS at (key TEXT PRIMARY KEY, item INTEGER, li INTEGER, sa INTEGER, od INTEGER, made INTEGER, look INTEGER);
CREATE TABLE IF NOT EXISTS old (key TEXT PRIMARY KEY, pts BLOB);
CREATE TABLE IF NOT EXISTS few (key TEXT PRIMARY KEY, n INTEGER, top REAL);"""
LISTINGS = """SELECT l.id, l.scan_id, l.item_id, l.price, l.bundle_size, l.sold, l.stats, l.expires_at IS NOT NULL,
 l.listed_quantity IS NOT NULL, l.serial, julianday(c.scanned_at), c.seller, c.seller_id, c.shop_id
 FROM listings l CROSS JOIN scans c ON c.id = l.scan_id WHERE """
SALES = """SELECT x.id, x.item_id, x.unit_price, x.bundle_size, julianday(x.seen_at), c.seller, c.seller_id, c.shop_id, l.position,
 l.serial, l.stats, l.expires_at IS NOT NULL FROM sales x CROSS JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id
 WHERE x.quantity IS NOT NULL AND """


def _ms(jd):
    return None if jd is None else int(round((jd - 2440587.5) * B.DAY))


def open_store(path):
    s = sqlite3.connect(path, timeout=60, isolation_level=None)
    s.executescript("PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;" + SCHEMA)
    return s


def meta(s, k, d=None):
    r = s.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return json.loads(r[0]) if r else d


def set_meta(s, k, v):
    s.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, json.dumps(v)))


# ---------- packing ----------
class Packer:
    """Rows of one chunk by item. An offer: [id, scan, price, bundle, sold | expiring x 2 | lasting x 4, serial key, copy];
    a sale: [id, t, price, bundle, seller, slot, serial key, copy, expiring]; "sc": the scans [id, t, seller id, seller,
    first read of its shop's opening], "st": the copies [copy key, one of its stats texts] (both by place)."""

    def __init__(self, db):
        self.db, self.by, self.first = db, {}, {}
        self.equip = {int(i) for (i,) in db.execute("SELECT item_id FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) != 1 "
                                                    "AND item_id IS NOT NULL")}
        self.ck = {}

    def _item(self, item):
        e = self.by.get(item)
        if e is None:
            e = self.by[item] = {"sc": [], "st": [], "r": [], "_sc": {}, "_st": {}}
        return e

    def _copy(self, e, item, stats):
        """The place of the copy of these stats (None: not equipment, or no key)."""
        if item not in self.equip or not stats:
            return None
        if stats not in self.ck:
            if len(self.ck) > 50_000:
                self.ck.clear()
            self.ck[stats] = EF.copy_key(stats)
        ck = self.ck[stats]
        if ck is None:
            return None
        if ck not in e["_st"]:
            e["_st"][ck] = len(e["st"])
            e["st"].append([ck, stats])
        return e["_st"][ck]

    def _first(self, scan, sid, shop):
        if sid is None or shop is None:
            return True
        if (sid, shop) not in self.first:
            if len(self.first) > 200_000:
                self.first.clear()
            self.first[(sid, shop)] = self.db.execute("SELECT MIN(id) FROM scans WHERE seller_id = ? AND shop_id = ?", (sid, shop)).fetchone()[0]
        return self.first[(sid, shop)] == scan

    def offer(self, rid, scan, item, price, bundle, sold, stats, exp, lasting, serial, jd, seller, sid, shop):
        if item is None or jd is None or not price:
            return
        e = self._item(int(item))
        if scan not in e["_sc"]:
            e["_sc"][scan] = len(e["sc"])
            e["sc"].append([scan, _ms(jd), sid, seller, int(self._first(scan, sid, shop))])
        eq = int(item) in self.equip
        e["r"].append([rid, e["_sc"][scan], price, bundle, (1 if sold else 0) | (2 if exp else 0) | (4 if lasting else 0),
                       EF.serial_key(serial) if eq else None, self._copy(e, int(item), stats)])

    def sale(self, rid, item, price, bundle, jd, seller, sid, shop, pos, serial, stats, exp):
        if item is None or jd is None or not price:
            return
        e = self._item(int(item))
        eq = int(item) in self.equip
        e["r"].append([rid, _ms(jd), price, bundle, seller, f"{sid}|{shop}|{pos}" if None not in (sid, shop, pos) else None,
                       EF.serial_key(serial) if eq else None, self._copy(e, int(item), stats), int(bool(exp))])

    def out(self):
        """[(item, its rows)] so far, and none held after."""
        by, self.by = self.by, {}
        return [(i, {k: e[k] for k in ("sc", "st", "r")}) for i, e in by.items()]


def pack(e):
    return zlib.compress(json.dumps(e, separators=(",", ":")).encode(), 6)


def unpack(b):
    return json.loads(zlib.decompress(b))


# ---------- filling ----------
def sale_ref(db, sid):
    r = db.execute("SELECT scan_id, listing_id FROM sales WHERE id = ?", (sid,)).fetchone()
    return list(r) if r else None


def fill(db, s, rest=0.0, log=print, most=None):
    """Every whole CHUNK of new listings and sales into the store (the first time all there are); rest: seconds slept for
    each second worked (the server's two processors answer the orders); most: chunks at most (a test's)."""
    if meta(s, "version") != VERSION:
        s.executescript("DELETE FROM li; DELETE FROM sa; DELETE FROM meta;")
        set_meta(s, "version", VERSION)
    k, n = Packer(db), 0
    for tab, add, sql in (("sales", "sale", SALES + "x.id > ? AND x.id <= ? ORDER BY x.id"), ("listings", "offer", LISTINGS + "l.id > ? AND l.id <= ? ORDER BY l.id")):
        t2 = {"sales": "sa", "listings": "li"}[tab]
        top = tops(db)[tab == "sales"]
        last = meta(s, t2, 0) or (db.execute(f"SELECT MIN(id) FROM {tab}").fetchone()[0] or 1) - 1
        while top - last >= CHUNK and (most is None or n < most):
            t0, upto = time.time(), last + CHUNK
            for r in db.execute(sql, (last, upto)):
                getattr(k, add)(*r)
            rows = [(i, upto, pack(e)) for i, e in k.out()]
            s.execute("BEGIN IMMEDIATE")
            s.executemany(f"INSERT INTO {t2} VALUES (?, ?, ?)", rows)
            set_meta(s, t2, upto)
            s.execute("COMMIT")
            last, n = upto, n + 1
            log(f"{tab} to {upto:,} of {top:,}: {len(rows):,} items in {time.time() - t0:.1f} s")
            time.sleep(rest * (time.time() - t0))
        set_meta(s, t2 + "_top", top)
        if top - last < CHUNK:
            set_meta(s, t2 + "_ready", True)
            if not meta(s, t2):
                set_meta(s, t2, last)


def renumbered(db, s, log=print):
    """The sales numbered again on the server (research/lean/sales_fair.anchor): the packed ones out, to be read again, and
    the lines go on from the same sale under its number now."""
    last, ref = meta(s, "b_sa"), meta(s, "b_ref")
    if ref is None or sale_ref(db, last) == ref:
        return
    now = (db.execute("SELECT MAX(id) FROM sales WHERE scan_id = ? AND listing_id IS ?", ref).fetchone()[0]
           or db.execute("SELECT MAX(id) FROM sales WHERE scan_id <= ?", (ref[0],)).fetchone()[0] or 0)
    s.execute("BEGIN IMMEDIATE")
    s.execute("DELETE FROM sa")
    s.execute("UPDATE at SET sa = ?", (now,))
    for k, v in (("sa", 0), ("sa_ready", False), ("b_sa", now), ("b_ref", sale_ref(db, now))):
        set_meta(s, k, v)
    s.execute("COMMIT")
    log(f"the sales were numbered again: {last:,} is {now:,} now")


def rules_now():
    """The buy rules as they are: their files' own text and the buy line's switch, hashed (meta "rules": when each came into
    the lines)."""
    h = hashlib.sha1(b"line on" if B.LINE_ON else b"line off")
    for f in RULES:
        with open(os.path.join(HERE, f), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:12]


# ---------- a thing's events ----------
def same_ids(db, iid):
    """(the item's name, every id whose sales and quotes count for it: the NX ids of one name, category and period,
    research/lean/sales_fair.same_item), or None: no such item."""
    r = db.execute("SELECT name, category, is_cash, nx_period_days FROM game_items WHERE item_id = ?", (iid,)).fetchone()
    if r is None:
        return None
    name, cat, cash, days = r
    if not cash:
        return name, {iid}
    return name, {iid} | {int(i) for (i,) in db.execute(
        "SELECT item_id FROM game_items WHERE is_cash = 1 AND name = ? AND category IS ? AND nx_period_days IS ?", (name, cat, days))}


def rows_of(db, s, tab, name, ids, after, upto):
    """[(item, its packed rows)] of the ids' offers (tab "li") or sales ("sa") with an id in (after, upto]: the store's, and
    the newest from the database (by the item's name, its index)."""
    out = [(int(i), unpack(b)) for i, b in s.execute(
        f"SELECT item, b FROM {tab} WHERE item IN ({','.join('?' * len(ids))}) AND upto > ? ORDER BY upto", (*ids, after))]
    k, since = Packer(db), max(after, meta(s, tab, 0))
    sql, add = (LISTINGS + "l.item_name = ? AND l.id > ? AND l.id <= ? ORDER BY l.id", k.offer) if tab == "li" else (
        SALES + "x.item_name = ? AND +x.id > ? AND x.id <= ? ORDER BY x.id", k.sale)
    for r in db.execute(sql, (name, since, upto)):
        if r[2 if tab == "li" else 1] in ids:
            add(*r)
    return out + k.out()


def sales_of(packed, ck, perm, after=0):
    """([(t, 0, "sale", price each, seller, serial, slot)], the copies sold as another one [(t, serial)])."""
    out, other = [], []
    for item, e in packed:
        for rid, t, price, bundle, seller, slot, sk, c, exp in e["r"]:
            if rid <= after or (exp and item in perm):
                continue
            if ck is not None and (c is None or e["st"][c][0] != ck):
                if sk:
                    other.append((t, sk))
                continue
            pe = low_offers.price_each(item, price, bundle)
            if pe is not None:
                out.append((t, 0, "sale", pe, seller, sk, slot))
    return out, other


def offers_of(packed, iid, ck, perm, after=0):
    """([quotes and reads], the copies offered as another one [(t, serial)]): a quote is the first read of a shop's opening, ours
    as anyone's (OWNER_DECISIONS 251)."""
    out, other = [], []
    for item, e in packed:
        reads = {}
        for rid, sc, price, bundle, f, sk, c in e["r"]:
            if rid <= after or (f & 2 and item in perm):
                continue
            t = e["sc"][sc][1]
            if ck is not None and (c is None or e["st"][c][0] != ck):
                if sk and not f & 1:
                    other.append((t, sk))
                continue
            pe = low_offers.price_each(item, price, bundle)
            _, _, _, who, first = e["sc"][sc]
            if first and not f & 1 and pe is not None:
                out.append((t, 1, "quote", rid, math.log10(pe), sk, pe, int(F.ours(who))))
            if item == iid:   # (the hour's offers go by the id; the two medians by the item)
                reads.setdefault(sc, []).append({"item_id": iid, "price": price, "bundle_size": bundle, "sold": f & 1, "stats": e["st"][c][1] if ck is not None else None,
                                                 "expires_at": 1 if f & 2 else None, "listed_quantity": 1 if f & 4 else None, "pe": pe, "sk": sk})
        out += [(e["sc"][sc][1], 2, "read", e["sc"][sc][2], e["sc"][sc][3], rows) for sc, rows in reads.items()]
    return out, other


def history(db, s, perm, iid, ck):
    """One equipment copy's whole past for the Variants tab (owner, 2026-12-15: "when i try to click full history or 30
    days the window doesn't actually widen"): ([(t, price each, seller, serial key)] its sales, [(t, price each, ours)] the
    quotes), from the packed rows and the newest of the database; None: no such item."""
    got = same_ids(db, iid)
    if got is None:
        return None
    (name, ids), top = got, tops(db)
    sales, _ = sales_of(rows_of(db, s, "sa", name, ids, 0, top[1]), ck, perm)
    quotes, _ = offers_of(rows_of(db, s, "li", name, ids, 0, top[0]), iid, ck, perm)
    return (sorted(((t, pe, seller, sk) for t, _, _, pe, seller, sk, _ in sales), key=lambda r: r[:2]),   # (a serial or seller may be None)
            sorted((e[0], e[6], e[7]) for e in quotes if e[2] == "quote"))


def lifetime(db, s, perm, was=None, step=20_000):
    """{"item id|copy key": the mesos of every sale of that equipment copy, the chart's sales (sales_of's rules)} for the
    Variants tab (owner, 2026-12-15: "a column which is total lifetime mesos. not just 7days"): the packed sales (~2 s) and
    the newest of the database, `step` at a time (~3,000 a second on the server's disk: 74,000 took 25 s). was: the last
    call's {} (kept up to date here): only the sales since are read while no chunk was packed since."""
    sa, top = meta(s, "sa", 0), tops(db)[1]
    was = {} if was is None else was

    def add(out, packed):
        for item, e in packed:
            for _, _, price, bundle, _, _, _, c, exp in e["r"]:
                pe = c is not None and not (exp and item in perm) and low_offers.price_each(item, price, bundle)
                if pe:
                    out[f"{item}|{e['st'][c][0]}"] += pe
        return out
    if (was.get("sa"), was.get("perm")) != (sa, perm):   # (kept only once whole: an error halfway reads it all again)
        out = add(collections.Counter(), ((i, unpack(b)) for i, b in s.execute("SELECT item, b FROM sa WHERE upto <= ?", (sa,))))
        was.update(sa=sa, perm=perm, to=sa, out=out)   # (upto <= sa: a chunk packed since, its sales are read below)
    k = Packer(db)
    for lo in range(was["to"], top, step):
        for r in db.execute(SALES + "x.id > ? AND x.id <= ?", (lo, min(lo + step, top))):
            k.sale(*r)
        was["out"].update(add(collections.Counter(), k.out()))   # (a step's whole or nothing)
        was["to"] = min(lo + step, top)
    return was["out"]


def orders_of(ops, iid, after):
    """(our buy orders of the item after that order's id: [(t, 3, "order", seller, price each, serial)], the newest's id)."""
    if not ops:
        return [], after
    try:
        rows = ops.execute("SELECT id, julianday(created_at), seller, price, bundle_size, serial FROM buy_orders WHERE item_id = ? AND id > ?", (iid, after)).fetchall()
    except sqlite3.Error:
        return [], after
    return ([(_ms(jd), 3, "order", seller, low_offers.price_each(iid, price, bundle), EF.serial_key(serial)) for _, jd, seller, price, bundle, serial in rows if jd is not None],
            max([r[0] for r in rows], default=after))


# ---------- a line ----------
class Floor(B.Item):
    """The least fair of an NX piece as a line: the palette coupon's fair by step 1 / 5 (research/lean/feed.nx_floor)."""

    def level(self, t, seller_id=None, seller=None):
        r = self.row(t)
        return {"pay": r["fair"] / 5 if r else 0.0, "why": "cap", "on": None, "chance": None}

    def read(self, t, seller_id, seller, rows):
        pass


def tops(db):
    return tuple(db.execute(f"SELECT MAX(id) FROM {t}").fetchone()[0] or 0 for t in ("listings", "sales"))


def last_order(ops):
    return ops and ops.execute("SELECT MAX(id) FROM buy_orders").fetchone()[0] or 0


class Batch:
    """The offers, sales and orders that came in after the last update, by item: read once for all the lines."""

    def __init__(self, db, s, ops):
        self.li0, self.sa0, self.od0 = (meta(s, k) for k in ("b_li", "b_sa", "b_od"))
        (self.li, self.sa), self.od = tops(db), last_order(ops)
        k = Packer(db)
        for r in db.execute(LISTINGS + "l.id > ? AND l.id <= ? ORDER BY l.id", (self.li0, self.li)):
            k.offer(*r)
        self.offers = dict(k.out())
        for r in db.execute(SALES + "x.id > ? AND x.id <= ? ORDER BY x.id", (self.sa0, self.sa)):
            k.sale(*r)
        self.sales = dict(k.out())
        self.ordered = {i for (i,) in ops.execute("SELECT DISTINCT item_id FROM buy_orders WHERE id > ?", (self.od0,))} if ops else set()
        self.items = set(self.offers) | set(self.sales) | self.ordered


class Items:
    """What the things are, asked once each: the items we don't buy, the game's table, the items listed to last (the
    refresh's "perm"), each item's row of the live feed."""

    def __init__(self, db, st, rows):
        self.db, self.rows, self.kept = db, rows, {}
        self.buy = set(trade_items.buy_ids(db))
        try:
            self.buy -= {int(i) for i, u in db.execute("SELECT item_id, MAX(untradable) FROM nx_trade_reads GROUP BY item_id") if u}
        except sqlite3.Error:
            pass
        self._own = None
        self.perm = set(json.loads((st.execute("SELECT v FROM meta WHERE k = 'perm'").fetchone() or ("[]",))[0])) if st else set()

    def own(self):
        """The listings that are our own stores' offers, asked once: for the lines saved before a quote said so."""
        if self._own is None:
            self._own = {rid for rid, _, _ in own_sales.offers(self.db, F.OURS)}
        return self._own

    def get(self, iid):
        """{"iid", "equip", "never" (we don't buy it), "kind", "info" (buy_level.Item's), "name", "ids", "piece" (an NX piece
        with a least fair)}, or None: no such item."""
        if iid in self.kept:
            return self.kept[iid]
        g, t = self.db.execute("SELECT category, is_cash FROM game_items WHERE item_id = ?", (iid,)).fetchone(), None
        if g is not None:
            equip, kind = g[0] == "Equip" and not g[1], P.fair_kind(iid, *g)
            name, ids = same_ids(self.db, iid)
            t = {"iid": iid, "equip": equip, "never": iid in EF.excluded() if equip else iid not in self.buy, "kind": kind, "name": name, "ids": ids,
                 "info": {"item_id": iid, "group": trade_items.item_group(iid, *g), "fair_kind": kind, "first_seen_ms": (self.rows.get(iid) or {}).get("first_seen_ms")},
                 "piece": not equip and bool(g[1]) and kind == "NX" and iid // 10000 not in trade_items.RECHARGE and iid != B.COUPON}
        self.kept[iid] = t
        return t


def worth(kind, n, top):
    """Whether a thing of n sales, the dearest at top each, could ever be bought: enough of them (the kind's "least": an
    equipment copy from 1 since OWNER_DECISIONS 302), and (a kind that goes by the lower of its two medians never pays more
    than its dearest sale would bring) one that leaves our profit."""
    return n >= P.KINDS[kind]["least"] and (P.KINDS[kind]["fair"] != "lower" or P.bid(kind, top, 1.0, fair=top) > 0)


def put(s, key, iid, m, at, pts, new, li, sa, od, until):
    """A line kept: pts its older points to add (None: none), new its newest. look: when it is to be worked on though nothing
    came in (its offers grow old, a new item's cut runs out); None: only when something does."""
    moves = at is not None and (at - m.last < m.memory or at < (m.i.get("first_seen_ms") or -math.inf) + P.NEW_CUT_END_H * B.HOUR)
    if pts:
        was = s.execute("SELECT pts FROM old WHERE key = ?", (key,)).fetchone()
        s.execute("INSERT OR REPLACE INTO old VALUES (?, ?)", (key, pack((unpack(was[0]) if was else []) + pts)))
    s.execute("INSERT OR REPLACE INTO lv VALUES (?, ?, ?, ?)", (key, STATE, zlib.compress(pickle.dumps((m, at)), 1), json.dumps(new, separators=(",", ":"))))
    s.execute("INSERT OR REPLACE INTO at VALUES (?, ?, ?, ?, ?, ?, ?)", (key, iid, li, sa, od, until, at if moves else None))


def key_of(iid, ck):
    return f"{iid}|{ck}" if ck is not None else str(iid)


def whole(db, s, ops, items, t, ck, until, floor, ps, pl, top, keep=None):
    """A line from the thing's first sale on, kept (a new thing's, or every one's once: make). ps, pl: its item's packed
    sales and offers; top: (the listing, the sale) they go up to; keep: (the points drawn already, until when)."""
    ev, other = sales_of(ps, ck, items.perm)
    o, other2 = offers_of(pl, t["iid"], ck, items.perm)
    ours, od = orders_of(ops, t["iid"], 0)
    held = {e[5] for e in o if e[2] == "quote"} | {r["sk"] for e in o if e[2] == "read" for r in e[5]}
    ev += o + ours + [(u, 2, "moved", sk) for u, sk in other + other2 if sk in held]
    ev.sort(key=lambda e: (e[0], e[1]))
    m = Floor(t["info"]) if floor is FLOOR else B.Copy(t["info"], ck) if ck is not None else B.Item(t["info"], floor)
    key = FLOOR if floor is FLOOR else key_of(t["iid"], ck)
    pts, at = B.replay(m, ev, until)
    if keep:   # (the level in force when they end, where it is another one, is a point of its own)
        then = [p for p in pts if p[0] <= keep[1]][-1:] if keep[0] else []
        pts = keep[0] + [[keep[1] + 1, *p[1:]] for p in then if p[1:3] != keep[0][-1][1:3]] + [p for p in pts if p[0] > keep[1]]
        s.execute("DELETE FROM old WHERE key = ?", (key,))
    put(s, key, t["iid"], m, at, pts[:-1], pts[-1:], *top, od, until)


def further(db, s, ops, items, key, t, ck, until, floor, new, rules=False):
    """A kept line from its end on to `until`, by the rules of now; rules: they are new, so it is looked at now though nothing
    came in."""
    li, sa, od, made, shape, state, kept = s.execute("SELECT at.li, at.sa, at.od, at.made, lv.shape, lv.state, lv.new FROM at JOIN lv ON lv.key = at.key "
                                                     "WHERE at.key = ?", (key,)).fetchone()
    if shape != STATE:
        return whole(db, s, ops, items, t, ck, until, floor, rows_of(db, s, "sa", t["name"], t["ids"], 0, new.sa),
                     rows_of(db, s, "li", t["name"], t["ids"], 0, new.li), (new.li, new.sa), (points(s, key), made))
    (m, at), kept = pickle.loads(zlib.decompress(state)), json.loads(kept)
    if m.g.two == 1 and m.g.q and F.our_count(until) > 1:   # (its quotes kept so far: which are ours; they count twice from here on)
        m.g.mark(items.own())
    ev, other = sales_of([(i, new.sales[i]) for i in t["ids"] if i in new.sales], ck, items.perm, sa)   # (after: one made after the batch before it ended)
    o, other2 = offers_of([(i, new.offers[i]) for i in t["ids"] if i in new.offers], t["iid"], ck, items.perm, li)
    ours, od = orders_of(ops, t["iid"], od) if t["iid"] in new.ordered else ([], max(od, new.od))
    m.i = t["info"]
    if floor is not FLOOR:
        m.floor = floor
    held = {e[5] for e in o if e[2] == "quote"} | {r["sk"] for e in o if e[2] == "read" for r in e[5]} | set(getattr(m, "asks", ()))
    ev += o + ours + [(u, 2, "moved", sk) for u, sk in other + other2 if sk in held]
    ev.sort(key=lambda e: (e[0], e[1]))
    if rules and at is not None:   # (from the last update on: before it the line stays as it was drawn)
        at = min(max(at, meta(s, "until", 0)), until - 1)
    kept, at = B.replay(m, ev, until, kept, at)
    full = len(kept) > NEW_MOST
    put(s, key, t["iid"], m, at, kept[:-1] if full else None, kept[-1:] if full else kept, *(max(a, b) for a, b in ((li, new.li), (sa, new.sa))), od, until)


def floor_of(db, s, ops, items, until, new=None):
    """at ms -> the least fair of an NX piece then (the line FLOOR, made or brought up to `until` first)."""
    t = items.get(B.COUPON)
    if t is None:
        return None
    if s.execute("SELECT 1 FROM at WHERE key = ?", (FLOOR,)).fetchone() is None:
        top = tops(db)
        whole(db, s, ops, items, t, None, until, FLOOR, rows_of(db, s, "sa", t["name"], t["ids"], 0, top[1]), rows_of(db, s, "li", t["name"], t["ids"], 0, top[0]), top)
    elif new is not None:
        further(db, s, ops, items, FLOOR, t, None, until, FLOOR, new)
    pts = points(s, FLOOR)
    ts = [p[0] for p in pts]
    return lambda u: pts[max(0, bisect.bisect_right(ts, u) - 1)][1] if ts else None


def make_item(db, s, ops, items, iid, until, floor, only=None, keep=None):
    """Every line of an item we buy that has none yet, from its first sale (only: that copy's); returns how many. keep: {key:
    (the points drawn already, until when)}, whole's."""
    t = items.get(iid)
    if t is None or t["never"]:
        return 0
    top = tops(db)
    ps = rows_of(db, s, "sa", t["name"], t["ids"], 0, top[1])
    n, pl = 0, None
    for ck, (count, dearest) in sold(ps, t, items.perm).items():
        key = key_of(iid, ck)
        if (only is not None and ck != only) or s.execute("SELECT 1 FROM at WHERE key = ?", (key,)).fetchone():
            continue
        if not worth(t["kind"], count, dearest):
            s.execute("INSERT OR REPLACE INTO few VALUES (?, ?, ?)", (key, count, dearest))
            continue
        if pl is None:
            pl = rows_of(db, s, "li", t["name"], t["ids"], 0, top[0])
            by = split(ps, pl) if t["equip"] and only is None else None
        whole(db, s, ops, items, t, ck, until, floor if t["piece"] else None, *(by(ck) if by else (ps, pl)), top, (keep or {}).get(key))
        s.execute("DELETE FROM few WHERE key = ?", (key,))
        n += 1
    return n


def sold(ps, t, perm, after=0):
    """{copy key (not equipment: None): (how many sales, the dearest's price each)} of an item's packed sales."""
    out = {}
    for item, e in ps:
        for r in e["r"]:
            pe = low_offers.price_each(item, r[2], r[3])
            if r[0] > after and pe is not None and not (r[8] and item in perm) and not (t["equip"] and r[7] is None):
                ck = e["st"][r[7]][0] if t["equip"] else None
                n, top = out.get(ck, (0, 0.0))
                out[ck] = (n + 1, max(top, pe))
    return out


def split(ps, pl):
    """ck -> (the sales, the offers) that copy's line needs of an item's: its own and those of the same serials."""
    cks, serials = collections.defaultdict(set), collections.defaultdict(set)   # serial -> its copies; copy -> its serials
    for rows, sk, c in ((ps, 6, 7), (pl, 5, 6)):
        for _, e in rows:
            for r in e["r"]:
                if r[sk] and r[c] is not None:
                    cks[r[sk]].add(e["st"][r[c]][0])
    for k, v in cks.items():
        if len(v) > 1:
            for ck in v:
                serials[ck].add(k)
    parts = []
    for rows, sk, c in ((ps, 6, 7), (pl, 5, 6)):
        out = []
        for item, e in rows:
            by, shared = collections.defaultdict(list), collections.defaultdict(list)
            for r in e["r"]:
                if r[c] is not None:
                    by[e["st"][r[c]][0]].append(r)
                if r[sk] and len(cks.get(r[sk], ())) > 1:
                    shared[r[sk]].append(r)
            out.append((item, e, by, shared, c))
        parts.append(out)

    def of(ck):
        res = []
        for out in parts:
            got = []
            for item, e, by, shared, c in out:
                rows = by.get(ck, []) + [r for k in serials.get(ck, ()) for r in shared.get(k, ()) if r[c] is None or e["st"][r[c]][0] != ck]
                if rows:
                    got.append((item, {"sc": e["sc"], "st": e["st"], "r": sorted(rows, key=lambda r: r[0])}))
            res.append(got)
        return res
    return of


# ---------- the update ----------
def late(db, s, ops, items, rest, log=print):
    """LATE's repair, an item at a time (meta "late": those still to do, so a stop goes on where it was)."""
    todo = meta(s, "late")
    if todo is None:
        ids = {int(i) for (i,) in db.execute("SELECT DISTINCT l.item_id FROM scans c CROSS JOIN listings l ON l.scan_id = c.id WHERE c.source = 'own'") if i}
        if B.COUPON in ids:   # (the NX pieces' least fair, no line of a page: the whole of it)
            s.execute("DELETE FROM at WHERE key = ?", (FLOOR,))
            s.execute("DELETE FROM old WHERE key = ?", (FLOOR,))
        have = {i for (i,) in s.execute("SELECT DISTINCT item FROM at WHERE key != ?", (FLOOR,))}
        todo = sorted(i for i in have if not (items.get(i) or {"never": True})["never"] and ids & items.get(i)["ids"])
        set_meta(s, "late", todo)
    if not todo:
        return
    t0, n, k, floor = time.time(), 0, len(todo), floor_of(db, s, ops, items, int(time.time() * 1000))
    while todo:
        t1, iid = time.time(), todo.pop()
        s.execute("BEGIN IMMEDIATE")
        try:
            was = s.execute("SELECT * FROM at WHERE item = ? AND key != ?", (iid, FLOOR)).fetchall()
            keep = {r[0]: ([p for p in points(s, r[0]) if p[0] < LATE], LATE - 1) for r in was}
            s.executemany("DELETE FROM at WHERE key = ?", [r[:1] for r in was])
            n += make_item(db, s, ops, items, iid, int(time.time() * 1000), floor, keep=keep)
            s.executemany("INSERT OR IGNORE INTO at VALUES (?, ?, ?, ?, ?, ?, ?)", was)   # (one not made again: as it was)
            set_meta(s, "late", todo)
            s.execute("COMMIT")
        except Exception as e:   # noqa: BLE001  (one item's: its lines stay as they were)
            s.execute("ROLLBACK")
            set_meta(s, "late", todo)
            log(f"{iid}: not worked out again: {type(e).__name__}: {e}")
        time.sleep(rest * (time.time() - t1))
    log(f"our ledgers' old sales at their own time: {n:,} lines of {k:,} items worked out again in {time.time() - t0:.0f} s")


def held(db, s, ops, items, rest, log=print):
    """The held items' lines again from their first "held" point on (meta "held": the items still to do, so a stop goes on
    where it was)."""
    todo = meta(s, "held")
    if todo is None:
        todo = sorted({i for k, i in s.execute("SELECT key, item FROM at WHERE key != ?", (FLOOR,)) if trade_items.held_key(i, k)})
        set_meta(s, "held", todo)
    if not todo:
        return
    t0, n, k, floor = time.time(), 0, len(todo), floor_of(db, s, ops, items, int(time.time() * 1000))
    while todo:
        t1, iid = time.time(), todo.pop()
        s.execute("BEGIN IMMEDIATE")
        try:
            was = s.execute("SELECT * FROM at WHERE item = ? AND key != ?", (iid, FLOOR)).fetchall()
            keep = {}
            for r in was:
                pts = points(s, r[0]) if trade_items.held_key(iid, r[0]) else None
                first = next((p[0] for p in pts or () if p[2] == "held"), None)
                if first is not None:
                    keep[r[0]] = ([p for p in pts if p[0] < first], first - 1)
            s.executemany("DELETE FROM at WHERE key = ?", [(key,) for key in keep])
            n += make_item(db, s, ops, items, iid, int(time.time() * 1000), floor, keep=keep) if keep else 0
            s.executemany("INSERT OR IGNORE INTO at VALUES (?, ?, ?, ?, ?, ?, ?)", was)   # (one not made again: as it was)
            set_meta(s, "held", todo)
            s.execute("COMMIT")
        except Exception as e:   # noqa: BLE001  (one item's: its lines stay as they were)
            s.execute("ROLLBACK")
            set_meta(s, "held", todo)
            log(f"{iid}: held lines not worked out again: {type(e).__name__}: {e}")
        time.sleep(rest * (time.time() - t1))
    log(f"the held items' lines by the formula: {n:,} lines of {k:,} items worked out again in {time.time() - t0:.0f} s")


def thin(db, s, ops, items, rest, log=print, most=THIN_S):
    """THIN's lines, an item at a time (meta "thin": those still to do, so a stop goes on where it was), for at most `most`
    seconds an update."""
    todo = meta(s, "thin")
    if todo is None:
        few = [(int(k.split("|", 1)[0]), n, top) for k, n, top in s.execute("SELECT key, n, top FROM few WHERE key LIKE '%|%'")]
        todo = sorted({i for i, n, top in few if not (items.get(i) or {"never": True})["never"] and items.get(i)["equip"]
                       and worth(items.get(i)["kind"], n, top)})
        set_meta(s, "thin", todo)
        log(f"{len(todo):,} items with copies of 1 or 2 identical sales to draw lines for (OWNER_DECISIONS 302)")
    if not todo:
        return
    t0, n, k, floor = time.time(), 0, len(todo), floor_of(db, s, ops, items, int(time.time() * 1000))
    while todo and time.time() - t0 < most:
        t1, iid = time.time(), todo.pop()
        s.execute("BEGIN IMMEDIATE")
        try:
            n += make_item(db, s, ops, items, iid, int(time.time() * 1000), floor)
            set_meta(s, "thin", todo)
            s.execute("COMMIT")
        except Exception as e:   # noqa: BLE001  (one item's: its copies wait for their next sale)
            s.execute("ROLLBACK")
            set_meta(s, "thin", todo)
            log(f"{iid}: thin lines not made: {type(e).__name__}: {e}")
        time.sleep(rest * (time.time() - t1))
    log(f"copies of 1 or 2 identical sales: {n:,} lines of {k - len(todo):,} items made in {time.time() - t0:.0f} s, {len(todo):,} items to go")


def make(db, s, ops, items, rest, log=print):
    """Every line there is, once (meta "todo": the items still to do, so a stop goes on where it was)."""
    todo = meta(s, "todo")
    if todo is None:
        li, sa = tops(db)   # (the first update after this one starts here: what came in while it ran is in no line twice)
        ids = {i for (i,) in s.execute("SELECT DISTINCT item FROM sa")} | {int(i) for (i,) in db.execute("SELECT DISTINCT item_id FROM sales WHERE id > ?", (meta(s, "sa", 0),)) if i}
        size = dict(s.execute("SELECT item, SUM(LENGTH(b)) FROM li GROUP BY item"))
        todo = sorted((i for i in ids if not (items.get(i) or {"never": True})["never"]), key=lambda i: size.get(i, 0))
        for k, v in (("b_li", li), ("b_sa", sa), ("b_od", last_order(ops)), ("b_ref", sale_ref(db, sa)), ("todo_all", len(todo)), ("todo", todo), ("late", []), ("thin", []), ("held", [])):
            set_meta(s, k, v)
        log(f"{len(todo):,} items to work out from their first sale")
    floor, n, t0 = floor_of(db, s, ops, items, int(time.time() * 1000)) if todo else None, 0, time.time()
    while todo:   # (the last first: the busiest)
        t1, iid = time.time(), todo.pop()
        s.execute("BEGIN IMMEDIATE")
        try:
            n += make_item(db, s, ops, items, iid, int(time.time() * 1000), floor)
        except Exception as e:   # noqa: BLE001  (one thing's: the others go on)
            log(f"{iid}: not made: {type(e).__name__}: {e}")
        set_meta(s, "todo", todo)
        s.execute("COMMIT")
        if len(todo) % 100 == 0:
            log(f"{n:,} lines, {len(todo):,} items to go, {time.time() - t0:.0f} s")
        time.sleep(rest * (time.time() - t1))


def advance(db, s, ops, items, rules=False, log=print):
    """What came in since the last update into the lines it is of, by the rules of now, all in one go or not at all; the lines
    whose offers grow old looked at (rules: they are new, so every line); a line made for each thing that can be bought since."""
    t0, until, new = time.time(), int(time.time() * 1000), Batch(db, s, ops)
    n, made, lines, cks = 0, 0, {}, {}
    floor = floor_of(db, s, ops, items, until, new)

    def came(t, iid, ck, live):
        """Whether something came in for this line (live: one with offers that count, which a copy seen with other stats
        since is out of: any of the item's)."""
        if not t["equip"] or live:
            return any(i in new.items for i in t["ids"])
        if iid not in cks:
            cks[iid] = {st[0] for x in (new.offers, new.sales) if iid in x for st in x[iid]["st"]}
        return ck in cks[iid] or iid in new.ordered

    for key, iid, look in s.execute("SELECT key, item, look FROM at").fetchall():
        t, ck = items.get(iid), key.partition("|")[2] or None
        lines.setdefault(iid, set()).add(ck)
        if key == FLOOR or t is None:
            continue
        if t["never"]:   # (not bought any more: no line from here on)
            pts = json.loads(s.execute("SELECT new FROM lv WHERE key = ?", (key,)).fetchone()[0]) if rules or any(i in new.items for i in t["ids"]) else None
            if pts and pts[-1][2] != "never":
                s.execute("UPDATE lv SET new = ? WHERE key = ?", (json.dumps(pts + [[until, 0, "never", None, None]], separators=(",", ":")), key))
            continue
        if rules or look is not None and look <= until or came(t, iid, ck, look is not None):
            try:
                further(db, s, ops, items, key, t, ck, until, floor if t["piece"] else None, new, rules)
                n += 1
            except Exception as e:   # noqa: BLE001  (one line's: the others go on)
                log(f"{key}: not gone on with: {type(e).__name__}: {e}")
    for iid in {j for i in new.sales for j in (items.get(i) or {"ids": ()})["ids"]}:
        t = items.get(iid)
        if t is None or t["never"]:
            continue
        for ck, (count, top) in sold([(i, new.sales[i]) for i in t["ids"] if i in new.sales], t, items.perm, new.sa0).items():
            if ck in lines.get(iid, ()):
                continue
            was = s.execute("SELECT n, top FROM few WHERE key = ?", (key_of(iid, ck),)).fetchone() or (0, 0.0)
            count, top = was[0] + count, max(was[1], top)
            if worth(t["kind"], count, top):
                made += make_item(db, s, ops, items, iid, until, floor, ck)
            else:
                s.execute("INSERT OR REPLACE INTO few VALUES (?, ?, ?)", (key_of(iid, ck), count, top))
    few = {k for (k,) in s.execute("SELECT key FROM few")}
    for iid in items.rows:   # (an NX item all of whose sales so far came under another id of its name: same_ids)
        if iid in items.buy and iid not in lines and str(iid) not in few and not items.get(iid)["equip"]:
            made += make_item(db, s, ops, items, iid, until, floor)
    s.execute("UPDATE at SET li = MAX(li, ?), sa = MAX(sa, ?), od = MAX(od, ?)", (new.li, new.sa, new.od))   # (those nothing came in for have read it too)
    for k, v in (("b_li", new.li), ("b_sa", new.sa), ("b_od", new.od), ("b_ref", sale_ref(db, new.sa)), ("until", until)):
        set_meta(s, k, v)
    log(f"{n:,} of {sum(map(len, lines.values())):,} lines gone on with, {made} new: {new.li - new.li0:,} listings, {new.sa - new.sa0:,} sales in {time.time() - t0:.1f} s")


def update(db, s, st, ops, rows, rest=0.0, log=print, again=False):
    """After each refresh. The first time (or again: the owner's word): the store filled and every line worked out."""
    if again:
        s.executescript("DELETE FROM lv; DELETE FROM at; DELETE FROM old; DELETE FROM few; DELETE FROM meta WHERE k IN ('todo', 'until', 'thin');")
    items, rules, was = Items(db, st, rows), rules_now(), meta(s, "rules", [])
    renumbered(db, s, log)
    if meta(s, "todo") is None or meta(s, "todo"):
        fill(db, s, rest, log)
        make(db, s, ops, items, rest, log)
    held(db, s, ops, items, rest, log)   # (before the lines go on: as one made whole, then gone on with by the rules of now)
    other = not was or was[-1][1] != rules
    s.execute("BEGIN IMMEDIATE")
    try:
        advance(db, s, ops, items, other, log)
        if other:
            set_meta(s, "rules", was + [[int(time.time() * 1000), rules]])
            log(f"the buy rules are {rules} from here on")
        s.execute("COMMIT")
    except BaseException:
        s.execute("ROLLBACK")
        raise
    fill(db, s, rest, log)
    late(db, s, ops, items, rest, log)
    thin(db, s, ops, items, rest, log)


# ---------- for the pages ----------
def points(s, key):
    """The whole line of a key, or None: it has none."""
    r = s.execute("SELECT lv.new, old.pts FROM lv LEFT JOIN old ON old.key = lv.key WHERE lv.key = ?", (key,)).fetchone()
    return r and (unpack(r[1]) if r[1] else []) + json.loads(r[0])


def progress(s):
    """None once every line has been made; else how far it is, in words."""
    if meta(s, "until"):
        return None
    li, top, todo, n = meta(s, "li", 0), meta(s, "li_top"), meta(s, "todo"), meta(s, "todo_all")
    return f"{100 * (n - len(todo)) / n:.0f}% of the items done" if todo is not None and n else f"reading the offers, {100 * li / top:.0f}%" if li and top else "just begun"


def main():
    a = argparse.ArgumentParser()
    for x in ("db", "store", "ops", "state", "feed"):
        a.add_argument("--" + x)
    a.add_argument("--rest", type=float, default=0.0, help="seconds slept for each second worked, while it all is made")
    a.add_argument("--again", action="store_true", help="the whole past again by today's rules: only when the owner says so")
    a = a.parse_args()
    ro = lambda p: sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=30) if p and os.path.exists(p) else None   # noqa: E731
    rows = {}
    if a.feed and os.path.exists(a.feed):
        with open(a.feed, encoding="utf-8") as fh:
            rows = {r["item_id"]: r for r in json.load(fh)["items"] if r.get("item_id") is not None}
    B.LINE_ON = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(a.db)), "low_line_on"))   # (central_server.LOW_LINE_ON)
    with open(a.store + ".lock", "w") as lock:   # (one at a time)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("another update is running")
        update(ro(a.db), open_store(a.store), ro(a.state), ro(a.ops), rows, a.rest, lambda m: print(time.strftime("%H:%M:%S"), m, flush=True), a.again)


if __name__ == "__main__":
    main()
