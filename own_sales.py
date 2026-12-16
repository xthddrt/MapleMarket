"""Our own stores' sales in the market's sales, every one, seen by a scraper or not (owner, 2026-12-16: "i think
fundementally our own sales should be included in the sales data points. so can you make it so its included even if a
scraper didn't see it. and backtrack and find all our sales and push it into the sales database"; OWNER_DECISIONS 255).

Each sale of a trader's ledger (its logs/store_sales.jsonl: the game server's own list of what our store sold; the
buyer report's "sales", 14 days of it, every 2 minutes) goes into the central database as a read of our store that saw
that slot sold: one scan (seller: the account, source "own", no machine, local_id: the sale's key) and its one listing
(the units sold put up, none left, the price each), so sales.record_for_scan works its sale out as any shop's, and a
rebuild of every sale works it out again. A scraper's read of our store from the ledger's first sale on is no sale
(central_server.our_units): the ledger has every one, exactly when and how many.

    python own_sales.py --db central.db --account Brahma FILE.jsonl [...]   the ledger's sales not in yet put in
    python own_sales.py --db central.db --again                             a scraper's reads of our stores since our
                                                                            ledgers began worked out again (no sale now)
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


def first_sale(db, seller):
    """The julian day of the first sale of our ledger of this seller (None: we have none): from then on it is every sale."""
    return db.execute("SELECT MIN(julianday(scanned_at)) FROM scans WHERE seller = ? COLLATE NOCASE AND source = ?",
                      (seller, SOURCE)).fetchone()[0]


def again(db):
    """A scraper's reads of our stores since each ledger's first sale left for the central server to work out again
    (our_units: no sale now). Returns how many."""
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
