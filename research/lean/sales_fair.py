"""Fair prices from sales only, kept up from the new sales alone (owner, 2026-12-06: "a fully no link sales framework and
sales only pricing logic for all items including unique equipments. and i want it to be only incrementally updated by
the data of the last 1 hour. not something you need to recompute the previously computed fairs from last refresh").

The rule, one for every group (an item; an equipment copy's group also its item, stats and slots left):
  fair = the weighted median of the group's recent sales (price each, in logs), a sale weighing half as much as the one
         H sales newer, H = max(3, a tenth of the group's sales in the 24 h before), over its last max(6H, 20) sales
  sigma = half the 16th-84th percentile gap of its last 50 misses (a sale against the fair just before it), 0.1 under 10
Each group keeps its recent sales (the last 24 h, at least 30) and misses; each run reads the sales added since the last
one (by id), puts each in its groups in time order and works their fair out again. Nothing before is worked out again.
No asks in these fairs (the buyer's own rule, equip_feed.price, blends a copy's live asks into its list fair from the
table below), no links between shop reads, no equipment model, no smoothing. A shop read again (sales.py per read: its new
sale replaces the earlier one of the same slot) replaces that slot's kept sale here too.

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
                                                                  sold, "a" those read in the last 6 h
and refresh.py makes <out>/feed_web from the table (feed.py, as before). The Equipment deviation tab (equip_tab) only
when asked for (tabs(); owner, 2026-12-06: "deviations and equipments page we only refresh if i click it").

    state: <state>/sales_fair.db (meta, grp; ask: each equipment copy's latest unsold listing, kept 4 days, from the
           listings added since the last run, by id)
"""
import bisect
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
import trade_items  # noqa: E402
from fair_item import line_since  # noqa: E402,F401  (deviation.py reads an item's line with it)
from trade_items import RECHARGE  # noqa: E402

KIND = {"sold": "s", "partial": "p", "sold_on_first_sight": "f", "partial_on_first_sight": "pf"}

HL_MIN, HL_SHARE, WINDOW_MIN = 3.0, 0.1, 20   # (floor 3, was 5: thin items lagged; owner, 2026-12-06: "lets do floor 3")
KEEP_MIN = 30           # (the window is never more than max(30, the last 24 h's sales): what is kept)
MISS_N, SIGMA_N, SIGMA_DEFAULT, SIGMA_MIN = 50, 10, 0.1, 0.005
EQ_LAST_N = 20          # an equipment group's sales in the buyer's table (equip_feed.price weighs them itself)
DAY = 86_400_000
FAIR_MODEL = ("sales only, every item and equipment group (owner 2026-12-06): the weighted median of the group's recent "
              "sales, a sale weighing half as much as the one H sales newer, H = max(3, a tenth of the last 24 h's sales), "
              "over its last max(6H, 20); sigma half the 16th-84th percentile gap of its last 50 misses; kept up from the "
              "new sales only")
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS grp (key TEXT PRIMARY KEY, g TEXT);
CREATE TABLE IF NOT EXISTS ask (item INTEGER, serial TEXT, seller TEXT, ck TEXT, t INTEGER, price REAL,
                                PRIMARY KEY (item, serial)) WITHOUT ROWID;
"""
LIVE_H = 6              # a copy read this recently is listed now (equip_feed.price's "a"; research/lean/equip.py's LIVE_H)
NEW_ASKS = """
SELECT l.item_id, l.serial, l.stats, l.price, l.expires_at, c.seller, julianday(c.scanned_at)
FROM listings l CROSS JOIN scans c ON c.id = l.scan_id
WHERE l.id > ? AND l.sold = 0 AND l.price > 0 AND l.serial IS NOT NULL AND l.stats IS NOT NULL AND l.item_id IS NOT NULL"""
NEW_SALES = """
SELECT x.id, x.item_id, x.unit_price, x.bundle_size, x.quantity, x.quantity_assumed, julianday(x.seen_at),
       julianday(x.sold_after), x.kind, x.channel, x.room, c.seller, c.seller_id, c.shop_id, l.position, l.serial, l.stats,
       l.expires_at
FROM sales x JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id
WHERE x.id > ? AND x.id <= ? ORDER BY x.id"""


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


def wmed(x, w):
    o = np.argsort(x, kind="stable")
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, 0.5 * c[-1])])


def new_group(first):
    # s: [t, log price, qty, seller, serial, slot, fair after]; m: misses; n: sales ever; f: fair now (log);
    # f0: the fair after the newest sale no longer kept (the table's 24 h change)
    return {"s": [], "m": [], "n": 0, "first": first, "f": None, "f0": None}


def add_sale(g, t, lp, qty, seller, serial, slot, keep_all=True):
    """The sale into its group; returns the fair (log) just before it (None: none yet)."""
    before = g["f"]
    s = g["s"]
    if slot is not None:   # (the same slot read again: this read's sale replaces the kept one)
        for i in range(len(s) - 1, -1, -1):
            if s[i][5] == slot:
                del s[i]
                g["n"] -= 1
                break
    i = len(s) if not s or t >= s[-1][0] else bisect.bisect_right([r[0] for r in s], t)   # (mostly in time order)
    s.insert(i, [t, lp, qty, seller, serial, slot, None])
    g["n"] += 1
    if before is not None:
        g["m"] = (g["m"] + [lp - before])[-MISS_N:]
    k, n24, cut = len(s), 0, s[-1][0] - DAY
    while n24 < k and s[k - 1 - n24][0] > cut:
        n24 += 1
    H = max(HL_MIN, HL_SHARE * n24)
    n = int(min(k, max(6 * H, WINDOW_MIN)))
    x = np.array([r[1] for r in s[k - n:]])
    g["f"] = wmed(x, 0.5 ** (np.arange(n)[::-1] / H))
    s[i][6] = g["f"]
    if not keep_all:   # (an equipment group: the buyer's last EQ_LAST_N)
        del s[:-EQ_LAST_N]
    else:
        keep = max(KEEP_MIN, n24)
        if len(s) > keep:
            g["f0"] = s[len(s) - keep - 1][6]
            del s[:len(s) - keep]
    return before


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


def run(db, st, out, log=print, whole=False, upto=None):
    """The groups brought up to the newest sale, the files written. whole (the owner's word only): every sale read again
    from the first (the first run does that by itself). upto: the sales to this id only (a test's). Returns {"sales", "items", "s"}."""
    t0 = time.time()
    fair_out = os.path.join(out, "fair_web")
    if whole or meta(st, "last_sale") is None:
        st.executescript("DELETE FROM meta; DELETE FROM grp;")
        if os.path.isdir(fair_out) and not os.path.exists(os.path.join(fair_out, "sales_fair")):
            # (the Fair tab files made by the model before: kept beside, not deleted)
            keep = fair_out + "_before_sales_fair"
            for sub in ("item", "hist"):
                if os.path.isdir(os.path.join(fair_out, sub)):
                    os.makedirs(keep, exist_ok=True)
                    shutil.move(os.path.join(fair_out, sub), os.path.join(keep, sub))
        for sub in ("item", "hist"):
            d = os.path.join(fair_out, sub)
            if os.path.isdir(d):
                shutil.rmtree(d)
        log("sales fair: from the first sale")
    for sub in ("item", "hist"):
        os.makedirs(os.path.join(fair_out, sub), exist_ok=True)
    open(os.path.join(fair_out, "sales_fair"), "w").close()
    last = meta(st, "last_sale", 0)
    run_no = meta(st, "run", 0) + 1
    groups = {k: json.loads(g) for k, g in st.execute("SELECT key, g FROM grp")}
    gi = {int(i): (name, cat, cash) for i, name, cat, cash in db.execute(
        "SELECT item_id, name, category, is_cash FROM game_items WHERE item_id IS NOT NULL ORDER BY rowid DESC")}
    # the items seen listed without an expiry: their copies with one are another product (left out)
    perm = set(meta(st, "perm", []))
    last_listing = db.execute("SELECT MAX(id) FROM listings").fetchone()[0] or 0
    perm |= {r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE id > ? AND listed_quantity IS NOT NULL "
                                      "AND expires_at IS NULL AND item_id IS NOT NULL", (meta(st, "last_listing", 0),))}
    changed, lines, n, newest, sold = set(), {}, 0, last, []
    for (sid, item, price, bundle, qty, assumed, seen, after, kind, ch, rm, seller, seller_id, shop_id, pos, serial, stats,
         exp) in db.execute(NEW_SALES, (last, 1 << 62 if upto is None else upto)):
        newest = sid
        if item is None or price is None or qty is None or seen is None or (exp is not None and item in perm):
            continue
        pe = float(price) if item // 10000 in RECHARGE else price / (bundle or 1)
        if not pe > 0:
            continue
        t, lp = jd_ms(seen), math.log10(pe)
        slot = f"{seller_id}|{shop_id}|{pos}" if seller_id is not None and shop_id is not None and pos is not None else None
        k = str(item)
        name, cat, cash = gi.get(item, (None, None, None))
        equip = cat == "Equip" and cash != 1
        g = groups.get(k) or groups.setdefault(k, new_group(t))
        if equip:
            # An equipment sale counts for its item as its normal copy's price (owner, 2026-12-06: "do the old stat
            # adjusted model but use sales only fair price"): its price times the normal copy's sales-only fair over its
            # own group's (item, stats and slots left), both as they stood before it; only a copy whose group has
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
            add_sale(gc, t, lp, 1, seller, EF.serial_key(serial), slot, keep_all=False)
            changed.add(f"{item}|{ck}")
            if gc["n"] > top[1] or ck == top[0]:
                top[:] = [ck, gc["n"]]
            if adj is None:
                continue
            lp, pe = lp + adj, pe * 10 ** adj
        g["first"] = min(g["first"], t)
        before = add_sale(g, t, lp, qty, seller, serial, slot)
        changed.add(k)
        f, sg = g["f"], sigma(g)
        ln = lines.setdefault(k, {"f": [], "s": []})
        ln["f"].append([t, rnd(10 ** f), rnd(10 ** (f - sg)), rnd(10 ** (f + sg))])
        ln["s"].append([t, jd_ms(after), KIND.get(kind, kind), rnd(pe, 6), int(qty), int(bundle or 1), ch, rm,
                        rnd(10 ** before, 6) if before is not None else None, "a" if assumed == 1 else ""])
        n += 1
    gen = int(time.time() * 1000)
    snap = jd_ms(db.execute("SELECT julianday(seen_at) FROM sales ORDER BY id DESC LIMIT 1").fetchone()[0]) or gen
    # the Fair tab: a history line a run for each item with new sales, its recent file, the table
    for k, ln in lines.items():
        with open(os.path.join(fair_out, "hist", f"{k}.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"r": run_no, **ln}, separators=(",", ":")) + "\n")
        name = gi.get(int(k), (None,))[0]
        tmp = os.path.join(fair_out, "item", f"{k}.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"r": run_no, "generated_ms": gen, "key": k, "name": name, "fair_src": "sales"},
                                separators=(",", ":")))
        os.replace(tmp, os.path.join(fair_out, "item", f"{k}.json"))
    recs, rows = trade_items.item_records(db), []
    for k, g in groups.items():
        if "|" in k or not g["s"]:
            continue
        s, f, sg = g["s"], g["f"], sigma(g)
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
                     "group": rec.get("group", "Unknown"), "tags": rec.get("tags", [])})
    rows.sort(key=lambda r: r["key"])
    _write_json(os.path.join(fair_out, "items.json"), {
        "meta": {"generated_ms": gen, "snapshot_ms": snap, "fair_model": FAIR_MODEL,
                 "first_ms": min((r["first_seen"] for r in rows), default=snap), "n_priced": len(rows)}, "items": rows})
    # the buyer's equipment table: each group with IDENT_MIN sales, its last EQ_LAST_N [price, seller, serial, t], and
    # the listings of its copies (asks_of)
    t1 = time.time()
    n_asks = update_asks(db, st, gi, perm, sold, last_listing)
    asks, eq = asks_of(st), {}
    for k, g in groups.items():
        if "|" in k and len(g["s"]) >= EF.IDENT_MIN:
            item, ck = k.split("|", 1)
            a, w = asks.get(k, ((), ()))
            eq.setdefault(item, {})[ck] = {"s": [[round(10 ** r[1]), r[3], r[4], r[0]] for r in g["s"]], "a": list(a), "w": list(w)}
    del asks
    t_asks = time.time() - t1
    _write_json(os.path.join(out, "equip_deviation_web", "equip_feed.json"), {
        "meta": {"snapshot_ms": snap, "generated_ms": gen, "curve": EF.CURVE, "min_fair": EF.MIN_FAIR, "cons_n": EF.CONS_N,
                 "last_n": EQ_LAST_N, "fair_model": FAIR_MODEL}, "items": eq})
    st.execute("BEGIN")
    st.executemany("INSERT OR REPLACE INTO grp VALUES (?, ?)",
                   [(k, json.dumps(groups[k], separators=(",", ":"))) for k in changed])
    for k, v in (("last_sale", newest), ("run", run_no), ("perm", sorted(perm)), ("last_listing", last_listing)):
        set_meta(st, k, v)
    st.execute("COMMIT")
    log(f"sales fair: {n:,} new sales, {len(rows):,} items, {sum(len(v) for v in eq.values()):,} equipment groups "
        f"({n_asks:,} new listings of copies, {t_asks:.1f} s) in {time.time() - t0:.1f} s")
    return {"sales": n, "items": len(rows), "s": time.time() - t0}


def update_asks(db, st, gi, perm, sold, last_listing):
    """The ask table brought up to the newest listing: each equipment copy's latest unsold listing (who lists it now, at
    what), from the listings added since the last run; the first time from those of the last STOOD_D + 1 days. Then the
    copies seen sold in this run taken out (sold: [(item, serial, when)]; a copy listed again after its sale stays), and
    those not read for STOOD_D + 1 days. Returns the listings read.
    shortcut: a copy's listing uploaded in a later run than its sale comes back as unsold until it ages out; upgrade
    (check a group's kept sales in asks_of) if the PCs' late uploads ever show in the buy cap."""
    now = _newest_scan(db)
    cur = meta(st, "ask_listing")
    if cur is None:   # (scans and listings get their ids in upload order: the first scan of those days, its first listing)
        first = db.execute("SELECT MIN(id) FROM listings WHERE scan_id = (SELECT MIN(scan_id) FROM listings WHERE scan_id >= "
                           "(SELECT MIN(id) FROM scans WHERE julianday(scanned_at) >= ?))",
                           ((now - (EF.STOOD_D + 1) * DAY) / DAY + 2440587.5,)).fetchone()[0]
        cur = (first or 1) - 1
    key_of, n = {}, 0

    def rows():
        nonlocal n
        for item, serial, stats, price, exp, seller, jd in db.execute(NEW_ASKS, (cur,)):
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
    st.execute("BEGIN")
    st.executemany("INSERT INTO ask VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (item, serial) DO UPDATE SET seller = excluded.seller, "
                   "ck = excluded.ck, t = excluded.t, price = excluded.price WHERE excluded.t >= ask.t", rows())
    st.executemany("DELETE FROM ask WHERE item = ? AND serial = ? AND t <= ?", sold)
    st.execute("DELETE FROM ask WHERE t < ?", (now - (EF.STOOD_D + 1) * DAY,))
    set_meta(st, "ask_listing", last_listing)
    set_meta(st, "ask_now", now)
    st.execute("COMMIT")
    return n


def _newest_scan(db):
    return jd_ms(db.execute("SELECT julianday(scanned_at) FROM scans ORDER BY id DESC LIMIT 1").fetchone()[0])


def asks_of(st):
    """{group key: (a, w)} for equip_feed.price, each [[price, seller, serial]] cheapest first, as of the newest scan the
    ask table has: w the group's copies read in the last STOOD_D days (not seen sold; our own stores' left out: no offer
    to us), each seller's cheapest, 3 sellers (the buyer leaves out the offering seller's and the offered copy's, so 3
    cover it); a its copies read in the last LIVE_H hours (our own too: a real offer buyers pick from).
    shortcut: a copy counts as listed now if read in the last LIVE_H hours, not if in its shop's latest reading
    (equip.py's); a copy taken down shows as a sale and leaves anyway."""
    now, out = meta(st, "ask_now", 0), {}
    for item, serial, seller, ck, t, price in st.execute(
            "SELECT item, serial, seller, ck, t, price FROM ask WHERE t >= ? ORDER BY price", (now - EF.STOOD_D * DAY,)):
        a, w = out.setdefault(f"{item}|{ck}", ([], {}))
        if seller not in trade_items.OUR_SELLERS:
            w.setdefault(seller, [round(price), seller, serial])
        if t >= now - LIVE_H * 3_600_000:
            a.append([round(price), seller, serial])
    return {k: (a, list(w.values())[:3]) for k, (a, w) in out.items()}


def tabs(db, st, out, log=print):
    """The Equipment deviation tab from the state as the last run left it (no sale read): only when asked for."""
    t0 = time.time()
    groups = {k: json.loads(g) for k, g in st.execute("SELECT key, g FROM grp")}
    gi = {int(i): (name, cat, cash) for i, name, cat, cash in db.execute(
        "SELECT item_id, name, category, is_cash FROM game_items WHERE item_id IS NOT NULL ORDER BY rowid DESC")}
    gen = int(time.time() * 1000)
    snap = jd_ms((db.execute("SELECT julianday(seen_at) FROM sales WHERE id = ?", (meta(st, "last_sale", 0),)).fetchone() or (None,))[0])
    n = equip_tab(db, groups, gi, set(meta(st, "perm", [])), asks_of(st), out, snap or gen, gen)
    log(f"equipment tab: {n:,} rows in {time.time() - t0:.1f} s")
    return n


TAB_H = 24
TAB_LISTINGS = """
SELECT julianday(s.scanned_at), s.machine, s.channel, s.room, s.seller, l.item_id, l.price, l.serial, l.stats, l.expires_at
FROM scans s CROSS JOIN listings l ON l.scan_id = s.id
WHERE julianday(s.scanned_at) >= ? AND l.sold = 0 AND l.price > 0 AND l.stats IS NOT NULL AND
      l.item_id IN (SELECT value FROM json_each(?)) ORDER BY s.scanned_at"""
TAB_COLS = ["seen", "pc", "ch", "rm", "seller", "item", "copy", "kind", "price", "fair", "c1", "w", "N", "src", "n",
            "sigma_pct", "sold", "s24", "t", "cell", "sn", "kn", "iid", "shop", "ev"]


def _label(ck):
    stats, left = json.loads(ck)
    return ", ".join(f"{k} {v}" for k, v in stats) + f", {left} slots left"


def equip_tab(db, groups, gi, perm, asks, out, snap, gen):
    """The Equipment deviation tab (review/equip_deviation.html) on the sales-only fairs: every equipment copy first seen
    listed in the last TAB_H hours by another seller, and every one seen sold then, each priced as the buyer would
    (equip_feed.price on its group's kept sales before it, and the group's listings as they are now, asks_of: now's
    cheapest other listing and unsold copy, not that moment's)."""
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
        before = [[round(10 ** r[1]), r[3], r[4], r[0]] for r in (g["s"] if g else ()) if r[0] < t]
        a, w = asks.get(f"{item}|{ck}", ((), ()))
        p = EF.price({"s": before, "a": a, "w": w}, seller, serial, now_ms=t)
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
                     label[ck], "copy", round(price), round(p["sell"]), p["raw"]["c1"], p["raw"]["stood"], round(p["N"], 3),
                     "sales", p["n"],
                     spread[(item, ck)], int(sold), day_sales[item], t, c, -1, -1, item,
                     f"{seller}|{ch}|{rm}", {}])
    for jd, m, ch, rm, seller, item, price, serial, stats, exp in db.execute(
            TAB_LISTINGS, ((since / DAY) + 2440587.5, json.dumps(eq_ids))):
        if seller in trade_items.OUR_SELLERS:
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
                 "generated": datetime.now().astimezone().isoformat(timespec="seconds"), "fee": 0.03, "last_n": EQ_LAST_N,
                 "spread": {}, "fair_model": FAIR_MODEL},
        "cols": TAB_COLS, "rows": rows, "sales": sales, "cells": cells})
    return len(rows)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))
    os.replace(path + ".tmp", path)
