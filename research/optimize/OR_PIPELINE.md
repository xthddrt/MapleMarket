# The buy / sell / shop research pipeline (operations research)


> **The website's Factors tab** (https://maplestory-market.com/factors) is made by ONE command, which re-runs
> everything (inputs, π re-derived, the simple LP, the smooth factors, every item's factors) and pushes it:
> `.venv-research/Scripts/python.exe research/optimize/refresh_factors.py --push` (`--pi 0.08` pins π;
> `--skip-inputs` reuses steps 1–3). Page: review/factors.html; data: central/factors_web/factors.json.

> **Simple, general version: SIMPLE_LP.md / or_simple.py** (2026-10-16): five inputs, one LP. Within 0.02
> (list) and 0.04 (buy) of the full model below on today's data. It also holds the audit of every piece.

Built 2026-10-16 with the owner, to be re-run as data grows: it re-derives the buy factor b, the sell factor s and the
scraper/shop split from market data under the live fair (fair_simple, OWNER_DECISIONS 26). The exact LP and where
each number comes from: **LP_MODEL.md**. The earlier simulation design and its known weaknesses:
BACKTEST_PROPOSAL.md (its deal supply from sales was wrong: see "Lessons" below).

## What the numbers mean

- **b:** buy when price ≤ b × fair. No fee on buying. Capped at 0.80 (owner rule).
- **r:** list price ÷ fair, the LP's decision. Live, the store lists at s × fair × the room's location factor, so
  **s = r ÷ the room's factor** (Thrifty's ch6 r1 is 1.0266, so s = r ÷ 1.03). We receive 97% of the list price: the
  3% fee is charged in the LP's objective, not in r or s.
- **Margin per unit:** r × 0.97 − b, in fairs.

## Re-running (from the repo root, research packages)

```
.venv-research/Scripts/python.exe research/optimize/bt_prep.py                    # 1. sales + hourly fair grid      -> bt_inputs.pkl
.venv-research/Scripts/python.exe research/optimize/bt_sightings.py               # 2. deal supply from the quotes   -> bt_sightings.pkl
.venv-research/Scripts/python.exe research/optimize/bt_liq.py --mode corrected --from-hour 48 --bands   # 3. selling speed per fair band -> bt_liq_corrected_from48_bands.json
.venv-research/Scripts/python.exe research/optimize/bt_item_speed.py               # (check) pooled vs per-item speed on held-out hours
.venv-research/Scripts/python.exe research/optimize/or_run.py                     # 4. the LP: the comparison table
.venv-research/Scripts/python.exe research/optimize/or_gradient.py                # 5. THE GRID: r and b in 21 fair buckets, 5k-3M (one shop)
```

- Steps 1–3 read `central/research.db` (read only) through the fair harness. Each takes about 1–5 min; the event
  cache rebuilds itself when the database is newer.
- Step 4 takes seconds. Options: `--M` (mesos), `--open` (store open share), `--hours a:b` (a window of the data).
- The `.pkl` and `.json` outputs are git-ignored: re-make them on the PC that runs this.

**Knobs in `or_lp.py`** (all adjustable):
- `SHOP_MAX` (1 = one permanent shop); `SEARCH_H` / `EPISODE_H` (the spot search for shops beyond the first);
- `OPEN`; `CAP`; `STACK_H` (units a scroll listing holds); `WORK_H` (mesos in transit);
- `R_GRID` (list prices tried); `B_STEP` (deal bins);
- `HOLD` (the wealth layer: excess mesos into the held NX items; `HOLD['on'] = True` and pass `hold_ids`).

**Checks:**
- `or_validate.py` (the LP's rule in the hourly simulator, rolling folds, warm start; the simulator still has the old
  sales-based deals);
- `../scrolls/wf_fairvariants.py` (fair's accuracy against the next sale).

## Result on 2026-10-16, after the line-by-line audit (hours 48–213, M 5M, open 90%)

| Setup | Model profit | Split | NX r/b by fair <25k · 25–60k · 60–150k · 150k+ | Scroll r/b, same bands |
|---|---|---|---|---|
| Flexible shops, no search cost | 61.6k/h | 1.33 scrapers / 1.67 shops | 0.78/0.59 · 0.84/0.67 · 0.90/0.74 · 0.94/0.80 | 0.76/0.44 · 0.89/0.62 · 1.01/0.78 · 1.10/0.80 |
| **Exactly 1 shop (owner's preference)** | **56.4k/h** | 2 / 1 | **0.70/0.52 · 0.77/0.60 · 0.84/0.68 · 0.90/0.75** | **0.67/0.38 · 0.78/0.52 · 0.92/0.70 · 1.03/0.80** |

- r is the list price ÷ fair (live s = r ÷ the room's factor). b is the buy price ÷ fair, capped at 0.80.
- One shop costs about 8% against flexible shops with no search cost, and 4–6% against flexible shops that spend
  1 hour searching per 3–6 hour stint. Searches of over an hour in busy times, and failed searches, aren't counted.
- Spending was 105k/h with 1 shop, about 53k per scraper-hour.

**The grid** (`or_gradient.py`; `or_gradient.json`).

**Objective: total profit = realized + unrealized** (owner, 2026-10-16), with held stock at a **realistic liquidation
value** (owner's option 2):
- Held stock is worth what the market would pay to absorb it, sold by **the same single shop** (it takes the shop's
  slot-hours) to **the same buyers** as the live stock (it counts in the item's demand rows).
- Purchases are paid from sales (unrealized profit buys nothing).
- No slot headroom (the owner doesn't mind items never listed) and no capital charge (held stock is valued, not idle).
- No owner trade rules (no 0.80 cap, no 0.35 floor, the held NX traded); one shop.

Result: total profit 95.0k/h, against 85.4k/h realized-only on the same settings. Valued realistically, the model holds
almost nothing (about 0.04 units/h, an expensive item sold patiently to high-paying buyers). Valuing held stock at fair
gave 125–143k/h, but on a pile growing about 13M a week that one shop could never sell: paper profit.

| Fair bucket | NX r | NX b | NX items | Scroll r | Scroll b | Scroll items |
|---|---|---|---|---|---|---|
| 15k–20k | 0.625 | 0.444 | 21 | 0.525 | 0.177 | 1 |
| 20k–30k | 0.642 | 0.462 | 6 | 0.575 | 0.276 | 3 |
| 30k–40k | 0.683 | 0.486 | 2 | 0.638 | 0.394 | 6 |
| 40k–50k | 0.737 | 0.565 | 3 | 0.862 | 0.577 | 2 |
| 50k–65k | 0.750 | 0.600 | 3 | 0.900 | 0.632 | 3 |
| 65k–80k | 0.750 | 0.584 | 2 | 0.900 | 0.652 | 6 |
| 80k–100k | 0.770 | 0.605 | 3 | 0.897 | 0.666 | 7 |
| 100k–130k | 0.850 | 0.677 | 2 | 0.875 | 0.681 | 2 |
| 130k–170k | 0.892 | 0.724 | 2 | 0.950 | 0.717 | 1 |
| 170k–220k | 0.850 | 0.725 | 2 | 0.940 | 0.730 | 5 |
| 220k–300k | 0.875 | 0.740 | 2 | 0.903 | 0.738 | 4 |
| 300k–400k | – | – | 0 | 0.900 | 0.744 | 1 |
| 400k–550k | 0.961 | 0.795 | 2 | – | – | 0 |
| 550k–750k | 1.000 | 0.828 | 1 | – | – | 0 |
| 750k–1M | 1.000 | 0.838 | 1 | – | – | 0 |
| 1M–1.5M | 1.037 | 0.861 | 1 | | | |
| 2M–3M | 1.100 | 0.909 | 1 | | | |

**Knobs** (all in `or_lp.py`):
- `MTM` (total profit) with `MARK_MODE` `'liquidation'` / `'flat'` (MARK x fair).
- `LIQ_SHARED` (the pile shares the shop and the buyers); with it False, `LIQ_SHARE` / `LIQ_RATIO` / `LIQ_SHOPS` give the
  sell-off its own shop.
- `SLOT_UTIL`; `RHO_H`; `OWNER_RULES`.

**Scroll stacks and per-item inputs** (owner, 2026-10-16):

- **How the LP sells a listing.** A listing (a scroll stack of up to 100 units, or one NX piece) sells at the per-listing
  speed for its price/fair, at most what it holds.
- **Stack size.** A stack holds at most min(100, the item's 24-hour market volume).
- **The owner's liquidity rule.** Our sales of an item never exceed the market's buyers of that item at or above our
  price (the demand cap): at most 1x its usual volume. Held stock shares those same buyers.
- **Pooled or per item?** Tested on held-out hours (`bt_item_speed.py`: fit on hours 48–130, predict 130–213, Poisson
  deviance, lower = better):
  - pooled per-listing speed: **30,810** (best);
  - partially pooled mix (empirical Bayes): 32,752;
  - each item's own speed: 38,552 (worst).

  So per-listing speed is pooled (`SPEED 'pooled'`). An item's popularity lives in its total volume (its own 7-day
  count, in the demand cap), not in per-listing speed: popular items draw more competing listings.
- **The demand cap's price profile** (sparse for thin items) is partially pooled with its kind and fair band
  (`DEM_POOL_B` 10 sales).
- **Deal supply** stays the item's own counted sightings (data, not an estimate).
- **Why cheap scrolls aren't bought with one shop.** They sell about 0.2–0.4 units per listing-hour, even at half fair,
  so a unit takes 3–5 slot-hours. That costs more than the item is worth when a slot-hour earns about 3k elsewhere.
  More shops (cheaper slot-hours) would bring them back.

**On ranking the listings:** the bot's "most valuable listings first" is kept. On the LP's items it orders listings
almost exactly like profit per slot-hour, the theoretically right rule (rank correlation 0.94; dearer listings also earn
more per slot-hour: about 2.1k under 25k fair, about 3.5k over 400k). The ranking decides who waits, not what sells.

**Grid fixes, 2026-10-16:**

- **Selling speed per fair band** (`--bands`): 10 bands per kind, each its own curve, interpolated between bands.
  The single curve made scrolls over 250k sell 2–3x too fast above fair (raw 0.016 against 0.046 units per
  listing-hour at 1.0–1.1 x fair); the banded curve matches the raw rates near and above fair in every band.
- **A capital charge** (`RHO_H` 0.1%/h on mesos tied up in trading stock): spare mesos earn about 0.06–0.37%/h in the
  held NX (the wealth layer), so slow stock isn't free. Without it, NX at 2M+ listed at 1.24 x fair.

**What the audit fixed** (each checked in the data first):

1. **Held items were traded.** The 9 held NX were only left out when the wealth layer was on, and 3 of the top 5
   earners were held items. They are now always excluded (owner rule), which cut model profit by about 23%.
2. **The steady window.** On days 0–1 the median sale was 6–11% above fair (fair lagged a fast-rising market) and
   there were few scans. Deals, demand, selling speed (`--from-hour 48`) and the scraper curve now use hours 48 on.
3. **Our own shops' listings are never deals** (`bt_sightings.OURS`).
4. **An NX listing sells at most 1 unit an hour** (`NX_MAX_RATE`): the fitted rate reached about 1.07 at 0.6 x fair.
5. **Deal prices** are the class's real unit-weighted price/fair, not the bin's midpoint.
6. **Reporting:** r instead of s, so the room's location factor is applied per store, not as an assumed 0.97.

**Checked and found sound:**
- Misread prices: only 54 of 3.0M readings are unverified; the 41 sightings under 0.2 x fair are verified, real
  fat-finger listings.
- The scroll holding rule (it follows Little's law).
- The shop cap and search cost rows, the slots (exactly full), flow balance, the concave scraper curve, and the buy
  rule from the duals (each sits just above the highest deal class bought).

## Lessons (don't repeat these)

1. **Deal supply comes from the quotes, not the sales.** A deal is a listing our scrapers SAW at a price. 56% of
   sales (90–98% of cheap NX) sold before anyone saw them; counting them inflated profit 2.5x and made the model dump
   stock (sell factors around 0.6–0.7).
2. **More scrapers see more, with diminishing returns, and this is measured** from `scans.machine`: about 15.7 /
   27.2 / 34.7 cheap sightings an hour with 1 / 2 / 3 machines.
3. **Selling speed:** count the unseen hours of first-sight listings (`--mode corrected`), or cheap listings look
   faster than they are.
4. **Don't calibrate to our own buy or sell records,** which reflect the old fair and old rules.
5. **Score simulations with care.** A short window from a big stock rewards dumping; valuing stock at fair rewards
   hoarding. The steady-state LP avoids both.

## Open items

- The demand cap undercounts in hours with fewer scrapers.
- The simulator (`bt_sim.py`) still uses sales-based deals: switch it to the sightings before re-validating.
- A risk-aware (quadratic) version of the wealth layer.
