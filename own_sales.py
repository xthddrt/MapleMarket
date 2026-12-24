"""Our own stores' sales in the market's sales, every one, seen by a scraper or not (owner, 2026-12-16: "i think
fundementally our own sales should be included in the sales data points. so can you make it so its included even if a
scraper didn't see it. and backtrack and find all our sales and push it into the sales database"; OWNER_DECISIONS 255).

Each sale of a trader's ledger (its logs/store_sales.jsonl: the game server's own list of what our store sold; the
buyer report's "sales", 14 days of it, every 2 minutes) goes into the central database as a read of our store that saw
that slot sold: one scan (seller: the account, source "own", no machine, local_id: the sale's key) and its one listing
(the units sold put up, none left, the price each), so sales.record_for_scan works its sale out as any shop's, and a
rebuild of every sale works it out again.
Each sale counts ONCE, by the copy that was in first (owner, 2026-12-16: "we need to make sure our sales only gets
included once. so logic should be when it sold it gets sent to sales data. but it is checked if it was already scraped.
if scraped then ignore. if not then included"; OWNER_DECISIONS 263): counted(), asked for both copies as each is worked
out (central_server.our_units). A copy is known by our account, the item, the price each and the opening it sold in.

    python own_sales.py --db central.db --account Brahma FILE.jsonl [...]   the ledger's sales not in yet put in
    python own_sales.py --db central.db --again                             a scraper's reads of our stores since our
                                                                            ledgers began worked out again (counted)
Standard library only."""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone

SOURCE = "own"
TS = "%Y-%m-%dT%H:%M:%SZ"


def utc(at):
    """A ledger time ("2026-12-07T01:14:15-06:00") as UTC ISO ("...Z"), None if it can't be read."""
    try:
        d = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime(TS)


def keyed(account, sales):
    """[(key, sale)] of a ledger's sales in its order: key "account|UTC time|item id|n", n telling apart two sales of one
    item in one second (buyers.realized_rows' n: the same sale has the same key in the file and in every report)."""
    out, count = [], {}
    for s in sales:
        t = utc(s.get("at"))
        if t is None or s.get("item_id") is None or not s.get("paid"):
            continue
        k = (t, int(s["item_id"]))
        count[k] = count.get(k, -1) + 1
        out.append((f"{account}|{t}|{k[1]}|{count[k]}", s))
    return out


def offers(db, sellers, since=None):
    """(listing id, item id, stats) of every unsold listing read in a store of these sellers (ours), since then (ms; None:
    all): the kept quotes that are ours (OWNER_DECISIONS 318; the points kept before it don't say whose they were)."""
    for who in sorted({s.lower() for s in sellers}):
        yield from db.execute("SELECT l.id, l.item_id, l.stats FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE s.seller = ? "
                              "COLLATE NOCASE AND julianday(s.scanned_at) >= ? AND l.sold = 0 AND l.price > 0",
                              (who, (since or 0) / 86_400_000 + 2440587.5))


STATS_DAYS = 3   # (our store's read: a copy up this long before it sold)


def stats_of(db, item_id, serial, at, seller, each):
    """An equipment copy's stats as last read in a shop by the time it sold (buyers.sold_variant's read); without a serial
    (the ledgers' older lines) or none read: our store's own listing of the item at that price as a scraper read it in the
    STATS_DAYS before, if one set of stats alone (2026-12-16: 243 of 823 copies' stats, 63 left without). None: neither."""
    sk = None if not serial else serial[6:] if serial.startswith("000000") else serial[:10]
    # (CROSS JOIN and the +: always by the serial's own few reads, never the item's million)
    r = db.execute("SELECT l.stats FROM listings l CROSS JOIN scans s ON s.id = l.scan_id WHERE l.serial >= ? AND l.serial < ? "
                   "AND +l.item_id = ? AND l.stats IS NOT NULL AND julianday(s.scanned_at) <= julianday(?) "
                   "ORDER BY julianday(s.scanned_at) DESC, l.id DESC LIMIT 1", (sk, sk + "g", item_id, at)).fetchone() if sk else None
    if r:
        return r[0]
    r = db.execute("SELECT DISTINCT l.stats FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE s.seller = ? COLLATE NOCASE "
                   "AND julianday(s.scanned_at) BETWEEN julianday(?) - ? AND julianday(?) AND s.source IS NOT ? AND l.item_id = ? "
                   "AND l.price = ? AND l.stats IS NOT NULL LIMIT 2", (seller, at, STATS_DAYS, at, SOURCE, item_id, each)).fetchall()
    return r[0][0] if len(r) == 1 else None


def add(db, account, sales):
    """The sales of an account's ledger (or report) not in the database yet put in as reads of our store, left for
    sales.record_for_scan (session_note NULL: the central server's next round). In the caller's transaction: commit
    after. Everything is read first, then written in one go (the write lock held a moment, not for the reads). Returns
    how many were added."""
    if not account:
        return 0
    have = {k for (k,) in db.execute("SELECT local_id FROM scans WHERE machine IS NULL AND source = ? AND seller = ?",
                                      (SOURCE, account))}
    rows = []
    for key, s in keyed(account, sales):
        if key in have:
            continue
        iid, units = int(s["item_id"]), max(int(s.get("units") or 1), 1)
        each = int(s["paid"]) // units
        g = db.execute("SELECT name, category, is_cash FROM game_items WHERE item_id = ?", (iid,)).fetchone()
        stats = stats_of(db, iid, s.get("serial"), s["at"], account, each) if g and g[1] == "Equip" and g[2] != 1 else None
        rows.append(((s["at"], s["at"], account, SOURCE, key),
                     (int(s.get("slot") or 0), s.get("name") or (g[0] if g else None), each, stats, 1 if stats else None, iid,
                      units, s.get("serial") or None)))
    for scan, listing in rows:
        sid = db.execute("INSERT INTO scans (scanned_at, started_at, seller, seller_checked, complete, source, local_id) "
                         "VALUES (?, ?, ?, 1, 1, ?, ?)", scan).lastrowid
        db.execute("INSERT INTO listings (scan_id, position, item_name, quantity, bundle_size, price, sold, name_checked, "
                   "stats, stats_checked, item_id, price_checked, item_id_checked, listed_quantity, serial) "
                   "VALUES (?, ?, ?, 0, 1, ?, 1, 1, ?, ?, ?, 1, 1, ?, ?)", (sid, *listing))
    return len(rows)


SLACK_S = 120   # (the PCs' clocks, and the list of our store read a moment after the sale)
OPEN_DAYS = 3   # (an opening we have no read of another one before: it began this long ago at most)
# (a listing's units sold, as sales.record_for_scan has them: a star or bullet set sold out has no listed_quantity, 2026-12-16)
SOLD = ("CASE WHEN l.listed_quantity > 0 THEN l.listed_quantity - COALESCE(l.quantity, 0) WHEN l.sold THEN COALESCE(l.bundle_size, 1) "
        "ELSE 0 END")
MARK = "auto: counted by a scraper's read of slot "   # (scans.excluded of a ledger's sale left out)


def _opened(db, seller, scan_id):
    """(no earlier than when this read's opening of our store began, when it was read), julian days: the last read of
    another opening before it."""
    t, shop = db.execute("SELECT julianday(scanned_at), shop_id FROM scans WHERE id = ?", (scan_id,)).fetchone()
    was = db.execute("SELECT MAX(julianday(scanned_at)) FROM scans WHERE seller = ? COLLATE NOCASE AND julianday(scanned_at) < ? "
                     "AND julianday(scanned_at) > ? - ? AND source IS NOT ? AND shop_id IS NOT ?",
                     (seller, t, t, OPEN_DAYS, SOURCE, shop)).fetchone()[0]
    return was or t - OPEN_DAYS, t


def counted(db, ev):
    """How many units of this sale of our own store (a sales.record_for_scan event) the sales have by its other copy.
    Our ledger's: all of it when a scraper's read of that opening counts it: a slot sold at that price with units no
    other sale of the ledger has taken (the slot it took is kept on its read, scans.excluded "auto: ..."). A scraper's:
    those our ledger has in that opening already; a read covers every sale of its opening so far, its slots of one
    item and price taken in their order."""
    who, item, q, slack = ev["seller"], ev["item_id"], ev["quantity"] or 0, SLACK_S / 86400
    if item is None or not ev["unit_price"] or not q:
        return 0
    each = ev["unit_price"] // (ev["bundle_size"] or 1)
    if ev["source"] != SOURCE:
        lo, t = _opened(db, who, ev["scan_id"])
        (slot,) = db.execute("SELECT c.seller_id || '|' || c.shop_id || '|' || l.position FROM scans c JOIN listings l ON l.scan_id = c.id "
                             "WHERE l.id = ?", (ev["listing_id"],)).fetchone()
        # (one left out for another slot's count used that one up: it is still one of this read's)
        have = db.execute(
            "SELECT COALESCE(SUM(l.listed_quantity), 0) FROM scans c CROSS JOIN listings l ON l.scan_id = c.id WHERE c.seller = ? COLLATE NOCASE "
            "AND julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ? AND c.source = ? AND c.session_note IS NOT NULL "
            "AND c.excluded IS NOT ? AND l.item_id = ? AND l.price = ?",
            (who, lo, t + slack, SOURCE, MARK + str(slot or ev["scan_id"]), item, each)).fetchone()[0]
        before = have and db.execute(
            f"SELECT COALESCE(SUM({SOLD}), 0) FROM listings l WHERE l.scan_id = ? AND l.id < ? AND l.item_id = ? "
            "AND l.price / MAX(COALESCE(l.bundle_size, 1), 1) = ?",
            (ev["scan_id"], ev["listing_id"], item, each)).fetchone()[0]
        return min(q, max(0, have - before))
    t = db.execute("SELECT julianday(?)", (ev["seen_at"],)).fetchone()[0]
    for scan, slot, n in db.execute(
            "SELECT c.id, c.seller_id || '|' || c.shop_id || '|' || l.position, s.quantity FROM scans c CROSS JOIN sales s ON s.scan_id = c.id "
            "JOIN listings l ON l.id = s.listing_id WHERE c.seller = ? COLLATE NOCASE AND julianday(c.scanned_at) >= ? "
            "AND julianday(c.scanned_at) <= ? AND c.source IS NOT ? AND s.item_id = ? AND s.unit_price / MAX(COALESCE(s.bundle_size, 1), 1) = ? "
            "ORDER BY julianday(c.scanned_at), s.id", (who, t - slack, t + OPEN_DAYS, SOURCE, item, each)).fetchall():
        if _opened(db, who, scan)[0] >= t:
            break   # (an opening after the sale, and so are the next)
        mark = MARK + str(slot or scan)
        took = db.execute("SELECT COALESCE(SUM(l.listed_quantity), 0) FROM scans c CROSS JOIN listings l ON l.scan_id = c.id "
                          "WHERE c.seller = ? COLLATE NOCASE AND julianday(c.scanned_at) BETWEEN ? - ? AND ? + ? AND c.source = ? "
                          "AND c.excluded = ? AND c.id != ?", (who, t, OPEN_DAYS, t, OPEN_DAYS, SOURCE, mark, ev["scan_id"])).fetchone()[0]
        if n - took >= q:
            db.execute("UPDATE scans SET excluded = ? WHERE id = ?", (mark, ev["scan_id"]))
            return q
    return 0   # (no scraper's copy: included)


def uncounted(db, sellers):
    """The slots a scraper read sold in our stores (sellers) since each ledger's first sale whose sale isn't in the sales,
    our ledger's of it is: ({(item id, "seller id|shop id|slot"): [(ms, channel, room) of each read]}, how many more
    have no sale of the ledger's). What a fair from before they left the sales may hold a second time."""
    out, alone = {}, 0
    for who in sellers:
        since = first_sale(db, who)
        for i, jd, slot, ch, rm, ours in db.execute(
                "SELECT l.item_id, julianday(c.scanned_at), c.seller_id || '|' || c.shop_id || '|' || l.position, c.channel, c.room, "
                "EXISTS (SELECT 1 FROM scans o CROSS JOIN listings k ON k.scan_id = o.id WHERE o.seller = c.seller COLLATE NOCASE "
                "AND julianday(o.scanned_at) > julianday(c.scanned_at) - ? AND julianday(o.scanned_at) <= julianday(c.scanned_at) + ? "
                "AND o.source = ? AND k.item_id = l.item_id AND k.price = l.price / MAX(COALESCE(l.bundle_size, 1), 1)) "
                "FROM scans c CROSS JOIN listings l ON l.scan_id = c.id WHERE c.seller = ? COLLATE NOCASE AND julianday(c.scanned_at) >= ? "
                f"AND c.source IS NOT ? AND l.item_id IS NOT NULL AND {SOLD} > 0 "
                "AND NOT EXISTS (SELECT 1 FROM sales s WHERE s.scan_id = c.id AND s.listing_id = l.id)",
                (OPEN_DAYS, SLACK_S / 86400, SOURCE, who, since, SOURCE)) if since is not None else ():
            if ours and slot:
                out.setdefault((int(i), slot), []).append((int(round((jd - 2440587.5) * 86_400_000)), ch, rm))
            else:
                alone += 1
    return out, alone


def first_sale(db, seller):
    """The julian day of the first sale of our ledger of this seller (None: we have none)."""
    return db.execute("SELECT MIN(julianday(scanned_at)) FROM scans WHERE seller = ? COLLATE NOCASE AND source = ?",
                      (seller, SOURCE)).fetchone()[0]


def again(db):
    """A scraper's reads of our stores since each ledger's first sale left for the central server to work out again
    (what the ledger has is no second sale: counted). Returns how many."""
    n = 0
    for (seller,) in db.execute("SELECT DISTINCT seller FROM scans WHERE machine IS NULL AND source = ?", (SOURCE,)).fetchall():
        n += db.execute("UPDATE scans SET session_note = NULL WHERE seller = ? COLLATE NOCASE AND source IS NOT ? AND "
                        "julianday(scanned_at) >= ?", (seller, SOURCE, first_sale(db, seller))).rowcount
    return n


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--account")
    ap.add_argument("--again", action="store_true")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    db = sqlite3.connect(a.db, timeout=120)
    if a.files:
        sales = [json.loads(line) for f in a.files for line in open(f, encoding="utf-8") if line.strip()]
        sales.sort(key=lambda s: utc(s.get("at")) or "")   # (several files of one account: one ledger, in time order)
        print(f"{a.account}: {add(db, a.account, sales):,} of {len(sales):,} sales put in")
    if a.again:
        print(f"{again(db):,} reads of our stores by a scraper to be worked out again")
    db.commit()


if __name__ == "__main__":
    main(sys.argv[1:])
