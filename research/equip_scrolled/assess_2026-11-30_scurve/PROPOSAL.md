# Buy rule proposal (2026-12-01, data to 12-01 14:28)

Nothing here is built. The 1% list price is committed on a branch, not pushed.

## 0. CURRENT: refitted on the champion fair (2026-12-01 evening; nothing built)

The owner: "lets save this as the fair pricing current champion. and refit N, A and C on this unified fair next".

**Fair, every kind** (research/fairprice/unified/README.md): fair = 0.5 x S + 0.5 x A on log prices when 1+ ask, else S. S = the weighted middle of the last max(6 H, 20) sales (identical copies for equipment), half weight every H sales back, H = max(5, a tenth of the 24 h's sales), 3+ sales; A = the 10th percentile of the asks up (latest reading in 6 h, the priced copy or listing left out), held within S / 1.5 .. S x 1.5. Equipment loses its demand discount, cheapest-ask cap and unsold-copy cap; the buy fair and the list fair are the same number. Selling: 0.99 x fair, rounded down to 3 digits then 9s.

**1. N's half-life: 4 days stays.** How well N / (N + A) follows what came back, error at 4 days against the best: scrolls 10.91 / 10.90 (8 days), NX 13.90 best, Etc 2.89 / 2.87 (16 days, 119 offers), equipment 24.42 / 24.30 (6 days).

**2. A per kind** (lot by lot, by mesos, all the data):

| Kind | Offers at or under 0.80 x fair | A, 50th percentile | A, 25th percentile | A, average |
|---|---|---|---|---|
| Stat scrolls | 12,309 | 3 | 30 | 6 |
| NX | 972 | 1.5 | 4 | 1 |
| Etc | 119 | 0 | 0 | 1.5 |
| Equipment | 39,518 | 1.5 | 5 | 2 |

Equipment has ten times the offers it had: without the unsold-copy cap every copy at or under 0.80 x fair counts, and its 25th-percentile A went from 2.5 to 5.

**3. Sale time, 50/50** (middle hours): scrolls 26.3 x N^-0.51, NX 4.65 x N^-0.23, Etc 169 x N^-0.78, equipment 17.9 x N^-0.48. The market's rows are now those at 0.97-0.99 of the champion fair; our own lots unchanged.

**4b. C settled (the method fixed, `ac_rounds.py`; the owner asked why C came out the same for one and two accounts on scrolls, NX and Etc).** The first fit scored each kind beside the other three buying on live's rules; live's scroll rule crowds the store, which hid how much room each setup really has. Scoring each kind beside the others' own picks, round after round until they hold (2-3 rounds):

| Kind | A | C, one account | C, two accounts |
|---|---|---|---|
| Stat scrolls | 30 | 6,000 | 4,000 |
| NX | 4 | 2,000 | 250 |
| Etc | 0 | 4,000 | 1,000 |
| Equipment | 5 | 8,000 | 4,000 |

One account: 45 trips a day, +45.16M, 0.18M unsold. Two accounts: 84 trips a day, +51.36M, 0.11M unsold.

Why C should differ by setup: what a buy brings is the same in both (each kind's gained at each C is the same number in both setups while the store has room); what differs is how much the stores can sell. One store of 18 slots is over its slots 36% of the time; equipment holds a slot about 20 hours, so below C 8,000 its extra buys sit unsold (two accounts' set run with one account: 12.3M unsold, 316 bag slots at the peak). One account given 36 slots picks equipment C 5,000, near two accounts' 4,000: the slots are the cause. One set for both: one account's set gives two accounts exactly what it gives one (+45.16M), so the second account adds nothing; two accounts' set overflows one account. `ac_one_vs_two.py`, `ac_cross.py`.

**4a. C, the first fit** (each kind beside live's rules; fewest trips keeping 95% of the most gained; 16.2 days, 11-11 to 11-27, 43,297 offers):

| Kind | A | C, one account | C, two accounts |
|---|---|---|---|
| Stat scrolls | 30 | 3,000 | 3,000 |
| NX | 4 | 500 | 500 |
| Etc | 0 | 1,000 | 1,000 |
| Equipment | 5 | 10,000 | 4,000 |

| | Trips a day | Spent | Gained | Gained a day | Still unsold |
|---|---|---|---|---|---|
| One account | 57 | 53.84M | +46.13M | 2.85M | 0.18M |
| Two accounts | 90 | 66.94M | +51.22M | 3.17M | 0.81M |
| Live's rule on the champion fair | 60 | 90.44M | +36.19M | 2.24M | 0.02M |
| Live today (its own fairs, the run before) | 55 | 59.43M | +33.58M | 2.08M | 0.57M |

By kind, one account (buys a day / spent / profit): scrolls 20.5 / 9.56M / +12.54M; NX 14.5 / 16.88M / +10.38M; Etc 2.2 / 1.86M / +0.59M; equipment 19.5 / 25.53M / +22.75M. Two accounts: the same but equipment 53.0 / 38.63M / +28.67M.

- With two accounts the 95% pick keeps one account's C on scrolls, NX and Etc; the next pick (91 trips, +52.08M, 0.11M unsold) lowers NX to 250.
- Fair, A and C are measured and replayed on the same days: no hold-out.
- Raw: `half_life_n_uni_raw.txt`, `a_from_data_uni_raw.txt`, `market_tts_uni_raw.txt`, `tts_blend_uni_raw.txt`, `refit_uni_raw.txt`. Data: UNIFIED=<parts folder> UNIFIED_S=Sa lean_offers.py; pass_unified.py and rows_unified.py for equipment.

## 0a. Before that: all the data on the old fairs, the owner's four steps (2026-12-01 evening; nothing built)

Data: every sale and reading from 11-11 (equipment copies from 11-15) to 12-01 17:18. An offer counts as soon as its resale can be known: 5 later sales of it seen, or the full wait passed (24 h for a busy item, 4 days otherwise, when no resale means never resold). Still waiting: 1,343 equipment rows of the last 4 days.

**1. N's half-life: 4 days stays.**

| Read as | Stat scrolls | NX | Etc | Equipment |
|---|---|---|---|---|
| Which items sell the next day (best half-life) | 0.5-1 day | 0.5-1 day | 0.5 day | 2 days (2 to 6 within 1%) |
| How well N / (N + A) follows what came back (best half-life; error at it, at 4 days) | 3 days; 11.11, 11.12 | 3 days; 13.53, 13.54 | 16 days; 2.78, 2.84 | 4 days; 24.72 |

A short half-life tells best what sells tomorrow, but the rule uses N for how far fair can be trusted, and there 3 to 4 days is best and the curve is flat. `half_life_n.py`.

**2. A per kind** (lot by lot, by mesos; `a_from_data.py` with JUDGE_EARLY=1):

| Kind | Offers | A, 50th percentile | A, 25th percentile | A, average |
|---|---|---|---|---|
| Stat scrolls | 13,508 | 2.5 | 40 | 6 |
| NX | 951 | 3 | 5 | 2.5 |
| Etc | 123 | 0 | 4 | 2 |
| Equipment | 3,702 | 0.75 | 2.5 | 1 |

By halves of the period (50th, 25th): scrolls 8, 40 then 0, 8; NX 4, 5 then 0.25, 3; Etc 4, 6 then 0, 0; equipment 0.5, 2.5 then 0.75, 2.5.

**3. Sale time, middle hours by N** (`market_tts.py`, `tts_blend.py`, SPEED_DAYS=99):

| Kind | The market | Ours | The 50/50 estimate | At a thin, middle, thick N |
|---|---|---|---|---|
| Stat scrolls | 114 x N^-0.72 | 7.0 x N^-0.32 | 28.2 x N^-0.52 | N 50: 3.8 h; 300: 1.5 h; 1,500: 0.65 h |
| NX | 121 x N^-0.71 | 0.24 x N^+0.20 | 5.4 x N^-0.26 | N 50: 2.0 h; 300: 1.3 h; 1,000: 0.9 h |
| Etc | 96 x N^-0.77 | 219 x N^-0.77 | 145 x N^-0.77 | N 300: 1.9 h; 700: 1.0 h |
| Equipment | 53 x N^-0.60 | 7.3 x N^-0.42 | 19.6 x N^-0.51 | N 2: 13.8 h; 10: 6.1 h; 50: 2.7 h |

**4. C with the 25th-percentile A** (fewest trips keeping 95% of the most gained; replay on the 16.1 days whose offers are all judged, 11-11 to 11-27, 14,132 offers; `A_GIVEN=40,5,4,2.5 WIN_ALL=1 refit_proposal.py`):

| Kind | A | C, one account | C, two accounts |
|---|---|---|---|
| Stat scrolls | 40 | 1,500 | 1,000 |
| NX | 5 | 250 | 250 |
| Etc | 4 | 500 | 0 |
| Equipment | 2.5 | 5,000 | 500 |

| | Trips a day | Spent | Gained | Gained a day | Still unsold | Bag slots, average / peak |
|---|---|---|---|---|---|---|
| One account | 78 | 40.43M | +40.66M | 2.52M | 0.57M | 27 / 79 |
| Two accounts | 130 | 47.15M | +45.13M | 2.80M | 0.58M | 23 / 62 each |
| Live | 55 | 59.43M | +33.58M | 2.08M | 0.57M | 12 / 53 |

By kind, buys a day / spent / profit. One account: scrolls 48.3 / 11.62M / +14.03M; NX 14.5 / 15.57M / +10.09M; Etc 2.8 / 2.21M / +0.65M; equipment 12.9 / 11.02M / +18.05M. Two accounts: scrolls 77.5 / 13.68M / +15.18M; NX 14.5 / 15.57M / +10.09M; Etc 3.2 / 2.40M / +0.68M; equipment 34.7 / 15.49M / +21.37M. Live: scrolls 37.8 / 30.22M / +13.59M; NX 11.8 / 21.27M / +9.70M; Etc 2.2 / 3.59M / +0.88M; equipment 2.9 / 4.35M / +11.58M.

- A and C are measured and replayed on the same days: no hold-out.
- Scrolls' A is the unsteady one (40 in the first half, 8 in the second).
- The replay stops at 11-27: later days lack their thin equipment offers, so trips a day would read low.
- Raw: `half_life_n_raw.txt`, `a_from_data_all_raw.txt`, `market_tts_all_raw.txt`, `tts_blend_all_raw.txt`, `refit_all_a25_raw.txt`. The 14-day sale-time files are kept as `*_14d.json`.

## 0b. Before that: A measured straight from the data, then C fitted (2026-12-01 night; the owner has not picked a set yet)

A no longer comes out of the replay. N / (N + A) is read as "the share of the fair price a unit with N recent sales brings back":

1. Every offer at or under 0.80 x fair in the 14 days. What came back = what the unit resold for later (never over fair), over the fair at the offer; never resold = 0.
2. A = the one number for which N / (N + A) follows that share by N (least squares, each lot weighted by its mesos). `a_from_data.py`, 4 seconds, no replay.
3. C per kind and scenario as before (the replay with the 50/50 sale time, fewest trips keeping 95%), A held. `A_GIVEN=scrolls,NX,Etc,equipment ... refit_proposal.py`, 10 seconds.

Two ways to read "what came back":

| Kind | A, on the average | A, what 3 buys in 4 at least bring back |
|---|---|---|
| Stat scrolls | 6 | 30 |
| NX | 2.5 | 5 |
| Etc | 2 | 2 (too few offers to tell: 95, all at N over 200, where A hardly matters) |
| Equipment | 1 | 2.5 |

| | C scrolls / NX / Etc / equipment | Trips a day | Spent | Gained | Still unsold |
|---|---|---|---|---|---|
| Average A, one account | 3,000 / 2,000 / 1,000 / 10,000 | 64 | 45.74M | +37.79M | 0.32M |
| Average A, two accounts | 2,000 / 500 / 1,000 / 3,000 | 108 | 58.40M | +42.81M | 0.34M |
| 3-in-4 A, one account | 2,000 / 1,000 / 250 / 5,000 | 67 | 35.26M | +35.43M | 0.00M |
| 3-in-4 A, two accounts | 1,000 / 250 / 1,000 / 750 | 139 | 44.14M | +40.34M | 0.00M |
| Replay-fitted A (section 2), one / two | | 58 / 89 | 58.90M / 69.68M | +38.50M / +42.97M | 0.35M / 0.34M |
| Live, one / two | | 58 / 58 | 55.78M | +28.68M / +29.65M | 0.92M / 0.00M |

- Equipment's share by N: 21% at N under 1 (42% never resold), 62% at 1-2, 76% at 2-3, 80% at 3-5, 75% at 5-8, 85% at 8-12, 86% at 12-25, 93% at 25-50, 97% over 50. One A does not follow it everywhere: A 1 fits N under 5, A 2 fits N 5 to 50.
- Etc's C is flat from 0 to 1,000 (2.4 to 3.1 buys a day): the two-account 1,000 over one account's 250 in the 3-in-4 set is that, not a finding.
- The A's above are from all the data there is (scrolls from 11-11, NX 11-12, Etc 11-15, equipment 11-15 to 11-27), not 14 days. Fitted lot by lot instead of by N group, the 25th percentile is scrolls 40, NX 5, Etc 4, equipment 2.5 (C not refitted for 40 and 4). By halves of the period (average, 25th): scrolls 8, 40 then 0, 15; NX 2.5, 5 then 3, 5; equipment 0.75, 2.5 then 1, 3.
- A measured on the days the C replay also uses: no hold-out. Raw: `a_from_data_raw.txt`, `a_plot.json`, `refit_a_given_avg_raw.txt`, `refit_a_given_low_raw.txt`.

## 1. Selling

List at 0.99 x fair, rounded down to 3 digits, the rest 9s (`buy_rule.LIST_AT = 0.99`, commit 5a17632, branch `list-at-1pct`).

## 2. Buying

Buy a lot of u units at price p each when

    u x (0.80 x fair x N / (N + A) - p) >= C

- fair: the trigger's fair (a new NX item's cut kept). Equipment: the lower of its list fair and the cheapest unsold copy.
- N: the item's recent sales, each weighing half as much every 4 days. Equipment: sales of identical copies, 3 or more as today.
- A and C per kind, nothing else. No S-curve, no least fair, no floor on A or C.

| Kind | A (one account and two) | C, one account | C, two accounts |
|---|---|---|---|
| Stat scrolls | 8 | 4,000 | 3,000 |
| NX | 0 | 1,000 | 500 |
| Etc | 0 | 1,500 | 1,500 |
| Equipment | 1 | 10,000 | 3,000 |

How the stores run:
- One account: one store of 18 slots; each buy closes it about 79 s.
- Two accounts: both stores stay open (36 slots). The account holding fewer items makes each buy trip (its store closes about 79 s) and keeps what it buys; each sells its own.
- A store holding more than 18 items lists the ones that earn the most per hour on the shelf first; the rest wait.

## 3. How each refit gets there (about three minutes)

1. Pull the data (`deploy/fetch_central.py --delta`), lean refresh, `lean_offers.py`: every offer at or under 0.80 x fair, with its fair and N.
2. Take the last 14 days that can be fully played out (a lot needs up to 4 days after it).
3. Judge each lot: a unit resells at 0.97 x the store price of the lower of fair and the middle of the item's sales in the next 24 hours. Equipment: the middle of the next identical sales; none seen, the price is lost.
4. Estimate the sale time by kind and N, from the last 14 days, meso-weighted (`market_tts.py`, `tts_blend.py`):
   - The market: rows at 0.97-0.99 of fair at their shop's first reading, found sold or not; the shop opened at an unknown moment of the gap since the room's previous completed crawl.
   - Ours: our own lots, hours with the store open from the buy to the sale (lots not sold: longer than held).
   - The estimate: the 50/50 of the two curves (averaged on the log scale).

   | Kind | The market | Ours | The estimate (middle hours to sell) |
   |---|---|---|---|
   | Stat scrolls | 369 x N^-0.89 | 7.0 x N^-0.32 | 50.8 x N^-0.60 |
   | NX | 231 x N^-0.80 | 0.24 x N^+0.20 | 7.5 x N^-0.30 |
   | Etc | 635 x N^-1.05 | 1,570 x N^-1.05 | 998 x N^-1.05 |
   | Equipment | 55 x N^-0.60 | 7.3 x N^-0.42 | 20.0 x N^-0.51 |
5. Replay the store (`tabs_basic.py`, TWO=both, LIST_ORDER=value) as described in section 2. Each lot's wait is drawn from the estimate's spread around the middle for its kind and N (shapes 0.82 scrolls, 0.59 NX, 0.74 Etc, 0.64 equipment), so some lots take far longer than the middle; an item's lots, and equipment copies of one identical group, sell one after the other. The replay's mechanics are matched once to our real lots on our own curve; the estimate then runs through the same mechanics. A lot's profit counts when it sells; what is still unsold 3 days after the window counts as lost at cost.
6. Score every (A, C) of each kind once (16 x 19 pairs): its trips, and what it gains in that replay with the other three kinds buying as live does (`ac_table_1.csv`, `ac_table_2.csv`).
7. One A per kind for one account and for two: the A with the most gained - L x trips summed over the two scenarios (each with its best C).
8. C per scenario: for each L (what a trip must earn at least) take each kind's C with the most gained - L x trips, and replay the four kinds together. Of those picks, take the one with the fewest buy trips that still gains 95% of the most any pick gains.

    FW=<fair_web> ... python market_tts.py <repo> <lots> <equipment rows> <lean state>
    FW=<fair_web> PICK="blend 50% ours" ... python tts_blend.py <repo> <lots> <equipment rows> <lean state>
    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 python refit_proposal.py <repo> <lots> <equipment rows> <lean state>      (the selling logic above and sale_time.json are its defaults)

## 4. Result against live (lots of 11-13 to 11-27, 12,868 offers)

| | Trips a day | Spent | Gained | Gained a day | Still unsold | Bag slots per account, average / peak |
|---|---|---|---|---|---|---|
| One account | 58 | 58.90M | +38.50M | 2.75M | 0.35M | 30 / 70 |
| One account, live | 58 | 55.78M | +28.68M | 2.05M | 0.92M | 14 / 49 |
| Two accounts | 89 | 69.68M | +42.97M | 3.07M | 0.34M | 18 / 49 |
| Two accounts, live | 58 | 55.78M | +29.65M | 2.12M | 0.00M | 6 / 26 |

The most any pick gains: 39.09M with one account, 44.47M with two.

| One account, by kind | A / C | Buys a day | Spent | Profit |
|---|---|---|---|---|
| Stat scrolls | 8 / 4,000 | 19.6 | 11.77M | +12.10M |
| NX | 0 / 1,000 | 21.9 | 29.09M | +8.67M |
| Etc | 0 / 1,500 | 2.2 | 3.36M | +0.84M |
| Equipment | 1 / 10,000 | 13.9 | 14.68M | +17.06M |

| Two accounts, by kind | A / C | Buys a day | Spent | Profit |
|---|---|---|---|---|
| Stat scrolls | 8 / 3,000 | 33.6 | 14.30M | +13.18M |
| NX | 0 / 500 | 24.5 | 31.49M | +8.96M |
| Etc | 0 / 1,500 | 2.2 | 3.36M | +0.84M |
| Equipment | 1 / 3,000 | 29.1 | 20.54M | +20.19M |

Bag slots by tab, average / peak. One account: equip 14 / 32, use 4 / 22, etc 1 / 3, deco 12 / 28, cash 0 / 3. Two accounts, each: equip 11 / 27, use 2 / 18, etc 0 / 2, deco 4 / 19, cash 0 / 2.

How much each A loses against the best (gained - L x trips, the two scenarios summed):

| Kind | A 0 | A 1 | A 2 | A 3 | A 4 | A 5 | A 8 | A 10 |
|---|---|---|---|---|---|---|---|---|
| Stat scrolls | -1.46M | -1.28M | -1.08M | -1.07M | -1.13M | -0.36M | best | -0.20M |
| NX | best | -0.13M | -0.64M | -0.79M | -1.12M | -1.34M | -1.93M | -3.48M |
| Etc | best | -0.04M | -0.60M | -0.60M | -0.61M | -0.62M | -0.69M | -0.70M |
| Equipment | -0.67M | best | -1.88M | -4.31M | -5.59M | -8.15M | -11.36M | -12.52M |

Equipment sold as the market's curve alone says (three times slower): A still 1 (A 2 -1.38M, A 0 -3.09M); C 16,000 with one account and 8,000 with two.

Two-account setups compared (A held at 8, 2, 0, 2; C by the 95% rule; every lot waiting the middle hours, before the spread was added):

| Setup | Which items take the slots | Trips a day | Gained | Bag slots, average / peak |
|---|---|---|---|---|
| One buys, one sells, in turns | Slowest first | 70 | +38.77M | 36 / 156 |
| One buys, one sells, in turns | Most profit per hour first | 61 | +37.07M | 15 / 66 |
| Both stores open | Slowest first | 129 | +43.91M | 65 / 160 |
| Both stores open | Most profit per hour first | 120 | +43.41M | 28 / 86 |
| One account | Most profit per hour first | 66 | +38.25M | 32 / 106 |

## 5. What to know

- Sale time only costs through the 18 slots and the 3-day cutoff: a slow lot that still sells and crowds nothing out costs nothing. Mesos tied up are not charged. What is still unsold 3 days after the window counts as lost at cost; counted as nothing instead, the fit hoards (21.5M unsold, 300 bag slots at the peak, equipment's A 0).
- With one buying and one selling in turns, a second account adds almost nothing (38.8M against 38.3M for one account): what the buyer buys waits in its bag until the two change over. With both stores open it adds about 7M, and C is lower than one account's in every kind.
- Listing the slowest items first gains about 0.5M more than the most profit per hour first, but holds twice the bag slots.
- Equipment's A is 1; A 2 costs 1.9M over the two scenarios. What protects equipment in the fit is C (the margin a copy must show), not a larger A.
- A lot's wait is one draw from the spread: the picks move a little with the draw.
- Under the 50/50 estimate our own lots replay at about twice the hours they really took this week (scrolls 2.85 h against 1.42, NX 4.69 against 2.21, equipment 11.6 against 4.6). That is the point of leaning on the market, and it is why this version gains less than the ones fitted to our week.
- Neither source is firm. Ours: one week, at night, the items live's rule chose. The market's curve moves from one week to the next (scrolls 2.7 h then 1.0 h at N 300; equipment 31 h then 7 h at N 10): crawls went from about 6,000 to 40,000 a day on 11-27, and a shop's age is harder to bound when a room is read that often.
- Tested on lots the fit never saw (an N range or items left out), the 50/50 and the 75/25 came out best; fitted and tested within our own week, ours alone did.
- The lots' window still ends 11-27: a lot needs up to 4 days after it, and the equipment rows (`rows_all.pkl`, rebuilt by hand) end 11-30.
- The pairs near the 95% line move between versions; the gained curve is flat around it.
- Etc: 18 lots of ours from one night.

Raw output: `refit_trips_raw.txt`, `tts_blend_raw.txt`, `market_tts_raw.txt`, `speed_fit_raw.txt`. Working notes: `REPORT.md`.
