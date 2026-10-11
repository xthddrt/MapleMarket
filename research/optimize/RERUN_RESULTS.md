# Rerun on the latest data after the code review fixes (2026-10-10, 22:05)

Everything below was run on one snapshot on this PC. Nothing was pushed or deployed and no git commands were run.

- **Snapshot**: `deploy/fetch_central.py` (a read-only SSH copy of the server's `central.db`), then frozen to
  `central/research.db`. Last scan **2026-10-10 22:00:46 -06:00** (T = JD 2461324.667199): 36,117 scans and
  57,950 sales. The previous research.db (17:32) is kept as `central/research_prev.db`.
- **Refresh**: `research/optimize/refresh_scalp.py` (with fetch, no `--push`) exited 0 in 190 s. The log is in
  `research/optimize/refresh_scalp.log`.
- **Checks**: the Scalp export's J checks gave 0 mismatches, and the fair line matched the runs' recorded values on
  166,519 points (max difference 0). `test_strategy.py` passed (17 tests, including TabsAgree and the market-edge
  checks run against the new `central/scalp_web` and `central/backtest_web`). `test_foundation.py` passed
  (14 tests). The duplicate-sale check by content drops [26087, 26088] on this snapshot.
- **Windows**: recent 12 h = 10:00:46 to 22:00:46 on 2026-10-10. Previous 12 h = 22:00:46 on 2026-10-09 to
  10:00:46 on 2026-10-10.

## 1. Scalp tab (`central/scalp_web`)

| | Value |
|---|---|
| Previous 12 h | **not measurable**. No usable fill table: 0 listing intervals before T-24h. Only one clock hour before T-24h had full scraper coverage (>= 1,000 scans), and no listing interval fits inside it and ends at least the censoring lag before the cutoff. |
| Recent 12 h, J | **413,638** (optimistic p(k): **465,422**) |
| J of the items with J > 0 | 569,606 (200 items positive, 145 negative, 363 traded) |
| Passing items | **not evaluated**: the pass rule needs both windows |
| Out-of-sample store (top 18 / 25 / 40) | **not measurable**: the item list must be ranked on the previous window |
| Hindsight store | not measurable (needs both windows) |
| Buys / units bought / units sold | 2,362 / 130,544 / 2,610 (sell-through **2%**; the units are mostly arrows: Arrows for Crossbows 57,679 and Arrows for Bows 42,368 bought, about 0 sold) |
| Realized (recent) | 663,894 |
| Market, 24 h | 1,688,173 units, 491.4 M mesos; market edge 86.1 M |

The recent window's fill table, `fill_table_T-12h.json`, was fitted on listing intervals that ended at least
2.41 h (the censoring lag) before T-12h, inside 8 full-coverage hours. No bin is thin.

| k cheaper offers | 0 | 1-2 | 3-4 | 5-9 | 10-19 | 20+ |
|---|---:|---:|---:|---:|---:|---:|
| p(k) | 0.155 | 0.115 | 0.092 | 0.067 | 0.045 | 0.023 |
| optimistic (p + 1.645 se) | 0.169 | 0.125 | 0.102 | 0.073 | 0.049 | 0.025 |
| intervals | 693 | 900 | 747 | 1,400 | 1,745 | 3,675 |

Out of sample (99,500 intervals after T-12h), the table's predicted/actual sold units are **0.8 for single-unit
listings and 1.4 for multi-unit listings** (1.9-2.5 at k 0-4). So stackable J is still optimistic.

### Top 15 (recent 12 h, by J)

There is no passing list (the Rank column), so this table is sorted by J in the recent window. That is in sample: it
is a description of what worked, not a forecast. 8 of the 15 rows are 1-3 buys of one item, so they could be a
single lucky (or misread) cheap listing.

| # | Item | Kind | J recent | J optimistic | J per slot-hour | Buys | Units bought | Units sold | Market sales (24 h) | Median price |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Earring DEX Scroll: Intermediate | stackable | 30,924 | 30,924 | 9,881 | 1 | 1 | 1.00 | 198 | 40,000 |
| 2 | Staff Magic Attack Scroll: Intermediate | stackable | 25,569 | 25,530 | 3,127 | 1 | 1 | 1.00 | 83 | 35,000 |
| 3 | Iron Ore | stackable | 24,428 | 25,978 | 2,052 | 28 | 272 | 218.74 | 1,900 | 400 |
| 4 | Hat Accuracy Scroll: Intermediate | stackable | 17,138 | 17,545 | 1,429 | 7 | 7 | 4.92 | 359 | 8,888 |
| 5 | Leather | stackable | 15,367 | 16,730 | 1,302 | 37 | 355 | 200.20 | 908 | 199 |
| 6 | Aquamarine Ore | stackable | 12,074 | 12,642 | 1,019 | 25 | 108 | 44.10 | 439 | 599 |
| 7 | Mithril Ore | stackable | 12,036 | 12,523 | 1,016 | 41 | 231 | 152.92 | 1,153 | 322 |
| 8 | Pet Equip Speed Scroll: Intermediate | stackable | 11,836 | 13,838 | 1,371 | 1 | 1 | 1.00 | 76 | 29,499 |
| 9 | Gephart | equip piece | 10,902 | 11,899 | 1,876 | 1 | 1 | 0.20 | 25 | 69,999 |
| 10 | Pet Equip Jump Scroll: Intermediate | stackable | 10,246 | 10,199 | 923 | 2 | 2 | 1.00 | 79 | 18,999 |
| 11 | Overall Armor INT Scroll: Greater | stackable | 9,435 | 10,036 | 1,054 | 2 | 2 | 1.07 | 75 | 17,000 |
| 12 | Two-handed Blunt Weapon Attack Scroll: Intermediate | stackable | 9,364 | 10,877 | 813 | 2 | 2 | 1.43 | 83 | 15,999 |
| 13 | Overall Armor LUK Scroll: Greater | stackable | 9,345 | 9,727 | 834 | 3 | 3 | 1.67 | 106 | 15,000 |
| 14 | Dark Wolfskin | equip piece | 8,215 | 8,967 | 208 | 4 | 4 | 1.74 | 78 | 9,999 |
| 15 | Bronze Ore | stackable | 8,211 | 8,993 | 685 | 69 | 370 | 237.96 | 1,380 | 189 |

Units sold are expected values (p(k) x a sale's units), so they can be fractional.

## 2. Backtest tab (`central/backtest_web`): the Scalp strategy, latest 12 h, unlimited slots

This is the same run as the Scalp tab's recent window. J and buys agree (the TabsAgree test passes).

| | Value |
|---|---|
| Items | 861 (852 with a kind: 239 stackable, 97 NX piece, 516 equip piece) |
| Buys / units bought / units sold | 2,362 / 130,544 / 2,609.8 |
| Cost (spent) | 6,010,769 |
| Realized | **663,894** |
| Net (unsold stock at the end mark) | 998,582 |
| J (unsold stock only counts against) | **413,638** |
| Our edge (gross, before fee) | 3,100,716 (buy side 3,000,122, sell side 100,594) |
| Market edge (12 h, exact matching) | 48,627,624 over 394,742 matched units; capture = realized / market edge = 1.4% |
| Market volume (12 h) | 992,215 units, 292.0 M mesos |
| Fill table | T-12h, as above; no thin bins |

## 3. Starting cash for the owner's setup (`research/optimize/capital.py`, rewritten)

**Setup**: buyer A covers ch 1-9 and buyer B covers ch 10-18, on 1.5 h cycles. At each handover the items go to an
18-slot shop and the shop's sale mesos go back to the buyers.

**Engine settings**: the fixed engine, with fill A_rank, the table fitted before the run's start, and fair_v3 with
`t_fit` = the run's start. Each b-run is scored up to the window's end.

**Listing**: an item is listed at the next cycle end. This is modelled as a constant delay of 45 min (the average)
or 90 min (the worst case), because the engine has only one constant delay.

**Window**: the 24 h run needs the T-24h table, which is not measurable (see 1), so capital.py falls back to the
recent 12 h with the T-12h table. **"Per 24 h" below is that 12 h figure x 2.**

**Two shop lists**:
- **all items** (causal: the buyers take every deal while the shop has a free slot).
- **top 40 (hindsight)**: only the 40 best items by J per slot-hour in the same run. This is in sample, an upper
  bound.

A causal item list needs a measurable earlier window, which does not exist yet.

**Cash**:
- *Perfect split*: max over cycles of (that cycle's spend + spent minus received before it).
- *Practical float*: each buyer is topped up to their largest cycle spend at every handover, plus the most mesos
  tied up at a handover.
- NX at 4 mesos/NX.

**Main fill table** (optimistic is in `capital_scenarios.csv`: the cash needs are within about 5% and J is somewhat
higher):

| Shop list | Cap | Listing delay | Buys | Spent | Realized (12 h) | J (12 h) | **J per 24 h** | Perfect split: mesos / NX | Practical float: mesos / NX | Stock left at cost |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all items | 20k | 45 min | 223 | 259,921 | 28,927 | 6,630 | **13,261** | 202,220 / 50,555 | 381,196 / 95,299 | 190,149 |
| all items | 20k | 90 min | 220 | 258,576 | 24,048 | 1,791 | **3,582** | 200,606 / 50,152 | 387,623 / 96,906 | 190,800 |
| all items | 50k | 45 min | 292 | 525,035 | 28,080 | -23,277 | **-46,553** | 450,538 / 112,635 | 803,766 / 200,942 | 452,104 |
| all items | 50k | 90 min | 292 | 526,841 | 25,449 | -25,482 | **-50,963** | 461,576 / 115,394 | 814,768 / 203,692 | 456,399 |
| all items | none | 45 min | 898 | 4,763,789 | 29,532 | -315,901 | **-631,802** | 4,673,741 / 1,168,435 | 5,468,399 / 1,367,100 | 4,686,284 |
| all items | none | 90 min | 898 | 4,763,789 | 26,915 | -318,187 | **-636,373** | 4,679,074 / 1,169,768 | 5,473,732 / 1,368,433 | 4,689,189 |
| top 40 (hindsight) | 20k | 45 min | 244 | 550,969 | 154,299 | 148,864 | **297,728** | 321,136 / 80,284 | 535,781 / 133,945 | 238,875 |
| top 40 (hindsight) | 20k | 90 min | 229 | 529,034 | 136,382 | 128,371 | **256,742** | 328,182 / 82,045 | 548,958 / 137,239 | 236,785 |
| top 40 (hindsight) | 50k | 45 min | 291 | 1,054,782 | 229,116 | 214,820 | **429,639** | 632,156 / 158,039 | 998,497 / 249,624 | 606,522 |
| top 40 (hindsight) | 50k | 90 min | 260 | 952,540 | 200,192 | 189,889 | **379,779** | 613,968 / 153,492 | 987,640 / 246,910 | 516,190 |
| top 40 (hindsight) | none | 45 min | 213 | 3,218,614 | 337,814 | 317,198 | **634,395** | 2,648,018 / 662,004 | 4,145,956 / 1,036,489 | 2,533,634 |
| top 40 (hindsight) | none | 90 min | 222 | 1,994,129 | 214,384 | 176,966 | **353,931** | 1,417,429 / 354,357 | 1,769,328 / 442,332 | 1,545,032 |

What this says:
- **Cap 20k**:
  - Starting cash is about **200-330k mesos (50-82k NX) with a perfect split**, or **380-550k mesos (95-137k NX)**
    with the practical float.
  - Most of it is spent in the first cycle, when the 18 slots fill. After that, slots free up only as stock sells
    (2% sell-through), so the buying stalls.
- **Profit per 24 h**:
  - between about **4k-13k** (every deal, causal) and **257k-298k** (the hindsight best-40 list) at cap 20k.
  - The difference is item choice: without a list, the slots fill with stock that does not sell.
  - A realistic number needs an item list chosen on earlier data. That is possible once the previous window becomes
    measurable.
- **Cap 50k and no cap**:
  - Without a list they lose money: more stock that does not sell, marked down at the end.
  - With the hindsight list they earn more but tie up 0.6-2.6 M mesos.
- **Listing at 90 min instead of 45 min** costs 12-14% of J with the hindsight list at a 20k/50k cap, and 44-73%
  in the thinner cases. It changes the cash need little (except with no cap and the list, where fewer big buys are
  admitted).
- **Earlier result for comparison**: the apps-group run of capital.py on the 19:43 snapshot (with the old, thin
  T-24h table and a 24 h top-40 list) gave 1,544,606 (perfect) / 1,675,617 (float) mesos and 635,607 realized per
  24 h. That table's p(k) was 50%/39%/... on 2-148 intervals per bin and is now refused, so that result should not
  be used.

Output: `research/optimize/capital_scenarios.csv` (+ `.meta.json`); `--cycles` prints each scenario's cycle table.

## 4. Item 25 for the owner: b per kind, walk-forward (`research/optimize/b_grid.py`, new)

**Setup**: the owner's pricing (buy at -b sigma, sell at +b/2 sigma, no cap on the ask, cap 20k, delay 0), A_rank,
and the fair fit and fill table from before each window. J per kind uses unlimited slots, and the Scalp tab's J.

**Rule**: the b of each kind is chosen on the earlier window and scored on the later one.

**Check**: the recent-12 h cells at the owner's current b add up to the Scalp tab's J_recent: 197,586 + 141,000 +
75,052 = 413,638.

**Split 1, the Scalp windows** (previous 12 h, table T-24h, then recent 12 h, table T-12h): **not measurable**. The
previous window has no usable table, so no walk-forward choice can be made. The recent 12 h on its own (in sample,
for reference):

| recent 12 h, main | stackable | NX piece | equip piece |
|---|---:|---:|---:|
| b 0.5 | **197,586** | **141,000** | -42,879 |
| b 0.75 | 252,925 | 133,619 | **75,052** |
| b 1.0 | 276,244 | 101,083 | 141,553 |
| b 1.5 | 181,542 | 36,652 | 125,144 |

| recent 12 h, optimistic | stackable | NX piece | equip piece |
|---|---:|---:|---:|
| b 0.5 | 222,133 | 151,042 | -25,386 |
| b 0.75 | 276,740 | 145,812 | 92,248 |
| b 1.0 | 299,400 | 109,798 | 156,116 |
| b 1.5 | 197,481 | 40,021 | 136,831 |

(bold = the owner's current b per kind)

**Split 2, 6 h + 6 h inside the fully covered hours** (a measurable stand-in, not the tab's windows):
- Choose on [T-12h, T-6h) = 10:00-16:00, with table T-12h.
- Score on [T-6h, T] = 16:00-22:00, with table T-6h. That table is new: `fill_table_T-6h.json`, the same rules,
  66,680 intervals in 14 full-coverage hours, p = 0.163/0.122/0.096/0.071/0.046/0.022.

| main | prev6: stackable | NX piece | equip piece | recent6: stackable | NX piece | equip piece |
|---|---:|---:|---:|---:|---:|---:|
| b 0.5 | -11,258 | 24,711 | -123,282 | -42,984 | 34,136 | -88,557 |
| b 0.75 | 42,078 | 29,172 | -24,248 | 29,710 | 24,640 | -255 |
| b 1.0 | 90,530 | 26,204 | 31,600 | 57,207 | 19,564 | 50,383 |
| b 1.5 | 62,702 | 7,147 | 32,060 | 37,008 | 8,508 | 53,942 |

| optimistic | prev6: stackable | NX piece | equip piece | recent6: stackable | NX piece | equip piece |
|---|---:|---:|---:|---:|---:|---:|
| b 0.5 | 3,315 | 29,554 | -115,411 | -36,176 | 35,844 | -82,234 |
| b 0.75 | 52,430 | 32,519 | -17,567 | 34,691 | 26,624 | 5,070 |
| b 1.0 | 100,226 | 28,460 | 36,375 | 61,294 | 21,054 | 54,902 |
| b 1.5 | 68,194 | 7,661 | 35,051 | 39,389 | 9,134 | 57,707 |

Scored on the later 6 h (16:00-22:00):

| Fill table | b per kind (stackable / NX / equip) | J later 6 h, unlimited slots | Store top 18 / 25 (list ranked on the earlier 6 h) |
|---|---|---:|---:|
| main | owner's current 0.5 / 0.5 / 0.75 | **-9,103** | 34,300 / 35,822 |
| main | **walk-forward, chosen on the earlier 6 h: 1.0 / 0.75 / 1.5** | **135,789** | 30,989 / 32,749 |
| main | hindsight (best on the later 6 h itself): 1.0 / 0.5 / 1.5 | 145,285 | 30,915 / 40,395 |
| optimistic | owner's current | 4,738 | 34,037 / 39,244 |
| optimistic | walk-forward: 1.0 / 0.75 / 1.0 | 142,820 | 33,978 / 39,103 |
| optimistic | hindsight: 1.0 / 0.5 / 1.5 | 154,846 | 32,590 / 42,767 |

What this says (for the owner's decision; nothing was changed):
- **Wider bands for stackables and equipment** (b about 1.0, and 1.0-1.5 for equipment) beat the current
  0.5 / 0.75 in every window measured here. This holds for the earlier 6 h, the later 6 h and the recent 12 h.
- At the current b, stackables lose money in both 6 h windows. NX pieces are best at 0.5-0.75.
- The walk-forward choice comes within about 7% of the later window's own best: 135,789 vs 145,285.
- **The 18/25-slot store numbers hardly change with b** (31-40k over 6 h). Store slots, not b, are the limit there.
- This is one 6 h to 6 h step on one day. Rerun when a full day of coverage exists (the tab's own 12 h + 12 h split
  then becomes measurable).
- **Pricing cap, for comparison** (`half_b.py` on this snapshot, recent 12 h, current b): the earlier capped
  pricing (sell at min(fair + 0.5 sigma, lowest offer - 1)) gives **696,596**, vs **413,638** for the owner's
  uncapped pricing. Sell-through is 51% vs 2%. Optimistic: 737,913 vs 465,422.

Output: `research/optimize/b_grid.csv` (+ `.meta.json`).

## 5. What changed vs before the fixes

The "before" page is the 19:11 export of the 17:32 snapshot, with the old code. It showed 9 passing items, J 599,973
(previous 498,927, recent 101,046) and a store of 222,567 (in fact hindsight, at a 6% share). An earlier export the
same day showed 107 passing items and J 3,936,428 at a 48% share. The snapshots differ (17:32 vs 22:00), so the
before/after headline mixes new data with the fixes. The amounts given for each fix below were measured by the fix
groups with the snapshot held fixed.

1. **Selling model: per-sale capture p(k) by cheaper offers (A_rank), instead of a constant share per interval.**
   - p(0) is 15.5%, and only 2.3% at 20+ cheaper offers. Our ask usually has many cheaper offers below it (median
     k 20-27 on the 17:32 snapshot).
   - On the 17:32 snapshot, Scalp b=0.5 went from 2,053,447 to 649,726.
   - The coverage and censoring rules (repair) lowered the T-12h table again: from 0.231..0.027 to 0.178..0.023 on
     17:32. On the 19:43 snapshot that took the recent J from 395,143 to 277,316.
   - Today's table is 0.155..0.023.
2. **Each window is its own run, scored only up to its end.**
   - The previous window no longer gets credit for sales in the recent window.
   - On 17:32: J_prev 753,520 (continuous run) became 166,383 (separate runs).
3. **No look-ahead in fair_v3**: it is fitted before each window's start. The fitted constants move a little (for
   example k 0.976 at T-1.0 vs 0.982 at T-0.5).
4. **Previous window, passing list and stores are now "not measurable"**: only one clock hour before T-24h (at T-25h) had full
   coverage, and only 8 had it before T-12h (14 before T-6h). Before, they were computed on pilot-period data. The old thin T-24h
   table had p(0) = 0.50 on 148 intervals.
5. **Out-of-sample store**: the headline store is now ranked on the previous window and run on the recent one.
   Hindsight was 3.2-3.6x the out-of-sample figure (19:43 snapshot). Today neither is measurable.
6. **Market edge**:
   - It is the exact best matching (+14.8% over greedy on the 19:43 export).
   - A sale at fair counts as neither buy nor sell.
   - Today it is 86.1 M (Scalp, 24 h) and 48.6 M (Backtest, 12 h).
7. **Backtest tab = the Scalp strategy on the recent 12 h** (was the run.py default C2_any config: 277 buys, 527,305
   realized on 17:32). Today: 2,362 buys, realized 663,894, J 413,638.
8. **Duplicate sales are found by content**: on the current data this drops [26087, 26088] (Bronze Ore 10 @309,
   Topaz Ore 2 @349). It no longer drops 46676 and 46677, which are two genuine equipment sales.
9. **Stackable rule** (game data OR ever listed with quantity > 1): 242 stackable keys now. Three Cash items were
   added on the 17:32 snapshot.
10. **Smaller engine fixes**:
    - The cheapest ask fills first: on 17:32 Scalp, 2,071,402 became 2,053,317.
    - Listing waits for the scan just read (ENG-7).
    - The scan is deduplicated (no change).
    - first-sight sales are joined to their time bounds on (listing_id, scan_id).
11. **Starting cash (capital.py)**:
    - Before: 1.54 M (perfect) / 1.68 M (float) mesos and 635,607 realized per 24 h, on the thin T-24h table and an
      in-sample top-40 list.
    - Now, cap 20k: 0.20-0.33 M (perfect) / 0.38-0.55 M (float) mesos, and 4k-298k per 24 h (12 h x 2) depending
      on the item list.

## Caveats

- **The previous 12 h is not measurable on this snapshot.** The pass rule, the out-of-sample store, the 24 h capital
  run and the tab's own walk-forward b choice all wait for about one more day of continuous scraping. They become
  measurable without any code change.
- **Multi-unit listings**: A_rank still predicts about 1.4x the units they really sold out of sample (0.8x for
  single units). Stackable J is optimistic.
- **Sell-through under the owner's uncapped pricing is 2%**: most bought stock is still held at the end and only
  counts against J. Capped pricing sells 51%.
- **Capital** uses one constant listing delay, not the exact next-cycle end per buy. Its "per 24 h" is the 12 h
  figure x 2. The two shop lists bracket the answer (causal-but-naive vs hindsight).
- **Thin items in the top 15**: they are driven by 1-3 cheap buys and could be single outlier listings.
