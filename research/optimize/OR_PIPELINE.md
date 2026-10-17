# The buy / sell / shop research pipeline (operations research)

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
.venv-research/Scripts/python.exe research/optimize/bt_liq.py --mode corrected --from-hour 48   # 3. selling speed -> bt_liq_corrected_from48.json
.venv-research/Scripts/python.exe research/optimize/or_run.py                     # 4. the LP: the comparison table
.venv-research/Scripts/python.exe research/optimize/or_gradient.py                # 5. smooth r(fair) and b(fair) curves (one shop)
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

**As smooth curves** (`or_gradient.py`, one shop; x = log10(fair / 50,000); fair clamped to the range of the items the
LP trades, NX 17k–254k and scrolls 15k–310k):

- NX: r = 0.787 + 0.198x; b = clip(0.618 + 0.235x, 0.35, 0.80). Weighted R² 0.99.
- Scroll: r = 0.846 + 0.391x − 0.164x²; b = clip(0.616 + 0.512x − 0.354x², 0.35, 0.80). Weighted R² 0.99 / 1.00.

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
