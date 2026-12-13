# Audit notes (label: audit)

Job: rebuild the key numbers from the RAW extracts with my own code, then compare with the lead's (build.py, a1/a3/a4).
Data files I write: /home/bob/missed-large-2026-12-13/agents/audit/ (deals_audit.json, day_crawls_1209.json, day_crawls_25h.json).

## Done so far
- x1.py .. x4.py: what is in the raw files (orders, verdicts, tries, edge rows, scans, crawls).
- a_deals.py: my deal table (4,824 orders + 1,511 sold-before no-orders + 29 thin-history / untradable no-orders + 19 edge
  rows read unsold with no order = 6,383), each tied to a scans row.
- b_day.py <crawls_1209|crawls_25h>: instances of the day, their reads, class of each deal.

## Facts found in the raw data (before looking at the lead's tables)
- Time zones: scans and crawls all carry -06:00, orders' created_at Z, seen_at -06:00 (11 without a colon, parsed fine),
  edge Z. No naive time anywhere. No slip possible in ml.ts().
- scans are in id order, NOT time order (169,078 rows step back; late uploads up to 15 days). "First read" must be a min().
- Join deal -> read by (channel, room, seller name lower): every deal finds a read; 6,373 of 6,383 within 2 s (orders 11-24/25:
  6 farther than 180 s). The order's own seller id = the read's in 3,131 of 3,131.
- crawls_25h has ONE stray visit dated 12-03 06:20 CST (12 instances "first listed" then). min(visit time) is not the day's start.
- seen_at is moved later when an open order's offer is seen again (2 orders, +763 s): use created_at there.
- Edge rows are one per offer key (seller|item|serial or price), 8 days kept: a repeat of the same offer by the same seller is
  one row (no-orders under-counted; orders are not: 79 of 3,349 orders since 12-05 repeat a key = 2.4%).
- After 12-09 16:17 UTC every no-order has units = 1 (before: the sold units). Stat scrolls before the cut: 46.9M with units vs
  43.6M at one unit (7%); large 132 vs 127. So missed stackable mesos since the cut are a few % low.
- Edge rows with an order of the SAME offer up to a day before (our own buy read later as "sold", or a skip read later as
  sold): 10 rows, 3 large (Work Gloves 631k 12-05, Work Gloves 316k 12-09, Pink-Flowered Earrings 426k 12-10). The Buyers tab
  drops these (edge_view: key in ordered). Double counts if kept.
- 19 edge rows before the cut read unsold with no order (8 in the 7 days, 0 large, 0.56M): neither an order nor a no-order.
- The low line (12-09 15:01 UTC on): 514 orders "skipped: over the line"; of the no-orders since, 36 (all small) are refused
  by the line too (lows.over and lows.on): the Buyers tab leaves those out of the market edge.
- Order results that are a decline by a rule, not a lost trip (ml.orders() calls them "missed: no_packets" etc.):
  star ceiling 276 (all 12-08 CST, crash night), "not worth a trip" 28, "declined by the buy rule here" 11.
  "skipped: seen N min before the money account got to it": 174 have verdict too_old ("missed" in ml), 68 have none ("skipped" in ml).
- Days: crawls_25h 270,112 visits, 72,812 instances (9,864 read before their first listing, 5,381 never read, 37,634
  set-up seen, 19,933 new); deals 373 (241 orders, 132 no-orders): set-up seen 263, new 103, edge 5, known shop 2.
  crawls_1209 188,366 visits, 70,383 instances (8,862 / 5,288 / 30,747 / 25,486); deals 1,005 (742 / 260 / 3 unsold):
  set-up seen 488, new 513, edge 4.
- Unread listings, my instances vs the visits' own counters (listed - known - read): 128,449 vs 135,905 (25h), 97,236 vs 103,319.

## Next
- c_tables.py: the five tables from my files. Then read build.py, run a1/a3/a4, read deals.json / instances.json and diff.
