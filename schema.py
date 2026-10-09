"""The market database's tables and views (shared by the scraper on each PC and the central server,
which can't import the Windows-only screen reading code)."""
import sales


def ensure(db):
    """Create the tables and views, and add columns to databases made before they existed."""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY,
            scanned_at TEXT NOT NULL,
            channel INTEGER,
            room INTEGER,
            seller TEXT,
            shop_title TEXT,
            image_path TEXT,       -- the item rows as read
            title_checked INTEGER, -- 1: title read exactly with the game font; 0: OCR
            title_image TEXT
        );
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY,
            scan_id INTEGER NOT NULL REFERENCES scans(id),
            position INTEGER NOT NULL,
            item_name TEXT,
            quantity INTEGER,
            bundle_size INTEGER,
            price INTEGER,
            sold INTEGER NOT NULL,
            raw_price TEXT,
            name_checked INTEGER,  -- 1: every letter matched the game font exactly; 0: OCR guess
            stats TEXT,            -- equipment stats as JSON (from the hover tooltip), else NULL
            stats_checked INTEGER, -- 1: stat names known and numbers consistent; 0: flagged
            item_id INTEGER        -- the game's id for this item (see game_items), when the name is known
        );
        CREATE TABLE IF NOT EXISTS item_kinds (   -- what hovering an item showed, so it isn't re-hovered
            item_name TEXT PRIMARY KEY,
            has_stats INTEGER NOT NULL            -- 1: equipment with stats (hover every time)
        );
        CREATE TABLE IF NOT EXISTS crawls (        -- one pass over a room by room_crawler
            id INTEGER PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            channel INTEGER,
            room INTEGER,
            shops_found INTEGER,                  -- signs found in the room
            shops_logged INTEGER,                 -- shops opened and saved
            shops_failed INTEGER,                 -- found but not opened (full twice, or didn't open)
            finished_all INTEGER,                 -- 1: every shop found was tried (not stopped early)
            channel_confirmed INTEGER             -- 1: a later read of the game's Change Channel window showed
                                                  -- this channel (0: it showed another one; NULL: not read yet;
                                                  -- 2: the run stopped first, the read before the crawl showed it)
        );
        CREATE INDEX IF NOT EXISTS idx_scans_seller ON scans(seller, scanned_at);
        CREATE INDEX IF NOT EXISTS idx_listings_item ON listings(item_name);
        CREATE TABLE IF NOT EXISTS crawl_shops (   -- every shop a crawl found, where it stands, and what happened
            crawl_id INTEGER NOT NULL REFERENCES crawls(id),
            x INTEGER, y INTEGER,       -- the shop's sign point on screen (the same spot on every visit)
            outcome TEXT,               -- logged, full, not_opened, opens_another_shop, under_minimap, not_tried
            scan_id INTEGER             -- the scan, when logged
        );
        CREATE INDEX IF NOT EXISTS idx_crawl_shops ON crawl_shops(crawl_id);
        -- Everything for sale right now, cheapest first: the unsold items of each seller's latest
        -- fully read scan (a relisted shop's newest scan replaces what it listed before), unless
        -- their shop has closed: a later crawl of that channel and room tried every shop it found,
        -- didn't scan this seller, and found no shop it couldn't open at the spot where this
        -- seller's shop stood (one that couldn't be opened, e.g. full, might be theirs). Crawls from
        -- before shop spots were recorded count only if they opened every shop they found.
        DROP VIEW IF EXISTS current_offers;
        CREATE VIEW current_offers AS
            WITH latest AS (
                SELECT s.* FROM scans s
                WHERE s.id = (SELECT MAX(s2.id) FROM scans s2 WHERE s2.seller = s.seller COLLATE NOCASE
                              AND s2.excluded IS NULL AND s2.complete IS NOT 0)
            ), open_shops AS (
                SELECT l.* FROM latest l
                WHERE NOT EXISTS (
                    SELECT 1 FROM crawls c
                    WHERE c.room = l.room AND c.channel = l.channel
                      AND julianday(c.started_at) > julianday(l.scanned_at)
                      AND c.finished_all = 1
                      AND NOT EXISTS (SELECT 1 FROM scans x WHERE x.crawl_id = c.id AND x.seller = l.seller COLLATE NOCASE)
                      AND CASE WHEN l.sign_x IS NOT NULL AND EXISTS (SELECT 1 FROM crawl_shops k WHERE k.crawl_id = c.id)
                               THEN NOT EXISTS (SELECT 1 FROM crawl_shops k WHERE k.crawl_id = c.id
                                                AND k.outcome != 'logged'
                                                AND abs(k.x - l.sign_x) <= 30 AND abs(k.y - l.sign_y) <= 30)
                               ELSE c.shops_failed = 0 END)
            )
            SELECT li.item_name, li.quantity, li.bundle_size, li.price,
                   1.0 * li.price / li.bundle_size AS price_each,
                   o.channel, o.room, o.sign_x AS shop_x, o.sign_y AS shop_y,
                   o.seller, o.shop_title, o.scanned_at AS last_checked,
                   li.position + 1 AS slot, li.item_id, g.category, g.item_type, g.is_cash, li.stats,
                   li.name_checked, li.price_checked, li.stats_checked, o.id AS scan_id, li.id AS listing_id
            FROM open_shops o
            JOIN listings li ON li.scan_id = o.id
            LEFT JOIN game_items g ON g.item_id = li.item_id
            WHERE li.sold = 0
            ORDER BY price_each, li.item_name;
        DROP VIEW IF EXISTS listing_log;
        CREATE VIEW listing_log AS
            SELECT s.scanned_at, s.channel, s.room, s.seller, s.shop_title, l.position, l.item_name,
                   l.quantity, l.bundle_size, l.price, l.sold
            FROM listings l JOIN scans s ON s.id = l.scan_id;
    """)
    if "channel_confirmed" not in [r[1] for r in db.execute("PRAGMA table_info(crawls)")]:
        db.execute("ALTER TABLE crawls ADD COLUMN channel_confirmed INTEGER")
    scan_columns = [r[1] for r in db.execute("PRAGMA table_info(scans)")]
    for col, kind in (("title_checked", "INTEGER"), ("title_image", "TEXT"), ("seller_checked", "INTEGER"),
                      ("seller_image", "TEXT")):
        if col not in scan_columns:
            db.execute(f"ALTER TABLE scans ADD COLUMN {col} {kind}")
    columns = [r[1] for r in db.execute("PRAGMA table_info(listings)")]
    for col, kind in (("name_checked", "INTEGER"), ("stats", "TEXT"), ("stats_checked", "INTEGER"),
                      ("item_id", "INTEGER"), ("reused_from", "INTEGER")):
        if col not in columns:   # databases made before these columns existed
            db.execute(f"ALTER TABLE listings ADD COLUMN {col} {kind}")
    sales.ensure_table(db)   # also adds the scans and listings columns sales reads
    # Each item's prices by channel and room (offers now, and sales), to compare locations: e.g.
    # whether a room or channel commands a premium for the same item.
    db.executescript("""
        DROP VIEW IF EXISTS price_by_location;
        CREATE VIEW price_by_location AS
            WITH o AS (SELECT item_id, item_name, channel, room, COUNT(*) AS offers,
                              MIN(price_each) AS cheapest_offer_each, AVG(price_each) AS avg_offer_each
                       FROM current_offers GROUP BY item_id, item_name, channel, room),
                 s AS (SELECT item_id, item_name, channel, room, COUNT(*) AS sales, SUM(quantity) AS items_sold,
                              1.0 * SUM(mesos) / SUM(quantity) AS avg_sale_each
                       FROM sales WHERE mesos IS NOT NULL GROUP BY item_id, item_name, channel, room),
                 k AS (SELECT item_id, item_name, channel, room FROM o
                       UNION SELECT item_id, item_name, channel, room FROM s)
            SELECT k.item_id, k.item_name, k.channel, k.room, o.offers, o.cheapest_offer_each, o.avg_offer_each,
                   s.sales, s.items_sold, s.avg_sale_each
            FROM k LEFT JOIN o USING (item_id, item_name, channel, room)
                   LEFT JOIN s USING (item_id, item_name, channel, room)
            ORDER BY k.item_name, k.channel, k.room;
    """)
