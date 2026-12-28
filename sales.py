"""Sales history: what each read of a shop shows as sold.

Each read is worked out from itself alone, never compared with the shop's earlier reads (record_for_scan; owner, 2026-12-06):
    the game server's data: put up with N, M left    N - M sold: "sold_on_first_sight" (none left) or
                                                     "partial_on_first_sight"
    a screen reading: a greyed row                   "sold_on_first_sight": 1 for equipment and pets (they don't stack:
                                                     exact), else 1 bundle (assumed)
A shop read again (known by its seller id and shop number: the game server's data only) keeps one sale a slot and item, the
later read's. What we bought ourselves is no sale (OURS). A scan not read to the end of the list (scans.complete = 0), known
to be misread (scans.excluded) or without a readable time gives none.
(Before, a shop's reads were compared, for sales of kind "sold" and "partial" too; previous_scan stays for the older research
that calls it.)

Each sale row is complete on its own: shop (seller, title, room, channel, sign position, crawl), item (name, game id, category,
type, NX or not, required level, Cash Shop NX price), quantity, bundle size, unit price, total mesos, the price text as shown,
equipment stats, when it was seen (seen_at; sold_after and the prev_ columns only on a sale from before), and whether the
name, price, game id, stats, seller and shop title were verified (NULL: not known; shown as not verified).
mesos = quantity / bundle_size * unit_price (quantity = the number on the item's icon, which counts items: "1,000 for 850"
arrows show 1000).

    python sales.py             # summary
    python sales.py --rebuild   # work out every sale again from the saved scans
"""
import difflib
import json
import os
import re
import sqlite3
import sys

SIMILAR = 0.85          # an unverified title or name this close to the previous one counts as the same
SIMILAR_SELLER = 0.8    # a seller name this close, in the same room with the same listing, is the same seller
USABLE = "excluded IS NULL AND complete IS NOT 0"
# Visit order, by scanned_at: ids follow the order the uploads reach the server, and older scans have no started_at. Through
# julianday(), as the times carry their UTC offset ("...-06:00"). BEFORE: the visits before a scan (:at = its scanned_at, :id);
# its first comparison lets the indexes below narrow the search, the second breaks ties of one second by id.
VISIT_ORDER = "julianday(scanned_at), id"
VISIT_ORDER_DESC = "julianday(scanned_at) DESC, id DESC"
BEFORE = "julianday(scanned_at) <= julianday(:at) AND (julianday(scanned_at), id) < (julianday(:at), :id)"
# Throwing stars and bullets, by item_id // 10000: a set is one item at its price, whatever its charge (owner, 2026-11-19).
RECHARGE = (207, 233)


def one_set(li):
    """A listing (dict) of a star or bullet set as one item at its price: bundle_size 1, quantity in sets. Others as
    they are. Idempotent."""
    b = li.get("bundle_size")
    if li.get("item_id") is None or int(li["item_id"]) // 10000 not in RECHARGE or not b or b == 1:
        return li
    if li.get("quantity"):
        li["quantity"] = max(1, round(li["quantity"] / b))
    li["bundle_size"] = 1
    if li.get("raw_price"):
        li["raw_price"] = re.sub(r"^\d+ for ", "1 for ", li["raw_price"])
    return li


def sets_as_one(db):
    """The stored listings and sales of star and bullet sets as one item each (one_set's rule; idempotent). Run at every
    start (schema.ensure): the indexes hold only the rows still to fix, so neither table is read whole (~2 GB on the server)."""
    ids = " OR ".join(f"item_id / 10000 = {r}" for r in RECHARGE)
    for table in ("listings", "sales"):
        db.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_sets ON {table}(id) WHERE ({ids}) AND bundle_size > 1")
    for table in ("listings", "sales"):
        db.execute(f"UPDATE {table} SET quantity = CASE WHEN quantity > 0 THEN max(1, CAST(round(1.0 * quantity / bundle_size) AS INTEGER)) "
                   "ELSE quantity END, bundle_size = 1, raw_price = CASE WHEN raw_price GLOB '[0-9]* for *' "
                   "THEN '1' || substr(raw_price, instr(raw_price, ' for ')) ELSE raw_price END "
                   f"WHERE ({ids}) AND bundle_size > 1")


SALE_COLUMNS = ("kind", "quantity", "quantity_assumed", "unit_price", "bundle_size", "mesos", "raw_price",
                "seller", "shop_title", "channel", "room", "sign_x", "sign_y",
                "item_name", "item_id", "category", "item_type", "is_cash", "req_level",
                "nx_price", "nx_period_days", "stats", "stats_checked",
                "name_verified", "price_verified", "item_id_verified", "seller_verified", "title_verified",
                "sold_after", "seen_at", "session_id", "session_first_seen",
                "scan_id", "prev_scan_id", "listing_id", "prev_listing_id", "crawl_id",
                "listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "source")
# (the last seven: what the game server's data has for the listing, packet_shop; NULL for a screen reading)
# What we bought ourselves is never a sale (owner, 2026-12-10): the next read of that shop shows the slot sold, at our bargain
# price. OURS(ev): how many of a sale's units were ours, set by the central server from its buy orders (our_units); None (a PC's
# own database): not looked at.
OURS = None

SERVER_FIELDS = ("listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "market.db")


def ensure_table(db):
    """Create the sales table (dropped and made anew, empty, if its columns changed), add the scans and
    listings columns this module reads, and the indexes its lookups use."""
    columns = {r[1] for r in db.execute("PRAGMA table_info(sales)")}
    if columns and columns != set(SALE_COLUMNS) | {"id"}:
        db.execute("DROP TABLE sales")   # an older layout; `python sales.py --rebuild` refills it
        db.execute("DROP TABLE IF EXISTS auto_exclusions")   # (its sales are of that layout too)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY,
            kind TEXT NOT NULL,          -- sold, partial, sold_on_first_sight, partial_on_first_sight
            quantity INTEGER,            -- items sold
            quantity_assumed INTEGER,    -- 1: not seen, assumed (one bundle sold on first sight)
            unit_price INTEGER,          -- mesos per bundle
            bundle_size INTEGER,         -- items per bundle ("N for X mesos")
            mesos INTEGER,               -- quantity / bundle_size * unit_price
            raw_price TEXT,              -- the price line as read
            seller TEXT,
            shop_title TEXT,
            channel INTEGER,
            room INTEGER,
            sign_x INTEGER,              -- where the shop's sign was on screen (NULL for old scans)
            sign_y INTEGER,
            item_name TEXT,
            item_id INTEGER,             -- game_items.item_id
            category TEXT,
            item_type TEXT,
            is_cash INTEGER,             -- 1: NX (Cash Shop) item
            req_level INTEGER,
            nx_price INTEGER,            -- Cash Shop price in NX, when the game data has one
            nx_period_days INTEGER,      -- how long that NX purchase lasts (0 = permanent)
            stats TEXT,                  -- equipment stats JSON from the tooltip
            stats_checked INTEGER,
            name_verified INTEGER,       -- 1: exactly a game item name in every scan used
            price_verified INTEGER,      -- 1: price line read exactly in every scan used (NULL: not known)
            item_id_verified INTEGER,    -- 1: the name was verified and only one game item has it; 0: several
                                         -- share it (item_id is the likeliest) or the name is unverified
            seller_verified INTEGER,     -- 1: seller name read exactly (scans.seller_checked); NULL: not known
            title_verified INTEGER,      -- 1: shop title read exactly (scans.title_checked); NULL: not known
            sold_after TEXT,             -- start of the scan before (it sold after this; NULL = unknown)
            seen_at TEXT,                -- the scan that saw it sold (it sold before this)
            session_id INTEGER,          -- scans.id of the first scan of this shop listing
            session_first_seen TEXT,
            scan_id INTEGER REFERENCES scans(id),
            prev_scan_id INTEGER REFERENCES scans(id),
            listing_id INTEGER REFERENCES listings(id),
            prev_listing_id INTEGER REFERENCES listings(id),
            crawl_id INTEGER,
            listed_quantity INTEGER,     -- items first put up in the slot (server data; NULL: not known)
            serial TEXT,                 -- the copy's own id (server data): the same copy sold again has the same one
            upgrades INTEGER,            -- scrolls that took on this copy (server data)
            expires_at TEXT,             -- when a time-limited item ends (server data; NULL: never or not known)
            tag TEXT,                    -- a name on the item (server data)
            pet_name TEXT,               -- a pet's name (server data)
            source TEXT                  -- 'server': the scan that saw it was the game server's data
        );
        CREATE INDEX IF NOT EXISTS idx_sales_item ON sales(item_name, seen_at);
        CREATE INDEX IF NOT EXISTS idx_sales_scan ON sales(scan_id);
    """)
    # Scans once excluded automatically ("auto: ..."), the later scan that showed each and the sales taken back. Nothing adds
    # to it since each read is worked out by itself; central_server clears a scan's row when the scan comes again or goes.
    columns = {r[1] for r in db.execute("PRAGMA table_info(auto_exclusions)")}
    if columns and columns != {"scan_id", "by_scan_id", "session_id", "session_note", "sales"}:
        db.execute("DROP TABLE auto_exclusions")   # an older layout
    db.execute("""CREATE TABLE IF NOT EXISTS auto_exclusions (
                      scan_id INTEGER PRIMARY KEY, by_scan_id INTEGER NOT NULL,
                      session_id INTEGER, session_note TEXT,
                      sales TEXT NOT NULL)   -- JSON: its sales rows (SALE_COLUMNS values)""")
    for table, cols in (("scans", (("sign_x", "INTEGER"), ("sign_y", "INTEGER"), ("session_id", "INTEGER"),
                                   ("session_note", "TEXT"),
                                   ("excluded", "TEXT"),      # why a scan is known to be misread
                                   ("complete", "INTEGER"),   # 0: the list wasn't read to the end
                                   ("started_at", "TEXT"), ("crawl_id", "INTEGER"),
                                   ("seller_checked", "INTEGER"))),   # (schema.py's; sales read it too)
                        ("listings", (("price_checked", "INTEGER"), ("item_id_checked", "INTEGER")))):
        have = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        for col, kind in cols:
            if col not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
    # A seller's and a room's scans in visit order, every scan in visit order, scans not worked out yet, a scan's rows:
    # without them each lookup reads the whole table.
    db.executescript("""
        CREATE INDEX IF NOT EXISTS idx_scans_seller_visit ON scans(seller COLLATE NOCASE, julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_room_visit ON scans(channel, room, julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_visit ON scans(julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_unrecorded ON scans(julianday(scanned_at), id) WHERE session_note IS NULL;
        CREATE INDEX IF NOT EXISTS idx_listings_scan ON listings(scan_id, position);
    """)
    # Each sale's game item (_game_info). (central_server.replace_reference makes game_items anew, with this index.)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'game_items'").fetchone():
        db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_id ON game_items(item_id)")
    db.commit()


def _all(db, sql, args):
    """A query's rows, their columns by name."""
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.row_factory = None


def _scan(db, where, args):
    return next(iter(_all(db, "SELECT * FROM scans WHERE " + where, args)), None)


def _rows(db, scan_id):
    return _all(db, "SELECT * FROM listings WHERE scan_id = ? ORDER BY position", (scan_id,))


def _norm(text):
    return re.sub(r"\s+", "", (text or "").lower())


def _same_text(a, b, both_checked):
    """Equal, or when either reading is unverified, nearly equal (one misread letter). A name the
    list cut off ("Claw Attack Scroll: Interm...") matches the full name it's the start of."""
    if _norm(a) == _norm(b):
        return True
    for cut, full in ((a, b), (b, a)):
        m = re.match(r"^(.*?)(\.\.+|…)$", cut or "")
        if m and _norm(full).startswith(_norm(m.group(1))) and not re.search(r"(\.\.+|…)$", full or ""):
            return True
    return not both_checked and difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio() >= SIMILAR


def same_session(prev_scan, prev_rows, cur_scan, cur_rows):
    """(True, "") if cur_scan is the same shop listing as prev_scan, else (False, why not)."""
    if not _same_text(prev_scan["shop_title"], cur_scan["shop_title"],
                      bool(prev_scan["title_checked"]) and bool(cur_scan["title_checked"])):
        return False, f"title changed ({prev_scan['shop_title']!r} -> {cur_scan['shop_title']!r})"
    if (prev_scan["room"], prev_scan["channel"]) != (cur_scan["room"], cur_scan["channel"]):
        return False, (f"moved (ch{prev_scan['channel']} fm{prev_scan['room']} -> "
                       f"ch{cur_scan['channel']} fm{cur_scan['room']})")
    if len(prev_rows) != len(cur_rows):
        return False, f"item count changed ({len(prev_rows)} -> {len(cur_rows)})"
    for p, c in zip(prev_rows, cur_rows):
        slot = f"slot {c['position'] + 1}"
        if not _same_text(p["item_name"], c["item_name"], bool(p["name_checked"]) and bool(c["name_checked"])):
            return False, f"{slot} item changed ({p['item_name']!r} -> {c['item_name']!r})"
        if (p["price"], p["bundle_size"]) != (c["price"], c["bundle_size"]):
            return False, (f"{slot} price changed ({p['bundle_size']} for {p['price']} -> "
                           f"{c['bundle_size']} for {c['price']})")
        if p["sold"] and not c["sold"]:
            return False, f"{slot} sold item is back"
        if (not c["sold"] and p["quantity"] is not None and c["quantity"] is not None
                and c["quantity"] > p["quantity"]):
            return False, f"{slot} quantity went up ({p['quantity']} -> {c['quantity']})"
        if p["stats_checked"] and c["stats_checked"] and p["stats"] and c["stats"]:
            # Compare the stats both readings have: one cut short (missing its last lines) is still
            # the same copy; a different copy differs in a stat both show.
            ps, cs = json.loads(p["stats"]), json.loads(c["stats"])
            if any(ps[k] != cs[k] for k in ps.keys() & cs.keys() if k != "_unread"):
                return False, f"{slot} equipment stats changed (a different copy of the item)"
    return True, ""


def _session_latest(db, c, at):
    """The latest usable visit, before this scan, of the shop listing c belongs to (its session, same room and channel), else
    c: a misread name can match an earlier visit while a later one, under yet another reading, was already compared with it."""
    sid = c["session_id"]
    if sid is None:
        return c
    return _scan(db, f"session_id = :sid AND room IS :room AND channel IS :channel AND {BEFORE} AND {USABLE} "
                     f"ORDER BY {VISIT_ORDER_DESC} LIMIT 1", dict(at, sid=sid)) or c


def _newer_misread_visit(db, scan, prev, at):
    """The latest visit of this same shop after prev and before this scan under a nearly identical seller name (one of the two
    was misread, so not both are verified), else None. Same room and channel, the names SIMILAR_SELLER alike, and it
    continues as this shop: same_session(it, this scan). Without it this scan is compared with the older visit."""
    # (the plain >= first, as in BEFORE: the room's index then starts at prev, not at the room's first scan)
    later = _all(db, f"SELECT * FROM scans WHERE {BEFORE} AND {USABLE} AND room IS :room AND channel IS :channel "
                     "AND seller != :seller COLLATE NOCASE AND (seller_checked IS NOT 1 OR :checked IS NOT 1) "
                     "AND julianday(scanned_at) >= julianday(:pat) AND (julianday(scanned_at), id) > (julianday(:pat), :pid) "
                     f"ORDER BY {VISIT_ORDER_DESC}",
                 dict(at, pat=prev["scanned_at"], pid=prev["id"], checked=scan["seller_checked"]))
    if not later:
        return None
    cur_rows = _rows(db, scan["id"])
    for c in later:
        if (difflib.SequenceMatcher(None, c["seller"].lower(), scan["seller"].lower()).ratio() >= SIMILAR_SELLER
                and same_session(c, _rows(db, c["id"]), scan, cur_rows)[0]):
            return _session_latest(db, c, at)
    return None


def previous_scan(db, scan):
    """(the seller's last usable scan visited before this one, note): the latest anywhere (the shop may have moved), but
    the one in this room and channel when this shop continues that and not the latest: a seller can keep two shops open at
    once in different rooms. If the seller has none, a shop in the same room and channel with a nearly identical seller name
    and the same listing: the name was misread once."""
    at = {"seller": scan["seller"], "at": scan["scanned_at"], "id": scan["id"],
          "room": scan["room"], "channel": scan["channel"]}
    # (+room, +channel: by the seller's index; without the + SQLite took the room's and walked every scan of the room back to
    #  the seller's, 3 ms a scan at 318,000 scans)
    here, latest = (_scan(db, f"seller = :seller COLLATE NOCASE {where}AND {BEFORE} AND {USABLE} "
                              f"ORDER BY {VISIT_ORDER_DESC} LIMIT 1", at)
                    for where in ("AND +room IS :room AND +channel IS :channel ", ""))
    last = latest
    if here is not None and latest is not None and here["id"] != latest["id"]:
        # The seller's latest visit was in another room: another shop open at the same time, or this shop moved there and
        # back (same title). The contents decide: the visit here only if this shop continues it and not the one seen
        # elsewhere (compared as if in this room). A moved-back shop compared with its old visit here would count the
        # sales made elsewhere in between again.
        cur_rows = _rows(db, scan["id"])
        elsewhere = dict(latest, room=scan["room"], channel=scan["channel"])
        if (same_session(here, _rows(db, here["id"]), scan, cur_rows)[0]
                and not same_session(elsewhere, _rows(db, latest["id"]), scan, cur_rows)[0]):
            last = here
    if last is not None:
        newer = _newer_misread_visit(db, scan, last, at)
        return (newer, f"seller read as {newer['seller']!r} on a later visit of the same shop") if newer is not None \
            else (last, "")
    # Each other seller's last usable scan in this room before this one, the latest first.
    others = _all(db, f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY seller COLLATE NOCASE "
                      f"ORDER BY {VISIT_ORDER_DESC}) AS nth FROM scans WHERE {BEFORE} AND {USABLE} "
                      "AND room IS :room AND channel IS :channel AND seller != :seller COLLATE NOCASE) "
                      f"WHERE nth = 1 ORDER BY {VISIT_ORDER_DESC}", at)
    cur_rows = _rows(db, scan["id"])
    for other in others:
        if (difflib.SequenceMatcher(None, other["seller"].lower(), scan["seller"].lower()).ratio() >= SIMILAR_SELLER
                and same_session(other, _rows(db, other["id"]), scan, cur_rows)[0]):
            other = _session_latest(db, other, at)
            return other, f"seller read as {scan['seller']!r}, same shop as {other['seller']!r}"
    return None, ""


def _game_info(db, item_id):
    row = None
    if item_id is not None:
        row = db.execute("SELECT category, item_type, is_cash, req_level, nx_price, nx_period_days "
                         "FROM game_items WHERE item_id = ?", (item_id,)).fetchone()
    return dict(zip(("category", "item_type", "is_cash", "req_level", "nx_price", "nx_period_days"),
                    row or (None,) * 6))


def _flag(value):
    """1 if true, 0 if false, None if not known (NULL: older scans)."""
    return None if value is None else int(bool(value))


def _event(db, kind, qty, assumed, scan, row):
    """The sale of a listing's row that this scan shows, by SALE_COLUMNS."""
    bundle, price = row["bundle_size"], row["price"]
    return {
        "kind": kind, "quantity": qty, "quantity_assumed": int(assumed),
        "unit_price": price, "bundle_size": bundle,
        "mesos": None if price is None or not bundle else qty * price // bundle,
        "raw_price": row["raw_price"],
        "seller": scan["seller"], "shop_title": scan["shop_title"],
        "channel": scan["channel"], "room": scan["room"],
        "sign_x": scan["sign_x"], "sign_y": scan["sign_y"],
        "item_name": row["item_name"], "item_id": row["item_id"],
        "stats": row["stats"] or None, "stats_checked": row["stats_checked"] if row["stats"] else None,
        "name_verified": int(bool(row["name_checked"])),
        "price_verified": _flag(row["price_checked"]),
        # (a screen reading's game id is looked up from the name as read, so with an unverified name the id is a guess too)
        "item_id_verified": row["item_id_checked"] if row["name_checked"] else 0,
        "seller_verified": _flag(scan["seller_checked"]),
        "title_verified": _flag(scan["title_checked"]),
        "sold_after": None, "seen_at": scan["scanned_at"],
        "session_id": scan["id"], "session_first_seen": scan["scanned_at"],
        "scan_id": scan["id"], "prev_scan_id": None,
        "listing_id": row["id"], "prev_listing_id": None,
        "crawl_id": scan["crawl_id"],
        "source": _get(scan, "source"),
        **{key: _get(row, key) for key in SERVER_FIELDS},
        **_game_info(db, row["item_id"]),
    }


def _get(row, key):
    """A column of a row (None when the row is older than the column)."""
    return row[key] if key in row.keys() else None


def _first_sight_quantity(db, row):
    """(quantity, assumed) for a row already sold when its listing was first seen."""
    category = _game_info(db, row["item_id"])["category"]
    # (only when the name was read exactly: the id, and so the category, comes from the name)
    if category in ("Equip", "Pet") and row["name_checked"] and row["item_id_checked"] != 0:
        return 1, False   # these never stack: a listing holds exactly one
    return (row["bundle_size"] or 1), True   # at least one bundle sold


def record_for_scan(db, scan_id):
    """Record this read's sales from the read alone (in the caller's transaction: commit after); returns them as dicts (the
    rules: the file's header; owner, 2026-12-06: "i only care about scraping the rooms once"). Of a shop read twice
    (known by its ids: the game server's data only) the later read's sale of a slot and item stays (sold so far: it only
    grows), whatever order the reads are worked out in."""
    db.execute("DELETE FROM sales WHERE scan_id = ?", (scan_id,))
    scan = _scan(db, "id = ?", (scan_id,))
    now = db.execute("SELECT julianday(?)", (scan["scanned_at"],)).fetchone()[0]   # (None: it can't be put in visit order)
    if scan["excluded"] or scan["complete"] == 0 or now is None:
        why = (scan["excluded"] or ("the list wasn't read to the end" if scan["complete"] == 0 else
                                    f"visit time not readable ({scan['scanned_at']!r})"))
        db.execute("UPDATE scans SET session_id = NULL, session_note = ? WHERE id = ?", ("left out: " + why, scan_id))
        return []
    rows = _rows(db, scan_id)
    events = []
    for row in rows:
        if _get(row, "listed_quantity"):
            qty = row["listed_quantity"] - (row["quantity"] or 0)
            if qty > 0:
                events.append(_event(db, "sold_on_first_sight" if row["sold"] else "partial_on_first_sight", qty, False, scan, row))
        elif row["sold"]:   # (a screen reading: greyed out, how many not always shown)
            events.append(_event(db, "sold_on_first_sight", *_first_sight_quantity(db, row), scan, row))
    seller_id, shop_id = _get(scan, "seller_id"), _get(scan, "shop_id")
    if seller_id is not None and shop_id is not None and events:
        # (the same shop read again: one sale a slot and item, the later read's)
        position = {row["id"]: row["position"] for row in rows}
        kept = []
        for ev in events:
            others = db.execute(
                "SELECT s.id, julianday(sc.scanned_at) FROM sales s JOIN scans sc ON sc.id = s.scan_id "
                "JOIN listings l ON l.id = s.listing_id WHERE sc.seller_id = ? AND sc.shop_id = ? AND sc.id != ? "
                "AND l.position IS ? AND s.item_id IS ?",
                (seller_id, shop_id, scan_id, position[ev["listing_id"]], ev["item_id"])).fetchall()
            if any(t is not None and t > now for _, t in others):
                continue   # (a later read of the shop has this slot's sale)
            for sid, _ in others:
                db.execute("DELETE FROM sales WHERE id = ?", (sid,))
            kept.append(ev)
        events = kept
    if OURS is not None and events:
        kept = []
        for ev in events:
            ours = OURS(ev) or 0
            if ours >= (ev["quantity"] or 0):
                continue   # (all of it was our buy: no sale)
            if ours:
                ev["quantity"] -= ours
                ev["mesos"] = (None if ev["unit_price"] is None or not ev["bundle_size"]
                               else ev["quantity"] * ev["unit_price"] // ev["bundle_size"])
            kept.append(ev)
        events = kept
    db.execute("UPDATE scans SET session_id = ?, session_note = 'read' WHERE id = ?", (scan_id, scan_id))
    db.executemany(f"INSERT INTO sales ({', '.join(SALE_COLUMNS)}) VALUES ({', '.join('?' * len(SALE_COLUMNS))})",
                   [tuple(ev[c] for c in SALE_COLUMNS) for ev in events])
    return events


def describe(ev):
    qty = f"{ev['quantity']}{' (assumed)' if ev['quantity_assumed'] else ''}"
    price = "?" if ev["unit_price"] is None else f"{ev['unit_price']:,}"
    mesos = "?" if ev["mesos"] is None else f"{ev['mesos']:,}"
    nx = ""
    if ev.get("is_cash"):
        nx = " [NX" + (f", {ev['nx_price']:,} NX in Cash Shop" if ev.get("nx_price") else "") + "]"
    flags = [f for f, bad in (("name unverified", not ev["name_verified"]),
                              ("price unverified", ev["price_verified"] == 0)) if bad]
    return (f"SALE {ev['kind']}: {qty} x {ev['item_name']}{nx} at {ev['bundle_size']} for {price} "
            f"= {mesos} mesos" + (f" ({', '.join(flags)})" if flags else ""))


def _record_each(db, scan_ids):
    """record_for_scan for each scan in turn, each in its own savepoint: a scan that can't be worked
    out is noted ("error: ...", tried again by the central server about every 10 minutes) and the others are still recorded.
    Returns the errors as (scan id, why)."""
    errors = []
    for scan_id in scan_ids:
        db.execute("SAVEPOINT scan")
        try:
            record_for_scan(db, scan_id)
        except Exception as e:
            db.execute("ROLLBACK TO scan")
            why = f"{type(e).__name__}: {e}"
            db.execute("UPDATE scans SET session_id = NULL, session_note = ? WHERE id = ?", ("error: " + why, scan_id))
            print(f"sales: scan {scan_id} not worked out ({why})", flush=True)
            errors.append((scan_id, why))
        db.execute("RELEASE scan")
    return errors


def rebuild(db, error_share=0.0):
    """Work out every sale again, in visit order. If more than error_share of the scans can't be worked out, nothing is
    changed (rolled back, RuntimeError): a bug in the rules would otherwise replace every sale with nothing. On a PC any
    error does that; the central server lets a few odd scans through (noted "error: ...")."""
    ensure_table(db)
    db.execute("DELETE FROM sales")
    db.execute("DELETE FROM auto_exclusions")
    db.execute("UPDATE scans SET excluded = NULL WHERE excluded LIKE 'auto:%'")   # worked out again below
    db.execute("UPDATE scans SET session_id = NULL, session_note = NULL")
    scan_ids = [scan_id for (scan_id,) in db.execute(f"SELECT id FROM scans ORDER BY {VISIT_ORDER}").fetchall()]
    errors = _record_each(db, scan_ids)
    if len(errors) > error_share * len(scan_ids):
        db.rollback()
        raise RuntimeError(f"{len(errors)} of {len(scan_ids)} scans not worked out (scan {errors[0][0]}: {errors[0][1]}); "
                           "sales left as they were")
    db.commit()


def summary(db):
    ensure_table(db)
    print("Scans:", db.execute("SELECT COUNT(*) FROM scans").fetchone()[0],
          " left out:", db.execute(f"SELECT COUNT(*) FROM scans WHERE NOT ({USABLE})").fetchone()[0],
          " shop sessions:", db.execute("SELECT COUNT(DISTINCT session_id) FROM scans").fetchone()[0])
    print("Sessions:")
    for note, n in db.execute("SELECT CASE WHEN session_note LIKE 'new session: %' "
                              "THEN substr(session_note, 14, instr(substr(session_note, 14) || ' (', ' (') - 1) "
                              "ELSE session_note END AS why, COUNT(*) FROM scans GROUP BY why ORDER BY 2 DESC"):
        print(f"  {n:>4}  {note}")
    print("Sales:")
    for kind, n, qty, mesos in db.execute("SELECT kind, COUNT(*), SUM(quantity), SUM(mesos) FROM sales GROUP BY kind"):
        print(f"  {kind:<20} {n:>4} sales, {qty or 0:>5} items, {mesos or 0:>15,} mesos")
    for label, where in (("quantity assumed", "quantity_assumed = 1"), ("name unverified", "name_verified = 0"),
                         ("price unverified", "price_verified = 0"), ("game id not sure", "item_id_verified IS NOT 1"),
                         ("seller unverified", "seller_verified IS NOT 1"), ("title unverified", "title_verified IS NOT 1"),
                         ("equipment without stats",
                          "category = 'Equip' AND is_cash = 0 AND stats IS NULL")):
        print(f"  {label + ':':<26} {db.execute('SELECT COUNT(*) FROM sales WHERE ' + where).fetchone()[0]}")


def main(argv):
    db = sqlite3.connect(DB_PATH)
    if "--rebuild" in argv:
        rebuild(db)
    summary(db)


if __name__ == "__main__":
    main(sys.argv[1:])
