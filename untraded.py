"""The Buyers tab's Not Traded section (owner, 2026-12-30; OWNER_DECISIONS 357 to 359): the market's bargains that aren't in Trades, so that
one can see whether our rules leave something out they shouldn't. A sale or an offer at UNDER x its fair floor or less that brings LEAST or
more if our store sells it at its fair (the blend; buyers.shown_profit): the units sold, or the whole offer. Not what can't be traded
again or is time-limited, nor our own stores'. The sales are the server's own count (sales.py: each once, none of them a buy of ours,
10 to 20 minutes after the shop's read).

Each with the fair of when it was read and why we don't buy it: by our own rules as they stood at that moment. The server judges each new
shop read within UNTRADED_S of its upload (central_server.untraded_round, untraded_judge), by the feed and the buyers' table of
then, and keeps it here, in a file of its own: the orders and the no-orders never wait for it. One row an offer (buyers.offer_key), as it was
judged first, until it is sold; one row a sale, judged when a scraper read it sold (`judged` holds that until the sale is counted).

Nothing here decides a buy. Standard library only.

    python untraded.py      its self-check"""
import json
import re
import sqlite3
import time

import pricing
import trade_items

UNDER = 0.90      # THE OWNER'S TWO NUMBERS: at most this x the fair floor (0.80 at first),
LEAST = 20_000    # and at least this profit, sold at its fair
NEVER = ("resale", "timed")   # (the outcomes nothing is kept with: "AND is not untradable or time limited")
KEEP_D = 8        # days a row not read again is kept (the no-orders' in edge.db)
MOST = 5_000      # rows one answer has at most
SHAPE = 3         # the tables' shape and the rule they were filled by: a file of another one starts anew, from the same moment
COLS = ("key", "offer", "sale", "item_id", "name", "kind", "seller", "each", "units", "remain", "fair", "blend", "profit", "low", "channel", "room", "at",
        "last_seen", "code", "why", "copy", "serial")
# (key: an offer's own, "sale|" and its listing for a sale; offer: buyers.offer_key; sale 1 or 0; units: sold, or still offered; remain: what a
#  sale left up; at: when read sold, or an offer's first read)
SCHEMA = f"""CREATE TABLE IF NOT EXISTS seen ({', '.join(COLS)}, PRIMARY KEY (key)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS seen_at ON seen(at);
CREATE TABLE IF NOT EXISTS judged (listing INTEGER PRIMARY KEY, at TEXT, row TEXT);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);"""


def open_db(path):
    db = sqlite3.connect(path, timeout=20)
    db.execute("PRAGMA journal_mode = WAL")   # (the page reads while a round writes)
    db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v)")
    if meta(db, "shape") != SHAPE:
        db.executescript("DROP TABLE IF EXISTS seen; DELETE FROM meta WHERE k IN ('scan', 'sale');")
        meta(db, "shape", SHAPE)
    db.executescript(SCHEMA)
    db.commit()
    return db


def meta(db, k, v=None):
    """The number kept under k (None: none); v: kept from now on."""
    if v is not None:
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, v))
        return v
    r = db.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return r and r[0]


def units_of(item_id, quantity, bundle):
    """The units of an offer: what is left of it, whole bundles, one at least; a star or bullet set one."""
    if int(item_id or 0) // 10000 in trade_items.RECHARGE:
        return 1
    b = max(int(bundle or 1), 1)
    return max(int(quantity or 0) // b, 1) * b


def bargain(floor, blend, each, units):
    """The profit of a sale or an offer that is one of the section's, or None."""
    if not floor or not blend or each > UNDER * floor + 1e-6:
        return None
    p = pricing.profit(blend, each, units)
    return round(p) if p >= LEAST else None


def code_of(why):
    """Our rules' words for a no, as the page's short outcome."""
    w = why or ""
    return ("line" if "over the line" in w else "few" if re.search(r"fewer than \d+", w)
            else "bid" if re.search(r"over (the bid|the hold list's bid|\S+ of the bid)", w) else "profit" if "a unit brings" in w
            else "refused")


def keep(db, row):
    """A judged row (a dict of COLS) into the file: a new one whole; an offer there already, read again: when, its judgement as it was; a
    sale counted again (its shop's read sent twice): its units."""
    db.execute(f"INSERT INTO seen ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))}) ON CONFLICT(key) DO UPDATE SET "
               "last_seen = MAX(last_seen, excluded.last_seen), units = CASE WHEN sale THEN excluded.units ELSE MAX(units, excluded.units) END, "
               "profit = CASE WHEN sale THEN excluded.profit ELSE profit END", [row.get(c) for c in COLS])


def hold(db, listing, at, row):
    """The judgement of a listing read sold, or sold in part, until its sale is counted (sold); None: nothing for the section."""
    db.execute("INSERT OR IGNORE INTO judged VALUES (?, ?, ?)", (listing, at, json.dumps(row, separators=(",", ":"))))


def judged(db, listing):
    """[hold's row], or None: that listing isn't held."""
    r = db.execute("SELECT row FROM judged WHERE listing = ?", (listing,)).fetchone()
    return r and [json.loads(r[0])]


def sold(db, row, listing, offer, units, remain):
    """A sale counted: `units` of the listing judged as `row` (None: nothing for the section), `remain` of it still up. True: it is one of
    the section's. Nothing left: its offer's row goes."""
    if not remain:
        db.execute("DELETE FROM seen WHERE key = ? AND NOT sale", (offer,))
    p = row and bargain(row["fair"], row["blend"], row["each"], units)
    if p is None:
        return False
    keep(db, dict(row, key=f"sale|{listing}", sale=1, units=units, remain=remain, profit=p))
    return True


def _ago(days, now=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now or time.time()) - days * 86400))


def trim(db, now=None):
    db.execute("DELETE FROM judged WHERE at < ?", (_ago(1, now),))
    return db.execute("DELETE FROM seen WHERE last_seen < ?", (_ago(KEEP_D, now),)).rowcount


SORTS = {"t": "at", "name": "name", "kind": "kind", "each": "each", "fair": "fair", "blend": "blend", "low": "low", "units": "units",
         "profit": "profit", "seen": "sale", "outcome": "code", "where": "channel * 100 + room"}


def offers(db, hours, now=None):
    """The offers of the window's rows (their buyers.offer_key), sold or not."""
    return {k for k, in db.execute("SELECT offer FROM seen WHERE at >= ?", (_ago(hours / 24, now),))}


def view(db, hours, placed, sort="t", down=True, only="", most=300, now=None):
    """GET /api/buyers/untraded: {rows: the first `most` of the window's, sales, offers: how many of each, since: the first read judged},
    without what is in the tab's Trades (placed: buyers.placed's; a refused one with the server's own words where ours of then had nothing
    against it). only: "sale" or "offer", those rows alone."""
    order, out, n = SORTS.get(sort, "at"), [], [0, 0]
    most = min(max(int(most), 1), MOST)
    for r in db.execute(f"SELECT {', '.join(COLS)} FROM seen WHERE at >= ? ORDER BY ({order}) IS NULL, ({order}) {'DESC' if down else 'ASC'}, at DESC",
                        (_ago(hours / 24, now),)):
        r = dict(zip(COLS, r))
        no = placed.get(r.pop("offer"), "")
        if no is None:
            continue
        if no and r["code"] == "buy":
            r["code"], r["why"] = code_of(no), no
        n[r["sale"]] += 1
        if len(out) < most and only in ("", None, "sale" if r["sale"] else "offer"):
            r.pop("copy"), r.pop("serial")
            out.append(r)
    return {"rows": out, "sales": n[1], "offers": n[0], "since": meta(db, "since"), "hours": hours}


def row_of(db, key):
    """(item id, name, serial, seller, "item|copy key" or None, when read) of a row (buyers.chart's `given`); None: no such row."""
    r = db.execute("SELECT item_id, name, serial, seller, copy, at FROM seen WHERE key = ?", (key,)).fetchone()
    return r and (r[0], r[1], r[2], r[3], f"{r[0]}|{r[4]}" if r[4] else None, r[5])


def self_check():
    import os
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "u.db")
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE seen (key); CREATE TABLE meta (k TEXT PRIMARY KEY, v); INSERT INTO meta VALUES ('since', 'x'), ('scan', 5); INSERT INTO seen VALUES (1);")
    old.close()
    db = open_db(path)
    assert (meta(db, "since"), meta(db, "scan"), db.execute("SELECT COUNT(*) FROM seen").fetchone()) == ("x", None, (0,))   # (another shape: anew, from the same moment)
    meta(db, "scan", 7)
    db.commit()
    db.close()
    db = open_db(path)
    assert meta(db, "scan") == 7
    assert units_of(2000000, 250, 100) == 200 and units_of(2000000, 40, 100) == 100 and units_of(2070006, 800, 1) == 1 and units_of(1002000, None, 1) == 1
    # (the floor's 90% to the meso, the profit at the blend: 0.97 x the store's rounding of 1,300,000 less 900,000)
    assert bargain(1e6, 1.3e6, 900_000, 1) == round(pricing.profit(1.3e6, 900_000)) and bargain(1e6, 1.3e6, 900_001, 1) is None and bargain(None, None, 1, 1) is None
    assert bargain(20_000, 20_000, 10_000, 1) is None and bargain(20_000, 20_000, 10_000, 3) > LEAST   # (the whole offer's)
    assert [code_of(w) for w in ("skipped: over the line: 9 each", "fewer than 5 sales of the item known (2)", "over the bid 5: 0.8 x", "over 1/2 of the bid with 1 identical sale: 5",
                                 "a unit brings 60 at our list price", "over the hold list's bid 9: the blend 10", "no list price for it")] == \
        ["line", "few", "bid", "bid", "profit", "bid", "refused"]
    T = 1_800_000_000
    iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T + s))   # noqa: E731
    row = lambda key, s, **kw: dict({"key": key, "offer": key, "sale": 0, "item_id": 5, "name": key, "kind": "etc", "seller": "A", "each": 10, "units": 1,   # noqa: E731
                                     "profit": 30_000, "fair": 40_000, "blend": 40_000, "at": iso(s), "last_seen": iso(s), "code": "bid", "why": "over the bid"}, **kw)
    names = lambda placed=(), **k: [r["key"] for r in view(db, 1, dict(placed), now=T, **k)["rows"]]   # noqa: E731
    for r in (row("a", -100), row("b", -50, profit=90_000, code="buy", why="our rules take it"), row("c", -40, profit=20_000), row("old", -9000)):
        keep(db, r)
    # two sales: one of an offer kept (nothing left: its row goes), one with part of it still up; not one that brings too little for the units
    # sold, nor one judged nothing for the section, its offer's row gone all the same
    for lid, r in ((71, row("c", -30, profit=None)), (72, row("d", -20, profit=None, code="line")), (73, row("f", -10, each=30_000)), (74, None)):
        hold(db, lid, iso(-30), r)
    keep(db, row("g", -45))
    assert [sold(db, judged(db, lid)[0], lid, offer, n, left) for lid, offer, n, left in ((71, "c", 2, 0), (72, "d", 3, 4), (73, "f", 1, 0), (74, "g", 9, 0))] == \
        [True, True, False, False] and judged(db, 75) is None
    v = view(db, 1, {"b": "skipped: over the line: x"}, now=T)
    assert [(r["key"], r["code"], r["units"], r["remain"], r["profit"]) for r in v["rows"]] == \
        [("sale|72", "line", 3, 4, round(pricing.profit(40_000, 10, 3))), ("sale|71", "bid", 2, 0, round(pricing.profit(40_000, 10, 2))),
         ("b", "line", 1, None, 90_000), ("a", "bid", 1, None, 30_000)], v
    assert (v["sales"], v["offers"]) == (2, 2) and offers(db, 1, T) == {"a", "b", "c", "d"}
    assert names({"b": None, "c": None}) == ["sale|72", "a"]   # (in Trades: neither the offer nor its sale here)
    assert names(sort="profit") == ["sale|72", "b", "sale|71", "a"] and names(sort="profit", down=False) == ["a", "sale|71", "b", "sale|72"]
    assert names(only="sale") == ["sale|72", "sale|71"] and names(only="offer") == ["b", "a"] and names(most=1) == ["sale|72"]
    sold(db, judged(db, 71)[0], 71, "c", 1, 1)   # (counted again: one row, its units of now)
    assert [r["units"] for r in view(db, 1, {}, now=T, only="sale")["rows"]] == [3, 1]
    keep(db, row("old", -5, code="profit"))   # (an old offer read again is no news, and its first judgement stays)
    assert "old" not in names() and db.execute("SELECT code, last_seen FROM seen WHERE key = 'old'").fetchone() == ("bid", iso(-5))
    assert trim(db, T + 7 * 86400) == 0 and trim(db, T + 8 * 86400 - 60) == 1 and row_of(db, "a") is None and row_of(db, "b")[:2] == (5, "b")
    assert judged(db, 71) is None
    print("untraded: self-check ok")


if __name__ == "__main__":
    self_check()
