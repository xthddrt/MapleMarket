"""The Buyers tab's Not Traded section (owner, 2026-12-30; OWNER_DECISIONS 357 to 361): the market's bargain sales that aren't in Trades, so that
one can see whether our rules leave something out they shouldn't. A sale at UNDER x its fair floor or less that would have brought LEAST or
more for the units sold, had our store sold them at their fair (the blend; buyers.shown_profit). Not of what can't be traded again or
is time-limited, nor our own stores'. Off since 2026-12-30: central_server.UNTRADED_ON. The sales are the server's own count (sales.py: each once, none of them a buy of ours, 10 to
20 minutes after the shop's read).

Each with the fair of when it was read and why we didn't buy it, by our own rules as they stood at that moment. The server judges what a new
shop read shows sold within UNTRADED_S of its upload (central_server.untraded_round, untraded_judge), by the feed and the buyers' table of
then, and holds that here (`judged`) until the sale is counted; the BACK_H hours before the first round, by the saved buy-level lines
(level_of; level_store.py). A file of its own: the orders never wait for it.

Nothing here decides a buy. Standard library only.

    python untraded.py      its self-check"""
import bisect
import json
import re
import sqlite3
import time

import pricing

UNDER = 0.85      # THE OWNER'S TWO NUMBERS: at most this x the fair floor,
LEAST = 40_000    # and at least this profit, sold at its fair. Another number: SHAPE raised with it, so the last BACK_H hours go by it too
NEVER = ("resale", "timed")   # (the outcomes nothing is kept with: "AND is not untradable or time limited")
BACK_H = 24       # the first round begins this far back: the page's longest window is full
KEEP_D = 8        # days a sale is kept
MOST = 5_000      # rows one answer has at most
SHAPE = 6         # the tables' shape and the rule they were filled by: a file of another one starts anew
COLS = ("key", "offer", "item_id", "name", "kind", "seller", "each", "units", "fair", "blend", "profit", "low", "channel", "room", "at", "code", "why",
        "copy", "serial")   # (key: the sold listing's id; offer: buyers.offer_key; units: those sold; at: when it was read sold)
SCHEMA = f"""CREATE TABLE IF NOT EXISTS seen ({', '.join(COLS)}, PRIMARY KEY (key)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS seen_at ON seen(at);
CREATE TABLE IF NOT EXISTS judged (listing INTEGER PRIMARY KEY, at TEXT, row TEXT);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);"""


def open_db(path):
    db = sqlite3.connect(path, timeout=20)
    db.execute("PRAGMA journal_mode = WAL")   # (the page reads while a round writes)
    db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v)")
    if meta(db, "shape") != SHAPE:
        db.executescript("DROP TABLE IF EXISTS seen; DROP TABLE IF EXISTS judged; DELETE FROM meta;")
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


def anew(db, now=None):
    """Everything kept gone, and begun again BACK_H back."""
    db.executescript("DELETE FROM seen; DELETE FROM judged; DELETE FROM meta WHERE k IN ('scan', 'sale');")
    meta(db, "since", _ago(BACK_H / 24, now))


def cheap(floor, blend, each):
    """Whether a price is at most UNDER x the floor of something with a fair."""
    return bool(floor and blend) and each <= UNDER * floor + 1e-6


def level_of(pts, t):
    """(floor, fair, our bid, what set it) at t (ms) from a saved buy-level line (buy_level.replay's points: what was known before t), or
    None: no line, or no floor then. Its floor is the price the bid was worked out on, the hour's cut under another seller's offer in it."""
    i = bisect.bisect_left(pts or [], t, key=lambda p: p[0]) - 1
    p = pts[i] if i >= 0 else None
    return (p[3], p[5], p[1], p[2]) if p and len(p) > 5 and p[3] and p[5] else None


def code_of(why):
    """Our rules' words for a no, as the page's short outcome: the server's to an order, or what set a saved line's bid."""
    w = why or ""
    return ("line" if "over the line" in w or w == "line" else "few" if re.search(r"fewer than \d+|no identical sale", w)
            else "bid" if re.search(r"over (the bid|the hold list's bid|\S+ of the bid)", w) or w.startswith("cap")
            else "profit" if "a unit brings" in w or w.startswith("profit") else "refused")


def hold(db, listing, at, row):
    """The judgement of a listing read sold, or sold in part, until its sale is counted (sold); None: nothing for the section."""
    db.execute("INSERT OR IGNORE INTO judged VALUES (?, ?, ?)", (listing, at, json.dumps(row, separators=(",", ":"))))


def judged(db, listing):
    """[hold's row], or None: that listing isn't held."""
    r = db.execute("SELECT row FROM judged WHERE listing = ?", (listing,)).fetchone()
    return r and [json.loads(r[0])]


def sold(db, row, listing, units):
    """A sale counted: `units` of the listing judged as `row` (None: nothing for the section). True: it is one of the section's, kept
    (counted again, its shop's read sent twice: as it is now)."""
    profit = row and pricing.profit(row["blend"], row["each"], units)
    if not row or profit < LEAST:
        return False
    row = dict(row, key=listing, units=units, profit=round(profit))
    db.execute(f"INSERT OR REPLACE INTO seen ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})", [row.get(c) for c in COLS])
    return True


def _ago(days, now=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now or time.time()) - days * 86400))


def trim(db, now=None):
    db.execute("DELETE FROM judged WHERE at < ?", (_ago(1, now),))
    return db.execute("DELETE FROM seen WHERE at < ?", (_ago(KEEP_D, now),)).rowcount


SORTS = {"t": "at", "name": "name", "kind": "kind", "each": "each", "fair": "fair", "blend": "blend", "low": "low", "units": "units",
         "profit": "profit", "outcome": "code", "where": "channel * 100 + room"}


def offers(db, hours, now=None):
    """The offers sold in the window (their buyers.offer_key)."""
    return {k for k, in db.execute("SELECT offer FROM seen WHERE at >= ?", (_ago(hours / 24, now),))}


def view(db, hours, placed, sort="t", down=True, most=300, now=None):
    """GET /api/buyers/untraded: {rows: the first `most` of the window's sales, all: how many, since: the first read judged}, without what
    is in the tab's Trades (placed: buyers.placed's; a refused order's with the server's own words where ours of then had nothing against it)."""
    order, out, n = SORTS.get(sort, "at"), [], 0
    most = min(max(int(most), 1), MOST)
    for r in db.execute(f"SELECT {', '.join(COLS)} FROM seen WHERE at >= ? ORDER BY ({order}) IS NULL, ({order}) {'DESC' if down else 'ASC'}, at DESC",
                        (_ago(hours / 24, now),)):
        r = dict(zip(COLS, r))
        no = placed.get(r.pop("offer"), "")
        if no is None:
            continue
        if no and r["code"] == "buy":
            r["code"], r["why"] = code_of(no), no
        n += 1
        if len(out) < most:
            r.pop("copy"), r.pop("serial")
            out.append(r)
    return {"rows": out, "all": n, "since": meta(db, "since"), "hours": hours}


def row_of(db, key):
    """(item id, name, serial, seller, "item|copy key" or None, when read) of a row (buyers.chart's `given`); None: no such row."""
    r = db.execute("SELECT item_id, name, serial, seller, copy, at FROM seen WHERE key = ?", (key,)).fetchone()
    return r and (r[0], r[1], r[2], r[3], f"{r[0]}|{r[4]}" if r[4] else None, r[5])


def self_check():
    import os
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "u.db")
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE seen (key); CREATE TABLE judged (listing); CREATE TABLE meta (k TEXT PRIMARY KEY, v); "
                      "INSERT INTO meta VALUES ('since', 'x'), ('scan', 5), ('shape', 5); INSERT INTO seen VALUES (1); INSERT INTO judged VALUES (1);")
    old.close()
    db = open_db(path)
    assert (meta(db, "since"), meta(db, "scan"), db.execute("SELECT (SELECT COUNT(*) FROM seen), (SELECT COUNT(*) FROM judged)").fetchone()) == (None, None, (0, 0))   # (another shape: anew)
    meta(db, "scan", 7)
    db.commit()
    db.close()
    db = open_db(path)
    assert meta(db, "scan") == 7
    anew(db, 1_800_000_000)
    assert (meta(db, "scan"), meta(db, "since"), meta(db, "shape")) == (None, "2027-01-14T08:00:00Z", SHAPE)
    assert cheap(1e6, 1.3e6, 850_000) and not cheap(1e6, 1.3e6, 850_001) and not cheap(None, None, 1) and not cheap(1e6, None, 1)   # (the floor's 85% to the meso)
    assert [code_of(w) for w in ("skipped: over the line: 9 each", "fewer than 5 sales of the item known (2)", "over the bid 5: 0.8 x", "over 1/2 of the bid with 1 identical sale: 5",
                                 "a unit brings 60 at our list price", "over the hold list's bid 9: the blend 10", "no list price for it", "line", "cap", "cap 1/2", "profit 3/4", "no identical sale by other sellers")] == \
        ["line", "few", "bid", "bid", "profit", "bid", "refused", "line", "bid", "bid", "profit", "few"]
    # a saved line at a moment: what was known before it; no point yet, or no floor (too few sales, never bought): none
    line = [[100, 0, "sales", None, None, None], [200, 70, "cap", 100, 0.9, 120], [300, 60, "line", 95, 0.9, 118]]
    assert [level_of(line, t) for t in (100, 200, 201, 300, 999)] == [None, None, (100, 120, 70, "cap"), (100, 120, 70, "cap"), (95, 118, 60, "line")] and level_of(None, 5) is None
    T = 1_800_000_000
    iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T + s))   # noqa: E731
    row = lambda offer, s, **kw: dict({"offer": offer, "item_id": 5, "name": offer, "kind": "etc", "seller": "A", "each": 10, "fair": 60_000, "blend": 60_000,   # noqa: E731
                                       "at": iso(s), "code": "bid", "why": "over the bid"}, **kw)
    names = lambda placed=(), **k: [r["name"] for r in view(db, 1, dict(placed), now=T, **k)["rows"]]   # noqa: E731
    for lid, r, n, ok in ((1, row("a", -100), 1, True), (2, row("b", -50, code="buy", why="our rules take it"), 3, True), (3, row("c", -40, each=30_000), 1, False),
                          (4, None, 9, False), (5, row("old", -9000), 1, True), (6, row("d", -30, fair=39_000), 2, True)):
        hold(db, lid, iso(-30), r)
        assert sold(db, judged(db, lid)[0], lid, n) == ok, lid
    assert judged(db, 99) is None
    v = view(db, 1, {"b": "skipped: over the line: x"}, now=T)
    assert [(r["key"], r["code"], r["units"], r["profit"]) for r in v["rows"]] == \
        [(6, "bid", 2, round(pricing.profit(60_000, 10, 2))), (2, "line", 3, round(pricing.profit(60_000, 10, 3))), (1, "bid", 1, round(pricing.profit(60_000, 10)))], v
    assert v["all"] == 3 and offers(db, 1, T) == {"a", "b", "d"} and names({"b": None}) == ["d", "a"]   # (in Trades: not here)
    assert names(sort="profit") == ["b", "d", "a"] and names(sort="profit", down=False) == ["a", "d", "b"] and names(most=1) == ["d"]
    assert sold(db, row("a", -100), 1, 4) and [r["units"] for r in view(db, 1, {}, now=T)["rows"]] == [2, 3, 4]   # (counted again: one row, its units of now)
    assert trim(db, T + 5 * 86400) == 0 and trim(db, T + 8 * 86400 - 60) == 2 and row_of(db, 1) is None and row_of(db, 2)[:2] == (5, "b")
    print("untraded: self-check ok")


if __name__ == "__main__":
    self_check()
