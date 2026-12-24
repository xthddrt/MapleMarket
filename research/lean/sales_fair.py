"""Fair prices from sales only, kept up from the new sales alone (owner, 2026-12-06: "a fully no link sales framework and
sales only pricing logic for all items including unique equipments. and i want it to be only incrementally updated by
the data of the last 1 hour. not something you need to recompute the previously computed fairs from last refresh").

The rule since 2026-12-07, one for every group (an item; an equipment copy's group also its item, stats and slots left),
is fair_formula.py's (owner: "lets keep this one formula. lets implement this across all aspects of the code"):
  fair = S^w x (Q / premium)^(1 - w), w = Ns / (Ns + 0.05 Nq): S the group's sales median and Q its quote
         median (weighted medians of the side's last 60 sales / 300 quotes, half every N / 8 points, 2-10 for sales and
         3-50 for quotes), Ns and Nq the side's points, each halving every day (every kind the blend, the settings
         since 2026-12-14: fair_formula.py); a quote: an unsold listing of the first read
         of a shop (one opening: the game's seller and shop ids), our own stores' as anyone's since 2026-12-15
         (OWNER_DECISIONS 251), whatever its price (no ask cap since 2026-12-16: OWNER_DECISIONS 265); left out: an
         equipment offer one of our buy orders was sent for (own_quotes, since 2026-12-15)
  sigma = half the 16th-84th percentile gap of its last 50 misses (a sale against the fair just before it), 0.1 under 10
Each group keeps its recent sales (the last 24 h, at least 60), its misses and, in the state's quote table, its last
300 quotes; each run reads the sales and the scans added since the last one (by id), in time order, and works out again
only the groups that got one (a group's quote points are read only when it gets a new one). An equipment item's own
row (its copies' sales as its normal copy's) has no quotes: its sales median. An equipment copy's fair is worked out by
the buyer (equip_feed.price) from the table below: its group's sales, and the group's N and quote side from here.
Smoothed since 2026-12-18 (owner: "implement k = 1 smoothing for fair price blend going forward"; OWNER_DECISIONS 290):
the fair each run writes, an item's (the Fair tab's line and table, the feed's "blend") and an equipment copy's (the
buyer's table's "bl", over "bl0" the blend it was smoothed from: equip_feed.price), is the one the run before wrote moved
toward the blend of now by fair_formula.smooth's share of this run's sales and quotes; nothing new: it stays; never under
the lower of the two medians. A group's first run since then starts at its blend (no backfill). Giveaways, sales at or under
pricing.cheap_line, are out of the fair's sales median and N since 2026-12-24 (OWNER_DECISIONS 328: list_side; a sale keeps its
mark), not out of "S" and "N", which we buy by. A run from the first
sale draws the Fair tab's line sale by sale, unsmoothed, as before, and the smoothing starts at its end.
No links between shop reads, no equipment model. A shop read again (sales.py per read: its new
sale replaces the earlier one of the same slot) replaces that slot's kept sale here too.
A never-sold group keeps its quote side in the state and has no fair anywhere (nothing buys, lists or values by it).

Measured on the local copy to 2026-12-03 (non-equipment, the next sale's miss over 7 days): today's fair 3.96% median,
this rule 4.00%; a fixed last-20 rule 4.29%.

Writes what the live processes read, in the shapes they read:
  <out>/fair_web/items.json, item/<key>.json, hist/<key>.jsonl   the Fair price tab (fair_item.assemble), a line a run
  <out>/equip_deviation_web/equip_feed.json                       the buyer's equipment table (equip_feed.price): a
                                                                  group's last 20 sales, and the listings its two
                                                                  rules read (owner, 2026-12-06: "add the buy cap at
                                                                  cheapest copy unsold in 3 days and under 10 identical
                                                                  list at cheapest other ask we wouldn't buy rules"):
                                                                  "w" the copies read in the last 3 days and not seen
                                                                  sold, "a" those read in the last 6 h; and the
                                                                  formula's other numbers: "ns", "nt" the group's
                                                                  sales N and its time, "q", "nq", "nqt" its quote
                                                                  median, N and its time
and refresh.py makes <out>/feed_web from the table (feed.py, as before). The Equipment deviation tab (equip_tab) only
when asked for (tabs(); owner, 2026-12-06: "deviations and equipments page we only refresh if i click it").

    state: <state>/sales_fair.db (meta, grp; quote: a group's quote points, median and N; shop: the shops read;
           ask: each equipment copy's latest unsold listing, kept 4 days, from the listings added since the last run, by id)
"""
import bisect
import collections
import json
import math
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import own_sales  # noqa: E402
import pricing as P  # noqa: E402  (each kind's fair rule and premium, the credible low)
import trade_items  # noqa: E402
from fair_item import line_since  # noqa: E402,F401  (deviation.py reads an item's line with it)
from low_offers import TAKE_SLACK_MS  # noqa: E402
from trade_items import RECHARGE  # noqa: E402
OURS_LOWER = {x.lower() for x in trade_items.OUR_SELLERS}   # (a sale row's "o": our own store's)

KIND = {"sold": "s", "partial": "p", "sold_on_first_sight": "f", "partial_on_first_sight": "pf"}

KEEP_MIN, KEEP_Q = F.keep(F.SALES), F.keep(F.QUOTES)   # (what a median reads: 60 sales, 300 quotes; the last 24 h's sales
#                                                         kept too if more, for the Fair tab's 24 h change)
QUOTES_HELD = 3_000     # groups' quote points in memory at once (a run from the first scan writes out the half used
#                         longest ago as it goes; 8,000, all written at once, took ~250 MB and 21 of its 25 minutes
#                         on the local copy, the PC out of memory at the 24th, 2026-12-07)
LINES_HELD = 50_000     # sales' Fair tab rows in memory at once (the same)
LINE_STEP = math.log10(1.01)   # the Fair tab's line gets a point when quotes alone moved an item's fair this far
MODEL = "four_fair_5"   # (the state's and the Fair tab files' model: one made by another is never read on, see run;
#                          _3: the 1M cap of fair_formula.PRICE_MAX and the 2-sale copies are in the kept points, so a
#                          state built before them is refused, not seeded; _4: c = 0.1 and the premiums 1.05 / 1.04 /
#                          1.10 / 1.10, every Fair tab line built again from the first sale (owner, 2026-12-09: "fully
#                          refit everything with it and publish it")); _5: the blend for every kind, N halving every day,
#                          sales H 2-10, C 20, the newest 60 sales / 300 quotes, every line built again from the first sale
#                          (owner, 2026-12-14: "i want new fair to fully reflect this"; OWNER_DECISIONS 215)
MISS_N, SIGMA_N, SIGMA_DEFAULT, SIGMA_MIN = 50, 10, 0.1, 0.005
EQ_LAST_N = 20          # an equipment group's sales in the buyer's table's "s" (equip_feed.price weighs them itself)
DAY = 86_400_000
OWN_BACK = 1   # days of our buy orders before the newest one done that each run looks at again (own_quotes)
FAIR_MODEL = ("every kind (owner 2026-12-14): fair = S^w x (Q / premium)^(1 - w), w = Ns / (Ns + 0.05 Nq), the one there is "
              "when only one; what we buy on: the lower of S and Q / premium, then the credible low "
              "and the other sellers' offers (pricing.py: 15% band, none for NX); S the "
              "sales median, Q the quote median (first-scan asks; weighted medians of the newest 60 sales / 300 quotes, half every "
              "N / 8 points, 2-10 sales, 3-50 quotes), Ns and Nq the sales and quotes counted with a 1-day half-life; premium "
              "1.06 stackables, 1.04 scrolls, 1.10 NX, 1.09 equipment (owner 2026-12-15); the blend shown smoothed (owner "
              "2026-12-18): each refresh moves it n / (n + n before + 1) of the way to the formula's, n the sales and quotes / 20 "
              "read since the refresh before, never under the lower of the two; a sale at or under 0.80 x the lower of the medians x the chance it sells is left out of the "
              "fair's sales side, not of what we buy on (owner 2026-12-24); "
              "sigma half the 16th-84th percentile gap of the last 50 "
              "misses; kept up from the new sales and scans only")
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS grp (key TEXT PRIMARY KEY, g TEXT);
CREATE TABLE IF NOT EXISTS quote (key TEXT PRIMARY KEY, pts TEXT, q REAL, n REAL, nt INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS shop (k TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ask (item INTEGER, serial TEXT, seller TEXT, ck TEXT, t INTEGER, price REAL,
                                PRIMARY KEY (item, serial)) WITHOUT ROWID;
"""
LIVE_H = 6              # a copy read this recently is listed now (equip_feed.price's "a"; research/lean/equip.py's LIVE_H)
NEW_ASKS = """
SELECT l.item_id, l.serial, l.stats, l.price, l.expires_at, c.seller, julianday(c.scanned_at)
FROM listings l CROSS JOIN scans c ON c.id = l.scan_id
WHERE l.id > ? AND l.id <= ? AND l.sold = 0 AND l.price > 0 AND l.serial IS NOT NULL AND l.stats IS NOT NULL AND l.item_id IS NOT NULL"""
NEW_SCANS = "SELECT id, seller_id, shop_id, julianday(scanned_at), seller FROM scans WHERE id > ? AND id <= ? ORDER BY id"
NEW_QUOTES = """
SELECT l.id, l.item_id, l.price, l.bundle_size, f.t, l.stats, l.expires_at
FROM temp.fs f CROSS JOIN listings l ON l.scan_id = f.id WHERE l.sold = 0 AND l.price > 0"""
NEW_SALES = """
SELECT x.id, x.item_id, x.unit_price, x.bundle_size, x.quantity, x.quantity_assumed, julianday(x.seen_at),
       julianday(x.sold_after), x.kind, x.channel, x.room, c.seller, c.seller_id, c.shop_id, l.position, l.serial, l.stats,
       l.expires_at
FROM sales x JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id
WHERE x.id > ? AND x.id <= ? ORDER BY {}"""
# (a run from the first sale reads them in time order: a sale put in late, ours from the ledger since 2026-12-16
#  (own_sales), has a new id and its own old time; a run that goes on reads by id, what came in since)
BY_ID, BY_TIME = "x.id", "julianday(x.seen_at), x.id"


def jd_ms(jd):
    """A julian day as ms since 1970 (None for none)."""
    return None if jd is None or not math.isfinite(jd) else int(round((float(jd) - 2440587.5) * DAY))


def rnd(x, sig=4):
    """x to sig significant digits (whole mesos at and above 10^sig), None for NaN."""
    if x is None or not math.isfinite(float(x)):
        return None
    x = float(x)
    if x == 0:
        return 0
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(x)))))
    v = round(x, d)
    return int(v) if d == 0 or v == int(v) else v


def kind_of(category, is_cash):
    if is_cash is None or is_cash:   # (an item the game's table doesn't have: NX)
        return "NX"
    return "equipment" if category == "Equip" else "stackable"


def meta(st, k, default=None):
    r = st.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return default if r is None else json.loads(r[0])


def set_meta(st, k, v):
    st.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, json.dumps(v)))


def anchor(db, st, k):
    """The last sale read, kept under k (an id), checked against the sale it was: its read and listing, kept under k +
    "_ref". The server works a read's sales out again now and then (central_server.record_sales deletes them and adds
    them anew): new ids. On 2026-12-09 the sales since Dec 5 moved up 85,639 ids, and the next run would have read 82,398
    sales twice (owner: "yes build the GUARD For renumbering"). That sale's id now; gone, the newest sale of the reads
    up to its own."""
    last, ref = meta(st, k, 0), meta(st, k + "_ref")
    if not last or not ref:
        return last
    row = db.execute("SELECT scan_id, listing_id FROM sales WHERE id = ?", (last,)).fetchone()
    if row is not None and list(row) == ref:
        return last
    now = db.execute("SELECT MAX(id) FROM sales WHERE scan_id = ? AND listing_id IS ?", ref).fetchone()[0]
    if now is None:
        now = db.execute("SELECT MAX(id) FROM sales WHERE scan_id <= ?", (ref[0],)).fetchone()[0] or 0
    return now


def mark(db, st, k, sid):
    """sid kept under k as the last sale read, with the sale it is (anchor)."""
    set_meta(st, k, sid)
    row = db.execute("SELECT scan_id, listing_id FROM sales WHERE id = ?", (sid,)).fetchone()
    set_meta(st, k + "_ref", list(row) if row else None)


def new_group(first):
    # s: [t, log price, qty, seller, serial, slot, fair after]; m: misses; n: sales ever; S: the sales median (log);
    # N, Nt: the sales N as of its newest sale, and that sale's time; f: the fair after its newest sale (log); fl: the
    # fair of the Fair tab line's last point; f0: the fair after the newest sale no longer kept (the table's 24 h change);
    # sf, sn: the smoothed fair the last run wrote (log) and the sales and quotes it read (smooth)
    # A sale's 8th field, 1: a giveaway (pricing.CHEAP_SALE, OWNER_DECISIONS 328), in S and N (what we buy by), not in the fair's
    # own side: SL, NL, NLt (list_side), there only while the group keeps such a sale
    return {"s": [], "m": [], "n": 0, "first": first, "S": None, "N": 0.0, "Nt": None, "f": None, "f0": None}


def fair_at(g, q, prem, now, kind=None):
    """The group's fair (log) as of now: the blend (fair_formula.fair, THE fair of every kind since 2026-12-14; OWNER_DECISIONS
    215) on its sales median and N and its quote side q ([median, N, N's time], None: no quotes), prem its kind's premium
    (pricing.KINDS). kind: unused (what we buy on, the lower of the two medians, is
    worked out from the table's medians: research/lean/feed.step1, equip_feed.price; pricing.fair)."""
    s, n, nt = list_side(g)
    return F.fair(s, F.n_at(n, nt, now), q[0] if q else None, F.n_at(q[1], q[2], now) if q else 0.0, prem)


def cheap(r):
    """A kept sale marked a giveaway (its 8th field)."""
    return len(r) > 7 and bool(r[7])


def list_side(g):
    """(median, N, N's time) of the sales THE fair goes by: without the giveaways ("SL", "NL", "NLt"), else all."""
    return (g["SL"], g["NL"], g["NLt"]) if g.get("SL") is not None else (g["S"], g["N"], g["Nt"])


def relist(g, half=None):
    """The fair's own sales side worked out again from the kept sales ("SL", "NL", "NLt"); gone when none kept is a giveaway, or
    all are (then every sale counts). Its N: the group's less the giveaways'."""
    rows = [r for r in g["s"] if not cheap(r)]
    if not rows or len(rows) == len(g["s"]):
        for k in ("SL", "NL", "NLt"):
            g.pop(k, None)
        return
    t = rows[-1][0]
    n = max(0.0, g["N"] - sum(0.5 ** (max(0.0, g["Nt"] - r[0]) / F.HALF_MS) for r in g["s"] if cheap(r)))
    g["NL"], g["NLt"] = max(1.0, n * 2 ** ((g["Nt"] - t) / F.HALF_MS)), t   # (as of the newest of them)
    g["SL"] = F.wmedian([r[1] for r in rows[-KEEP_MIN:]], half or F.half_n(g["NL"], F.SALES))


def line_of(g, q, k):
    """The giveaways' line (log) of the group as it stands (pricing.cheap_line); q its quote side, k its pricing kind."""
    return P.cheap_line(k, g["S"], g["N"], q[0] if q else None, q[1] if q else 0.0, g["n"])


def mark_cheap(groups, quotes, kind_of_key, log):
    """One time (meta "cheap"): the kept sales marked as the rule would have (pricing.cheap_marks: by the group's own sales and
    quotes before each), and the fair of a group it moves started again at its blend, not smoothed there from the old one
    (owner, 2026-12-24: "anything below that we don't include in sales median"; OWNER_DECISIONS 328). Returns the groups changed."""
    changed, n = set(), 0
    for k, g in groups.items():
        if len(g["s"]) < 2 or not g.get("N"):
            continue
        kd = kind_of_key(k)
        top = max(r[1] for r in g["s"][-90:]) + math.log10(P.CHEAP_SALE)
        if all(r[1] > top for r in g["s"][-90:]):   # (none under 0.80 x the dearest: no line can reach one)
            continue
        r = quotes.st.execute("SELECT pts FROM quote WHERE key = ?", (k,)).fetchone()
        half = F.SALES_HALF_FIXED.get(k)
        marks = P.cheap_marks(kd, [(x[0], x[1]) for x in g["s"]], [(x[0], x[2]) for x in json.loads(r[0])] if r else [], half)
        if not any(marks):
            continue
        for x, m in zip(g["s"], marks):
            if m:
                x[7:] = [1]
                n += 1
        relist(g, half)
        if g.get("SL") is not None and abs(g["SL"] - g["S"]) > 1e-9:
            g.pop("sf", None)
        changed.add(k)
    log(f"sales fair: {n:,} kept sales of {len(changed):,} groups marked giveaways, out of their fair's sales median")
    return changed


def smooth(g, raw, n, floor, fresh=False):
    """The group's fair (log) as this run writes it (fair_formula.smooth; OWNER_DECISIONS 290): the one the run before wrote
    ("sf") moved toward raw, its blend now, by the share of n, the sales and quotes x Q_SAY this run read of it, beside
    those the run before read ("sn"); never under floor, the lower of the two medians. fresh (a run from the first sale)
    or none before: raw. "sf" and "sn" kept in g."""
    f = F.smooth(None if fresh else g.get("sf"), raw, n, g.get("sn", 0.0), floor)
    g["sf"], g["sn"] = f, 0.0 if fresh else round(n, 6)
    return f


def add_sale(g, t, lp, qty, seller, serial, slot, keep_all=True, q=None, prem=1.0, kind=None, half=None, line=None):
    """The sale into its group; returns the fair (log) just before it, as of its time (None: none yet). q, prem, kind:
    fair_at's. half: the group's fair_formula.SALES_HALF_FIXED (its sales median's H; None: the formula's). line: the giveaways'
    (line_of, as the run began): a sale at or under it is marked, out of the fair's own sales side."""
    before = fair_at(g, q, prem, t, kind)
    s = g["s"]
    if slot is not None:   # (the same slot read again: this read's sale replaces the kept one)
        for i in range(len(s) - 1, -1, -1):
            if s[i][5] == slot:
                g["N"] = max(0.0, g["N"] - 0.5 ** (max(0.0, g["Nt"] - s[i][0]) / F.HALF_MS))
                del s[i]
                g["n"] -= 1
                break
    i = len(s) if not s or t >= s[-1][0] else bisect.bisect_right([r[0] for r in s], t)   # (mostly in time order)
    s.insert(i, [t, lp, qty, seller, serial, slot, None] + ([1] if line is not None and lp <= line else []))
    g["n"] += 1
    g["N"], g["Nt"] = F.add_n(g["N"], g["Nt"], t)
    if before is not None:
        g["m"] = (g["m"] + [lp - before])[-MISS_N:]
    k, n24, cut = len(s), 0, s[-1][0] - DAY
    while n24 < k and s[k - 1 - n24][0] > cut:
        n24 += 1
    g["S"] = F.wmedian([r[1] for r in s[-KEEP_MIN:]], half or F.half_n(g["N"], F.SALES))
    relist(g, half)
    g["f"] = fair_at(g, q, prem, g["Nt"], kind)
    s[i][6] = g["f"]
    if not keep_all:   # (an equipment group: all its median can ask for; the buyer's table takes its part of them)
        del s[:-KEEP_MIN]
    else:
        keep = max(KEEP_MIN, n24)
        if len(s) > keep:
            g["f0"] = s[len(s) - keep - 1][6]
            del s[:len(s) - keep]
    return before


def once(db, fair_out, groups, one, side, log):
    """One time (owner, 2026-12-16: "we need to make sure our sales only gets included once"; OWNER_DECISIONS 263): the
    scraper's copies of our own stores' sales out of the kept groups and the Fair tab's sales, where our ledger's copies
    are in too (both were read before the scraper's left the sales, OWNER_DECISIONS 255). The fair line so far stays as
    drawn. side(key): the group's (quote side, premium, kind). Returns the groups changed."""
    gone, alone = own_sales.uncounted(db, trade_items.OUR_SELLERS)
    slots, reads = collections.defaultdict(set), collections.defaultdict(set)
    for (item, slot), seen in gone.items():
        k = str(one.get(item, item))
        slots[k].add(slot)
        reads[k].update((t, ch, rm) for t, ch, rm in seen)
    changed, n, left = set(), 0, 0
    for k, g in groups.items():
        drop = slots.get(k.split("|", 1)[0])
        out = [r for r in g["s"] if r[5] in drop] if drop else []
        if not out:
            continue
        if len(out) == len(g["s"]):   # (the ledger's copy isn't in this group: its stats weren't known)
            left += len(out)
            continue
        g["s"] = [r for r in g["s"] if r[5] not in drop]
        g["n"] -= len(out)
        g["N"] = max(0.0, g["N"] - sum(0.5 ** (max(0.0, g["Nt"] - r[0]) / F.HALF_MS) for r in out))
        g["N"] *= 2 ** ((g["Nt"] - g["s"][-1][0]) / F.HALF_MS)   # (as of its newest sale left)
        g["Nt"] = g["s"][-1][0]
        g["S"] = F.wmedian([r[1] for r in g["s"][-KEEP_MIN:]], F.SALES_HALF_FIXED.get(k) or F.half_n(g["N"], F.SALES))
        relist(g, F.SALES_HALF_FIXED.get(k))
        g["f"] = fair_at(g, *side(k)[:2], g["Nt"], side(k)[2])
        changed.add(k)
        n += len(out) if "|" not in k else 0
    rows = 0
    for k, seen in reads.items():
        path = os.path.join(fair_out, "hist", f"{k}.jsonl")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            lines = [json.loads(x) for x in fh]
        had = sum(len(d.get("s", ())) for d in lines)
        for d in lines:
            if "s" in d:
                d["s"] = [r for r in d["s"] if (r[0], r[6], r[7]) not in seen]
        now = sum(len(d.get("s", ())) for d in lines)
        if now < had:
            with open(path + ".tmp", "w", encoding="utf-8") as fh:
                fh.writelines(json.dumps(d, separators=(",", ":")) + "\n" for d in lines)
            os.replace(path + ".tmp", path)
            rows += had - now
    log(f"sales fair: our sales once each: the scraper's copy of {n:,} out of {len(changed):,} groups, {rows:,} out of the Fair "
        f"tab's sales ({alone:,} of its reads have no sale in our ledger, {left:,} the only copy of their group: kept)")
    return changed


class Quotes:
    """Every group's quote side, in the state's quote table: num[key] = [median (log), N, N's time] for all of them, a
    group's points ([t, the listing's id, log price], oldest first) only while it gets new ones."""

    def __init__(self, st):
        self.st = st
        self.num = {k: [q, n, nt] for k, q, n, nt in st.execute("SELECT key, q, n, nt FROM quote")}
        self.pts = {}

    def add(self, key, t, rid, lp):
        p = self.pts.pop(key, None)   # (taken out and put back last: the dict's order is by latest use)
        if p is None:
            if len(self.pts) >= QUOTES_HELD:
                self.flush(QUOTES_HELD // 2)
            r = self.st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
            p = [tuple(x) for x in json.loads(r[0])] if r else []
        self.pts[key] = p
        bisect.insort(p, (t, rid, lp))
        del p[:-KEEP_Q]   # (the oldest: never among the newest KEEP_Q again, whatever comes later)
        num = self.num.get(key) or self.num.setdefault(key, [None, 0.0, None])
        num[1], num[2] = F.add_n(num[1], num[2], t)
        num[0] = None     # (its median: worked out when asked for)

    def get(self, key):
        num = self.num.get(key)
        if num is not None and num[0] is None:
            num[0] = F.wmedian([x[2] for x in self.pts[key]], F.half_n(num[1], F.QUOTES))
        return num

    def drop(self, key, rid, until):
        """Listing rid's point out of its group, if it is there and not later than until (ms): its median and N without
        it; a group with no other point has no quote side again. True: it was there."""
        num = self.num.get(key)
        if num is None:
            return False
        p = self.pts.get(key)
        if p is None:
            r = self.st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
            p = [tuple(x) for x in json.loads(r[0])] if r else []
        gone = next((x for x in p if x[1] == rid and x[0] <= until), None)
        if gone is None:
            return False
        p.remove(gone)
        if not p:
            del self.num[key]
            self.pts.pop(key, None)
            self.st.execute("DELETE FROM quote WHERE key = ?", (key,))
            return True
        self.pts[key] = p
        num[0], num[1] = None, max(0.0, num[1] - 0.5 ** (max(0.0, num[2] - gone[0]) / F.HALF_MS))
        return True

    def flush(self, n=None):
        """The groups with new points written to the state (inside the run's transaction) and out of memory: all of
        them, or the n used longest ago."""
        keys = list(self.pts)[:n]
        self.st.executemany("INSERT OR REPLACE INTO quote VALUES (?, ?, ?, ?, ?)",
                            [(k, json.dumps(self.pts[k], separators=(",", ":")), *self.get(k)) for k in keys])
        for k in keys:
            del self.pts[k]


def new_quotes(db, st, gi, perm, last_scan, max_scan, one=None):
    """(key, t ms, listing id, log price) of every quote of the scans in (last_scan, max_scan], in scan order: the unsold
    listings of the first read of each shop, ours as anyone's (OWNER_DECISIONS 251). A shop: one opening, the game's
    seller id and shop id (the state's shop table: those read before; a scan without them: a shop of its own). Not
    scans.session_id: every scan is its own session since sales.py's cc1056a (2026-12-05), and before it the two named the same first reads
    (54,511 of 54,520 on 12-04)."""
    # shortcut: the shop table keeps every shop ever read (~50,000 a day, ~1.5 MB); drop those older than a month if it
    # ever weighs on the state.
    db.execute("CREATE TEMP TABLE IF NOT EXISTS fs (id INTEGER PRIMARY KEY, t INTEGER)")
    db.execute("DELETE FROM temp.fs")
    first = []
    for sid, seller_id, shop_id, jd, _ in db.execute(NEW_SCANS, (last_scan, max_scan)):
        new = (seller_id is None or shop_id is None or
               st.execute("INSERT OR IGNORE INTO shop VALUES (?)", (f"{seller_id}|{shop_id}",)).rowcount == 1)
        if new and jd is not None:
            first.append((sid, jd_ms(jd)))
    db.executemany("INSERT INTO temp.fs VALUES (?, ?)", first)
    del first
    key_of = {}
    for rid, item, price, bundle, t, stats, exp in db.execute(NEW_QUOTES):
        if item is None or (exp is not None and item in perm):
            continue
        pe = float(price) if item // 10000 in RECHARGE else price / (bundle or 1)
        if not 0 < pe <= F.PRICE_MAX.get(item, math.inf):
            continue
        cat, cash = gi.get(item, (None, None, None))[1:]
        if cat == "Equip" and cash != 1:
            if stats not in key_of:
                if len(key_of) > 50_000:   # (the same copy read again has the same text: kept small)
                    key_of.clear()
                key_of[stats] = EF.copy_key(stats) if stats else None
            if key_of[stats] is None:
                continue
            yield f"{item}|{key_of[stats]}", t, rid, math.log10(pe)
        else:
            yield str((one or {}).get(item, item)), t, rid, math.log10(pe)


def ours_once(groups, quotes, fresh, now, log):
    """One time: our own stores' sales and offers count as one again (owner, 2026-12-24: "let's revert the last change we made in
    terms of our sales and quotes being worth 2x"; OWNER_DECISIONS 319). From 07:37 CST that day the kept N's and medians had
    each of ours twice, its quote points marked by a 4th field: the N's less the second one, the medians again, the marks gone.
    What goes out counts as this run's news (fresh: smooth), as it did coming in. Returns the groups changed."""
    left, changed, n = lambda t, u: 0.5 ** (max(0.0, u - t) / F.HALF_MS), set(), 0   # noqa: E731
    for k, g in groups.items():
        t = [r[0] for r in g["s"] if (r[3] or "").lower() in OURS_LOWER]
        if not t:
            continue
        g["N"] = max(0.0, g["N"] - sum(left(x, g["Nt"]) for x in t))
        g["S"] = F.wmedian([r[1] for r in g["s"][-KEEP_MIN:]], F.SALES_HALF_FIXED.get(k) or F.half_n(g["N"], F.SALES))
        relist(g, F.SALES_HALF_FIXED.get(k))
        if "|" in k:   # (a copy's "f" is its sales median)
            g["f"] = fair_at(g, None, 1.0, g["Nt"])
        fresh[k] += sum(left(x, now) for x in t)
        changed.add(k)
    for k in [k for k, in quotes.st.execute("SELECT key FROM quote WHERE pts LIKE '%,1]%'")]:
        p = json.loads(quotes.st.execute("SELECT pts FROM quote WHERE key = ?", (k,)).fetchone()[0])
        t, num = [x[0] for x in p if len(x) > 3], quotes.num[k]
        if not t:
            continue
        if len(quotes.pts) >= QUOTES_HELD:
            quotes.flush(QUOTES_HELD // 2)
        quotes.pts[k] = [tuple(x[:3]) for x in p]
        num[0], num[1] = None, max(0.0, num[1] - sum(left(x, num[2]) for x in t))
        fresh[k] += F.Q_SAY * sum(left(x, now) for x in t)
        n += 1
    log(f"sales fair: our own sales and offers count once again: the sales of {len(changed):,} groups, the offers of {n:,}")
    return changed


def same_item(db, groups):
    """{NX id: the id its sales and quotes count for}, of the NX ids one item: one name, category and period (the game's two
    White Label Rings, 1112100 / 1112222; owner, 2026-12-09: "the fair should just include all the data of all id that are
    the same item"; Megaphone's 90-day and 30-day ids stay apart, equipment by its id: Blue Moon, an earring and a top).
    The one: the id with the most sales so far (the lowest on a tie), so a running state keeps its own history."""
    by = collections.defaultdict(list)
    for i, name, cat, days in db.execute("SELECT DISTINCT item_id, name, category, nx_period_days FROM game_items "
                                         "WHERE is_cash = 1 AND name IS NOT NULL AND item_id IS NOT NULL"):
        by[(name, cat, days)].append(int(i))
    out = {}
    for ids in by.values():
        if len(set(ids)) > 1:
            top = min(ids, key=lambda i: (-(groups.get(str(i)) or {}).get("n", 0), i))
            out.update({i: top for i in ids if i != top})
    return out


def sigma(g):
    m = g["m"]
    if len(m) < SIGMA_N:
        return SIGMA_DEFAULT
    lo, hi = np.percentile(m, [16, 84])
    return max(SIGMA_MIN, float(hi - lo) / 2)


def open_state(folder):
    os.makedirs(folder, exist_ok=True)
    st = sqlite3.connect(os.path.join(folder, "sales_fair.db"), isolation_level=None)
    st.executescript("PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;" + SCHEMA)
    return st


def quote_fields(num):
    """A group's quote side as the buyer's table has it (equip_feed.price): its median, N and N's time; {}: no quotes."""
    return {"q": round(10 ** num[0]), "nq": round(num[1], 4), "nqt": num[2]} if num else {}


def run(db, st, out, log=print, whole=False, upto=None, upto_scan=None):
    """The groups brought up to the newest sale and scan, the files written. whole (the owner's word only): every sale and
    scan read again from the first (a run on an empty state does that by itself; one on an earlier model's state stops).
    upto, upto_scan: the sales and the scans (their listings with them) to these ids only: the tables as they stood
    then (a test's, a replay's). Returns {"sales", "quotes", "items", "s"}."""
    t0 = time.time()
    fair_out = os.path.join(out, "fair_web")
    if not whole and meta(st, "last_sale") is not None and meta(st, "model") != MODEL:
        raise SystemExit("sales fair: the state is an earlier model's: run once with --whole (the owner's word); nothing changed")
    first = whole or meta(st, "last_sale") is None
    if first:
        st.executescript("DELETE FROM meta; DELETE FROM grp; DELETE FROM quote; DELETE FROM shop;")
        if os.path.isdir(fair_out) and not os.path.exists(os.path.join(fair_out, MODEL)):
            # (the Fair tab files made by the model before: kept beside, not deleted)
            keep = fair_out + "_before_" + MODEL
            for sub in ("item", "hist"):
                if os.path.isdir(os.path.join(fair_out, sub)):
                    os.makedirs(keep, exist_ok=True)
                    shutil.move(os.path.join(fair_out, sub), os.path.join(keep, sub))
        for sub in ("item", "hist"):
            d = os.path.join(fair_out, sub)
            if os.path.isdir(d):
                shutil.rmtree(d)
        log("sales fair: from the first sale and scan")
    for sub in ("item", "hist"):
        os.makedirs(os.path.join(fair_out, sub), exist_ok=True)
    open(os.path.join(fair_out, MODEL), "w").close()
    last, last_scan = anchor(db, st, "last_sale"), meta(st, "last_scan", 0)
    if last != meta(st, "last_sale", 0):
        log(f"sales fair: the sales were numbered again on the server: the last one read, {meta(st, 'last_sale', 0):,}, "
            f"is {last:,} now")
    max_scan = upto_scan if upto_scan is not None else db.execute("SELECT COALESCE(MAX(id), 0) FROM scans").fetchone()[0]
    run_no = meta(st, "run", 0) + 1
    groups = {k: json.loads(g) for k, g in st.execute("SELECT key, g FROM grp")}
    gi = {int(i): (name, cat, cash) for i, name, cat, cash in db.execute(
        "SELECT item_id, name, category, is_cash FROM game_items WHERE item_id IS NOT NULL ORDER BY rowid DESC")}
    one = same_item(db, groups)   # (an NX id's sales and quotes: its item's)
    fkind = lambda item: P.fair_kind(item, *gi.get(item, (None, None, None))[1:])   # noqa: E731  (the fair's kind)
    premium = lambda item: P.KINDS[fkind(item)]["premium"]   # noqa: E731
    # the items seen listed without an expiry: their copies with one are another product (left out)
    perm = set(meta(st, "perm", []))
    last_listing = (db.execute("SELECT MAX(id) FROM listings").fetchone()[0] if upto_scan is None else
                    # (by the scan index: a plain MAX(id) ... scan_id <= ? walks every later listing, 30 s two weeks back)
                    db.execute("SELECT MAX(id) FROM listings WHERE scan_id = (SELECT MAX(scan_id) FROM listings WHERE scan_id <= ?)",
                               (max_scan,)).fetchone()[0]) or 0
    perm |= {r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE id > ? AND id <= ? AND listed_quantity IS NOT NULL "
                                      "AND expires_at IS NULL AND item_id IS NOT NULL", (meta(st, "last_listing", 0), last_listing))}
    # the state's writes of this run are one transaction: the quote points written as it goes, the groups at its end
    quotes = Quotes(st)
    st.execute("BEGIN")
    qit = new_quotes(db, st, gi, perm, last_scan, max_scan, one)
    nq, pending = 0, next(qit, None)

    def quotes_to(t):
        """The new quotes seen before t (None: all of them) into their groups: a sale meets the quotes there were before it."""
        nonlocal nq, pending
        while pending is not None and (t is None or pending[1] < t):
            quotes.add(*pending)
            fresh[pending[0]] += F.Q_SAY
            nq += 1
            pending = next(qit, None)
    changed, lines, n, newest, sold = set(), {}, 0, last, []
    fresh, new_rows = collections.Counter(), collections.defaultdict(list)   # (this run's sales and quotes x Q_SAY by group, and
    #                                                                          an item's new sale rows: smooth)
    if meta(st, "once") != 2:   # (2: the star and bullet sets too, left by the first one, 2026-12-16 21:35 UTC)
        if not first:
            changed |= once(db, fair_out, groups, one, lambda k: (None, 1.0, None) if "|" in k else (
                quotes.get(k), premium(int(k)), fkind(int(k))), log)
        set_meta(st, "once", 2)
    if meta(st, "ours"):   # (kept while each of ours counted twice: OWNER_DECISIONS 318)
        changed |= ours_once(groups, quotes, fresh, _newest_scan(db, max_scan) or 0, log)
        st.execute("DELETE FROM meta WHERE k = 'ours'")
    if not meta(st, "cheap"):
        if not first:
            quotes.flush()
            changed |= mark_cheap(groups, quotes, lambda k: "Equipment" if "|" in k else fkind(int(k)), log)
        set_meta(st, "cheap", 1)
    cheap_at = {}   # (each group's line for giveaways as it stood before this run's sales)

    def line_now(k, g, kd):
        """The giveaways' line of the group for this run's sales; a run from the first sale: as of each sale."""
        if first:
            return line_of(g, quotes.get(k), kd)
        if k not in cheap_at:
            cheap_at[k] = line_of(g, quotes.get(k), kd)
        return cheap_at[k]
    gen = int(time.time() * 1000)

    def write_lines():
        """The Fair tab: a history line for each item with new points, its recent file (a run from the first sale
        writes them out as it goes: several lines of one run)."""
        for k, ln in lines.items():
            with open(os.path.join(fair_out, "hist", f"{k}.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"r": run_no, **ln}, separators=(",", ":")) + "\n")
            name = gi.get(int(k), (None,))[0]
            tmp = os.path.join(fair_out, "item", f"{k}.json.tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"r": run_no, "generated_ms": gen, "key": k, "name": name, "fair_src": "sales"},
                                    separators=(",", ":")))
            os.replace(tmp, os.path.join(fair_out, "item", f"{k}.json"))
        lines.clear()
    for (sid, item, price, bundle, qty, assumed, seen, after, kind, ch, rm, seller, seller_id, shop_id, pos, serial, stats,
         exp) in db.execute(NEW_SALES.format(BY_TIME if first else BY_ID), (last, 1 << 62 if upto is None else upto)):
        newest = max(newest, sid)
        if item is None or price is None or qty is None or seen is None or (exp is not None and item in perm):
            continue
        pe = float(price) if item // 10000 in RECHARGE else price / (bundle or 1)
        if not 0 < pe <= F.PRICE_MAX.get(item, math.inf):
            continue
        t, lp = jd_ms(seen), math.log10(pe)
        quotes_to(t)
        slot = f"{seller_id}|{shop_id}|{pos}" if seller_id is not None and shop_id is not None and pos is not None else None
        k = str(one.get(item, item))
        name, cat, cash = gi.get(item, (None, None, None))
        equip = cat == "Equip" and cash != 1
        g = groups.get(k) or groups.setdefault(k, new_group(t))
        if equip:
            # An equipment sale counts for its item as its normal copy's price (owner, 2026-12-06: "do the old stat
            # adjusted model but use sales only fair price"): its price times the normal copy's sales median over its
            # own group's (item, stats and slots left; a copy group's "f" is its sales median: its quotes are the
            # buyer's to weigh, equip_feed.price), both as they stood before it; only a copy whose group has
            # EF.IDENT_MIN sales, as before. Its group has the sale either way (the buyer's table).
            # shortcut: the normal copy is the item's most-sold group, not the middle of its clean sales' stats
            # (equip.normal_copy); upgrade if an item's scrolled copy ever outsells its clean one.
            ck = EF.copy_key(stats)
            if serial:
                sold.append((item, EF.serial_key(serial), t))
            if ck is None:
                continue
            top = g.setdefault("top", [ck, 0])
            gc = groups.get(f"{item}|{ck}") or groups.setdefault(f"{item}|{ck}", new_group(t))
            gn = gc if ck == top[0] else groups[f"{item}|{top[0]}"]
            adj = (0.0 if gc is gn else gn["f"] - gc["f"] if gc["n"] >= EF.IDENT_MIN and gn["f"] is not None else None)
            ln = line_now(f"{item}|{ck}", gc, "Equipment")
            add_sale(gc, t, lp, 1, seller, EF.serial_key(serial), slot, keep_all=False, half=F.SALES_HALF_FIXED.get(f"{item}|{ck}"), line=ln)
            changed.add(f"{item}|{ck}")
            fresh[f"{item}|{ck}"] += 0 if ln is not None and lp <= ln else 1   # (a giveaway is no news to the fair)
            if gc["n"] > top[1] or ck == top[0]:
                top[:] = [ck, gc["n"]]
            if adj is None:
                continue
            lp, pe = lp + adj, pe * 10 ** adj
        g["first"] = min(g["first"], t)
        shown = None if first else g.get("sf")   # (the fair that stood when it sold: the last run's, smoothed)
        ln_ = line_now(k, g, fkind(item))
        before = add_sale(g, t, lp, qty, seller, serial, slot, q=quotes.get(k), prem=premium(item), kind=fkind(item), line=ln_)
        changed.add(k)
        fresh[k] += 0 if ln_ is not None and lp <= ln_ else 1
        ln = lines.setdefault(k, {"f": [], "s": []})
        if first:   # (a run from the first sale: the line sale by sale, unsmoothed, as before)
            f, sg = g["f"], sigma(g)
            g["fl"] = f
            ln["f"].append([t, rnd(10 ** f), rnd(10 ** (f - sg)), rnd(10 ** (f + sg))])
        else:       # (else the line's point is the run's own, at its end: the smoothed fair)
            new_rows[k].append(next((r for r in reversed(g["s"]) if r[0] == t and r[1] == lp and r[5] == slot), None))
            before = shown if shown is not None else before
        ln["s"].append([t, jd_ms(after), KIND.get(kind, kind), rnd(pe, 6), int(qty), int(bundle or 1), ch, rm,
                        rnd(10 ** before, 6) if before is not None else None,
                        # (a star or bullet slot is one set: never assumed, owner 2026-12-15 "nothing should be assumed";
                        #  "o": our own store's sale, the chart's hover "Our sale": owner, 2026-12-21, "when hovered it will
                        #  say our buys. or our sales")
                        ("a" if assumed == 1 and item // 10000 not in RECHARGE else "")
                        + ("o" if (seller or "").lower() in OURS_LOWER else "")])
        n += 1
        if n % LINES_HELD == 0:
            write_lines()
    quotes_to(None)
    nown = own_quotes(db, st, gi, quotes)
    snap = jd_ms((db.execute("SELECT julianday(seen_at) FROM sales WHERE id <= ? ORDER BY id DESC LIMIT 1",
                             (1 << 62 if upto is None else upto,)).fetchone() or (None,))[0]) or gen
    now = max(snap, _newest_scan(db, max_scan) or 0)
    # every item's fair as of now (its N's fade and its quotes come in between its sales), smoothed (smooth); the Fair
    # tab's line gets a point where the item sold in this run, or where the fair moved LINE_STEP since its last one
    fairs = {}
    for k, g in groups.items():
        if "|" in k or not g["s"] or int(k) in one:   # (an id of another's item: its row is that one's, below)
            continue
        q, pr, was = quotes.get(k), premium(int(k)), (g.get("sf"), g.get("sn"))
        f = fairs[k] = smooth(g, fair_at(g, q, pr, now, fkind(int(k))), fresh.get(k, 0.0),
                              max(F.fair_min(x, q[0] if q else None, pr) for x in (g["S"], list_side(g)[0])), first)
        if (g.get("sf"), g.get("sn")) != was:
            changed.add(k)
        for r in new_rows.get(k, ()):
            if r is not None:
                r[6] = f   # (the fair after each of this run's sales: the run's; the table's 24 h change reads it)
        if k in new_rows or abs(f - g.get("fl", f)) >= LINE_STEP:
            sg = sigma(g)
            lines.setdefault(k, {"f": [], "s": []})["f"].append([now, rnd(10 ** f), rnd(10 ** (f - sg)), rnd(10 ** (f + sg))])
            g["fl"] = f
            changed.add(k)
    write_lines()
    # every equipment copy's blend smoothed the same (smooth), on the buyer's table's numbers (the blend the PCs work out:
    # equip_feed.price's, no seller or copy left out): its "bl", and "bl0" the blend it was smoothed from
    blends = {}
    for k, g in groups.items():
        if "|" not in k or not g["s"]:
            continue
        p = EF.price({**table_sales(g), **F.half_fixed(k), "a": [], "w": [], "ns": round(g["N"], 4), "nt": g["Nt"], **list_n(g),
                      **quote_fields(quotes.get(k))}, None, None, now_ms=now, min_n=1)
        if p is None or not p["blend"]:
            continue
        was = (g.get("sf"), g.get("sn"))
        f = smooth(g, math.log10(p["blend"]), fresh.get(k, 0.0),   # (never under the lower median, with the giveaways or without)
                   max(math.log10(p["fair_formula"]), F.fair_min(math.log10(p["l_med"]), math.log10(p["q_med"]) if p["q_med"] else None,
                                                                 P.KINDS["Equipment"]["premium"])), first)
        blends[k] = {"bl": round(10 ** f, 6), "bl0": round(p["blend"], 6)}
        if (g.get("sf"), g.get("sn")) != was:
            changed.add(k)
    # the Fair tab's table
    recs, rows = trade_items.item_records(db), []
    for k, f in fairs.items():
        g = groups[k]
        s, sg, q = g["s"], sigma(g), quotes.get(k)
        ns, nqn = F.n_at(g["N"], g["Nt"], now), F.n_at(q[1], q[2], now) if q else 0.0
        day = [r for r in s if r[0] > snap - DAY]
        f24 = next((r[6] for r in reversed(s) if r[0] <= snap - DAY), g["f0"])
        name, cat, cash = gi.get(int(k), (None, None, None))
        rec = recs.get(int(k)) or {}
        rows.append({"key": k, "name": name, "category": cat, "kind": kind_of(cat, cash), "fair": rnd(10 ** f, 6),
                     "lo": rnd(10 ** (f - sg), 6), "hi": rnd(10 ** (f + sg), 6), "sigma_pct": rnd(100 * (10 ** sg - 1), 3),
                     "chg_24h": rnd(100 * (10 ** (f - f24) - 1), 3) if f24 is not None else None,
                     "sales": g["n"], "sales_24h": len(day), "units_24h": int(sum(r[2] for r in day)),
                     "mesos_24h": int(sum(10 ** r[1] * r[2] for r in day)),
                     "med_24h": rnd(float(np.median([10 ** r[1] for r in day])), 6) if day else None,
                     "last_sale": s[-1][0], "last_price": rnd(10 ** s[-1][1], 6), "offers_now": None, "ask_now": None,
                     "listed_now": None, "listed_days": None, "first_seen": g["first"], "timed": 0,
                     # the formula's four numbers, and the sales median's share of the fair
                     "s_med": rnd(10 ** g["S"], 6), "s_n": rnd(ns, 3), "q_med": rnd(10 ** q[0], 6) if q else None,
                     "q_n": rnd(nqn, 3), "s_w": rnd(F.weight(F.n_at(*list_side(g)[1:], now), nqn) if q else 1.0, 3),
                     # the sales median the fair goes by, where the giveaways left out of it make it another, and how many of the
                     # sales kept they are (OWNER_DECISIONS 328)
                     **({"l_med": rnd(10 ** g["SL"], 6), "l_out": sum(map(cheap, s[-KEEP_MIN:]))}
                        if g.get("SL") is not None and abs(g["SL"] - g["S"]) > 1e-9 else {}),
                     # the chance's N (pricing.chance, every kind: OWNER_DECISIONS 224): the sales N as of the newest
                     # sale plus the quotes N as of the newest quote at a twentieth of a sale, not faded to now (as an
                     # equipment copy's: flat between sales, so the bid doesn't slide down hour by hour). The chance
                     # itself is the feed's, on the fair it buys by (research/lean/feed.build; OWNER_DECISIONS 226)
                     "chance_n": rnd(g["N"] + F.Q_SAY * (q[1] if q else 0.0), 4),
                     "group": rec.get("group", "Unknown"), "tags": rec.get("tags", [])})
    by_key = {r["key"]: r for r in rows}
    rows += [{**by_key[str(top)], "key": str(i), "group": (recs.get(i) or {}).get("group", "Unknown"),
              "tags": (recs.get(i) or {}).get("tags", [])} for i, top in one.items() if str(top) in by_key]
    rows.sort(key=lambda r: r["key"])
    _write_json(os.path.join(fair_out, "items.json"), {
        "meta": {"generated_ms": gen, "snapshot_ms": snap, "fair_model": FAIR_MODEL,
                 "first_ms": min((r["first_seen"] for r in rows), default=snap), "n_priced": len(rows)}, "items": rows})
    quotes.flush()
    st.executemany("INSERT OR REPLACE INTO grp VALUES (?, ?)",
                   [(k, json.dumps(groups[k], separators=(",", ":"))) for k in changed])
    for k, v in (("last_scan", max_scan), ("run", run_no), ("perm", sorted(perm)),
                 ("last_listing", last_listing), ("model", MODEL)):
        set_meta(st, k, v)
    mark(db, st, "last_sale", newest)
    # (the copies' listings in the same transaction: a run killed between the two left its sold copies listed for 3 days)
    t1 = time.time()
    n_asks = update_asks(db, st, gi, perm, sold, last_listing, _newest_scan(db, max_scan))
    st.execute("COMMIT")
    # the buyer's equipment table: each group with a sale (owner, 2026-12-10: "the 3 limit is just to buy it": the
    # buyer's equip_feed.decide still wants IDENT_MIN; a copy we hold is priced from 1, equip_feed.price_held), its last
    # EQ_LAST_N [price, seller, serial, t], the listings of its copies (asks_of), and its sales N and quote side
    asks, eq = asks_of(st), {}
    for k, g in groups.items():
        if "|" in k and g["s"]:
            item, ck = k.split("|", 1)
            a, w, c = asks.get(k, ((), (), ()))
            e = eq.setdefault(item, {})[ck] = {**table_sales(g), **F.half_fixed(k), "a": list(a), "w": list(w),
                                               "ns": round(g["N"], 4), "nt": g["Nt"], **list_n(g), **quote_fields(quotes.get(k)),
                                               **blends.get(k, {})}
            # the credible low (fair_formula.credible_low; owner, 2026-12-10): the other sellers' copies of the last
            # CL_EQUIP_H hours not seen sold, each seller's cheapest, over our buy limit on the formula's fair (the group
            # as priced before "cl"); equip_feed.price takes the lower of it and the formula's fair
            p = EF.price(e, None, None, now_ms=now, min_n=1) if c else None
            cl = p and P.credible_low([x for x in c if x <= p["s_med"] * EF.ASK_MAX], p["line0"])
            if cl:
                e["cl"] = round(cl)
    del asks
    t_asks = time.time() - t1
    _write_json(os.path.join(out, "equip_deviation_web", "equip_feed.json"), {
        "meta": {"snapshot_ms": snap, "generated_ms": gen, "rule": P.describe(),
                 "last_n": EQ_LAST_N, "fair_model": FAIR_MODEL}, "items": eq})
    log(f"sales fair: {n:,} new sales and {nq:,} new quotes ({nown:,} out that our buy orders took), {len(rows):,} items, {sum(len(v) for v in eq.values()):,} equipment "
        f"groups ({n_asks:,} new listings of copies, {t_asks:.1f} s) in {time.time() - t0:.1f} s")
    return {"sales": n, "quotes": nq, "own": nown, "items": len(rows), "s": time.time() - t0}


def table_sales(g, before=None):
    """An equipment group's sales as the buyer's table holds them: "s" its last EQ_LAST_N [price, seller, serial, t]
    (every rule of equip_feed.price but the sales median reads these alone, as before the formula), "s0" the ones before
    them that the median reads (the newest KEEP_MIN in all). before: only the sales earlier than this. A giveaway's row has a
    5th field, 1 (cheap)."""
    rows = [[round(10 ** r[1]), r[3], r[4], r[0]] + [1] * cheap(r) for r in g["s"] if before is None or r[0] < before]
    rows = rows[-KEEP_MIN:]
    return {"s": rows[-EQ_LAST_N:], **({"s0": rows[:-EQ_LAST_N]} if len(rows) > EQ_LAST_N else {})}


def list_n(g):
    """The group's sales N without the giveaways, for the buyer's table ("nl", "nlt"); {}: none kept."""
    return {"nl": round(g["NL"], 4), "nlt": g["NLt"]} if g.get("SL") is not None else {}


def update_asks(db, st, gi, perm, sold, last_listing, now):
    """(Inside the run's transaction.) The ask table brought up to the newest listing: each equipment copy's latest unsold listing (who lists it now, at
    what), from the listings added since the last run; the first time from those of the last STOOD_D + 1 days. Then the
    copies seen sold in this run taken out (sold: [(item, serial, when)]; a copy listed again after its sale stays), and
    those not read for STOOD_D + 1 days. Returns the listings read.
    shortcut: a copy's listing uploaded in a later run than its sale comes back as unsold until it ages out; upgrade
    (check a group's kept sales in asks_of) if the PCs' late uploads ever show in the buy cap.
    now: the newest scan's time; last_listing: the newest listing read."""
    cur = meta(st, "ask_listing")
    if cur is None:   # (scans and listings get their ids in upload order: the first scan of those days, its first listing)
        first = db.execute("SELECT MIN(id) FROM listings WHERE scan_id = (SELECT MIN(scan_id) FROM listings WHERE scan_id >= "
                           "(SELECT MIN(id) FROM scans WHERE julianday(scanned_at) >= ?))",
                           ((now - (EF.STOOD_D + 1) * DAY) / DAY + 2440587.5,)).fetchone()[0]
        cur = (first or 1) - 1
    key_of, n = {}, 0

    def rows():
        nonlocal n
        for item, serial, stats, price, exp, seller, jd in db.execute(NEW_ASKS, (cur, last_listing)):
            cat, cash = gi.get(item, (None, None, None))[1:]
            if cat != "Equip" or cash == 1 or (exp is not None and item in perm):
                continue
            if stats not in key_of:
                if len(key_of) > 50_000:   # (the same copy read again has the same text: kept small)
                    key_of.clear()
                key_of[stats] = EF.copy_key(stats)
            if key_of[stats] is not None:
                n += 1
                yield item, EF.serial_key(serial), seller or "", key_of[stats], jd_ms(jd), price
    st.executemany("INSERT INTO ask VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (item, serial) DO UPDATE SET seller = excluded.seller, "
                   "ck = excluded.ck, t = excluded.t, price = excluded.price WHERE excluded.t >= ask.t", rows())
    st.executemany("DELETE FROM ask WHERE item = ? AND serial = ? AND t <= ?", sold)
    st.executemany("DELETE FROM ask WHERE item = ? AND serial = ? AND t <= ?", ordered(db, now - (EF.STOOD_D + 1) * DAY))
    st.execute("DELETE FROM ask WHERE t < ?", (now - (EF.STOOD_D + 1) * DAY,))
    set_meta(st, "ask_listing", last_listing)
    set_meta(st, "ask_now", now)
    return n


def own_quotes(db, st, gi, quotes):
    """The equipment offers our buy orders were sent for taken out of the quote side, bought or not, as ordered() takes them
    out of the live asks: an offer we took is no seller's price any more. Returns how many. (Owner, 2026-12-15: "what is
    the dark pilfer issue is it a bug fix it if it is"; a copy bought at 8,888 listed at 8,149, that 8,888 its group's
    quote median. Of the week's 654 copies bought, 20 had the fair more than halved by it.)
    That copy's quotes at the order's price, read up to the order (a copy listed again later, or its earlier asks at
    another price, stay). Each run the orders of the last OWN_BACK days before the newest one it did (an order is made
    seconds after its read, maybe after the run that read it; a read uploaded late); the first run all of them."""
    last = meta(st, "own_order")
    rows = _orders(db, 0 if last is None else last - OWN_BACK * DAY)
    key_of, n = {}, 0
    for item, serial, price, t in rows:
        cat, cash = gi.get(item, (None, None, None))[1:]
        if cat != "Equip" or cash == 1 or price is None:
            continue
        for rid, stats in db.execute("SELECT id, stats FROM listings WHERE serial = ? AND item_id = ? AND price = ? AND "
                                     "stats IS NOT NULL", (serial, item, price)):
            if stats not in key_of:
                key_of[stats] = EF.copy_key(stats)
            if key_of[stats] is not None:
                n += quotes.drop(f"{item}|{key_of[stats]}", rid, t + TAKE_SLACK_MS)
    if rows:
        set_meta(st, "own_order", max([r[3] for r in rows] + ([last] if last is not None else [])))
    return n


def ordered(db, since):
    """[(item, serial key, when)] of the copies a buy order of ours was sent for since then (ms), bought or not, from
    central_server's ops.db beside the database (MARKET_OPS_DB; none without it): no offer any more, though no scraper
    has read their shops again to see them gone (owner, 2026-12-15, a Work Gloves copy bought at 1.5M still read as its
    seller's offer: Brahma listed ours at 1,499,999 and sold it at a loss; then "if its a buy order it should be
    removed ... we don't always buy it": of 7 days' 1,310 equipment orders 89% bought, 8% sold before the click or gone
    from the shop, ~3% skipped or declined).
    The listings read up to the order (low_offers.TAKE_SLACK_MS after it: the PCs' and the server's clocks): one read
    later stands again (a copy still listed, or our own store's listing it anew). Each run takes the last days' again: a
    read uploaded late comes back in by the upsert and goes out the same run."""
    return [(i, EF.serial_key(s), t + TAKE_SLACK_MS) for i, s, _, t in _orders(db, since) if EF.serial_key(s)]


def _orders(db, since):
    """[(item, serial, price, when)] of our buy orders for a copy with a serial made since then (ms), from central_server's
    ops.db beside the database (MARKET_OPS_DB); none without it."""
    path = db.execute("PRAGMA database_list").fetchone()[2]
    ops = os.environ.get("MARKET_OPS_DB") or (os.path.join(os.path.dirname(path), "ops.db") if path else "")
    if not os.path.exists(ops):
        return []
    o = sqlite3.connect(f"file:{ops}?mode=ro", uri=True)
    try:
        rows = o.execute("SELECT item_id, serial, price, julianday(created_at) FROM buy_orders WHERE serial IS NOT NULL "
                         "AND julianday(created_at) >= ?", (since / DAY + 2440587.5,)).fetchall()
    except sqlite3.OperationalError:   # (an ops.db from before the buy orders)
        rows = []
    finally:
        o.close()
    return [(i, s, p, jd_ms(t)) for i, s, p, t in rows]


def _newest_scan(db, upto=1 << 62):
    # (not a read of our own ledger's: own_sales puts in sales of before, at new ids)
    r = db.execute("SELECT julianday(scanned_at) FROM scans WHERE id <= ? AND source IS NOT 'own' ORDER BY id DESC LIMIT 1",
                   (upto,)).fetchone()
    return jd_ms(r[0]) if r else None


def asks_of(st):
    """{group key: (a, w, c)} for equip_feed.price, a and w [[price, seller, serial]] cheapest first, as of the newest scan
    the ask table has: w the group's copies read in the last STOOD_D days (not seen sold; our own stores' as anyone's:
    OWNER_DECISIONS 251), each seller's cheapest, 3 sellers (the buyer leaves out the offering seller's and the offered copy's, so
    3 cover it); a its copies read in the last LIVE_H hours (our own too: a real offer buyers pick from); c the prices of
    the copies read in the last 24 hours (pricing.KINDS, equipment's "offers"), each seller's cheapest (the credible low's).
    shortcut: a copy counts as listed now if read in the last LIVE_H hours, not if in its shop's latest reading
    (equip.py's); a copy taken down shows as a sale and leaves anyway."""
    now, out = meta(st, "ask_now", 0), {}
    for item, serial, seller, ck, t, price in st.execute(
            "SELECT item, serial, seller, ck, t, price FROM ask WHERE t >= ? ORDER BY price", (now - EF.STOOD_D * DAY,)):
        a, w, c = out.setdefault(f"{item}|{ck}", ([], {}, {}))
        w.setdefault(seller, [round(price), seller, serial])
        if t >= now - P.KINDS["Equipment"]["offers"] * 60_000:
            c.setdefault(seller, round(price))
        if t >= now - LIVE_H * 3_600_000:
            a.append([round(price), seller, serial])
    return {k: (a, list(w.values())[:3], list(c.values())) for k, (a, w, c) in out.items()}


def tabs(db, st, out, log=print):
    """The Equipment deviation tab from the state as the last run left it (no sale read): only when asked for."""
    t0 = time.time()
    if meta(st, "model") != MODEL:   # (a click on the website between the install and the seed: the state is the model before's)
        raise SystemExit("sales fair: the state is an earlier model's: the tabs wait for the seed; nothing changed")
    groups = {k: json.loads(g) for k, g in st.execute("SELECT key, g FROM grp")}
    gi = {int(i): (name, cat, cash) for i, name, cat, cash in db.execute(
        "SELECT item_id, name, category, is_cash FROM game_items WHERE item_id IS NOT NULL ORDER BY rowid DESC")}
    gen = int(time.time() * 1000)
    snap = jd_ms((db.execute("SELECT julianday(seen_at) FROM sales WHERE id = ?", (anchor(db, st, "last_sale"),)).fetchone() or (None,))[0])
    qf = {k: quote_fields((q, n, nt)) for k, q, n, nt in st.execute("SELECT key, q, n, nt FROM quote WHERE key LIKE '%|%'")}
    n = equip_tab(db, groups, gi, set(meta(st, "perm", [])), asks_of(st), out, snap or gen, gen, qf)
    log(f"equipment tab: {n:,} rows in {time.time() - t0:.1f} s")
    return n


TAB_H = 24
TAB_LISTINGS = """
SELECT julianday(s.scanned_at), s.machine, s.channel, s.room, s.seller, l.item_id, l.price, l.serial, l.stats, l.expires_at
FROM scans s CROSS JOIN listings l ON l.scan_id = s.id
WHERE julianday(s.scanned_at) >= ? AND l.sold = 0 AND l.price > 0 AND l.stats IS NOT NULL AND
      l.item_id IN (SELECT value FROM json_each(?)) ORDER BY s.scanned_at"""
TAB_COLS = ["seen", "pc", "ch", "rm", "seller", "item", "copy", "kind", "price", "fair", "c1", "w", "N", "src", "n",
            "sigma_pct", "sold", "s24", "t", "cell", "sn", "kn", "iid", "shop", "ev", "chance"]


def _label(ck):
    stats, left = json.loads(ck)
    return ", ".join(f"{k} {v}" for k, v in stats) + f", {left} slots left"


def equip_tab(db, groups, gi, perm, asks, out, snap, gen, qf=None):
    """The Equipment deviation tab (review/equip_deviation.html) on the sales-only fairs: every equipment copy first seen
    listed in the last TAB_H hours by another seller, and every one seen sold then, each priced as the buyer would
    (equip_feed.price on its group's kept sales before it, and the group's listings as they are now, asks_of: now's
    cheapest other listing and unsold copy, and qf its quote median and N, not that moment's)."""
    eq_ids = [i for i, (_, cat, cash) in gi.items() if cat == "Equip" and cash != 1]
    since = snap - TAB_H * 3_600_000
    cells, cell_no, rows, seen, unpriced, timed = {}, {}, [], set(), 0, 0
    # (each worked out once a run, not once a row: a group's label and spread, an item's sales in 24 h, a copy's group)
    label, spread, day_sales, key_of = {}, {}, {}, {}

    def copy_key(stats):
        if stats not in key_of:
            key_of[stats] = EF.copy_key(stats)
        return key_of[stats]

    def row(t, m, ch, rm, seller, item, price, serial, ck, sold):
        nonlocal unpriced
        g = groups.get(f"{item}|{ck}")
        a, w, _ = asks.get(f"{item}|{ck}", ((), (), ()))   # (the tab on the formula's fair: no credible low)
        p = EF.price({**(table_sales(g, t) if g else {"s": []}), **F.half_fixed(f"{item}|{ck}"), "a": a, "w": w, **(qf or {}).get(f"{item}|{ck}", {})},
                     seller, serial, now_ms=t)
        if p is None:
            unpriced += 1
            return
        if ck not in label:
            label[ck] = _label(ck)
        c = cell_no.setdefault((item, ck), len(cells.setdefault(str(item), [])))
        if c == len(cells[str(item)]):
            cells[str(item)].append(label[ck])
        if (item, ck) not in spread:
            spread[(item, ck)] = round(100 * (10 ** sigma(g) - 1), 1)
        if item not in day_sales:
            gi_ = groups.get(str(item))
            day_sales[item] = sum(1 for r in gi_["s"] if r[0] > snap - DAY) if gi_ else 0
        rows.append([datetime.fromtimestamp(t / 1000).strftime("%m-%d %H:%M"), m, ch, rm, seller, gi.get(item, ("?",))[0],
                     label[ck], "copy", round(price), round(p["sell"]), p["c1"], p["stood"], round(p["N"], 3),
                     "sales", p["n"],
                     spread[(item, ck)], int(sold), day_sales[item], t, c, -1, -1, item,
                     f"{seller}|{ch}|{rm}", {}, round(p["chance"], 4)])
    for jd, m, ch, rm, seller, item, price, serial, stats, exp in db.execute(
            TAB_LISTINGS, ((since / DAY) + 2440587.5, json.dumps(eq_ids))):
        if seller in trade_items.OUR_SELLERS:   # (this tab's rows are offers to buy: never our own store's)
            continue
        if exp is not None and item in perm:
            timed += 1
            continue
        ck, sk = copy_key(stats), EF.serial_key(serial)
        if ck is None or (item, sk, seller) in seen:
            continue
        seen.add((item, sk, seller))
        row(jd_ms(jd), m, ch, rm, seller, item, price, sk, ck, False)
    listed = len(rows)
    for jd, item, price, ch, rm, m, seller, serial, stats in db.execute(
            "SELECT julianday(x.seen_at), x.item_id, x.unit_price, x.channel, x.room, c.machine, c.seller, l.serial, l.stats "
            "FROM scans c CROSS JOIN sales x ON x.scan_id = c.id LEFT JOIN listings l ON l.id = x.listing_id "
            "WHERE julianday(c.scanned_at) >= ? AND x.item_id IN (SELECT value FROM json_each(?))",
            ((since / DAY) + 2440587.5, json.dumps(eq_ids))):
        ck = copy_key(stats)
        if ck is not None and price:
            row(jd_ms(jd), m, ch, rm, seller, item, price, EF.serial_key(serial), ck, True)
    sales = {}   # (the evidence: each item's kept sales of every group, [seen, price, cell, -1, -1, seller, shop, ch, rm, after])
    for (item, ck), c in cell_no.items():
        for r in groups[f"{item}|{ck}"]["s"]:
            sales.setdefault(str(item), []).append([r[0], round(10 ** r[1]), c, -1, -1, r[3], None, None, None, None])
    for v in sales.values():
        v.sort(key=lambda s: s[0])
    when = lambda t: datetime.fromtimestamp(t / 1000).strftime("%Y-%m-%d %H:%M")   # noqa: E731
    _write_json(os.path.join(out, "equip_deviation_web", "quotes.json"), {
        "meta": {"since": when(since), "until": when(snap), "hours": TAB_H, "n": listed, "sales": sum(map(len, sales.values())),
                 "listed": listed, "n_unpriced": unpriced, "n_timed": timed,
                 "generated": datetime.now().astimezone().isoformat(timespec="seconds"), "fee": P.FEE, "last_n": EQ_LAST_N,
                 "spread": {}, "fair_model": FAIR_MODEL,
                 "rule": dict({k: P.KINDS["Equipment"][k] for k in ("cap", "min_profit", "sales", "least")}, fee=P.FEE,
                              chance_bar=P.CHANCE_BAR, text=P.describe())},
        "cols": TAB_COLS, "rows": rows, "sales": sales, "cells": cells})
    return len(rows)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))
    os.replace(path + ".tmp", path)
