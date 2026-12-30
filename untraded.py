"""The Buyers tab's Not Traded section (owner, 2026-12-30; OWNER_DECISIONS 357): what the market offers and sells that isn't in Trades,
so that one can see whether our rules leave something out they shouldn't. Two kinds of rows:

  priced      an offer or a sale at UNDER x its fair floor or less whose whole offer brings LEAST or more if our store sells it at
              its fair (the blend; buyers.shown_profit), with why we don't buy it: by our own rules as they stand at that moment
  no price    every offer and sale of something without a fair of its own sales, so without a bid line: a copy or an item never
              seen sold (its "fair" the offers' alone: never_sold.fair, or none yet), or one whose stats weren't read

Everything the scrapers read counts, equipment copies one by one, NX, the not-traded list and what can't be resold too; only our own
stores' offers don't. The server judges each new shop read within UNTRADED_S of its upload (central_server.untraded_round, untraded_judge),
by the feed and the buyers' table of that moment, and keeps what is one of the two here, in a file of its own: the orders and the
no-orders never wait for it. One row an offer (buyers.offer_key), as it was judged first; read again sold, it is a sale from then on.

Nothing here decides a buy. Standard library only.

    python untraded.py      its self-check"""
import re
import sqlite3
import time

import pricing
import trade_items

UNDER = 0.80      # THE OWNER'S TWO NUMBERS: at most this x the fair floor ("at least 80% from fair floor"),
LEAST = 20_000    # and at least this for the whole offer, sold at its fair
KEEP_D = 8        # days an offer not read again is kept (the no-orders' in edge.db)
MOST = 5_000      # rows one answer has at most
COLS = ("key", "item_id", "name", "kind", "seller", "each", "units", "fair", "blend", "profit", "low", "channel", "room", "first_seen",
        "last_seen", "sold_at", "sold_units", "code", "why", "copy", "serial")
SCHEMA = f"""CREATE TABLE IF NOT EXISTS seen ({', '.join(COLS)}, at, PRIMARY KEY (key)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS seen_at ON seen(at);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);"""   # (at: a sale's time read sold, an offer's first read: the row's time on the page)


def open_db(path):
    db = sqlite3.connect(path, timeout=20)
    db.execute("PRAGMA journal_mode = WAL")   # (the page reads while a round writes)
    db.executescript(SCHEMA)
    return db


def meta(db, k, v=None):
    """The number kept under k (None: none); v: kept from now on."""
    if v is not None:
        db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, v))
        return v
    r = db.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return r and r[0]


def units_of(item_id, quantity, listed, bundle, sold):
    """The units of a listing: what is left of an offer, all it had of a sale; a star or bullet set one; whole bundles, one at least."""
    if int(item_id or 0) // 10000 in trade_items.RECHARGE:
        return 1
    b = max(int(bundle or 1), 1)
    n = int((listed if sold else quantity) or 0)
    return max(n // b, 1) * b


def bargain(floor, blend, each, units):
    """The profit of an offer that is one of the priced rows, or None."""
    if not floor or not blend or each > UNDER * floor + 1e-6:
        return None
    p = pricing.profit(blend, each, units)
    return round(p) if p >= LEAST else None


def code_of(why):
    """Our rules' words for a no, as the page's short outcome."""
    w = why or ""
    return ("line" if "over the line" in w else "few" if re.search(r"fewer than \d+", w) else "never" if "no identical sale" in w
            else "bid" if re.search(r"over (the bid|the hold list's bid|\S+ of the bid)", w) else "profit" if "a unit brings" in w
            else "timed" if "a new item" in w else "refused")


def keep(db, rows):
    """The judged offers (dicts of COLS) into the file: a new one whole; one there already read again: when, and sold from the first read
    that says so, its judgement as it was."""
    db.executemany(
        f"INSERT INTO seen ({', '.join(COLS)}, at) VALUES ({', '.join('?' * len(COLS))}, ?) ON CONFLICT(key) DO UPDATE SET "
        "last_seen = MAX(last_seen, excluded.last_seen), at = CASE WHEN sold_at IS NULL AND excluded.sold_at IS NOT NULL THEN excluded.sold_at ELSE at END, "
        "sold_at = COALESCE(sold_at, excluded.sold_at), sold_units = MAX(sold_units, excluded.sold_units), units = MAX(units, excluded.units)",
        [[r.get(c) for c in COLS] + [r.get("sold_at") or r["first_seen"]] for r in rows])


def sold_too(db, key, at, units):
    """An offer kept before, read sold at `at` (units of it): a sale from then on, whatever its price is judged at now. False: not one kept."""
    return db.execute("UPDATE seen SET at = CASE WHEN sold_at IS NULL THEN ? ELSE at END, sold_at = COALESCE(sold_at, ?), last_seen = MAX(last_seen, ?), "
                      "sold_units = MAX(sold_units, ?) WHERE key = ?", (at, at, at, units, key)).rowcount == 1


def trim(db, now=None):
    old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now or time.time()) - KEEP_D * 86400))
    return db.execute("DELETE FROM seen WHERE last_seen < ?", (old,)).rowcount


SORTS = {"t": "at", "name": "name", "kind": "kind", "each": "each", "fair": "fair", "blend": "blend", "low": "low", "units": "units",
         "profit": "profit", "seen": "sold_at IS NOT NULL", "outcome": "code", "where": "channel * 100 + room"}


def view(db, hours, placed, sort="t", down=True, code=None, most=300, now=None):
    """GET /api/buyers/untraded: {rows: the first `most` of the window's (sales by when they were read sold, offers by their first
    read), codes: {code: how many}, all, sold, since: the first read judged}, without what is in the tab's Trades (placed: buyers.placed's;
    a refused one with the server's own words where ours of then had nothing against it). code: only the rows of it."""
    now = now or time.time()
    lo = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - hours * 3600))
    order = SORTS.get(sort, "at")
    out, codes, sold, all_ = [], {}, 0, 0
    most = min(max(int(most), 1), MOST)
    for r in db.execute(f"SELECT {', '.join(COLS)}, at FROM seen WHERE at >= ? ORDER BY ({order}) IS NULL, ({order}) {'DESC' if down else 'ASC'}, at DESC", (lo,)):
        r = dict(zip(COLS + ("at",), r))
        no = placed.get(r["key"], "")
        if no is None:
            continue
        if no and r["code"] == "buy":
            r["code"], r["why"] = code_of(no), no
        all_ += 1
        sold += r["sold_at"] is not None
        codes[r["code"]] = codes.get(r["code"], 0) + 1
        if len(out) < most and code in (None, "", r["code"]):
            r.pop("copy"), r.pop("serial")
            out.append(r)
    return {"rows": out, "codes": codes, "all": all_, "sold": sold, "since": meta(db, "since"), "hours": hours}


def keys(db, hours, now=None):
    """The window's rows' keys (view's)."""
    lo = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now or time.time()) - hours * 3600))
    return {k for k, in db.execute("SELECT key FROM seen WHERE at >= ?", (lo,))}


def row_of(db, key):
    """(item id, name, serial, seller, "item|copy key" or None, when first seen) of a row (buyers.chart's `given`); None: no such row."""
    r = db.execute("SELECT item_id, name, serial, seller, copy, first_seen FROM seen WHERE key = ?", (key,)).fetchone()
    return r and (r[0], r[1], r[2], r[3], f"{r[0]}|{r[4]}" if r[4] else None, r[5])


def self_check():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    assert units_of(2000000, 250, 300, 100, False) == 200 and units_of(2000000, 0, 300, 100, True) == 300 and units_of(2070006, 800, 800, 1, False) == 1
    assert units_of(2000000, 40, 100, 100, False) == 100 and units_of(1002000, None, None, 1, True) == 1
    # (the floor's 80% to the meso, the profit at the blend: 0.97 x the store's rounding of 1,300,000 less 800,000)
    assert bargain(1e6, 1.3e6, 800_000, 1) == round(pricing.profit(1.3e6, 800_000)) and bargain(1e6, 1.3e6, 800_001, 1) is None
    assert bargain(20_000, 20_000, 10_000, 1) is None and bargain(20_000, 20_000, 10_000, 3) > LEAST   # (the whole offer's)
    assert [code_of(w) for w in ("skipped: over the line: 9 each", "fewer than 5 sales of the item known (2)", "over the bid 5: 0.8 x", "over 1/2 of the bid with 1 identical sale: 5",
                                 "a unit brings 60 at our list price", "over the hold list's bid 9: the blend 10", "no identical sale by other sellers")] == \
        ["line", "few", "bid", "bid", "profit", "bid", "never"]
    T = 1_800_000_000
    iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T + s))   # noqa: E731
    row = lambda key, s, **kw: dict({"key": key, "item_id": 5, "name": key, "kind": "etc", "seller": "A", "each": 10, "units": 1, "profit": 30_000,   # noqa: E731
                                     "first_seen": iso(s), "last_seen": iso(s), "sold_units": 0, "code": "bid", "why": "over the bid"}, **kw)
    keep(db, [row("a", -100), row("b", -50, profit=90_000, code="buy", why="the rule takes it"), row("c", -40, code="never", profit=None), row("old", -9000)])
    v = view(db, 1, {"b": "skipped: over the line: x"}, now=T)
    assert [r["key"] for r in v["rows"]] == ["c", "b", "a"] and v["codes"] == {"never": 1, "line": 1, "bid": 1} and (v["all"], v["sold"]) == (3, 0), v
    assert [r["key"] for r in view(db, 1, {"b": None}, now=T)["rows"]] == ["c", "a"]   # (in Trades: not here)
    assert [r["key"] for r in view(db, 1, {}, sort="profit", now=T)["rows"]] == ["b", "a", "c"]   # (no profit: last, either way)
    assert [r["key"] for r in view(db, 1, {}, sort="profit", down=False, now=T)["rows"]] == ["a", "b", "c"]
    assert [r["key"] for r in view(db, 1, {}, code="bid", now=T)["rows"]] == ["a"] and len(view(db, 1, {}, most=1, now=T)["rows"]) == 1
    # an old offer read sold now is news; read again unsold it isn't; its first judgement stays
    keep(db, [row("old", -5, code="profit")])
    assert "old" not in [r["key"] for r in view(db, 1, {}, now=T)["rows"]]
    assert sold_too(db, "old", iso(-3), 1) and not sold_too(db, "none", iso(-3), 1)
    top = view(db, 1, {}, now=T)
    assert (top["rows"][0]["key"], top["rows"][0]["code"], top["sold"]) == ("old", "bid", 1), top
    keep(db, [row("old", -1, sold_at=iso(-1))])
    assert view(db, 1, {}, now=T)["rows"][0]["at"] == iso(-3)   # (sold from the first read that said so)
    assert trim(db, T + 7 * 86400) == 0 and trim(db, T + 8 * 86400 - 60) == 1 and row_of(db, "a") is None and row_of(db, "b")[:2] == (5, "b")
    print("untraded: self-check ok")


if __name__ == "__main__":
    self_check()
