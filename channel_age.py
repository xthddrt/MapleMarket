"""How stale a channel is: one rule for the scrapers' channel picker (room_mover --next oldest) and the website's PCs tab
(central_server: "stalest channel", "median channel"); owner, 2026-11-29: "most stale channel displayed on pc should
reconcile with how our channel staleness is chosen for most stale for next scraper". Plain Python, no game code: the
server imports it too (deploy/push_server.py FILES).

A room is fresh as of its last finished visit that read most of its shops (FRESH_SHARE), and a channel is as stale as its
STALE_ROOMS-th stalest room, or as its stalest room when that one is LAGGING_ROOM_S behind the rest.
"""

FRESH_SHARE = 0.75   # (owner, 2026-10-14: "a stale room is if less than 75% of its store scraped"; was 0.8)
STALE_ROOMS = 3      # a channel's age is its 3rd-stalest room's (owner, 2026-10-14: "a channel is stale if it has 3 or
                     # more rooms that are stale"; was the stalest room's: a channel left with one stale room was picked
                     # again and again, channel 17 three times in 4 h, 11 rooms each to refresh one)
LAGGING_ROOM_S = 20 * 60   # a room this much older than a channel's STALE_ROOMS-th makes the channel as stale as it
# (owner, 2026-10-16, "A"; 3 h until 2026-11-28: with 10 PCs every room is read about every 11 min, and room 17 of
#  channel 1 (full) stayed at 22:05 while mini-4's passes at 22:24 and 22:33 skipped it; owner: "lets do what you suggested")


def fresh_sql(t="crawls"):
    """The SQL condition for a visit (a row of crawls, as `t`) that leaves its room fresh: finished, and most of the
    room's shops read (shops read before and not opened again count as read: owner 2026-11-15; shops still full at the
    end, being set up or a blocked seller's are left out of the count: owner 2026-11-16, 2026-11-26, 2026-12-04), or no shops at all in a visit that
    finished completely. (An empty visit cut short, finished_all 0, is not fresh: channel 20 room 15, 2026-11-29 16:55,
    linux-home-2 saw 0 of its ~18 shops and left; the picker took the room as read and channel 20 as 3.5 h old while
    the room's last real read was 7.5 h old. 24 such visits of 61,827 in that day.)"""
    return (f"{t}.finished_at IS NOT NULL AND ((COALESCE({t}.shops_found, 0) = 0 AND {t}.finished_all IS NOT 0) OR "
            f"{t}.shops_found > 0 AND COALESCE({t}.shops_logged, 0) + COALESCE({t}.shops_known, 0) >= "
            f"{FRESH_SHARE} * ({t}.shops_found - (SELECT COUNT(*) FROM crawl_shops f WHERE f.crawl_id = {t}.id AND f.outcome IN ('full', 'being_set_up', 'blocked'))))")


def age(times):
    """(when the channel was last fresh, lagging) from its rooms' last fresh visits (epoch seconds, 0 = never): the
    STALE_ROOMS-th oldest, or the oldest when it is LAGGING_ROOM_S behind that one (lagging True: the pass then reads
    only the rooms left behind). (0.0, False) with no rooms."""
    ts = sorted(times)
    if not ts:
        return 0.0, False
    nth = ts[min(STALE_ROOMS, len(ts)) - 1]
    if nth - ts[0] > LAGGING_ROOM_S:
        return ts[0], True
    return nth, False
