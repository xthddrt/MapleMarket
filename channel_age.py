"""When a visit leaves its room fresh: the server's rule (central_server.fresh_rooms: /api/coverage and the PCs tab)."""

FRESH_SHARE = 0.75   # of the room's shops read, at least (owner, 2026-10-14)


def fresh_sql(t="crawls"):
    """The SQL condition for a visit (a row of crawls, as `t`) that leaves its room fresh: finished, and most of the
    room's shops read (shops read before and not opened again count as read: owner, 2026-11-15; shops still full at the
    end, being set up or a blocked seller's are left out of the count: owner, 2026-11-16, 2026-11-26, 2026-12-04), or no
    shops at all in a visit that finished completely (one cut short, finished_all 0, may just not have seen them:
    2026-11-29, 0 of ~18; OWNER_DECISIONS 70)."""
    return (f"{t}.finished_at IS NOT NULL AND ((COALESCE({t}.shops_found, 0) = 0 AND {t}.finished_all IS NOT 0) OR "
            f"{t}.shops_found > 0 AND COALESCE({t}.shops_logged, 0) + COALESCE({t}.shops_known, 0) >= "
            f"{FRESH_SHARE} * ({t}.shops_found - (SELECT COUNT(*) FROM crawl_shops f WHERE f.crawl_id = {t}.id AND f.outcome IN ('full', 'being_set_up', 'blocked'))))")
