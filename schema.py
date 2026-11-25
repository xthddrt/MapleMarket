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
            outcome TEXT,               -- logged, full, not_opened, not_read, opens_another_shop, under_minimap,
                                        -- not_tried, sign_mismatch (the shop that opened isn't this sign's)
            scan_id INTEGER             -- the scan, when logged
        );
        CREATE INDEX IF NOT EXISTS idx_crawl_shops ON crawl_shops(crawl_id);
    """)
    ensure_views(db)
    db.executescript("""
        DROP VIEW IF EXISTS listing_log;
        CREATE VIEW listing_log AS
            SELECT s.scanned_at, s.channel, s.room, s.seller, s.shop_title, l.position, l.item_name,
                   l.quantity, l.bundle_size, l.price, l.sold,
                   l.listed_quantity, l.serial, l.upgrades, l.expires_at, l.tag, l.pet_name, l.pet_level,
                   s.source, s.seller_id
            FROM listings l JOIN scans s ON s.id = l.scan_id;
    """)
    crawl_columns = [r[1] for r in db.execute("PRAGMA table_info(crawls)")]
    # server_shop_count / server_shops: the shops the game server listed in the room when it was entered (packet_shop,
    # 2026-11-15): their count, and [{"owner_id", "title", "shop_id"}] as JSON; NULL without client-server's recording.
    # shops_known: shops not opened because this PC had read them before (the same channel, seller and shop number;
    # crawl_shops outcome 'known'): they count as read for the room's freshness with shops_logged (owner, 2026-11-15)
    for col, kind in (("channel_confirmed", "INTEGER"), ("server_shop_count", "INTEGER"), ("server_shops", "TEXT"),
                      ("shops_known", "INTEGER")):
        if col not in crawl_columns:
            db.execute(f"ALTER TABLE crawls ADD COLUMN {col} {kind}")
    scan_columns = [r[1] for r in db.execute("PRAGMA table_info(scans)")]
    # source 'server': read from the game server's data (packet_shop), else NULL (the screen); seller_id: the seller's
    # character id there (stays the same when the name is read differently); shop_id: the shop's id in the room.
    for col, kind in (("title_checked", "INTEGER"), ("title_image", "TEXT"), ("seller_checked", "INTEGER"),
                      ("seller_image", "TEXT"), ("source", "TEXT"), ("seller_id", "INTEGER"), ("shop_id", "INTEGER")):
        if col not in scan_columns:
            db.execute(f"ALTER TABLE scans ADD COLUMN {col} {kind}")
    db.execute("CREATE INDEX IF NOT EXISTS idx_scans_shop ON scans(seller_id, shop_id)")   # (a shop read before)
    columns = [r[1] for r in db.execute("PRAGMA table_info(listings)")]
    # From the game server's data (packet_shop), else NULL: listed_quantity, the items first put up in the slot (sold or
    # not; not for throwing stars and bullets, whose slot is one stack); serial, the copy's own id (equipment, NX items,
    # stars: the same copy in another shop later is the same serial); upgrades, scrolls that took; expires_at, when a
    # time-limited item ends (NULL: never); tag, the name on an item; pet_name / pet_level.
    for col, kind in (("name_checked", "INTEGER"), ("stats", "TEXT"), ("stats_checked", "INTEGER"),
                      ("item_id", "INTEGER"), ("reused_from", "INTEGER"), ("listed_quantity", "INTEGER"),
                      ("serial", "TEXT"), ("upgrades", "INTEGER"), ("expires_at", "TEXT"), ("tag", "TEXT"),
                      ("pet_name", "TEXT"), ("pet_level", "INTEGER")):
        if col not in columns:   # databases made before these columns existed
            db.execute(f"ALTER TABLE listings ADD COLUMN {col} {kind}")
    sales.ensure_table(db)   # also adds the scans and listings columns sales reads
    sales.sets_as_one(db)    # (a star or bullet set: one item, owner 2026-11-19; once, then nothing to do)
    # A scan's listings and a crawl's scans (the offers views, the review page): on a made-up database
    # of 76k scans and 765k listings, the offers views 1.5 s -> 0.4 s and the review page's Shops tab
    # 9.5 s -> 0.9 s with these (2026-10-09). After ensure_table: old databases get scans.crawl_id there.
    db.executescript("""
        CREATE INDEX IF NOT EXISTS idx_listings_scan ON listings(scan_id);
        CREATE INDEX IF NOT EXISTS idx_listings_serial ON listings(serial);   -- a copy's history (the server's data)
        CREATE INDEX IF NOT EXISTS idx_scans_crawl ON scans(crawl_id);
    """)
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


def ensure_views(db):
    """(Re)create the offers views; also on their own, by the review page (no table is touched)."""
    db.executescript("""
        -- Offers by Free Market room (channel + room), as of each room's latest visit. The central
        -- server numbers rows in the order they arrive from the PCs, not the order shops were visited,
        -- so this goes by visit time: julianday(), since each PC writes its own UTC offset and text
        -- order can then be wrong. The owner's decisions (2026-10-09):
        -- - A room's version is its latest complete crawl (every shop found was tried; channel not shown
        --   wrong). One that found no shop counts too: quiet channels' rooms 9-11 really hold 0-2 shops
        --   (desk2, 2026-10-09), and the room was confirmed by name before looking. The shops it read are current, each with
        --   its newest usable reading; so are shops read since, by an interrupted crawl or another PC
        --   (each reading judged by its own time): an interrupted crawl never hides a shop or makes one
        --   look older than it is.
        -- - A shop read there or since whose newest reading couldn't be used (not read to the end, or
        --   left out) keeps its newest usable reading in the room, flagged last_visit_unopened
        --   (last_visit_outcome 'left_out').
        -- - A shop that crawl couldn't open (full, didn't open; or opened but the reading was left out
        --   and its seller has no usable reading here) keeps its last listing: the newest usable reading
        --   at its spot (within 30 px: the character arrives at the same place in a room, so a shop's
        --   sign is at the same point on every visit), flagged last_visit_unopened. Not when that seller
        --   has been seen since somewhere else, or when a complete crawl since tried every shop it found,
        --   didn't scan them and found no shop it couldn't open or read at their spot (closed).
        --   Where that crawl has the game server's list of the room's shops (crawls.server_shops, 2026-11-15) and
        --   the reading its seller id and shop number, the list decides instead: a shop in it is still there (a
        --   shop read before isn't opened again: outcome 'known'), whatever a shorter crawl in between found;
        --   one not in it has closed, whoever now stands at its spot. (Until 2026-11-22 a full shop's spot kept
        --   the last seller's listing, 233 of 14,378 shops, and one short crawl hid a shop that was still listed.)
        -- - At each spot only the newest reading stands: a shop where a later usable reading found
        --   another seller's shop (even an interrupted crawl's) is gone.
        -- - Crawls from before shop spots were recorded (no crawl_shops rows): only the shops they read
        --   count; a full shop can't be told apart there. Likewise readings without a sign point (old or
        --   manual scans) can't be matched to a full spot, so they aren't kept for one.
        -- - A room with no complete crawl yet: every shop read there counts (room_visit_complete = 0),
        --   rather than dropping the shops an interrupted crawl didn't reach.
        -- A seller has one shop: a later reading (usable or not) in another room means they moved. Left
        -- out: scans from a crawl whose channel turned out wrong (channel_confirmed = 0: labelled with
        -- the wrong channel), and scans without a channel, room or seller (they can't be placed).
        -- offer_scans: per room, the reading behind each seller's listing there: is_current 1 for
        -- current_offers, 0 for previous_offers (their newest usable reading in a room where it isn't
        -- current; older readings are in listing_log).
        DROP VIEW IF EXISTS current_offers;
        DROP VIEW IF EXISTS previous_offers;
        DROP VIEW IF EXISTS offer_scans;
        CREATE VIEW offer_scans AS
            WITH good AS (     -- newest = 1: the seller's latest reading anywhere (usable or not)
                SELECT s.id, s.channel, s.room, s.seller, lower(s.seller) AS who, s.sign_x, s.sign_y,
                       julianday(s.scanned_at) AS t, s.excluded IS NULL AND s.complete IS NOT 0 AS usable,
                       c.id AS crawl, s.seller_id, s.shop_id,
                       ROW_NUMBER() OVER (PARTITION BY lower(s.seller)
                                          ORDER BY julianday(s.scanned_at) DESC, s.id DESC) AS newest
                FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id
                WHERE s.channel IS NOT NULL AND s.room IS NOT NULL AND s.seller IS NOT NULL AND s.seller != ''
                  AND c.channel_confirmed IS NOT 0
            ), visit AS (      -- each room's latest complete crawl
                SELECT id, channel, room, started_at, t, server_shops FROM (
                    SELECT id, channel, room, started_at, julianday(started_at) AS t, server_shops,
                           ROW_NUMBER() OVER (PARTITION BY channel, room ORDER BY julianday(started_at) DESC, id DESC) AS n
                    FROM crawls WHERE finished_all = 1 AND channel_confirmed IS NOT 0)
                WHERE n = 1
            ), here AS (       -- the room each seller was last seen in
                SELECT channel, room, who FROM good WHERE newest = 1
            ), ranked AS (     -- usable readings, the newest per seller and room first; moved: seen elsewhere since
                SELECT g.*, ROW_NUMBER() OVER (PARTITION BY g.channel, g.room, g.who ORDER BY g.t DESC, g.id DESC) AS newest_here,
                       h.who IS NULL AS moved
                FROM good g LEFT JOIN here h USING (channel, room, who) WHERE g.usable
            ), seen AS (       -- sellers read (usable or not) in the room's latest complete crawl or since; t: the latest look
                SELECT g.channel, g.room, g.who, MAX(g.t) AS t
                FROM good g LEFT JOIN visit v ON v.channel = g.channel AND v.room = g.room
                WHERE v.id IS NULL OR g.crawl = v.id OR g.t > v.t
                GROUP BY g.channel, g.room, g.who
            ), fresh AS (      -- their newest usable reading there (stale: a later look couldn't be used)
                SELECT x.id, x.t < s.t AS stale FROM ranked x JOIN seen s USING (channel, room, who)
                WHERE x.newest_here = 1 AND NOT x.moved
            ), kept AS (       -- shops the latest complete crawl couldn't open: the newest usable reading at the spot
                SELECT id, MIN(outcome) AS outcome FROM (
                    SELECT x.id, x.newest_here, x.moved, x.who, x.t, x.channel, x.room, x.sign_x, x.sign_y,
                           CASE WHEN cs.outcome = 'logged' THEN 'left_out' ELSE cs.outcome END AS outcome,
                           ROW_NUMBER() OVER (PARTITION BY cs.rowid ORDER BY x.t DESC, x.id DESC) AS n,
                           v.server_shops IS NOT NULL AND x.seller_id IS NOT NULL AND x.shop_id IS NOT NULL AS listed   -- (0 can't be: left out below)
                    FROM visit v JOIN crawl_shops cs ON cs.crawl_id = v.id
                    LEFT JOIN scans ks ON ks.id = cs.scan_id
                    JOIN ranked x ON x.channel = v.channel AND x.room = v.room
                                 AND abs(x.sign_x - cs.x) <= 30 AND abs(x.sign_y - cs.y) <= 30
                    WHERE (cs.outcome != 'logged'
                       OR (NOT (ks.id IS NOT NULL AND ks.excluded IS NULL AND ks.complete IS NOT 0)   -- left out, and whoever was read
                           AND NOT EXISTS (SELECT 1 FROM fresh f JOIN ranked r ON r.id = f.id   -- isn't current anyway
                                           WHERE r.channel = v.channel AND r.room = v.room AND r.who = lower(ks.seller))))
                      -- (the game's list of the room's shops, where the crawl has one: a reading of a shop not in it
                      --  is not this spot's shop any more)
                      AND (v.server_shops IS NULL OR x.seller_id IS NULL OR x.shop_id IS NULL OR EXISTS (
                               SELECT 1 FROM json_each(v.server_shops) j
                               WHERE json_extract(j.value, '$.owner_id') = x.seller_id
                                 AND coalesce(json_extract(j.value, '$.shop_id'), x.shop_id) = x.shop_id))) z
                WHERE n = 1 AND newest_here = 1 AND NOT moved
                  AND id NOT IN (SELECT id FROM fresh)
                  AND (listed OR NOT EXISTS (
                      SELECT 1 FROM crawls c
                      WHERE c.channel = z.channel AND c.room = z.room AND c.finished_all = 1
                        AND c.channel_confirmed IS NOT 0 AND julianday(c.started_at) > z.t
                        AND NOT EXISTS (SELECT 1 FROM scans y WHERE y.crawl_id = c.id AND lower(y.seller) = z.who)
                        AND CASE WHEN EXISTS (SELECT 1 FROM crawl_shops j WHERE j.crawl_id = c.id)
                                 THEN NOT EXISTS (SELECT 1 FROM crawl_shops j WHERE j.crawl_id = c.id
                                                  AND (j.outcome != 'logged' OR NOT EXISTS (   -- or read, but left out
                                                       SELECT 1 FROM scans u WHERE u.id = j.scan_id
                                                       AND u.excluded IS NULL AND u.complete IS NOT 0))
                                                  AND abs(j.x - z.sign_x) <= 30 AND abs(j.y - z.sign_y) <= 30)
                                 ELSE c.shops_failed = 0 END))
                GROUP BY id
            ), cur AS (        -- those whose spot no later usable reading found another seller at
                SELECT c.* FROM (SELECT id, stale AS unopened, CASE WHEN stale THEN 'left_out' END AS outcome FROM fresh
                                 UNION ALL SELECT id, 1, outcome FROM kept) c
                JOIN ranked x ON x.id = c.id
                WHERE NOT EXISTS (SELECT 1 FROM ranked y WHERE y.channel = x.channel AND y.room = x.room
                                  AND y.who != x.who AND y.t > x.t
                                  AND abs(y.sign_x - x.sign_x) <= 30 AND abs(y.sign_y - x.sign_y) <= 30)
            )
            SELECT x.id AS scan_id, x.channel, x.room, x.seller, c.id IS NOT NULL AS is_current,
                   coalesce(c.unopened, 0) AS last_visit_unopened, c.outcome AS last_visit_outcome,
                   v.id IS NOT NULL AS room_visit_complete, v.started_at AS room_visited_at,
                   CASE WHEN c.id IS NOT NULL THEN NULL
                        WHEN x.moved THEN 'seen later in another channel or room'
                        WHEN f.id IS NOT NULL OR k.id IS NOT NULL THEN 'another shop read at its spot since'
                        ELSE 'not in the room''s latest complete visit' END AS reason
            FROM ranked x LEFT JOIN cur c ON c.id = x.id LEFT JOIN fresh f ON f.id = x.id LEFT JOIN kept k ON k.id = x.id
            LEFT JOIN visit v ON v.channel = x.channel AND v.room = x.room
            WHERE x.newest_here = 1;   -- (current readings are among these)
        -- Everything for sale now, cheapest first: the unsold items of each current shop's reading.
        -- last_visit_unopened = 1: the room's latest complete visit (or a later look) couldn't read this
        -- shop (last_visit_outcome: full, not_opened, ..., left_out), so this is its listing from
        -- last_checked, when it was last read.
        -- What was read exactly: name_checked, price_checked, stats_checked (the item row), item_id_checked
        -- (only one game item has that name; the id is still a guess when the name isn't checked),
        -- seller_checked, title_checked (the scan). NULL: not known (older readings): not verified.
        -- (Added at the end of both views, 2026-10-09: what read them by position keeps working.)
        -- The game server's data (packet_shop, 2026-11-15), also at the end: listed_quantity, serial, upgrades,
        -- expires_at, tag, pet_name, pet_level (NULL for screen readings), and the scan's source / seller_id.
        -- "+li.item_id": game_items copied from the server has untyped columns, and comparing them with
        -- an INTEGER column converts them, so no index (not even an automatic one) could be used: 0.38 s
        -- for desk2's 2,486 offers on 2026-10-09, 0.01 s with "+" (the ids are integers on both sides).
        -- CROSS JOIN keeps this order (the few offer scans first): SQLite otherwise chose to scan every
        -- listing, 6.7 s instead of 0.55 s for previous_offers on a made-up 765k listings (2026-10-09).
        CREATE VIEW current_offers AS
            SELECT li.item_name, li.quantity, li.bundle_size, li.price,
                   1.0 * li.price / li.bundle_size AS price_each,
                   s.channel, s.room, s.sign_x AS shop_x, s.sign_y AS shop_y,
                   s.seller, s.shop_title, s.scanned_at AS last_checked,
                   li.position + 1 AS slot, li.item_id, g.category, g.item_type, g.is_cash, li.stats,
                   li.name_checked, li.price_checked, li.stats_checked, s.id AS scan_id, li.id AS listing_id,
                   o.last_visit_unopened, o.last_visit_outcome, o.room_visit_complete, o.room_visited_at,
                   s.seller_checked, s.title_checked, li.item_id_checked,
                   li.listed_quantity, li.serial, li.upgrades, li.expires_at, li.tag, li.pet_name, li.pet_level,
                   s.source, s.seller_id
            FROM offer_scans o
            CROSS JOIN scans s ON s.id = o.scan_id
            CROSS JOIN listings li ON li.scan_id = s.id
            LEFT JOIN game_items g ON g.item_id = +li.item_id
            WHERE o.is_current AND li.sold = 0
            ORDER BY price_each, li.item_name;
        -- Previously quoted: what each seller last offered in a room where they're not current any more
        -- (closed, or moved), with when that was (last_seen) and why it's not current (reason).
        CREATE VIEW previous_offers AS
            SELECT li.item_name, li.quantity, li.bundle_size, li.price,
                   1.0 * li.price / li.bundle_size AS price_each,
                   s.channel, s.room, s.sign_x AS shop_x, s.sign_y AS shop_y,
                   s.seller, s.shop_title, s.scanned_at AS last_checked,
                   li.position + 1 AS slot, li.item_id, g.category, g.item_type, g.is_cash, li.stats,
                   li.name_checked, li.price_checked, li.stats_checked, s.id AS scan_id, li.id AS listing_id,
                   o.last_visit_unopened, o.last_visit_outcome, o.room_visit_complete, o.room_visited_at,
                   s.scanned_at AS last_seen, o.reason, s.seller_checked, s.title_checked, li.item_id_checked,
                   li.listed_quantity, li.serial, li.upgrades, li.expires_at, li.tag, li.pet_name, li.pet_level,
                   s.source, s.seller_id
            FROM offer_scans o
            CROSS JOIN scans s ON s.id = o.scan_id
            CROSS JOIN listings li ON li.scan_id = s.id
            LEFT JOIN game_items g ON g.item_id = +li.item_id
            WHERE NOT o.is_current AND li.sold = 0
            ORDER BY price_each, li.item_name;
    """)
