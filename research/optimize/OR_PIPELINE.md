# The buy / sell / shop research pipeline (operations research)

Built 2026-10-16 with the owner, to be re-run as data grows: it re-derives the buy factor b, the sell factor s and the
scraper/shop split from market data under the live fair (fair_simple, OWNER_DECISIONS 26). The exact LP and where
each number comes from: **LP_MODEL.md**. The earlier simulation design and its known weaknesses:
BACKTEST_PROPOSAL.md (its deal supply from sales was wrong: see "Lessons" below).

## What the numbers mean

- **b:** buy when price ≤ b × fair. No fee on buying. Capped at 0.80 (owner rule).
- **s:** list at s × fair × the room's location factor; we receive 97% of that (the store's 3% fee is charged in the
  LP's objective, not folded into s).
- **Margin per unit:** s × location × 0.97 − b, in fairs.

## Re-running (from the repo root, research packages)

```
.venv-research/Scripts/python.exe research/optimize/bt_prep.py                    # 1. sales + hourly fair grid      -> bt_inputs.pkl
.venv-research/Scripts/python.exe research/optimize/bt_sightings.py               # 2. deal supply from the quotes   -> bt_sightings.pkl
.venv-research/Scripts/python.exe research/optimize/bt_liq.py --mode corrected    # 3. selling speed by price/fair   -> bt_liq_corrected.json
.venv-research/Scripts/python.exe research/optimize/or_run.py                     # 4. the LP: the comparison table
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

## Result on 2026-10-16 (8.9 days of data, M 5M, open 90%)

| Setup | Model profit | Split | NX s/b by fair <25k · 25–60k · 60–150k · 150k+ | Scroll s/b, same bands |
|---|---|---|---|---|
| Flexible shops, no search cost | 68.8k/h | 1.46 scrapers / 1.54 shops | 0.78/0.57 · 0.86/0.66 · 0.91/0.73 · 0.98/0.80 | 0.78/0.45 · 0.90/0.61 · 1.02/0.77 · 1.12/0.80 |
| Exactly 1 shop (owner's preference) | 65.0k/h | 2 / 1 | 0.71/0.50 · 0.78/0.59 · 0.86/0.68 · 0.95/0.78 | 0.68/0.36 · 0.80/0.52 · 0.94/0.70 · 1.05/0.80 |

- One shop costs about 5% against flexible shops with no search cost, and 2–3% once searching for spots is counted.
- Spending was 133–138k/h, about 94k per scraper-hour: close to the 88k our real buyers spent per cash-ok hour.
  That was only a check; nothing was calibrated to our records.
- Mesos stop mattering around 1.5–2M of trading capital. The rest is excess: see the wealth layer (`HOLD`).
- Not modelled yet: the handovers that move the one shop spot between accounts (mesos are never traded), about
  15 min of store downtime each. Use `--open 0.85` as a stand-in.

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

- Check that the cheap sightings' prices were verified (a misread price is a fake deal).
- The scroll holding rule (a stack holds STACK_H hours of its sales) makes faster selling hold more mesos, which is
  wrong.
- The demand cap undercounts in hours with fewer scrapers.
- The simulator (`bt_sim.py`) still uses sales-based deals: switch it to the sightings before re-validating.
- A risk-aware (quadratic) version of the wealth layer.
