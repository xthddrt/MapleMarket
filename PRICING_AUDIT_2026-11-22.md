# Pricing audit, 2026-11-22

Every pricing module was reviewed against the data in `central/research.db` (scans 2026-11-09 to 11-22). Each
finding below was measured; the numbers are from that snapshot.

The fact behind most findings: **a shop is read once in its life.** Since 2026-11-15 a shop read in the last 24 hours
is not opened again (`room_crawler.KNOWN_HOURS`), and no shop stays open 24 hours (longest 23.96 h of 295,191; median
life 3.1 h). Of 283,437 shops read, 476 were read twice.

## Fixed and live

| # | Bug | Effect | Commit |
|---|---|---|---|
| 1 | Quote book took a skipped shop for a closed one: its offers ended at the room's next sweep, and moved again whenever the seller was next seen | Half of a day's readings marked ended. Live asks 45,721 -> 88,731. Past fair values that moved between two refreshes: 724 of 1,707 items -> 2 | d2dfae1 |
| 2 | Equipment: a clean normal copy's factor was not 1 (its own fair over the 50-sale median) | The fair line sat at the 50-sale median, not the price. Miss against the next hour's clean sales (22 items): 7.2% -> 3.8% | 54dd360 |
| 3 | Equipment: the typical copy's stat was an average of two middle values (5.5), which no copy has | 34 items (819 sales) had no fair line; lines came and went. 12 priced again at once | 54dd360 |
| 4 | Fair tab: an equipment item's cheapest ask was the cheapest of every copy, compared with the clean copy's fair | Over 20% "under fair" for 225 of 552 items | 54dd360 |

## Fixed and tested, waiting for a server deploy

`sales.py` runs on the server. Branch `sales-another-shop`.

| # | Bug | Effect |
|---|---|---|
| 5 | A new shop's sales were reduced by what the seller's previous shop had left | 5,064 sale events lost (625,762 -> 630,826), 3.3% of items sold. Iron Hog's Metal Hoof +8.1%, Wolbi Throwing Stars +7.7%, Orange Potion +7.6% |
| 6 | A server scan that differed from its neighbours was excluded as a "misread" | 16 scans and their 20 sales |

Checked by rebuilding every sale on a copy of the database (249 s): no sale lost, no errors, sales before 11-15
identical. Deploying means new `sales.py` on the server and one rebuild of the sales there.

## Found, not fixed

- **Market tab** (`schema.py` views): a full shop's spot shows the previous occupant's listing though the game's list
  says that seller left (233 of 14,378 shops, 2,051 offers); one short sweep hides a still-open shop (7 shops); the
  label "couldn't read it" is on 62% of shops, which were only skipped.
- **Buyer** (`buyer.py:462`): equipment offers are never evaluated while the scroll/NX feed is stale.
- **Equipment**: one copy carries two serial forms from 11-15 to 11-18 readings (86,078 copies; 1,027 sales count
  their own earlier sale as another copy); the ladder sees same-moment sales (12,504 sales, display only); sigma,
  ask weight and the typical copy use the whole history, so past rows move a little.
- **Labels**: `quantity_assumed` on 8,926 star-set sales that are exact; several docstrings describe retired behaviour.

## Owner decisions

1. **Re-reading shops.** Everything a shop sells after its one read is never recorded, and its offers are never seen
   sold. In 365 shops read twice by accident, the second read found 757 more sale events against 815 at the first,
   priced about 5% higher. Asks at or under 1.1x fair were sold by the next read in 25% of cases after 0.5-3 h, about
   half after 6-12 h. About 15-20% of "current" offers are probably gone. Re-reading open shops every few hours
   would fix this at the cost of scraping time.
2. **The ask price in fair.** "10th percentile of live asks" is the cheapest ask whenever there are 3 to 9 asks
   (`fair_simple.py:315`). One cheap listing moved fair by 14-20% in four scrolls checked.
3. **The pricing feed.** It stopped on 2026-11-17; nothing schedules it on this PC; the buyer is not live. A refresh
   that is killed or never starts raises no alert (the Fair tab was stale for 31 hours on 11-21/22).
4. **Smaller settings**: equipment "live asks" are those read in the last 6 h; identical equipment sales never age
   out; the buy curve was fitted on the fair before these fixes; the buyer's 240-minute freshness limit.

## Refresh time

| Step | Before | Now |
|---|---|---|
| Fetch | 68-198 s | 7-21 s (only the new rows, verified against the server) |
| Copy the database | 16 s | 0 |
| Quotes | 53 s (138 s whole) | 51-61 s |
| Equipment model | 300 s | every 3 hours (289 s then) |
| Fair export | 157 s | 155 s |
| Deviation tab | 14 s | 15 s |
| Upload | 31 s | 31 s |
| **Total** | **12.5 min** | **about 4.5 min** (10 when the equipment model runs) |

Memory: 5.5 GB at its peak, was over 8 GB.

Next stage, to reach about a minute:
- Quotes: redo only new scans and open readings (239,832 readings instead of 652,758).
- Fair export: keep the model's state between runs, write items with more workers, read the quote table once.
- Item files: a frozen history file and a small recent file per item, so only the recent one is rewritten and
  uploaded.
