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

## Fixed later the same day (owner's go-ahead)

| # | Bug | Effect | Commit |
|---|---|---|---|
| 5 | Sales: a new shop's sales were reduced by what the seller's previous shop had left | Server sales rebuilt (22 min): 642,254 -> 648,486 events, no errors. Orange Potion +7.6%, Iron Hog's Metal Hoof +8.1% | 9a71fdf |
| 6 | Sales: a server scan that differed from its neighbours was excluded as a "misread" | 16 scans and their sales back | 9a71fdf |
| 7 | Market tab: a full shop's spot showed the seller who had left | 281 of 13,764 shops; 0 after. The view: 109 s -> 6 s | e7ae618 |
| 8 | Market tab: skipped shops were labelled "not read last visit" | 6,460 shops no longer flagged; the real failures still are | e7ae618 |
| 9 | Equipment: one copy with two serial forms was two copies | Compared on the first 10 hex digits (0 collisions in 764,644) | 3110bf0 |

## The fair formula, fitted again by kind of item (bd0f963)

`research/fairprice/refit_groups.py`: every sale since 11-17 against the fair just before it; chosen on the first 70%
of the sales, checked on the last 30%.

| Group | Check sales | Miss before | Best variant | Gain |
|---|---|---|---|---|
| Scrolls | 33,049 | 13.56% | no smoothing | 0.06 |
| NX | 17,529 | 7.15% | none better | 0 |
| Stars | 2,871 | 11.74% | none beyond noise | 0 |
| Clean equipment | 24,881 | 25.60% | twice the sales memory | 0.12 |
| Others | 55,975 | 11.01% | no asks, longer memory | 0.08 |

The 0.8 sales / 0.2 asks weights, the 10th percentile and the smoothing stay: nothing beats them by more than 0.06
points. Three changes were supported in both periods and are live:
- the 10th percentile ask is interpolated between the offers (it was the cheapest ask under 10 asks);
- under 3 live asks, scrolls and equipment use the sales alone, not sales + 5% (that sat 3-5% over the sales); NX keeps it;
- equipment's sales memory is twice as long (better on each of 7 days).

## Found, not fixed

- **Market tab**: 189 shops the game lists and we have read are still not shown (1.4%).
- **Buyer** (`buyer.py:462`): equipment offers are never evaluated while the scroll/NX feed is stale.
- **Equipment**: the ladder sees same-moment sales (12,504 sales, display only); sigma, ask weight and the typical
  copy use the whole history, so past rows move a little.
- **Labels**: `quantity_assumed` on 8,926 star-set sales that are exact; several docstrings describe retired behaviour.
- **Server disk**: 94% full (41 GB of screenshots).

## Owner decisions

1. **Re-reading shops**: decided 2026-11-22, shops stay read once. What a shop sells after its one read is not recorded.
2. **The pricing feed** stopped on 2026-11-17; nothing schedules it on this PC; the buyer is not live. A refresh
   that is killed or never starts raises no alert.
3. **Smaller settings**: equipment "live asks" are those read in the last 6 h; identical equipment sales never age
   out; the buy curve was fitted on the fair before these fixes; the buyer's 240-minute freshness limit.

## Refresh time

| Step | Before | Stage 1 | Stage 2 (measured 22:50) |
|---|---|---|---|
| Fetch | 68-198 s | 7-35 s | 28 s (only the new rows, verified against the server) |
| Copy the database | 16 s | 0 | 0 |
| Quotes | 53 s (138 s whole) | 51-81 s | 50 s |
| Equipment model | 300 s | every 3 hours | every 3 hours (280-300 s then) |
| Fair export | 157 s | 155-167 s | 80 s |
| Deviation tab | 14 s | 13-21 s | 15 s |
| Upload | 31 s | 12-23 s | 12 s |
| **Total** | **12.5 min** | **about 5 min** | **3 min 9 s** (about 8 when the equipment model runs) |

Memory: about 5 GB at its peak. `refresh_tabs.sh` sets its limit to the free memory less 2.5 GB (7 GB at most) and
does not start when that is under 4.5 GB: on 2026-11-22 a refresh with a fixed 7 GB limit and 5 GB free ran the PC
out of memory and the kernel killed the desktop app.

Stage 2 (127acb1), each part checked to give the same output as before: the fair lines fitted and the item files
written by 8 workers that share the tables; each row's key kept between builds; the quote build redoes only the
scans that can still change; the snapshot's fingerprint in one pass per table.

Still to do for about a minute:
- Quotes (50 s): reading every usable scan's rows index (7 s), the derived columns over the whole table (8 s), the
  1.5 GB table read and written each time.
- Fair export (80 s): the event tables (about 25 s), equipment labels (8 s), item files (19 s).
- Item files: a frozen history file and a small recent file per item, so only the recent one is rewritten and
  uploaded.
