"""Sales history.

A shop "session" is one listing of a shop: to change anything (add, remove, reorder, reprice) the
seller has to close the shop and list it again. A scan continues the seller's previous session
only if the shop title, room, channel, the order of the items, their names, prices and bundle
sizes are all unchanged, no quantity went up and no sold row came back. Otherwise it starts a new
session. (The sign's position on screen is recorded but not compared: it moves with the camera.)

Sales recorded:
    same session: unsold -> sold (greyed)       "sold"                 the whole quantity it had
    same session: quantity went down            "partial"              the difference
    new session or first visit: a sold row      "sold_on_first_sight"  1 for equipment and pets
                                                                       (they don't stack: exact),
                                                                       else 1 bundle (assumed)
A sold row is counted once per session.

Scans are taken in the order the shops were visited (scanned_at), not the order they were saved: on
the central server two PCs' uploads arrive interleaved, and late after an outage (2026-10-09). A scan
that arrives after later visits were recorded makes those be worked out again (record_new), so the
result is always the same as recording every scan in visit order.

Guarding against misreads (a misread would look like a relisted shop, and count its sold rows again):
- Scans not read to the end of the list (scans.complete = 0) or known to be misread
  (scans.excluded) are left out; the next good scan is compared with the last good one.
- A scan that differs from the scans before and after it, while those two match each other, was
  misread: it's excluded automatically ("auto: ...") and its sales are taken back.
- A seller name read slightly differently, in the same room with the same listing, is the same shop.
- A sold row is never counted twice: relisting clears sold rows, so a sold row the seller's
  previous scan already showed sold (same price and bundle, and the same item name as a listing is
  compared: nearly equal when either reading is unverified) is the same sale, even when something
  else makes the shop look relisted. Matched one for one: 2 sold before, 3 now = 1 new.

Each sale row is complete on its own: shop (seller, title, room, channel, sign position, crawl),
item (name, game id, category, type, NX or not, required level, Cash Shop NX price), quantity,
bundle size, unit price, total mesos, the price text as shown, equipment stats, the time window it
sold in (sold_after = start of the scan before, seen_at = the scan that saw it), its session, and
whether the name, price, game id, stats, seller and shop title were verified (NULL: not known, e.g. a
scan from before that was checked; shown as not verified).
mesos = quantity / bundle_size * unit_price (quantity = the number on the item's icon, which counts
items: e.g. "1,000 for 850" arrows show 1000).

    python sales.py             # summary
    python sales.py --rebuild   # recompute sessions and sales from every saved scan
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
# Visit order. Not ids: the central server numbers rows in the order uploads arrive (2026-10-09). scanned_at,
# not started_at: every scan has it (started_at was added later, NULL on older scans); through julianday()
# because the times carry their UTC offset ("...-06:00"), which text comparison would get wrong. A scan's
# visits before it: BEFORE (named parameters :at = its scanned_at, :id; the first comparison lets the
# indexes below narrow the search, the second breaks ties of the same second by id). Times are to the second:
# two PCs reading the same shop in the same second would be taken in the order they arrived on the server (not
# expected: each PC scrapes its own channels). A time julianday() can't read is left out (record_for_scan).
VISIT_ORDER = "julianday(scanned_at), id"
# A throwing star or bullet set is one item (owner, 2026-11-19: "they are not stackable. so when you pay a price, you
# literarily are paying that price for just 1 item ... fixed and updated on our fair price, sales, quotes, etc. all
# data"): its price is for the set, whatever its charge; until then its charge (500, 700 ...) was its bundle size,
# a Kumbi set at 600,000 read as 857 a star.
RECHARGE = (207, 233)   # item_id // 10000: throwing stars, bullets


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
    """The stored listings and sales of star and bullet sets as one item each (one_set's rule; idempotent)."""
    ids = " OR ".join(f"item_id / 10000 = {r}" for r in RECHARGE)
    fix = "raw_price = CASE WHEN raw_price GLOB '[0-9]* for *' THEN '1' || substr(raw_price, instr(raw_price, ' for ')) ELSE raw_price END"
    db.execute(f"UPDATE listings SET quantity = CASE WHEN quantity > 0 THEN max(1, CAST(round(1.0 * quantity / bundle_size) AS INTEGER)) "
               f"ELSE quantity END, bundle_size = 1, {fix} WHERE ({ids}) AND bundle_size > 1")
    db.execute(f"UPDATE sales SET quantity = CASE WHEN quantity > 0 THEN max(1, CAST(round(1.0 * quantity / bundle_size) AS INTEGER)) "
               f"ELSE quantity END, bundle_size = 1, {fix} WHERE ({ids}) AND bundle_size > 1")
VISIT_ORDER_DESC = "julianday(scanned_at) DESC, id DESC"
BEFORE = "julianday(scanned_at) <= julianday(:at) AND (julianday(scanned_at), id) < (julianday(:at), :id)"
SINCE = "julianday(scanned_at) >= :jd AND (julianday(scanned_at), id) >= (:jd, :id)"   # at or after (:jd, :id)
SALE_COLUMNS = ("kind", "quantity", "quantity_assumed", "unit_price", "bundle_size", "mesos", "raw_price",
                "seller", "shop_title", "channel", "room", "sign_x", "sign_y",
                "item_name", "item_id", "category", "item_type", "is_cash", "req_level",
                "nx_price", "nx_period_days", "stats", "stats_checked",
                "name_verified", "price_verified", "item_id_verified", "seller_verified", "title_verified",
                "sold_after", "seen_at", "session_id", "session_first_seen",
                "scan_id", "prev_scan_id", "listing_id", "prev_listing_id", "crawl_id",
                "listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "source")
# (the last seven: what the game server's data has for the listing, packet_shop; NULL for a screen reading)
SERVER_FIELDS = ("listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "market.db")


def ensure_table(db):
    """Create the sales table (rebuilt from the scans if its columns changed), add the scans and
    listings columns this module reads, and the indexes its lookups use."""
    columns = {r[1] for r in db.execute("PRAGMA table_info(sales)")}
    if columns and columns != set(SALE_COLUMNS) | {"id"}:
        db.execute("DROP TABLE sales")   # an older layout; `python sales.py --rebuild` refills it
        # auto_exclusions keeps an excluded scan's sales as SALE_COLUMNS tuples: rows of the older layout
        # would no longer fit the INSERT that gives them back (record_new). They go with the sales.
        db.execute("DROP TABLE IF EXISTS auto_exclusions")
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
    # Scans excluded automatically ("auto: ..."), the later scan that showed it, and what the excluded scan
    # had recorded until then: when that later scan is worked out again (record_new) and the excluded one
    # isn't, it gets that back, as nothing visited before it changed.
    columns = {r[1] for r in db.execute("PRAGMA table_info(auto_exclusions)")}
    if columns and columns != {"scan_id", "by_scan_id", "session_id", "session_note", "sales"}:
        db.execute("DROP TABLE auto_exclusions")   # an older layout; `python sales.py --rebuild` refills it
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
    # A seller's and a room's scans in visit order, every scan in visit order, scans not worked out yet,
    # a scan's rows. Without them each lookup reads the whole table: rebuilding 7,920 made-up scans (two
    # passes over every room) took 143 s, against 1.7 s with them (2026-10-09).
    db.executescript("""
        CREATE INDEX IF NOT EXISTS idx_scans_seller_visit ON scans(seller COLLATE NOCASE, julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_room_visit ON scans(channel, room, julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_visit ON scans(julianday(scanned_at));
        CREATE INDEX IF NOT EXISTS idx_scans_unrecorded ON scans(julianday(scanned_at), id) WHERE session_note IS NULL;
        CREATE INDEX IF NOT EXISTS idx_listings_scan ON listings(scan_id, position);
    """)
    # Each sale's game item (_game_info): game_items had only a name index, so every lookup read all 7,431
    # rows: rebuilding 35,160 made-up scans (desk2's, repeated) took 45.7 s, 8.3 s with this (2026-10-09).
    # (The central server replaces game_items whole: central_server.replace_reference makes it again.)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'game_items'").fetchone():
        db.execute("CREATE INDEX IF NOT EXISTS idx_game_items_id ON game_items(item_id)")
    db.commit()


def _scan(db, where, args):
    db.row_factory = sqlite3.Row
    try:
        return db.execute("SELECT * FROM scans WHERE " + where, args).fetchone()
    finally:
        db.row_factory = None


def _rows(db, scan_id):
    db.row_factory = sqlite3.Row
    try:
        return db.execute("SELECT * FROM listings WHERE scan_id = ? ORDER BY position", (scan_id,)).fetchall()
    finally:
        db.row_factory = None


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


def another_shop(prev_scan, cur_scan):
    """True when the game server says the two scans are of different shops: both read from its data, and the channel,
    seller id or shop number differ (a seller gets a new shop number each time they open a shop; of 207,735 sold copies
    with a serial, 67 showed sold in two shops of one seller, 2026-11-22). False when either scan doesn't say."""
    a, b = [(_get(s, "channel"), _get(s, "seller_id"), _get(s, "shop_id")) for s in (prev_scan, cur_scan)]
    return None not in a[1:] and None not in b[1:] and a != b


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
    """The latest usable visit, before this scan, of the shop listing c belongs to (its session, same room and channel):
    a misread name matched an earlier visit while a later one of the same shop (under yet another reading) had already
    been compared with it (2026-10-12: 'Eomik' 07:12, 'Eomih' 09:29, 'Eomiuk' 13:00 compared with 07:12, and the 16
    Aquamarine sold before 09:29 were counted again). Else c."""
    sid = c["session_id"]
    if sid is None:
        return c
    return _scan(db, f"session_id = :sid AND room IS :room AND channel IS :channel AND {BEFORE} AND {USABLE} "
                     f"ORDER BY {VISIT_ORDER_DESC} LIMIT 1", dict(at, sid=sid)) or c


def _alike(a, b, least):
    """difflib's ratio of a and b is at least `least`: its two quick upper bounds first (the same answer; a seller new to
    a room is compared with every other seller there, and the full ratio was half the time of chaining a scan: 611,000
    of them for 14,600 scans, 2026-11-24)."""
    m = difflib.SequenceMatcher(None, a, b)
    return m.real_quick_ratio() >= least and m.quick_ratio() >= least and m.ratio() >= least


def _newer_misread_visit(db, scan, prev, at):
    """A visit of this same shop after prev and before this scan under a nearly identical seller name (one PC misread
    it: 2026-10-11, the Mac read a name one letter short; desk2's next visit, read right, was compared with desk1's
    older visit and its 50 Leather sold were counted again: 11 listings' sales counted twice by then), the latest
    such; else None. Same room and channel, a seller name SIMILAR_SELLER alike with it or this scan's unverified (one of
    the two is the misread; 2026-10-11: also desk2 reading a name one letter short twice around the Mac's verified
    reading), and it continues as this shop: same_session(it, this scan)."""
    db.row_factory = sqlite3.Row
    try:
        later = db.execute(f"SELECT * FROM scans WHERE {BEFORE} AND {USABLE} AND room IS :room AND channel IS :channel "
                           "AND seller != :seller COLLATE NOCASE AND (seller_checked IS NOT 1 OR :checked IS NOT 1) "
                           # (one of the two names is the misread: it can't be verified)
                           # (the plain >= first, as in BEFORE: the room's index then starts at prev, not at the room's
                           #  first scan)
                           "AND julianday(scanned_at) >= julianday(:pat) AND (julianday(scanned_at), id) > (julianday(:pat), :pid) "
                           f"ORDER BY {VISIT_ORDER_DESC}", dict(at, pat=prev["scanned_at"], pid=prev["id"], checked=scan["seller_checked"])).fetchall()
    finally:
        db.row_factory = None
    if not later:
        return None
    cur_rows = _rows(db, scan["id"])
    for c in later:
        if (_alike(c["seller"].lower(), scan["seller"].lower(), SIMILAR_SELLER)
                and same_session(c, _rows(db, c["id"]), scan, cur_rows)[0]):
            return _session_latest(db, c, at)
    return None


def previous_scan(db, scan):
    """(the seller's last usable scan visited before this one, note): in the same room and channel when
    there is one, else anywhere (the shop moved). A seller can keep two shops open at once in different
    rooms (a hired merchant and a personal shop: Fluxy, Climax, 2026-10-10): taking the latest anywhere
    compared each with the other, so every visit looked relisted and the guard below excluded real visits
    as misreads. If the seller has none, a shop in the same room and channel with a nearly identical
    seller name and the same listing counts: the name was misread in one of the two scans."""
    at = {"seller": scan["seller"], "at": scan["scanned_at"], "id": scan["id"],
          "room": scan["room"], "channel": scan["channel"]}
    # (+room, +channel: by the seller's index. Without the +, SQLite took the room's and walked every scan of the room
    #  back to the seller's, 3 ms a scan at 318,000 scans; a rebuild held the uploads up for 16 minutes; code review,
    #  2026-11-22)
    here, latest = (_scan(db, f"seller = :seller COLLATE NOCASE {where}AND {BEFORE} AND {USABLE} "
                              f"ORDER BY {VISIT_ORDER_DESC} LIMIT 1", at)
                    for where in ("AND +room IS :room AND +channel IS :channel ", ""))
    if here is not None and latest is not None and here["id"] != latest["id"]:
        # The seller's latest visit was in another room: another shop open at the same time, or this shop
        # moved there and back (same title; 2 such returns in the data by 2026-10-10). The contents decide:
        # the visit here only if this shop continues it and not the one seen elsewhere (compared as if in
        # this room), else the latest, as before: comparing a moved-back shop with its old visit here would
        # count the sales made elsewhere in between again.
        cur_rows = _rows(db, scan["id"])
        elsewhere = dict(latest, room=scan["room"], channel=scan["channel"])
        if (same_session(here, _rows(db, here["id"]), scan, cur_rows)[0]
                and not same_session(elsewhere, _rows(db, latest["id"]), scan, cur_rows)[0]):
            # (a later visit of this shop under a misread name continues it here too: 2026-10-12, the Mac's 'Carlos'
            # 17:07 was compared with its own 08:23 visit, not desk1's 'CarlosJ' 10:54 / 14:20, because another
            # 'Carlos' had a shop in ch9 room 1; Blue Lappy Boots counted twice and the feed stopped)
            newer = _newer_misread_visit(db, scan, here, at)
            return (newer, f"seller read as {newer['seller']!r} on a later visit of the same shop") if newer is not None \
                else (here, "")
    if latest is not None:
        newer = _newer_misread_visit(db, scan, latest, at)
        return (newer, f"seller read as {newer['seller']!r} on a later visit of the same shop") if newer is not None \
            else (latest, "")
    db.row_factory = sqlite3.Row
    try:
        # Each other seller's last usable scan in this room before this one, the latest first.
        others = db.execute(f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY seller COLLATE NOCASE "
                            f"ORDER BY {VISIT_ORDER_DESC}) AS nth FROM scans WHERE {BEFORE} AND {USABLE} "
                            "AND room IS :room AND channel IS :channel AND seller != :seller COLLATE NOCASE) "
                            f"WHERE nth = 1 ORDER BY {VISIT_ORDER_DESC}", at).fetchall()
    finally:
        db.row_factory = None
    cur_rows = _rows(db, scan["id"])
    for other in others:
        if (_alike(other["seller"].lower(), scan["seller"].lower(), SIMILAR_SELLER)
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


def _flag(*values):
    """1 if all are true, 0 if any is false, None if any is unknown (NULL: older scans)."""
    if any(v is not None and not v for v in values):
        return 0
    return None if any(v is None for v in values) else 1


def _event(db, kind, qty, assumed, cur_scan, cur, prev_scan, prev, session_id, session_first_seen):
    # The item: from the row as it was before it sold when that reading was verified (a greyed row
    # is fainter), else from this scan.
    # (the game server's data names it exactly: that over an earlier screen reading)
    item = prev if prev is not None and prev["name_checked"] and _get(cur_scan, "source") != "server" else cur
    stats_row = next((r for r in (cur, prev) if r is not None and r["stats"] and r["stats_checked"]),
                     next((r for r in (cur, prev) if r is not None and r["stats"]), None))
    bundle, price = cur["bundle_size"], cur["price"]
    ev = {
        "kind": kind, "quantity": qty, "quantity_assumed": int(assumed),
        "unit_price": price, "bundle_size": bundle,
        "mesos": None if price is None or not bundle else qty * price // bundle,
        "raw_price": cur["raw_price"],
        "seller": cur_scan["seller"], "shop_title": cur_scan["shop_title"],
        "channel": cur_scan["channel"], "room": cur_scan["room"],
        "sign_x": cur_scan["sign_x"], "sign_y": cur_scan["sign_y"],
        "item_name": item["item_name"], "item_id": item["item_id"],
        "stats": stats_row["stats"] if stats_row is not None else None,
        "stats_checked": stats_row["stats_checked"] if stats_row is not None else None,
        "name_verified": int(bool(cur["name_checked"]) and (prev is None or bool(prev["name_checked"]))),
        "price_verified": _flag(cur["price_checked"], *([prev["price_checked"]] if prev is not None else [])),
        # The game id is looked up from the name as read (shop_reader.set_game_item): item_id_checked says
        # only that one game item has that name, so with an unverified (OCR-guessed) name the id is a guess
        # too, and was published as verified (audit 2026-10-09).
        "item_id_verified": item["item_id_checked"] if item["name_checked"] else 0,
        "seller_verified": _flag(cur_scan["seller_checked"]),
        "title_verified": _flag(cur_scan["title_checked"]),
        "sold_after": (prev_scan["started_at"] or prev_scan["scanned_at"]) if prev_scan is not None else None,
        "seen_at": cur_scan["scanned_at"],
        "session_id": session_id, "session_first_seen": session_first_seen,
        "scan_id": cur_scan["id"], "prev_scan_id": prev_scan["id"] if prev_scan is not None else None,
        "listing_id": cur["id"], "prev_listing_id": prev["id"] if prev is not None else None,
        "crawl_id": cur_scan["crawl_id"],
        # 'server' only when every reading it rests on is the server's (one from the screen before: not exact)
        "source": _get(cur_scan, "source") if prev_scan is None or _get(prev_scan, "source") == _get(cur_scan, "source")
        else None,
    }
    for key in SERVER_FIELDS:   # (this reading's, else the one before's: a greyed row keeps them)
        ev[key] = _get(cur, key) if _get(cur, key) is not None else _get(prev, key)
    ev.update(_game_info(db, ev["item_id"]))
    return ev


def _get(row, key):
    """A column of a row (None when the row is None or older than the column)."""
    return row[key] if row is not None and key in row.keys() else None


def _first_sight_quantity(db, row):
    """(quantity, assumed) for a row already sold when its listing was first seen."""
    category = _game_info(db, row["item_id"])["category"]
    # Only when the name was read exactly: the id (and so the category) comes from the name, and an
    # OCR-guessed name made a bundle of stackable items an exact single sale (audit 2026-10-09).
    if category in ("Equip", "Pet") and row["name_checked"] and row["item_id_checked"] != 0:
        return 1, False   # these never stack: a listing holds exactly one
    return (row["bundle_size"] or 1), True   # at least one bundle sold


def _capped(p, c):
    """What the previous reading had left of a slot, at most what the server's data says it was put up with (a screen
    misread of 7 as 70 made a 68-item "exact" sale: review 2026-11-15)."""
    if p["quantity"] is not None and _get(c, "listed_quantity"):
        return min(p["quantity"], c["listed_quantity"])
    return p["quantity"]


def same_slots(prev_rows, rows):
    """{id of a row in rows: the row of prev_rows that is the same slot}, one for one: the same copy (serial), else the
    same item, price and bundle, put up with as many (listed_quantity, when both know it), with no more left now than
    then and no more then than were put up (a screen misread of the quantity: review 2026-11-15). Rows of a new session:
    the shop changed (title, a slot added), but slots that stayed are the same listing. Of several alike, the one at the
    least left that still covers this one's, the same position on a tie (two identical slots that swapped). A last pass takes an
    unsold row alike in everything but the quantity (a misread then): the same slot, nothing counted for it."""
    taken, out = set(), {}

    def alike(p, c):
        return ((p["price"], p["bundle_size"]) == (c["price"], c["bundle_size"])
                # (the id, or the name: a screen reading took the other of two same-named items' ids)
                and ((p["item_id"] and p["item_id"] == c["item_id"])
                     or _same_text(p["item_name"], c["item_name"], bool(p["name_checked"]) and bool(c["name_checked"])))
                and _get(p, "listed_quantity") in (None, c["listed_quantity"])
                and not (_get(p, "serial") and _get(c, "serial")))   # (two copies with their own ids)

    def counts(p, c):
        return (p["quantity"] is not None and (c["quantity"] or 0) <= p["quantity"]
                and (not c["listed_quantity"] or p["quantity"] <= c["listed_quantity"]))

    for rule in ("copy", "alike", "misread"):
        for c in sorted(rows, key=lambda r: -(r["quantity"] or 0)):   # (most left first: see below)
            if c["id"] in out:
                continue
            fits = [i for i, p in enumerate(prev_rows) if i not in taken and (
                (rule == "copy" and _get(c, "serial") is not None and _get(p, "serial") == _get(c, "serial")
                 and p["item_id"] == c["item_id"] and counts(p, c))   # (a new character's starter set shares one serial)
                or (rule == "alike" and alike(p, c) and counts(p, c))
                or (rule == "misread" and alike(p, c) and not p["sold"]))]
            if fits:
                # (the least left then that still covers what's left now, taken most-left first, is the one way two
                #  identical slots pair consistently; the same position only breaks ties)
                i = min(fits, key=lambda i: (prev_rows[i]["quantity"] or 0, prev_rows[i]["position"] != c["position"]))
                taken.add(i)
                out[c["id"]] = prev_rows[i]
    return out


def _sold_before(sold_before, sold_now):
    """The ids of the rows in sold_now that are rows of sold_before (same price and bundle, names as
    same_session compares them), one for one, as many as can be paired. Not first come first served: a
    cut-off name listed first ("Scroll for Helmet for...") took the earlier DEF scroll and left the exact
    DEF row unpaired, counted again; swapped, the same rows paired (2026-10-09). So the rows are paired
    the most ways possible (augmenting paths; a shop has a handful of rows), the same reading tried first."""
    options = [sorted((i for i, p in enumerate(sold_before)
                       if (p["price"], p["bundle_size"]) == (c["price"], c["bundle_size"])
                       and _same_text(p["item_name"], c["item_name"], bool(p["name_checked"]) and bool(c["name_checked"]))),
                      key=lambda i: (_norm(sold_before[i]["item_name"]) != _norm(c["item_name"]),
                                     -difflib.SequenceMatcher(None, _norm(sold_before[i]["item_name"]), _norm(c["item_name"])).ratio()))
               for c in sold_now]
    paired = {}   # index in sold_before -> index in sold_now

    def pair(j, tried):
        for i in options[j]:
            if i not in tried:
                tried.add(i)
                if i not in paired or pair(paired[i], tried):
                    paired[i] = j
                    return True
        return False
    # Unverified readings paired first (a row paired stays paired): a row left over is recorded as a sale
    # under its own name, so that's a verified one when it can be.
    for j in sorted(range(len(sold_now)), key=lambda j: bool(sold_now[j]["name_checked"])):
        pair(j, set())
    return {sold_now[j]["id"] for j in paired.values()}


def record_for_scan(db, scan_id):
    """Work out this scan's session and record its sales (in the caller's transaction: commit
    after). Returns the sales as dicts."""
    db.execute("DELETE FROM sales WHERE scan_id = ?", (scan_id,))
    cur_scan = _scan(db, "id = ?", (scan_id,))
    unplaced = db.execute("SELECT julianday(?) IS NULL", (cur_scan["scanned_at"],)).fetchone()[0]
    if cur_scan["excluded"] or cur_scan["complete"] == 0 or unplaced:
        # (A time that can't be read can't be put in visit order: no scan would come before it, and its
        # sold rows would all look new.)
        why = (cur_scan["excluded"] or ("the list wasn't read to the end" if cur_scan["complete"] == 0 else
                                        f"visit time not readable ({cur_scan['scanned_at']!r})"))
        db.execute("UPDATE scans SET session_id = NULL, session_note = ? WHERE id = ?", ("left out: " + why, scan_id))
        return []
    cur_rows = _rows(db, scan_id)
    prev_scan, seller_note = previous_scan(db, cur_scan)
    # (a shop is read once: the seller's previous scan is of their previous shop. It started with no sold rows and its
    #  own stock, so nothing of the earlier shop's is taken off what it sold: a restocked stack of 100 with 80 left sold
    #  20, whatever the last shop had left. Until 2026-11-22 the slots were paired: 1.1% of the sale events lost, 3.8%
    #  of the items, Orange Potion 7.9%.)
    new_shop = prev_scan is not None and another_shop(prev_scan, cur_scan)
    if prev_scan is None:
        same, note = False, "first visit"
    elif new_shop:
        same, note = False, f"another shop (shop {_get(prev_scan, 'shop_id')} -> {_get(cur_scan, 'shop_id')})"
    else:
        same, note = same_session(prev_scan, _rows(db, prev_scan["id"]), cur_scan, cur_rows)
        prev_note = prev_scan["session_note"] or ""
        # (the game server's data is never misread: a scan that differs from its neighbours is another shop)
        if (not same and prev_note.startswith("new session") and not prev_note.endswith("first visit")
                and _get(prev_scan, "source") != "server"):
            # The previous scan broke from the one before it. If this scan matches that earlier
            # one, the previous scan was the odd one out: misread, not a relisted shop.
            before, _ = previous_scan(db, prev_scan)
            if before is not None and same_session(before, _rows(db, before["id"]), cur_scan, cur_rows)[0]:
                taken_back = db.execute(f"SELECT {', '.join(SALE_COLUMNS)} FROM sales WHERE scan_id = ? ORDER BY id",
                                        (prev_scan["id"],)).fetchall()
                db.execute("INSERT OR REPLACE INTO auto_exclusions (scan_id, by_scan_id, session_id, session_note, sales) "
                           "VALUES (?, ?, ?, ?, ?)", (prev_scan["id"], scan_id, prev_scan["session_id"], prev_note,
                                                      json.dumps(taken_back)))
                db.execute("UPDATE scans SET excluded = ?, session_id = NULL, session_note = ? WHERE id = ?",
                           ("auto: differs from the scans before and after it (" + prev_note[len("new session: "):] + ")",
                            "left out: misread", prev_scan["id"]))
                db.execute("DELETE FROM sales WHERE scan_id = ?", (prev_scan["id"],))
                prev_scan, same = before, True

    events = []
    if same:
        session_id = prev_scan["session_id"] or prev_scan["id"]
        first = _scan(db, "id = ?", (session_id,))
        session_first_seen = first["scanned_at"] if first is not None else prev_scan["scanned_at"]
        for p, c in zip(_rows(db, prev_scan["id"]), cur_rows):
            if c["sold"] and not p["sold"]:
                qty, assumed = (_capped(p, c), False) if p["quantity"] else (1, True)
                events.append(_event(db, "sold", qty, assumed, cur_scan, c, prev_scan, p,
                                     session_id, session_first_seen))
            elif (not c["sold"] and p["quantity"] is not None and c["quantity"] is not None
                  and c["quantity"] < _capped(p, c)):
                events.append(_event(db, "partial", _capped(p, c) - c["quantity"], False, cur_scan, c,
                                     prev_scan, p, session_id, session_first_seen))
    else:
        # A new listing: anything already greyed out sold since it was listed (after the seller's
        # previous scan, if any). How many isn't shown. A sold row the previous scan already showed
        # sold was counted then (relisting clears sold rows), so it's skipped, one for one. Its name
        # is compared as same_session compares names: a greyed row is fainter, and one reading a
        # letter off ('Red Hwarang Shirl') was counted again when names had to be equal (2026-10-09).
        session_id, session_first_seen = scan_id, cur_scan["scanned_at"]
        prev_rows = _rows(db, prev_scan["id"]) if prev_scan is not None and not new_shop else []
        # The game server's data says how many each slot was put up with (listed_quantity): what has sold of it is
        # exact. A slot the seller's previous scan had too (same_slots) sold what it had then minus what's left now,
        # between the two visits (sold / partial); one not seen before sold it all since it was put up
        # (sold_on_first_sight / partial_on_first_sight, part of it). Until 2026-11-15 only greyed rows counted, as
        # one bundle "assumed" when the amount wasn't shown (56% of them), and part-sold slots seen first not at all.
        exact = [c for c in cur_rows if _get(c, "listed_quantity")]
        before = same_slots(prev_rows, exact)
        for c in exact:
            p = before.get(c["id"])
            left = c["quantity"] or 0
            then = c["listed_quantity"] if p is None or p["quantity"] is None else min(p["quantity"], c["listed_quantity"])
            qty = then - left
            if qty <= 0:
                continue
            kind = ("sold" if c["sold"] else "partial") if p is not None else (
                "sold_on_first_sight" if c["sold"] else "partial_on_first_sight")
            events.append(_event(db, kind, qty, False, cur_scan, c, prev_scan, p, session_id, session_first_seen))
        # Screen readings: anything already greyed out sold since it was listed (after the seller's previous scan, if
        # any). How many isn't shown. A sold row the previous scan already showed sold was counted then (relisting
        # clears sold rows), so it's skipped, one for one.
        sold_before = [r for r in prev_rows if r["sold"]]
        counted = _sold_before(sold_before, [c for c in cur_rows if c["sold"] and not _get(c, "listed_quantity")])
        for c in cur_rows:
            if c["sold"] and c["id"] not in counted and not _get(c, "listed_quantity"):
                qty, assumed = _first_sight_quantity(db, c)
                events.append(_event(db, "sold_on_first_sight", qty, assumed, cur_scan, c, prev_scan, None,
                                     session_id, session_first_seen))
    note = "continues" if same else "new session: " + note
    db.execute("UPDATE scans SET session_id = ?, session_note = ? WHERE id = ?",
               (session_id, note + (f"; {seller_note}" if seller_note else ""), scan_id))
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
    out is noted ("error: ...", tried again by the next rebuild) and the others are still recorded.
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
    """Recompute every scan's session and every sale, in visit order. If more than error_share of the scans
    can't be worked out, nothing is changed (rolled back, RuntimeError): a bug in the rules would otherwise
    replace every sale with nothing. On a PC any error does that, as before; the central server lets a few
    odd scans through (noted "error: ...") so that one can't hold up the rest."""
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


def record_new(db, max_redo=None):
    """Work out the scans not worked out yet (session_note IS NULL: new or corrected uploads on the
    central server), in visit order, in the caller's transaction (commit after). What a scan means
    depends on the scans visited before it, so if one of these was visited before scans already
    recorded (it arrived late), those are worked out again too: every scan from its visit on. A scan
    visited before that, excluded automatically by one of them, gets back what it had recorded
    (auto_exclusions): the exclusion may not hold any more, and nothing visited before it changed.
    (Going back to it and redoing everything since instead reached back through the whole history:
    exclusions of different shops overlap in time, so one led to the next; a scan 2 minutes late
    redid 34,885 of 35,161 scans, 2026-10-09.) The result is the same as a rebuild. Returns how many
    scans were worked out, or None (nothing done) when that would mean working out more than max_redo
    scans already recorded."""
    unplaced = [scan_id for (scan_id,) in db.execute("SELECT id FROM scans WHERE session_note IS NULL "
                                                     "AND julianday(scanned_at) IS NULL")]
    _record_each(db, unplaced)   # left out (record_for_scan): nothing goes by them
    first = db.execute("SELECT julianday(scanned_at), id FROM scans WHERE session_note IS NULL "
                       f"AND julianday(scanned_at) IS NOT NULL ORDER BY {VISIT_ORDER} LIMIT 1").fetchone()
    if first is None:
        return len(unplaced)
    start = {"jd": first[0], "id": first[1]}
    if max_redo is not None and db.execute(f"SELECT COUNT(*) FROM scans WHERE {SINCE} AND session_note IS NOT NULL",
                                           start).fetchone()[0] > max_redo:
        return None
    for scan_id, session_id, note, taken_back in db.execute(
            "SELECT a.scan_id, a.session_id, a.session_note, a.sales FROM auto_exclusions a "
            "JOIN scans q ON q.id = a.by_scan_id JOIN scans p ON p.id = a.scan_id "
            "WHERE (julianday(q.scanned_at), q.id) >= (:jd, :id) AND (julianday(p.scanned_at), p.id) < (:jd, :id)",
            start).fetchall():
        db.execute("UPDATE scans SET excluded = NULL, session_id = ?, session_note = ? WHERE id = ?", (session_id, note, scan_id))
        db.executemany(f"INSERT INTO sales ({', '.join(SALE_COLUMNS)}) VALUES ({', '.join('?' * len(SALE_COLUMNS))})",
                       json.loads(taken_back))
        db.execute("DELETE FROM auto_exclusions WHERE scan_id = ?", (scan_id,))
    scan_ids = [scan_id for (scan_id,) in db.execute(f"SELECT id FROM scans WHERE {SINCE} ORDER BY {VISIT_ORDER}", start)]
    db.execute(f"DELETE FROM sales WHERE scan_id IN (SELECT id FROM scans WHERE {SINCE})", start)
    db.execute(f"DELETE FROM auto_exclusions WHERE scan_id IN (SELECT id FROM scans WHERE {SINCE})", start)
    db.execute(f"UPDATE scans SET excluded = NULL WHERE excluded LIKE 'auto:%' AND {SINCE}", start)   # worked out again
    db.execute(f"UPDATE scans SET session_id = NULL, session_note = NULL WHERE {SINCE}", start)
    _record_each(db, scan_ids)
    return len(scan_ids)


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
