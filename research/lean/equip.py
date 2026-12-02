"""The equipment step, kept up from where the last refresh left it: what research/optimize/export_equip_deviation.py
makes in one pass over the whole snapshot (the Equipment deviation tab, the buyer's price table, the Fair price tab's
equipment factors and labels), from the rows of the last day and what is kept of the ones before.

SINCE 2026-12-01 a copy's fair is THE CHAMPION FAIR every item has (equip_feed.price; research/fairprice/unified):
0.5 S + 0.5 A, S the weighted middle of the group's last max(6 H, 20) sales (half weight every H sales back, H = max(5, a
tenth of the day's sales)), A the 10th percentile of its live asks (1 or more) held within S / 1.5 .. S x 1.5, only the
copy itself left out; each row's buy limit is the N / (N + A) - C rule's (buy_rule.py). What follows is the rule before.

The rule is that file's (its docstring): a copy's group is its item, stats and slots left; its fair price at a time is
half the weighted median of the group's last LAST_N sales before it (less its own seller's and copy's; 3 or more) and
half the 10th percentile of the group's live asks by other sellers (3 or more; an ask over EF.ASK_MAX x those sales'
median left out), in logs. Each row of the tab also carries the buy cap equip_feed.price takes (its "w": the cheapest
copy of the group another seller had listed in the STOOD_D days before it, not seen sold before it), so the tab's BUY is
the rule's.

Kept in state.db, up to the cut E (the newest scan less REPRICE_H; every row after it is priced again at each run):
  e_item   each item's type, its clean sales' stats (for its normal copy) and the normal copy its kept rows were made with
  e_cell   each item's groups (stats and slots left), numbered as first seen
  e_sale   every equipment sale of an item with a normal copy: its group, price, seller, copy, fair price, clean normal
           price then and kind
  e_copy   every listed copy at its first reading (its id: that listing's), the same
  e_ask    each seller's listing of a copy (item, serial, seller, stats and slots left): from when (t0) to its latest
           reading (t), at its latest price; kept STOOD_D + 1 days. A copy's newest one is who lists it now: the buy
           cap's asks
An item whose normal copy changes (the middle of its clean sales' stats moved) has its kept rows' kinds, clean normal
prices and labels made again from these tables; the Fair tab then draws that item's line again (fair.py, from its own
history file). An item that gets its normal copy now (its third clean sale) is read whole from the database.

Not as the whole pass (tools/lean_compare.py --equip says how far apart): a kept row's live asks are as they were when
it was priced (the whole pass ends an ask when the copy's LAST reading's shop is next read, a later reading than the
row may know of); a changed item's rows from before its first clean normal sale keep no clean normal price unless they
had the asks' one; the groups', sellers' and copies' numbers in the tab's file are this run's own.
"""
import bisect
import hashlib
import json
from array import array
import math
import os
import sys
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
REPO = os.path.dirname(RESEARCH)
for _p in (os.path.join(RESEARCH, "equip_scrolled"), REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import data as ED  # noqa: E402
import buy_rule as BR_  # noqa: E402  (the live rule's numbers, for the Equipment page)  (research/equip_scrolled/data.py: the stats' names, the scroll families, the middle copy)
import equip_feed as EF  # noqa: E402

WINDOW_H = 24      # the Equipment deviation tab's hours
REPRICE_H = 4      # every row of the last REPRICE_H hours priced again at each run (owner, 2026-11-29: "Equipment window 4 h";
                   #  24 h before: a row older than this keeps the price it had then. What could still move it: a late upload
                   #  (99.9% of scans arrive within 30 min) or a copy back in its shop after a read without it (0.27% of the
                   #  copies of 3 days to 11-29 came back more than 4 h later; the whole pass counts those as listed between).
                   #  The tab's older rows are kept as priced (e_tab) and shown from there.)
LAST_N = 30   # (the champion's window for a group under 50 sales a day, max(6 H, 20) at H 5; was 20 until 2026-12-01.
              #  shortcut: a group selling 50+ a day gets 30, not 6 H; upgrade if such groups matter for buying)
LIVE_H = 6
H = 3600 * 1000
BASE_N = 50
MIN_SIGMA_N = 30
ASKS_SHOWN = 8
ASK_LOG_MAX = math.log10(EF.ASK_MAX)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
KINDS = ("clean", "clean, odd stats", "finished", "slots left", "no points")
COLS = ["seen", "pc", "ch", "rm", "item", "copy", "kind", "price", "fair", "sd", "sigma_pct", "src", "n", "s24",
        "iid", "t", "cell", "sn", "kn", "ev", "seller", "shop", "c1", "sold", "w", "N"]   # (fair: our list fair, equip_feed.price's sell; N its weights)
SHOP = "s.seller || '|' || s.channel || '|' || s.room"
# The game's placeholder serial (some starter equipment: Sword, Blue Jean Shorts, Leather Sandals...; 1,735 listings and 19
# sales to 2026-11-29, in both forms EF.serial_key reads): not a copy. Taken as no serial (owner, 2026-11-29: "Fix
# placeholder serials"): every copy of it was one copy, linked to whichever reading of it a run met first, so a reading's
# copy hung on how far back the run started.
NO_SERIAL = "ffffffffff"
NOT_PLACEHOLDER = "NOT (l.serial GLOB 'ffffffffff*' OR l.serial = '000000ffffffffff')"   # (every serial copy_key reads as it)


def _cluster(st):
    """A state kept before e_sale and e_ask held an item's rows together: both made again in that order, the same rows, in
    one transaction."""
    sql = dict(st.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name IN ('e_sale', 'e_ask')"))
    for name, cols in (("e_sale", "sid, item, cell, t, price, seller, serial, fair, ns, base, fb, seg, shop, ch, rm, after"),
                       ("e_ask", "item, serial, seller, cell, t0, t, price")):
        if name in sql and "WITHOUT ROWID" not in sql[name]:
            st.execute("BEGIN")
            st.execute(f"ALTER TABLE {name} RENAME TO {name}_old")
            for (idx,) in st.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL",
                                     (name + "_old",)).fetchall():
                st.execute(f"DROP INDEX {idx}")
            for q in CLUSTERED[name]:
                st.execute(q)
            st.execute(f"INSERT INTO {name} ({cols}) SELECT {cols} FROM {name}_old")
            st.execute(f"DROP TABLE {name}_old")
            st.execute("COMMIT")


def copy_key(serial):
    """EF.serial_key, None for the placeholder."""
    k = EF.serial_key(serial)
    return None if k == NO_SERIAL else k
JD_UNIX_MS = 210866760000000   # (SQLite's julian day number in ms at the Unix epoch)
SCHEMA = """
CREATE TABLE IF NOT EXISTS e_item (item INTEGER PRIMARY KEY, itype TEXT, n_clean INTEGER, clean TEXT, typ TEXT, n_cells INTEGER);
CREATE TABLE IF NOT EXISTS e_cell (item INTEGER, cell INTEGER, key TEXT, PRIMARY KEY (item, key));
CREATE TABLE IF NOT EXISTS e_copy (cid INTEGER PRIMARY KEY, item INTEGER, cell INTEGER, t INTEGER, price REAL, seller TEXT,
    serial TEXT, h TEXT, fair REAL, ns INTEGER, base REAL, fb INTEGER, seg INTEGER);
DROP INDEX IF EXISTS e_copy_serial;
CREATE INDEX IF NOT EXISTS e_copy_key ON e_copy(serial, h, item);   -- (a copy by its readings: cid from the index alone)
CREATE INDEX IF NOT EXISTS e_copy_item ON e_copy(item, t);
CREATE INDEX IF NOT EXISTS e_copy_t ON e_copy(t);   -- (each run's DELETE ... WHERE t > the cut: read the whole table)
CREATE TABLE IF NOT EXISTS e_tab (real INTEGER, id INTEGER, t INTEGER, item INTEGER, cell INTEGER, price REAL, seller TEXT,
    serial TEXT, machine TEXT, ch INTEGER, rm INTEGER, shop TEXT, what INTEGER, fair REAL, n_w REAL, ns INTEGER, ev TEXT,
    c1 INTEGER, w INTEGER, PRIMARY KEY (real, id));   -- each row of the tab as priced (what: 0 priced, 1 timed, 2 unpriced)
CREATE INDEX IF NOT EXISTS e_tab_t ON e_tab(t);
"""
# e_sale and e_ask hold an item's rows together (WITHOUT ROWID, by item first): each run reads them an item at a time
# (owner, 2026-11-29: "keep improving": as rowid tables every row was a page of its own, 4.7 GB a run)
CLUSTERED = {
    "e_sale": ["CREATE TABLE IF NOT EXISTS e_sale (sid INTEGER NOT NULL, item INTEGER NOT NULL, cell INTEGER, t INTEGER NOT NULL, "
               "price REAL, seller TEXT, serial TEXT, fair REAL, ns INTEGER, base REAL, fb INTEGER, seg INTEGER, shop TEXT, ch INTEGER, "
               "rm INTEGER, after INTEGER, PRIMARY KEY (item, t, sid)) WITHOUT ROWID",
               "CREATE UNIQUE INDEX IF NOT EXISTS e_sale_sid ON e_sale(sid)",
               "CREATE INDEX IF NOT EXISTS e_sale_cell ON e_sale(item, cell, t)",
               "CREATE INDEX IF NOT EXISTS e_sale_t ON e_sale(t)"],
    "e_ask": ["CREATE TABLE IF NOT EXISTS e_ask (item INTEGER NOT NULL, serial TEXT NOT NULL, seller TEXT NOT NULL, cell INTEGER "
              "NOT NULL, t0 INTEGER, t INTEGER, price REAL, PRIMARY KEY (item, serial, seller, cell)) WITHOUT ROWID"],
}
SCHEMA += "".join(q + ";\n" for qs in CLUSTERED.values() for q in qs)

local = lambda t: datetime.fromtimestamp(t / 1000).strftime("%m-%d %H:%M")   # noqa: E731


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def jd(t_ms):
    return (t_ms + JD_UNIX_MS) / 86400000.0


def parse(stats):
    """(type, slots left, {stat: value}) of a copy's stats JSON (export_equip_deviation.parse)."""
    s = json.loads(stats)
    left = s.get("Remaining Enhancements")
    left = left.get("value") if isinstance(left, dict) else None
    return s.get("Type"), left, {ED.TIP[k]: v["value"] for k, v in s.items() if k in ED.TIP and isinstance(v, dict)
                                 and isinstance(v.get("value"), (int, float))}


def copy_label(final, L, N, typ):
    d = [(s, final.get(s, 0) - typ.get(s, 0)) for s in sorted(set(final) | set(typ))]
    return (", ".join(f"{v:+g} {s}" for s, v in d if v) or "normal stats") + f" · {L}/{N} slots"


def wmedian(v, w):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][np.searchsorted(c, c[-1] / 2)]


def pct(p, q):
    """np.percentile(p, q) (its linear method, the same arithmetic) without its overhead: called once or twice a row."""
    v = np.sort(p)
    n = len(v)
    f = q / 100
    vi = (n - 1) * f
    lo = int(math.floor(vi))
    g = vi - lo
    a, b = float(v[lo]), float(v[min(lo + 1, n - 1)])
    d = b - a
    return b - d * (1 - g) if g >= 0.5 else a + d * g


def median(x):
    """np.median(x), the same."""
    v = np.sort(x)
    n = len(v)
    return float(v[n // 2]) if n % 2 else (float(v[n // 2 - 1]) + float(v[n // 2])) / 2


def _middle_counts(counts, n):
    """ED._middle of a stat over n copies, from {value: copies} (the copies without the stat: 0)."""
    c = dict(counts)
    c[0] = c.get(0, 0) + n - sum(counts.values())
    vals = sorted(v for v, k in c.items() if k > 0)
    cum, lo, hi = 0, None, None
    for v in vals:
        cum += c[v]
        if lo is None and cum > (n - 1) // 2:
            lo = v
        if hi is None and cum > n // 2:
            hi = v
            break
    return hi if c[hi] > c[lo] else lo


def normal_copy(clean, n):
    """{stat: its middle value} over an item's n clean sales (clean: {stat: {value: sales}}); None under 3."""
    if n < 3:
        return None
    return {s: _middle_counts({float(v) if "." in v else int(v): k for v, k in by.items()}, n) for s, by in clean.items()}


def seg_of(final, L, N, typ, touched):
    """(the kind of copy, as cells.Data.seg; whether it is the item's clean normal copy)."""
    pts = any(final.get(s, 0) != typ.get(s, 0) for s in touched)
    normal = L == N and not pts
    return (0 if normal else 1 if L == N else 4 if not pts else 3 if L > 0 else 2), normal


def cell_key(final, L):
    return json.dumps([sorted(final.items()), L], separators=(",", ":"))


def factor(seg, fair, base):
    """A copy's fair / the item's clean normal price then (a clean normal copy: 1); None without one."""
    if seg == 0:
        return 1.0
    if fair is None or base is None:
        return None
    f = 10 ** (fair - base)
    return f if math.isfinite(f) else None


class _Finals(dict):
    """{(item, group): (its stats, slots left)}, read from the group's key when first asked for."""

    def __init__(self, keys):
        super().__init__()
        self.keys_ = keys

    def __missing__(self, k):
        f, L = json.loads(self.keys_[k])
        self[k] = (dict(f), L)
        return self[k]


class Equip:
    """The equipment model for one run: update(), then the Fair tab's lookups (by sale id; by copy id, the copy's
    first listing's id) and write()."""
    ready = True

    def __init__(self, db, st, log=print, out=None):
        self.db, self.st, self.log, self.out, self.meta = db, st, log, out, None   # (out: where update() writes the files)
        _cluster(st)
        st.executescript(SCHEMA)
        self.gi = {i: (name, n) for i, name, n in db.execute(
            "SELECT item_id, name, upgrade_slots FROM game_items WHERE category = 'Equip' AND is_cash = 0 AND upgrade_slots > 0")}
        self.fam = ED.families(db)
        self._touch = {}
        self.items = {r[0]: {"itype": r[1], "n": r[2], "clean": json.loads(r[3]), "typ": json.loads(r[4]) if r[4] else None,
                             "cells": r[5]} for r in st.execute("SELECT item, itype, n_clean, clean, typ, n_cells FROM e_item")}
        self.cells = {(i, k): c for i, c, k in st.execute("SELECT item, cell, key FROM e_cell")}
        self.finals = _Finals({(i, c): k for (i, k), c in self.cells.items()})       # (item, cell) -> (final, L)
        self.types = set(self._meta("e_types", []))
        self.sale, self.copy = {}, {}                        # this run's rows: sid / cid -> (seg, fair, base, cell, item)
        self._lid, self._cid = array("q"), array("q")       # each listing read this run and its copy
        self.typ = {}                                       # item -> its normal copy now
        self._seg = {}

    # ---- small things
    def _meta(self, k, default=None):
        r = self.st.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
        return default if r is None else json.loads(r[0])

    def _set_meta(self, k, v):
        self.st.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, json.dumps(v)))

    def touched(self, typ_):
        if typ_ not in self._touch:
            pre = ED.ARMOR_PREFIX.get(typ_, typ_.lower())
            self._touch[typ_] = {f["stat"] for name, f in self.fam.items() if name.startswith(pre + " ")}
        return self._touch[typ_]

    def cell(self, item, final, L):
        k = cell_key(final, L)
        c = self.cells.get((item, k))
        if c is None:
            it = self.items[item]
            c = self.cells[(item, k)] = it["cells"]
            it["cells"] += 1
            self.finals[(item, c)] = (final, L)
            self.st.execute("INSERT INTO e_cell VALUES (?, ?, ?)", (item, c, k))
        return c

    def seg(self, item, c):
        k = (item, c)
        if k not in self._seg:
            final, L = self.finals[k]
            self._seg[k] = seg_of(final, L, self.gi[item][1], self.typ[item], self.touched(self.items[item]["itype"]))
        return self._seg[k]

    def label(self, item, c):
        final, L = self.finals[(item, c)]
        return copy_label(final, L, self.gi[item][1], self.typ[item])

    # ---- the Fair tab's lookups
    def load(self, sale_ids, copy_ids):
        """The rows of these sales and copies (what a step of the Fair tab will ask for), from the kept tables at once."""
        ids = lambda a: json.dumps(sorted({int(x) for x in np.unique(a).tolist()} - {0}))   # noqa: E731
        self.sale = {r[0]: r[1:] for r in self.st.execute(
            "SELECT sid, seg, fair, base, cell, item FROM e_sale WHERE sid IN (SELECT value FROM json_each(?))", (ids(sale_ids),))
            if r[5] in self.typ}
        self.copy = {r[0]: r[1:] for r in self.st.execute(
            "SELECT cid, seg, fair, base, cell, item FROM e_copy WHERE cid IN (SELECT value FROM json_each(?))", (ids(copy_ids),))
            if r[5] in self.typ}

    def _label(self, r):
        return None if r is None else (factor(r[0], r[1], r[2]), self.label(r[4], r[3]))

    def _factor(self, r):
        return None if r is None or r[1] is None else factor(r[0], r[1], r[2])

    def sale_factor(self, sid): return self._factor(self.sale.get(sid))
    def sale_label(self, sid): return self._label(self.sale.get(sid))
    def copy_factor(self, cid): return self._factor(self.copy.get(cid))
    def copy_label(self, cid): return self._label(self.copy.get(cid))

    def cids(self, lids):
        """The copy each of these listings is a reading of (0: none known)."""
        a, b = np.frombuffer(self._lid, np.int64), np.frombuffer(self._cid, np.int64)
        if not len(a):
            return np.zeros(len(lids), np.int64)
        o = np.argsort(a, kind="stable")
        a, b = a[o], b[o]
        i = np.minimum(np.searchsorted(a, lids), len(a) - 1)
        return np.where(a[i] == lids, b[i], 0)

    def typical(self, item):
        t = self.typ.get(item)
        return None if t is None else (", ".join(f"{v:g} {s}" for s, v in sorted(t.items()) if v) or "no stats") + f" · {self.gi[item][1]} slots"

    def prepare(self, scan_ids):
        """The copies of these scans' listings (the Fair tab's readings outside this run's rows: shops still up from before)."""
        rows = [(lid, item, copy_key(serial), _h(st_)) for lid, item, st_, serial in self.db.execute(
            "SELECT l.id, l.item_id, l.stats, l.serial FROM listings l WHERE l.scan_id IN (SELECT value FROM json_each(?)) "
            "AND l.stats_checked = 1 AND l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL AND l.sold = 0 AND "
            + NOT_PLACEHOLDER,
            (json.dumps([int(s) for s in scan_ids]),)) if item in self.typ]
        known = {(k, h, i): c for c, k, h, i in self.st.execute(
            "SELECT cid, serial, h, item FROM e_copy WHERE serial IN (SELECT value FROM json_each(?))",
            (json.dumps(sorted({r[2] for r in rows})),))}
        for lid, item, skey, h in rows:
            c = known.get((skey, h, item), 0)
            if c:
                self._lid.append(lid)
                self._cid.append(c)


def _h(stats):
    return hashlib.blake2b(stats.encode(), digest_size=8).hexdigest()


def _update(self, t_end_ms, whole=False, days=1.5):
    """The kept rows brought up to t_end_ms (ms): every row after the last cut priced again. Returns the items whose kept
    rows were made again or that have their normal copy only now (the Fair tab draws those lines again); None: everything
    was built from the start."""
    st, db, gi = self.st, self.db, self.gi
    e_old = self._meta("e_cut")
    e_new = t_end_ms - REPRICE_H * H
    whole = whole or e_old is None or self._meta("e_version") != 1 or e_old > e_new
    st.execute("BEGIN")
    if not whole and self._meta("e_no_placeholder") is None:   # (rows kept before the placeholder was no serial)
        st.execute("UPDATE e_sale SET serial = NULL WHERE serial = ?", (NO_SERIAL,))
        st.execute("UPDATE e_tab SET serial = NULL WHERE serial = ? AND real = 1", (NO_SERIAL,))
        st.execute("DELETE FROM e_tab WHERE serial = ? AND real = 0", (NO_SERIAL,))
        st.execute("DELETE FROM e_copy WHERE serial = ?", (NO_SERIAL,))
        st.execute("DELETE FROM e_ask WHERE serial = ?", (NO_SERIAL,))
    self._set_meta("e_no_placeholder", 1)
    if whole:
        st.executescript("DELETE FROM e_item; DELETE FROM e_cell; DELETE FROM e_sale; DELETE FROM e_copy; DELETE FROM e_ask; DELETE FROM e_tab; BEGIN;")
        self.items, self.cells, self.finals, self.types, e_old = {}, {}, _Finals({}), set(), None
    else:
        st.execute("DELETE FROM e_sale WHERE t > ?", (e_old,))
        st.execute("DELETE FROM e_copy WHERE t > ?", (e_old,))
    # the sales after the cut: the types seen, each item's type and clean sales
    sales, now = [], {}
    # (after the cut: through the scans' julian day index, a sale's seen_at being its scan's; from the start: every sale)
    new_sales = ("SELECT x.id, x.item_id, x.stats, x.unit_price, x.seen_at, x.seller, x.serial, x.shop_title, x.channel, x.room, "
                 "x.sold_after FROM " + ("sales x WHERE julianday(x.seen_at) IS NOT NULL AND " if e_old is None else
                                         "scans c CROSS JOIN sales x ON x.scan_id = c.id WHERE julianday(c.scanned_at) > ? AND ")
                 + "x.stats_checked = 1 AND x.stats IS NOT NULL AND x.unit_price > 0 AND x.item_id IS NOT NULL ORDER BY x.id")
    for sid, item, stats, p, at, seller, serial, shop, ch, rm, after in db.execute(
            new_sales, () if e_old is None else (jd(e_old) - 1e-6,)):
        if item not in gi:
            continue
        t = ms(at)
        if e_old is not None and t <= e_old:
            continue
        typ_, L, final = parse(stats)
        if L is None or L > gi[item][1] or not typ_:
            continue
        self.types.add(typ_)
        it = self.items.setdefault(item, {"itype": typ_, "n": 0, "clean": {}, "typ": None, "cells": 0})
        sales.append((sid, item, L, final, t, p, seller, copy_key(serial), shop, ch, rm, ms(after) if after else None))
        if L == gi[item][1]:
            if item not in now:
                now[item] = [it["n"], {s: dict(v) for s, v in it["clean"].items()}]
            now[item][0] += 1
            for s, v in final.items():
                by = now[item][1].setdefault(s, {})
                by[str(v)] = by.get(str(v), 0) + 1
    changed, fresh = [], []
    for item, it in self.items.items():
        n, clean = now.get(item, (it["n"], it["clean"]))
        typ = normal_copy(clean, n)
        if typ is not None:
            self.typ[item] = typ
            if it["typ"] is None and not whole:
                fresh.append(item)
            elif it["typ"] is not None and it["typ"] != typ:
                changed.append(item)
    for item in changed:
        self._refactor(item)
    if changed or fresh:
        self.log(f"  equipment: {len(changed)} items' normal copy changed (their kept rows made again), {len(fresh)} have one now "
                 "(read whole)")
    if fresh:   # an item with its normal copy only now: its earlier sales too (its listings: _price)
        for sid, item, stats, p, at, seller, serial, shop, ch, rm, after in db.execute(
                "SELECT id, item_id, stats, unit_price, seen_at, seller, serial, shop_title, channel, room, sold_after FROM sales "
                "WHERE stats_checked = 1 AND stats IS NOT NULL AND unit_price > 0 AND item_id IN (SELECT value FROM json_each(?)) "
                "ORDER BY id", (json.dumps(fresh),)):
            t = ms(at)
            if t <= e_old:
                typ_, L, final = parse(stats)
                if L is not None and L <= gi[item][1] and typ_:
                    sales.append((sid, item, L, final, t, p, seller, copy_key(serial), shop, ch, rm, ms(after) if after else None))
        sales.sort(key=lambda r: r[0])
    add = {}   # every item's clean sales up to the new cut (the ones still without a normal copy too: it comes with the third)
    for s in sales:
        if s[2] == gi[s[1]][1] and s[4] <= e_new and (e_old is None or s[4] > e_old):
            add.setdefault(s[1], []).append(s[3])
    sales = [s for s in sales if s[1] in self.typ]
    # the rows, a stretch of days at a time when from the start (memory)
    lo = e_old
    if whole:
        first = db.execute("SELECT MIN(scanned_at) FROM scans").fetchone()[0]
        k = ms(first) + int(days * 24 * H)
        while k < t_end_ms - WINDOW_H * H:   # (the last slice holds the tab's hours: its rows are the ones e_tab gets)
            self._price(lo, k, [s for s in sales if (lo is None or s[4] > lo) and s[4] <= k], ())
            self.win = None
            self._lid, self._cid = array("q"), array("q")
            lo = k
            k += int(days * 24 * H)
    self._price(lo, t_end_ms, [s for s in sales if lo is None or s[4] > lo or s[1] in fresh], fresh)
    for item, it in self.items.items():   # the clean sales up to the new cut, and the normal copy the kept rows are made with
        for final in add.get(item, ()):
            it["n"] += 1
            for k_, v in final.items():
                by = it["clean"].setdefault(k_, {})
                by[str(v)] = by.get(str(v), 0) + 1
        st.execute("INSERT OR REPLACE INTO e_item VALUES (?, ?, ?, ?, ?, ?)",
                   (item, it["itype"], it["n"], json.dumps(it["clean"]), json.dumps(self.typ[item]) if item in self.typ else None,
                    it["cells"]))
    self._set_meta("e_cut", e_new)
    self._set_meta("e_version", 1)
    self._set_meta("e_types", sorted(self.types))
    st.execute("COMMIT")
    if self.out:   # the tab's file and the buyer's table now: this run's arrays are let go before the Fair tab's step
        self.meta = self.write(self.out)
    self.win = None
    return None if whole else set(changed) | set(fresh)


def _refactor(self, item):
    """An item whose normal copy changed: its kept rows' kind and clean normal price then, made again from the kept sales
    (a row from before the item's first clean normal sale keeps the asks' clean normal price it had, else none)."""
    st = self.st
    for k in [k for k in self._seg if k[0] == item]:
        del self._seg[k]
    rows = st.execute("SELECT sid, cell, t, price, fair, base, fb FROM e_sale WHERE item = ? ORDER BY t, sid", (item,)).fetchall()
    seg = [self.seg(item, r[1])[0] for r in rows]
    tg = np.array([r[2] for r, g in zip(rows, seg) if g == 0], np.int64)
    yg = np.log10(np.array([r[3] for r, g in zip(rows, seg) if g == 0], float))

    def base(t, fair, was, fb):
        if fair is None:
            return None, 0
        k = int(np.searchsorted(tg, t))
        if k:
            return median(yg[max(k - BASE_N, 0):k]), 0
        return (was, 1) if fb else (None, 0)
    for (sid, c, t, _, fair, was, fb), g in zip(rows, seg):
        st.execute("UPDATE e_sale SET seg = ?, base = ?, fb = ? WHERE sid = ?", (g,) + base(t, fair, was, fb) + (sid,))
    for cid, c, t, fair, was, fb in st.execute("SELECT cid, cell, t, fair, base, fb FROM e_copy WHERE item = ?", (item,)).fetchall():
        st.execute("UPDATE e_copy SET seg = ?, base = ?, fb = ? WHERE cid = ?", (self.seg(item, c)[0],) + base(t, fair, was, fb) + (cid,))


Equip.update = _update
Equip._refactor = _refactor


LISTINGS = ("SELECT l.id, l.item_id, l.stats, l.price, l.serial, s.scanned_at, s.seller, " + SHOP + ", s.machine, s.channel, s.room, "
            "l.expires_at, s.shop_title FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE l.stats_checked = 1 AND "
            "l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL AND l.sold = 0 AND s.excluded IS NULL AND "
            + NOT_PLACEHOLDER + " AND ")


def _price(self, lo, hi, sales, fresh):
    """The rows after lo up to hi (ms; lo None: from the start), and every row of the items in `fresh`, priced as
    export_equip_deviation.run prices them and written to the kept tables (the ones after the cut too: the next run takes
    them out and prices them again); what the files need beside the tables is left in self.win."""
    st, db, gi = self.st, self.db, self.gi
    lo_ms = -1 << 60 if lo is None else lo
    a_jd, b_jd = (-1e18 if lo is None else jd(lo - LIVE_H * H) - 1e-6), jd(hi) + 1e-6
    self.covered_from = a_jd     # (the listings of the scans after it are given their copies below: cid)
    sellers, serials, shops = {}, {}, {}
    sn = lambda k: -1 if k is None else serials.setdefault(k, len(serials))   # noqa: E731
    rows_s, rows_c = [], []    # this run's sales and listed copies: (id, item, t, price, cell, seller, serial key, more)
    for sid, item, L, final, t, p, seller, skey, shop, ch, rm, after in sales:
        rows_s.append((sid, item, t, p, self.cell(item, final, L), seller, skey, (shop, ch, rm, after)))
    # every listed copy's readings: the asks, and each copy (serial, stats) new since lo at its first reading
    rd = {k: array("d" if k == "y" else "q") for k in ("item", "t", "y", "serial", "shop", "seller", "cell")}
    parsed, copies, last_ms = {}, {}, {}
    where = "julianday(s.scanned_at) > ? AND julianday(s.scanned_at) <= ?"
    # the copies kept (first read up to lo) among these readings': one read of the kept table, by their serials
    seen = sorted({copy_key(r[0]) for r in db.execute(
        "SELECT DISTINCT l.serial FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE l.stats_checked = 1 AND "
        "l.serial IS NOT NULL AND l.sold = 0 AND " + NOT_PLACEHOLDER + " AND " + where, (a_jd, b_jd))})
    known = {(k, h, i): c for c, k, h, i in st.execute(
        "SELECT cid, serial, h, item FROM e_copy WHERE serial IN (SELECT value FROM json_each(?))", (json.dumps(seen),))}
    del seen

    def readings(cur, old):
        for lid, item, stats, p, serial, at, seller, shop, machine, ch, rm, exp, title in cur:
            if item not in self.typ:
                continue
            h = _h(stats)
            pc = parsed.get((item, h))
            if pc is None:
                typ_, L, final = parse(stats)
                pc = parsed[(item, h)] = (self.cell(item, final, L) if L is not None and L <= gi[item][1] else -1, typ_ in self.types)
            c, priced = pc
            if c < 0:
                continue
            t, sk = ms(at), copy_key(serial)
            if priced:
                q = copies.get((sk, h))
                if q is None:   # (a copy scrolled between two readings is another copy)
                    q = known.get((sk, h, item), 0)
                    if not q and (t > lo_ms or old or item in fresh):
                        q = lid   # a copy first read now: its row, under its first listing's id
                        rows_c.append((lid, item, t, p, c, seller, sk, (machine, ch, rm, exp, title, h)))
                    copies[(sk, h)] = q
                if q:
                    self._lid.append(lid)
                    self._cid.append(q)
                    last_ms[q] = t
            for k, v in zip(rd, (item, t, math.log10(p), sn(sk), shops.setdefault(shop, len(shops)),
                                 sellers.setdefault(seller, len(sellers)), c)):
                rd[k].append(v)
    if fresh:   # their readings from before this run's (by the game's name of each: the listings' index)
        names = [gi[i][0] for i in fresh]
        readings(db.execute(LISTINGS + "l.item_name IN (SELECT value FROM json_each(?)) AND l.item_id IN (SELECT value FROM "
                            "json_each(?)) AND julianday(s.scanned_at) <= ? ORDER BY s.scanned_at, l.id",
                            (json.dumps(names), json.dumps(list(fresh)), a_jd)), True)
    readings(db.execute(LISTINGS + where + " ORDER BY s.scanned_at, l.id", (a_jd, b_jd)), False)
    del known
    del parsed
    # the kept sales this run's rows are priced from: each of their groups' last LAST_N, each of their items' last BASE_N
    # clean normal ones
    R = {k: [] for k in ("id", "item", "t", "price", "cell", "seller", "serial")}
    extra = []
    groups = {(r[1], r[4]) for r in rows_s + rows_c}
    ghosts = {}
    for item in sorted({g[0] for g in groups} - set(fresh)):
        tail, norm = {}, []
        for sid, c, t, p, seller, serial, g in st.execute(
                "SELECT sid, cell, t, price, seller, serial, seg FROM e_sale WHERE item = ? AND t <= ? ORDER BY t, sid", (item, lo_ms)):
            if (item, c) in groups:
                tail.setdefault(c, []).append((sid, item, t, p, c, seller, serial, None))
            if g == 0:
                norm.append((sid, item, t, p, c, seller, serial, None))
        for rows in tail.values():
            for r in rows[-LAST_N:]:
                ghosts[r[0]] = r
        for r in norm[-BASE_N:]:
            ghosts[r[0]] = r
    n_ghost = len(ghosts)
    for i, item, t, p, c, seller, skey, more in sorted(ghosts.values(), key=lambda r: (r[2], r[0])) + rows_s + rows_c:
        for k, v in zip(R, (i, item, t, p, c, sellers.setdefault(seller, len(sellers)), sn(skey))):
            R[k].append(v)
        extra.append(more)
    n_sales = n_ghost + len(rows_s)
    del ghosts, rows_s, rows_c
    n = len(R["id"])
    A_ = {k: np.array(v, dtype=float if k == "price" else np.int64) for k, v in R.items()}
    rd = {k: np.frombuffer(v, dtype=float if k == "y" else np.int64) if len(v) else np.zeros(0, float if k == "y" else np.int64)
          for k, v in rd.items()}
    # a reading is gone from its shop's next good scan after the copy's (serial's) last reading
    sc = []
    scan_sql = f"SELECT {SHOP}, s.scanned_at FROM scans s WHERE s.excluded IS NULL AND s.complete IS NOT 0 AND "
    for shop, at in db.execute(scan_sql + "julianday(s.scanned_at) > ? AND julianday(s.scanned_at) <= ?", (a_jd, b_jd)):
        k = shops.get(shop)
        if k is not None:
            sc.append((k << 42) | ms(at))
    if fresh:
        for shop, at in db.execute(scan_sql + "julianday(s.scanned_at) <= ? AND s.seller IN (SELECT value FROM json_each(?))",
                                   (a_jd, json.dumps(sorted({k.split("|")[0] for k in shops if k})))):
            k = shops.get(shop)
            if k is not None:
                sc.append((k << 42) | ms(at))
    sc = np.sort(np.array(sc, np.int64))
    asks = {}
    if len(rd["t"]):
        o = np.lexsort((np.arange(len(rd["t"])), rd["t"], rd["serial"], rd["item"]))
        end = np.r_[np.flatnonzero((np.diff(rd["item"][o]) != 0) | (np.diff(rd["serial"][o]) != 0)), len(o) - 1]
        last = o[end]
        # each seller's listing of a copy kept (e_ask), first to latest reading: the buy cap's asks, a relisted or
        # marked-down copy at what it asks now
        s0 = np.flatnonzero(np.r_[True, (np.diff(rd["item"][o]) != 0) | (np.diff(rd["serial"][o]) != 0)
                                  | (np.diff(rd["seller"][o]) != 0) | (np.diff(rd["cell"][o]) != 0)])
        s1 = o[np.r_[s0[1:] - 1, len(o) - 1]]
        s0 = o[s0]
        who, ser = {v: k_ for k_, v in sellers.items()}, {v: k_ for k_, v in serials.items()}
        if lo is not None and not st.execute("SELECT 1 FROM e_ask LIMIT 1").fetchone():
            # (the first run with this table, 2026-11-26: the copies of the days before this run's readings from their first
            #  listings, what the cap was taken from until now, so it is no weaker while the table fills)
            st.execute("INSERT OR IGNORE INTO e_ask SELECT item, serial, COALESCE(seller, ''), cell, t, t, price FROM e_copy "
                       "WHERE t >= ? AND serial IS NOT NULL", (hi - (EF.STOOD_D + 1) * 24 * H,))
        st.executemany(
            "INSERT INTO e_ask VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(item, serial, seller, cell) DO UPDATE SET "
            "t0 = MIN(e_ask.t0, excluded.t0), t = excluded.t, price = excluded.price WHERE excluded.t >= e_ask.t",
            ((int(rd["item"][z]), ser[int(rd["serial"][z])], who[int(rd["seller"][z])] or "", int(rd["cell"][z]), int(rd["t"][a]),
              int(rd["t"][z]), 10 ** float(rd["y"][z])) for a, z in zip(s0.tolist(), s1.tolist())))
        st.execute("DELETE FROM e_ask WHERE t < ?", (hi - (EF.STOOD_D + 1) * 24 * H,))
        del s0, s1, who, ser
        j = np.searchsorted(sc, (rd["shop"][last] << 42) | rd["t"][last], "right")
        nxt = sc[np.minimum(j, len(sc) - 1)] if len(sc) else np.zeros(len(last), np.int64)
        g_last = np.where((j < len(sc)) & ((nxt >> 42) == rd["shop"][last]), nxt & ((1 << 42) - 1), np.iinfo(np.int64).max)
        G = np.empty(len(o), np.int64)
        G[o] = np.repeat(g_last, np.diff(np.r_[-1, end]))
        o = np.lexsort((np.arange(len(rd["t"])), rd["t"], rd["item"]))
        b = np.r_[0, np.flatnonzero(np.diff(rd["item"][o])) + 1, len(o)]
        asks = {int(rd["item"][o[a]]): tuple(x[o[a:z]] for x in (rd["t"], rd["y"], rd["serial"], G, rd["seller"], rd["cell"]))
                for a, z in zip(b[:-1], b[1:])}
        del G, o
    del rd, sc
    real = np.arange(n) < n_sales
    mine = (np.arange(n) >= n_ghost)          # this run's rows (the kept sales before them are only priced from)
    y = np.log10(A_["price"])
    seg = np.array([self.seg(i, c)[0] for i, c in zip(A_["item"].tolist(), A_["cell"].tolist())], np.int8)

    def live(item, t, own):
        a = asks.get(item)
        if a is None:
            return np.zeros(0), np.zeros(0, int), np.zeros(0, int)
        T, P, S, Gn, W, C = a
        lo_, hi_ = np.searchsorted(T, t - LIVE_H * H), np.searchsorted(T, t)
        idx = np.arange(lo_, hi_)[(Gn[lo_:hi_] >= t) & (S[lo_:hi_] != own)]
        if len(idx):
            _, k = np.unique(S[idx][::-1], return_index=True)
            idx = idx[len(idx) - 1 - k]
        return P[idx], W[idx], C[idx]
    S, A = np.full(n, np.nan), np.full(n, np.nan)
    ns, na, nx = np.zeros(n, int), np.zeros(n, int), np.zeros(n, int)
    o = np.lexsort((np.arange(n), A_["t"], A_["cell"], A_["item"]))
    b = np.r_[0, np.flatnonzero((np.diff(A_["item"][o]) != 0) | (np.diff(A_["cell"][o]) != 0)) + 1, n] if n else np.zeros(1, int)
    for a, z in zip(b[:-1], b[1:]):
        g = o[a:z]
        sold = g[real[g]]
        if len(sold) < EF.IDENT_MIN:
            continue
        ts = A_["t"][sold]
        for i, k in zip(g.tolist(), np.searchsorted(ts, A_["t"][g]).tolist()):
            if k < EF.IDENT_MIN or not mine[i]:
                continue
            e = sold[:k]   # (the champion: only the copy itself left out; half weight every H sales, the last max(6 H, 20))
            e = e[~((A_["serial"][e] == A_["serial"][i]) & (A_["serial"][i] >= 0))]
            ns[i] = len(e)
            if len(e) >= EF.IDENT_MIN:
                hl = max(EF.HL_MIN, EF.HL_SHARE * int((A_["t"][e] > A_["t"][i] - 24 * H).sum()))
                e = e[-int(max(6 * hl, 20)):]
                S[i] = wmedian(y[e], 0.5 ** (np.arange(len(e))[::-1] / hl))
    ident = ns >= EF.IDENT_MIN
    c1, base, fb = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, int)
    hist = {}
    for i in np.flatnonzero(real & (seg == 0))[np.argsort(A_["t"][real & (seg == 0)], kind="stable")]:
        hist.setdefault(int(A_["item"][i]), []).append(i)
    hist = {k: (A_["t"][v], y[v]) for k, v in hist.items()}
    for i in np.flatnonzero(ident).tolist():
        item, c = int(A_["item"][i]), int(A_["cell"][i])
        P, W, C = live(item, int(A_["t"][i]), int(A_["serial"][i]))
        p = P[C == c]   # (every live ask of the group but the copy's own: live() leaves out its serial)
        if len(p):
            c1[i] = p.min()
        if len(p) >= EF.MIN_ASKS:   # (held within S / 1.5 .. S x 1.5: the champion's band)
            A[i], na[i] = min(max(pct(p, EF.ASK_Q), S[i] - EF.ASK_BAND), S[i] + EF.ASK_BAND), len(p)
        tg, yg = hist.get(item, ((), ()))
        k = np.searchsorted(tg, A_["t"][i])
        if k:
            base[i] = median(yg[max(k - BASE_N, 0):k])
        else:
            m = np.array([self.seg(item, x)[1] for x in C.tolist()], bool)
            if m.sum() >= 3:
                base[i], fb[i] = pct(P[m], 25), 1
    fair = np.where(ident, np.where(np.isfinite(A), 0.5 * S + 0.5 * A, S), np.nan)
    num = lambda v: float(v) if np.isfinite(v) else None   # noqa: E731
    names = {v: k for k, v in sellers.items()}
    skeys = {v: k for k, v in serials.items()}
    ins_s, ins_c = [], []
    for i in np.flatnonzero(mine).tolist():
        item, c, t = int(A_["item"][i]), int(A_["cell"][i]), int(A_["t"][i])
        row = (int(seg[i]), num(fair[i]), num(base[i]), c, item)
        key = int(A_["id"][i])
        who, ser = names[int(A_["seller"][i])], skeys.get(int(A_["serial"][i]))
        if real[i]:
            ins_s.append((key, item, c, t, float(A_["price"][i]), who, ser, row[1], int(ns[i]), row[2], int(fb[i]), row[0]) + extra[i])
        else:
            ins_c.append((key, item, c, t, float(A_["price"][i]), who, ser, extra[i][5], row[1], int(ns[i]), row[2], int(fb[i]),
                          row[0]))
    st.executemany("INSERT OR REPLACE INTO e_sale VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ins_s)
    st.executemany("INSERT OR REPLACE INTO e_copy VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ins_c)
    self.win = {"R": A_, "y": y, "seg": seg, "real": real, "mine": mine, "ident": ident, "fair": fair, "S": S, "A": A, "ns": ns,
                "na": na, "nx": nx, "c1": c1, "base": base, "extra": extra, "live": live, "asks": asks, "names": names, "skeys": skeys,
                "sellers": sellers, "serials": serials,
                "last_ms": max(last_ms.values(), default=0), "keep": hi, "hi": hi, "lo": lo}


Equip._price = _price


def _evidence(w, i):
    """export_equip_deviation.evidence: what row i's fair price was made from."""
    R = w["R"]
    ev = {"s5": round(10 ** float(w["S"][i]))}
    if w["na"][i]:
        P, W, C = w["live"](int(R["item"][i]), int(R["t"][i]), int(R["serial"][i]))
        p = np.sort(P[C == R["cell"][i]])   # (the champion's asks: every one but the copy's own)
        ev["a"], ev["an"], ev["ap"] = [round(10 ** v) for v in p[:ASKS_SHOWN]], len(p), round(10 ** float(w["A"][i]))
    if w["nx"][i]:
        ev["x"] = int(w["nx"][i])   # (asks over EF.ASK_MAX x the sales, left out)
    if np.isfinite(w["base"][i]):
        ev["b"] = round(10 ** w["base"][i])
    return ev


def _write(self, out, hours=WINDOW_H):
    """<out>/quotes.json (the Equipment deviation tab) and <out>/equip_feed.json (the buyer's table), as
    export_equip_deviation.build and equip_table make them, written an item at a time from the kept sales (memory).
    Returns the tab's meta."""
    st, gi, w = self.st, self.gi, self.win
    R, real, mine, ident, fair, y, seg = w["R"], w["real"], w["mine"], w["ident"], w["fair"], w["y"], w["seg"]
    t, keep, sellers, serials, names, skeys = R["t"], w["keep"], w["sellers"], w["serials"], w["names"], w["skeys"]
    sx = lambda name: sellers.setdefault(name, len(sellers))                         # noqa: E731
    kx = lambda key: -1 if key is None else serials.setdefault(key, len(serials))    # noqa: E731
    js = lambda o: json.dumps(o, separators=(",", ":"))                              # noqa: E731
    until = int(max(int(t[mine].max()) if mine.any() else 0, w["last_ms"]))
    since = w["hi"] - hours * H   # (the tab's hours to the newest scan: a build from the start slices up to there too)
    win = np.flatnonzero(mine & (t >= since))
    # each item's sales of the last `hours` (the kept ones: this run prices only the last REPRICE_H)
    s24 = dict(st.execute("SELECT item, COUNT(*) FROM e_sale WHERE t >= ? GROUP BY item", (since,)))
    fresh = {}      # this run's sales not kept yet (seen after the cut), by item, in time order
    for i in sorted((i for i in np.flatnonzero(mine & real).tolist() if t[i] > keep), key=lambda i: (int(t[i]), i)):
        fresh.setdefault(int(R["item"][i]), []).append(i)
    n_fresh = sum(len(v) for v in fresh.values())
    # sigma: the priced sales' misses by kind
    res = {g: array("d") for g in range(len(KINDS))}
    for g, p, f in st.execute("SELECT seg, price, fair FROM e_sale WHERE fair IS NOT NULL"):
        res[g].append(math.log10(p) - f)
    for v in fresh.values():
        for i in v:
            if ident[i]:
                res[int(seg[i])].append(float(y[i] - fair[i]))
    half = lambda v: float(np.subtract(*np.percentile(v, [84, 16])) / 2) if len(v) else np.nan   # noqa: E731
    every = half(np.concatenate([np.frombuffer(v, float) for v in res.values() if len(v)]) if any(len(v) for v in res.values()) else [])
    sig = {g: half(np.frombuffer(res[g], float)) if len(res[g]) >= MIN_SIGMA_N else every for g in res}
    stood_of, D_ = {}, EF.STOOD_D * 24 * H

    def stood(item, c, ti, seller, serial):
        """equip_feed.price's buy cap as of ti: the cheapest copy of the group another seller had listed then (listed so
        since before ti, last read in the STOOD_D days before it or later), not seen sold between that reading and ti;
        at its latest price (a copy marked down after ti: that price). None: none."""
        if item not in stood_of:
            sold = {}
            for sr, ts in st.execute("SELECT serial, t FROM e_sale WHERE item = ? AND serial IS NOT NULL ORDER BY t", (item,)):
                sold.setdefault(sr, []).append(ts)
            by = {}
            rows = st.execute("SELECT serial, cell, t0, t, price, seller FROM e_ask WHERE item = ? ORDER BY serial, t0", (item,)).fetchall()
            for k, (sr, cc, t0, ta, p, sl) in enumerate(rows):
                nxt = rows[k + 1][2] if k + 1 < len(rows) and rows[k + 1][0] == sr else float("inf")   # (the copy's next listing)
                if sl not in OURS and ta >= since - D_:
                    by.setdefault(cc, []).append((t0, nxt, ta, p, sl, sr, sold.get(sr, ())))
            stood_of[item] = by
        best = None
        for t0, nxt, ta, p, sl, sr, ts in stood_of[item].get(c, ()):
            if t0 < ti <= nxt and ta >= ti - D_ and sl != seller and sr != serial and (best is None or p < best):
                if ta < ti:   # (read again after ti: still listed then)
                    k = bisect.bisect_left(ts, ta)
                    if k < len(ts) and ts[k] < ti:
                        continue
                best = p
        return None if best is None else round(best)
    # the buy rule (equip_feed.price, owner 2026-11-28): the group's last LAST_N sales before the offer, its live asks by
    # other sellers and its cheapest unsold copy, as the buyer has them; our list fair ("sell") and N
    sales_at = {}

    def buy_price(i, item, c, ti, seller, serial):
        if item not in sales_at:
            by = {}
            for cc, ts, p, sl, sr in st.execute("SELECT cell, t, price, seller, serial FROM e_sale WHERE item = ?", (item,)):
                by.setdefault(cc, []).append((ts, p, sl, sr))
            for k in fresh.get(item, ()):
                by.setdefault(int(R["cell"][k]), []).append((int(t[k]), float(R["price"][k]), names[int(R["seller"][k])],
                                                             skeys.get(int(R["serial"][k]))))
            sales_at[item] = {cc: sorted(v, key=lambda x: x[0]) for cc, v in by.items()}
        g = sales_at[item].get(c, [])
        k = bisect.bisect_left(g, (ti,))
        P, W, C = w["live"](item, ti, int(R["serial"][i]))
        m = C == c   # (the copy's own ask left out by live(); its seller's other copies count)
        sv = stood(item, c, ti, seller, serial)
        grp = {"s": [[p, sl, sr, ts] for ts, p, sl, sr in g[max(0, k - LAST_N):k]],
               "a": [[round(10 ** float(p)), names[int(ww)], None] for p, ww in zip(P[m], W[m])], "w": [[sv, "", None]] if sv is not None else [],
               "n4": sum(0.5 ** ((ti - x[0]) / (EF.HALF_D * 24 * H)) for x in g[:k]), "n4_ms": ti}   # (N from every earlier sale)
        return EF.price(grp, seller, serial, now_ms=ti), sv
    # this run's rows of the tab priced and kept (e_tab), the ones it prices again taken out first; then every kept row
    # of the last `hours` written as the tab shows it now (its kind, label and spread as they are now)
    st.execute("BEGIN")
    if w["lo"] is None:
        st.execute("DELETE FROM e_tab")
    else:
        st.execute("DELETE FROM e_tab WHERE t > ?", (w["lo"],))
    ins = []
    for i in win.tolist():
        ex = w["extra"][i]
        machine, ch, rm, expires, shop = (None, ex[1], ex[2], None, ex[0]) if real[i] else ex[:5]
        seller = names[int(R["seller"][i])]
        if seller in OURS:
            continue
        item, c, ti = int(R["item"][i]), int(R["cell"][i]), int(t[i])
        row = [int(real[i]), int(R["id"][i]), ti, item, c, float(R["price"][i]), seller, skeys.get(int(R["serial"][i])), machine,
               ch, rm, shop, 1 if expires else 2, None, None, None, None, None, None]
        if not expires and ident[i]:
            q, w_ = buy_price(i, item, c, ti, seller, skeys.get(int(R["serial"][i])))
            if q is not None:
                row[12:] = [0, q["sell"], q["N"], int(w["ns"][i]), js(_evidence(w, i)),
                            round(10 ** w["c1"][i]) if np.isfinite(w["c1"][i]) else None, w_]
        ins.append(row)
    st.executemany("INSERT OR REPLACE INTO e_tab VALUES (" + ",".join("?" * 19) + ")", ins)
    st.execute("DELETE FROM e_tab WHERE t < ?", (since - H,))
    st.execute("COMMIT")
    del ins
    out_rows, timed, unpriced, used = [], 0, 0, set()
    for (real_, ti, item, c, price, seller, serial, machine, ch, rm, shop, what, F, N, ns_, ev, c1, w_) in st.execute(
            "SELECT real, t, item, cell, price, seller, serial, machine, ch, rm, shop, what, fair, n_w, ns, ev, c1, w FROM e_tab "
            "WHERE t >= ? ORDER BY real DESC, CASE WHEN real = 1 THEN id ELSE t END, id", (since,)):   # (the run's own order)
        if what == 1:
            timed += 1
        elif what == 2:
            unpriced += 1
        else:
            g, sg = self.seg(item, c)[0], None
            sg = sig[g]
            out_rows.append([local(ti), machine, ch, rm, gi[item][0], self.label(item, c), KINDS[g], round(price), round(F),
                             round(float(np.log10(price / F) / sg), 2), round(100 * (10 ** float(sg) - 1), 1), "sales", ns_,
                             s24.get(item, 0), item, ti, c, sx(seller) if seller is not None else -1, kx(serial), json.loads(ev),
                             seller, shop, c1, real_, w_, round(N, 3)])
            used.add(item)
    out_rows.sort(key=lambda x: x[9])
    spread = {kind: {"sales": [round(100 * (10 ** sig[g] - 1), 1), len(res[g])]} for g, kind in enumerate(KINDS) if len(res[g])}
    meta = {"since": local(since), "until": local(until), "hours": hours, "n": len(out_rows), "n_timed": timed, "n_unpriced": unpriced,
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"), "fee": 0.03, "spread": spread,
            "sales": st.execute("SELECT COUNT(*) FROM e_sale").fetchone()[0] + n_fresh,
            "listed": st.execute("SELECT COUNT(*) FROM e_copy").fetchone()[0] + int((mine & ~real & (t > keep)).sum()), "last_n": LAST_N,
            "rule": {"cap": BR_.RULE_CAP, "A": BR_.RULE_A["equip"], "C": BR_.RULE_C[BR_.ACCOUNTS]["equip"], "half_d": BR_.RULE_HALF_D}}   # (the page's bid)
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write('{"meta":' + js(meta) + ',"cols":' + js(COLS) + ',"rows":' + js(out_rows) + ',"sales":{')
        del out_rows
        # every sale of the items shown, in time order (the page's evidence tables)
        for n, item in enumerate(sorted(used)):
            rows = [[tt, round(p), c, sx(seller) if seller is not None else -1, kx(serial), seller, shop, ch, rm, after]
                    for tt, p, c, seller, serial, shop, ch, rm, after in st.execute(
                        "SELECT t, price, cell, seller, serial, shop, ch, rm, after FROM e_sale WHERE item = ? ORDER BY t, sid", (item,))]
            for i in fresh.get(item, ()):
                seller = names[int(R["seller"][i])]
                rows.append([int(t[i]), round(float(R["price"][i])), int(R["cell"][i]), int(R["seller"][i]) if seller is not None else -1,
                             int(R["serial"][i]), seller] + list(w["extra"][i]))
            fh.write(("," if n else "") + f'"{item}":' + js(rows))
        fh.write('},"cells":{')
        for n, item in enumerate(sorted(used)):
            fh.write(("," if n else "") + f'"{item}":' + js([self.label(item, c) for c in range(self.items[item]["cells"])]))
        fh.write("}}")
    os.replace(tmp, os.path.join(out, "quotes.json"))
    # the buyer's table (equip_feed.py): per item and group with IDENT_MIN or more sales, its last LAST_N sales and its
    # live asks now
    t_cut = int(t[mine].max()) + 1 if mine.any() else w["hi"] + 1

    n4_at = lambda ts: 0.5 ** ((t_cut - ts) / (EF.HALF_D * 24 * H))   # noqa: E731  (a sale's weight in N at the table's time)

    def groups_of(item, last, count, n4):
        """An item's groups with enough sales, this run's sales not kept yet added: '"<item>":{...}' or None."""
        for i in fresh.get(item, ()):
            c = int(R["cell"][i])
            count[c] = count.get(c, 0) + 1
            n4[c] = n4.get(c, 0.0) + n4_at(int(t[i]))
            last.setdefault(c, []).append([round(float(R["price"][i])), names[int(R["seller"][i])], skeys.get(int(R["serial"][i])),
                                           int(t[i])])
        groups = {}
        for c, rows in last.items():
            if count[c] >= EF.IDENT_MIN:
                final, L = self.finals[(item, c)]
                groups[c] = (EF.key_of(final, L), {"s": rows[-LAST_N:], "a": [], "w": [], "n4": round(n4.get(c, 0.0), 4), "n4_ms": t_cut})
        if groups:   # each copy listed in the last STOOD_D days, at its latest listing, not seen sold since (equip_feed.price)
            sold = dict(st.execute("SELECT serial, MAX(t) FROM e_sale WHERE item = ? AND serial IS NOT NULL GROUP BY serial", (item,)))
            for c, p, seller, serial, ta in st.execute("SELECT cell, price, seller, serial, MAX(t) FROM e_ask WHERE item = ? "
                                                       "GROUP BY serial", (item,)):   # (each copy's newest listing: who lists it now)
                if (c in groups and ta >= t_cut - EF.STOOD_D * 24 * H and seller not in OURS   # (our own stores': no offers to us)
                        and sold.get(serial, -1) < ta):
                    groups[c][1]["w"].append([round(p), seller, serial])
            for _, g in groups.values():   # (only the cheapest counts: each seller's cheapest, 3 sellers cover the
                by = {}                    #  offering seller and copy, which the buyer leaves out)
                for a in sorted(g["w"], key=lambda a: a[0]):
                    by.setdefault(a[1], a)
                g["w"] = list(by.values())[:3]
        if groups and item in w["asks"]:
            T, P, S, G, W, C = w["asks"][item]
            lo_, hi_ = np.searchsorted(T, t_cut - LIVE_H * H), np.searchsorted(T, t_cut)
            idx = np.arange(lo_, hi_)[G[lo_:hi_] >= t_cut]
            if len(idx):
                _, k = np.unique(S[idx][::-1], return_index=True)
                for j in idx[len(idx) - 1 - k]:
                    if C[j] in groups:   # (our own stores' listings too: a real offer buyers pick from, as the tab counts it
                        #  (owner, 2026-11-28: "it should be included right. it is a real offer"); store.equip_fair
                        #  leaves out the copies we hold, by serial, pricing one of ours)
                        groups[C[j]][1]["a"].append([round(10 ** float(P[j])), names[int(W[j])], skeys[int(S[j])]])
        return f'"{item}":' + js(dict(groups.values())) if groups else None
    tmp = os.path.join(out, "equip_feed.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        import buy_rule
        fh.write('{"meta":' + js({"snapshot_ms": t_cut - 1, "generated_ms": int(datetime.now().timestamp() * 1000), "curve": EF.CURVE,
                                  "rule": {"cap": buy_rule.RULE_CAP, "A": buy_rule.RULE_A["equip"], "C": buy_rule.RULE_C[buy_rule.ACCOUNTS]["equip"],
                                           "half_d": buy_rule.RULE_HALF_D},
                                  "min_fair": EF.MIN_FAIR, "cons_n": EF.CONS_N, "last_n": LAST_N}) + ',"items":{')
        cur, last, count, n4, n, done = None, {}, {}, {}, 0, set()

        def flush():
            nonlocal n
            if cur is not None and cur in self.typ:
                got = groups_of(cur, last, count, n4)
                if got:
                    fh.write(("," if n else "") + got)
                    n += 1
            done.add(cur)
        for item, c, p, seller, serial, ts in st.execute("SELECT item, cell, price, seller, serial, t FROM e_sale ORDER BY item, cell, t, sid"):
            if item != cur:
                flush()
                cur, last, count, n4 = item, {}, {}, {}
            count[c] = count.get(c, 0) + 1
            n4[c] = n4.get(c, 0.0) + n4_at(ts)
            rows = last.setdefault(c, [])
            rows.append([round(p), seller, serial, ts])
            if len(rows) > LAST_N:
                rows.pop(0)
        flush()
        for item in sorted(set(fresh) - done):   # (an item whose every sale is of this run)
            cur, last, count, n4 = item, {}, {}, {}
            flush()
        fh.write("}}")
    os.replace(tmp, os.path.join(out, "equip_feed.json"))
    return meta


Equip.write = _write
