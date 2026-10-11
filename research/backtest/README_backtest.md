# Market-maker backtest: how to run it and what comes out

This implements `SPEC.md` as changed by `SPEC_v2.md` and the owner's decisions of 2026-10-10 (**v2**). It is
research only and opens `central/research.db` read-only (`?mode=ro`). All times are julian days. The v2 rules,
outputs and interpretations come first. The SPEC v1 documentation further down still applies wherever v2 doesn't
change it. Every change is in the **Changelog** at the end.

## v2 headline (default run: fair_v3, volume_depth buy rule, a = 1, b = 1, vol_frac = 0.10, market-wide selling)

| group | items traded | buys | units bought / sold | realized | net (spec mark) | leftover cost |
|---|---|---|---|---|---|---|
| **all (headline)** | 106 | 214 | 732 / 283 (39%) | **367,557** | 449,469 | 825,099 |
| Etc | 10 | 33 | 450 / 105 | 28,083 | 31,705 | 106,877 |
| Use | 16 | 30 | 131 / 114 | 120,908 | 132,311 | 151,745 |
| Setup | 0 | 0 | 0 | 0 | 0 | 0 |
| Cash/NX | 32 | 58 | 58 / 34 | 163,035 | 179,797 | 184,289 |
| Equip | 48 | 93 | 93 / 30 | 55,531 | 105,656 | 382,188 |

Buy rules compared (fair_v3, 'all'; `outputs/variants.csv`, sell-through from `outputs/sellthrough_by_rule.csv`):

| run | buys | units bought / sold | realized | net | leftover cost | sold within 2 / 4 / 6 h (KM) |
|---|---|---|---|---|---|---|
| **volume_depth (default)** | 214 | 732 / 283 | 367,557 | 449,469 | 825,099 | 38% / 75% / 84% |
| next_best (b = 0.5, the previous default) | 96 | 249 / 197 | 224,094 | 269,058 | 279,348 | 54% / 82% / 88% |
| threshold_only (b = 0.5, the v1 buy rule) | 1,715 | 35,998 / 22,954 | 1,424,727 | 1,741,112 | 3,382,269 | 35% / 69% / 81% |
| next_best (b = 1) | 96 | 249 / 196 | 213,271 | 262,751 | 291,348 | |
| threshold_only (b = 1) | 1,715 | 35,998 / 22,952 | 1,410,390 | 1,730,830 | 3,402,046 | |
| volume_depth, vol_frac 0.05 / 0.20 / 0.30 | 147 / 395 / 563 | 309 / 1,279 / 4,182 bought | 261,039 / 327,950 / 232,850 | 323,249 / 560,331 / 606,649 | 560,235 / 2,169,820 / 3,103,602 | |
| volume_depth, vol_frac 0 (check) | 96 | 249 / 196 | 213,271 | 262,751 | 291,348 | |

Sell-through by 2 h buy bucket, 'all' groups, default (% of units sold: by T_END / within 2, 4, 6 h of the buy;
empty = that horizon does not fit in the window):

| buy bucket | lots | units | by end | 2 h | 4 h | 6 h | lots with any sale |
|---|---|---|---|---|---|---|---|
| 0-2 h | 39 | 80 | 91% | 8% | 84% | 89% | 82% |
| 2-4 h | 28 | 127 | 96% | 81% | 90% | 91% | 82% |
| 4-6 h | 27 | 36 | 86% | 3% | 50% | 75% | 81% |
| 6-8 h | 4 | 4 | 75% | 0% | 50% | | 75% |
| 8-10 h | 54 | 120 | 24% | 16% | | | 20% |
| 10-12 h | 62 | 365 | 7% | | | | 2% |
| all | 214 | 732 | 39% | 35% | 81% | 88% | 43% |

- **What the volume_depth rule does.** 2,966 quotes passed the price threshold. 2,739 were rejected because the
  depth quote Q* was at or below fair (at 2,487 scan instants), and 13 by the planned-ask test. 214 were
  bought. It buys more than next_best: an offer at or below fair may stay on the market, as long as it sits
  inside the V units assumed to sell anyway.
- **Most of the stock is bought late.** 116 of the 214 buys, and 485 of the 732 units, are in the last 4 h. The
  share of buys with another offer at or below fair rises from 21% (0-2 h) to 73% (10-12 h), and the units
  bought late have had little time to sell. So the overall 39% sell-through and the 825k left over mostly
  reflect when the buys happen. Of units bought in the first 6 h, 86-96% sold by T_END. buy_cutoff_3h_before_end
  realizes 352,816 with 124,020 left over.
- **vol_frac is not monotone.** Realized peaks near 0.10 (261k at 0.05, 368k at 0.10, 328k at 0.20, 233k at
  0.30); net keeps rising because more stock is marked. Realized is the firm number; net rests on the mark of
  the leftovers.
- **The grid** (a x b, volume_depth): a = 0.5 makes 738 buys and realizes 821,286 at b = 1. b barely matters at
  a >= 1, because the ask is mostly capped by Q* - 1.
- **Checks.** vol_frac = 0 reproduces next_best (b = 1) exactly, since Q* is then the next best offer.
  threshold_only and next_best at b = 0.5 reproduce the previous report's numbers exactly.
- **fair_v2 under volume_depth** (`fair_v2`, Equip unpriced): 98 buys, realized 288,770, net 325,038. With the
  blend for equipment: 202 buys, 356,850 / 460,799. The full output set with fair_v2 as the default is in
  `outputs_fair_v2/` (`run.py --fair v2 --out outputs_fair_v2`).
- Read realized as the firm number, as before. The net rests on marking 825k of leftovers, 382k of them equipment.
- fair_v3 is `research/fairprice/fair_v3.py` sha256 `dababf8d55e4` (15:38:39). fair_v2 in the comparison runs is
  sha256 `6827736aba2d` (15:45:58). That file changed twice during this work, and an earlier copy
  (`a7913b87c074`) gave the same totals. run_log.txt records the hashes of every run.
- SPEC v1 outputs (the old engine and old rules) are kept in `outputs_spec_v1/`.
- **Regression check:** the v1 rules on the v2 key (`spec_v1_rules`, b = 0.5) give 698,248 realized for Etc + Use +
  Cash/NX, the v1 engine's fungible 698,247. Only equipment moved (449k vs 265k), because the key is now the
  item_id.

## Code review fixes (v2.2, 2026-10-10; research/CODE_REVIEW.md items 1, 5, 6, 7, 10, 12, 15, 16, 22, 23)

What changed in the engine (engine.py), and what it does to the numbers. Numbers are on the 2026-10-10 17:32
snapshot (research.db), the same prepared data and the same fair_v3 object for "before" and "after".

- **Regression.** `engine.LEGACY` (fill_priority="fifo", list_min_s=0, scan_dedup=False) reproduces the engine
  before these fixes exactly (items, buys, fills, epochs, fair records, displaced sales, queue use) on 16 configs:
  the default, fill_A_any, C2_any x0.5, timing_certain, tape_plus_sofs_le3h, C2_chan, cap 100k, data lag 2 min,
  quote_book valid_until, next_best / threshold_only b = 0.5, fair blend, literal rule A, delay 0, and the Scalp
  pricing at b = 0.5 and 0.75. On research_s1.db the rebuilt prepared.pkl.s1 is identical to the old one, and the
  old engine and the new one (LEGACY or new defaults) give the same totals (211 buys, realized 357,909): the move
  from run_log.txt's 214 / 367,557 comes from fair_v3 / the harness having changed since, not from the engine.
- **fill="A_rank"** (review 1.1). At each listing / reprice epoch the engine counts k = the other sellers' live
  offers below our ask (the market-wide as-of book, our lifted lineages out: the book market_min uses; recorded as
  `k_cheaper` on epochs and fills). Every qualifying sale (sold / partial, price >= our ask, mid timing as before)
  gives a lot p(k) x the sale's units (expected units, capped by what the lot holds), p(k) from a per-sale capture
  table: `cfg["fill_table"]` = a path to research/optimize/fill_check.py's JSON, or that dict. fill_check.py fits
  it by maximum likelihood (single-unit listings with >= 1 qualifying sale: P(sold) = 1 - (1 - p)^n) on real
  listing intervals that END before its cutoff, with the same k (engine.K_DEF), and records the cutoff and the
  snapshot's fingerprint. `run()` refuses a table whose cutoff is after buy_start, or whose k was counted on
  another book. With a constant table (every p = 0.35), A_rank equals A_any x 0.35 exactly (asserted in run.py).
  - The committed k code reproduces the review's table (k on quote_events' valid_until, last 24 h, no cutoff):
    0.188 / 0.138 / 0.114 / 0.081 / 0.057 / 0.026 for k 0 / 1-2 / 3-4 / 5-9 / 10-19 / 20+.
  - The engine's book (valid_until_hard), intervals ending before T - 12 h (`fill_table_T-12h.json`):
    0.231 / 0.156 / 0.129 / 0.094 / 0.056 / 0.027. Out of sample (intervals after the cutoff), the engine's rule
    predicts 1.0x the units single-unit listings really sold (0.35: 2.8x), but 1.4x for multi-unit listings
    (2.5-2.8x at k 0-2; 0.35: 3.9x). Read A_rank stackable results as still optimistic.
  - Before T - 24 h there are only ~5,300 intervals (`fill_table_T-24h.json`, the cutoff a run buying from
    T - 1.0 needs): bins 3-4 and up rest on fewer than 100 intervals (listed in the table's `thin_bins`).
  - Effect, recent 12 h, Scalp pricing (threshold_only, ask_cap off, delay 0, cap 20k), realized: b = 0.5
    2,053,447 (A_any x 0.35) -> 649,726 (A_rank); b = 0.75 2,075,895 -> 578,561. Our ask has k = 0 in only
    1.5-3.3% of epochs (median k 20-27). Default config: C2_any 527,305, A_rank 421,792.
- **Cheapest ask first** (1.5, `fill_priority="ask"`, the default; "fifo" = before). A sale fills our qualifying
  lots in ask order (FIFO among equal asks). Inline assertion: no fill above a cheaper qualifying lot that still had
  units and could have taken more of the sale; run.py's `check_price_priority` re-checks it from the outputs of a
  recorded A_rank run. Effect, realized: default unchanged (527,305; 181 -> 180 fill rows), Scalp b = 0.5
  2,071,402 -> 2,053,317, A_any 770,714 -> 770,856, threshold_only b = 0.5 1,424,151 -> 1,409,822.
- **Double-counted sales by content** (1.7): `mm_paths.duplicate_sales(db, expect=2)` (the earliest of two sales
  with the same prev_listing_id is kept; the other must match it on item, quantity and price). research.db drops
  26087 / 26088 (Bronze Ore x10 @309, Topaz Ore x2 @349); the hardcoded 46676 / 46677 were a Battle Shield
  @15,999 and a Brown Doroness Robe @7,999 there. research_s1.db still drops 46676 / 46677. `DROP_SALES` is kept
  (computed by content) for the audit scripts.
- **sales_evidence.csv joined on (listing_id, scan_id)** (1.10), with item_id and unit price asserted equal on every
  match (49,096 of 49,096 sales). The file is rebuilt per snapshot by deepdive/sales_evidence/build_evidence.py
  (no seller column any more; on research_s1.db it reproduces the old file exactly).
- **Smaller fixes** (1.12, 2.11): a lot is listed at t_buy + max(delay, 1 s) (`list_min_s`), so a delay-0 epoch
  sees the scan just read (delay-0 default config realized 570,870 -> 572,810; Scalp b = 0.5 unchanged, its ask
  ignores the book); a buy decision drops from the as-of book the lineages read in the current scan
  (`scan_dedup`; no change in these runs); sofs_max_h is read from the config (tape_plus_sofs_le1h is a new
  variant); fair="literal" honours ask_cap=False.
- **No look-ahead, no silent empty window** (1.6, 2.10): `fair_t_fit` (default None = the module's default fit,
  T_END - 0.5) loads `FairModel.from_db(t_fit=...)` per (name, t_fit) (`engine.fair_model(name, t_fit)`,
  `engine.fair_cutoff`); `run()` refuses a fit cutoff after buy_start, a buy_start before the data's key_start
  (`load_data(key_start=...)` records it), and buy_end after `horizon_end`. A run that buys from T - 1.0 must pass
  `fair_t_fit=<its buy_start>` and `load_data(key_start=<its buy_start>)`. run.py's check_fair now refits a copy on
  the data before min(t, cutoff) for its truncation test (a fit that used later data fails it).
- **horizon_end** (default T_END): fills (sale seen_at), reprices and the end mark stop there, and the liquidity cap
  uses the 12 h before it, so a window can be scored on data up to its own end (variant first_6h_scored_at_6h).
- **Caches carry their snapshot** (2.3, 2.4): prepared.pkl (`prepared.pkl[.TAG][.lean]`) has a stamp
  (`<file>.stamp.json`: mm_paths.fingerprint of the snapshot + PREP_VERSION + the input files' identities); a
  cache whose stamp differs is rebuilt, one built from another snapshot file is refused (set MM_TAG or MM_WORK),
  and on load the quote table is re-checked against the snapshot's quote rows. quote_events.pkl lives at
  `quote_book.quote_events_path()` (MM_TAG suffix, as the harness reads it), is written atomically with a stamp,
  and the engine refuses one not stamped for its snapshot. Example: MM_DB=research_prev.db now stops with "built
  from research.db" (it used to run on the wrong data).

## Switching the fair model (one line)

`engine.DEFAULT["fair"] = "v3"` in engine.py (now the default), or per run `run.py --fair v2` /
`engine.run(data, dict(fair="v2"))`. The built-ins `"blend"` (SPEC v1) and `"literal"` (owner's mean/std) work the
same way. Any other object with `predict(key, times) -> (fair_log10, sigma_log10)` can be plugged in with
`engine.register_fair_model("name", obj)` and then `fair="name"`.

## Run

```
/Users/sallyliu/MapleMarket/.venv/bin/python /Users/sallyliu/MapleMarket/research/backtest/run.py
    [--no-cache]   rebuild cache/prepared.pkl from the database (about 15 s more)
    [--serial]     run the grid and variants in one process (default: a fork pool of 6)
    [--fair NAME]  the default run's fair price (v3 unless given; v2, blend, literal)
    [--out DIR]    output directory under research/backtest/ (default outputs)
```

A full run takes about 2 minutes: about 15-25 s to load from the cache, 5 s to load and warm the fair objects
(fair_v3 and fair_v2 are both loaded; whichever isn't the default becomes three extra variants), 5-25 s per
backtest run, then 16 grid runs and 26 variant runs in a fork pool. The run is deterministic: the default run is
repeated inside the variants pool, and `run.py` asserts that both give the same totals.

`cache/prepared.pkl` holds the raw joined frames, seller names included. It is a local cache: don't share it or
commit it. The v2 item key is applied after loading (`engine._rekey`), so the cache stays the v1 build. Nothing in
`outputs*/` contains a seller name.

## v2 rules (what changed from SPEC v1)

1. **Selling is market-wide** (owner: players check all channels and rooms). The default fill rule is C2_any:
   the tape is sold and partial sales of the key in any channel or room, and the queue ahead is other sellers'
   items at price_each <= our ask in the market-wide as-of book. The ask is
   `max(floor, min(fair * 10^(b sigma), market_min - 1))`, where market_min is the lowest other-seller quote
   market-wide in the as-of book (our lifted lineages and placeholders excluded). Lots are not tied to a
   channel: 92 of the 96 default fills came from a sale in another channel than the buy. Config `ask_scope`
   (auto / any / chan): auto takes the channel cap only under a `*_chan` fill rule, so `fill="C2_chan"`
   reproduces v1 selling.
2. **Equipment as a whole: key = item_id** for every item. Different stats are the same item for now. The v1
   stat-bucket key is kept as `key_v1` in the history files. One universe; excluded are Pet, rechargeables
   (item_id // 10000 in 207, 233) and rows without a category. Equipment read without stats (22 sales, 79
   quote observations) and scrolled equipment (38, 182) are now **in**, since stats don't matter for now.
   Results are reported by group (Etc, Use, Setup, Cash/NX = Cash items + NX equipment, Equip = regular
   equipment), and the headline 'all' includes everything. Fat-finger flags are recomputed on the item_id key
   (59 flags; non-equipment flags are identical to v1, and one equipment flag differs).
3. **Pluggable fair price** (see above). The buy check calls `predict(key, [t])` at the scan instant t, and the
   object uses only data known strictly before t. Each listing or reprice calls it at the epoch start, and the
   end mark calls it at T_END. With `data_lag_min` these times are t - lag. A key the object can't price (NaN)
   is not traded, or gets the v1 blend with `fair_fallback="blend"`. The K rule (>= 10 clean sales before t)
   stays the engine's own count on the item_id key.
4. **Next-best buy rule** (owner, superseded as the default by rule 6; now the variant `buy_rule="next_best"`;
   the v1 rule is `"threshold_only"`). At a
   scan instant, the key's liftable rows in that scan are swept cheapest first, taking every row with
   price_each <= fair * 10^(-a sigma) (rule 1). next_best is the lowest price_each among every other live offer
   once those rows are bought. That means the market-wide as-of book (other sellers' quotes, placeholders and
   our lifted lineages excluded, the swept lineages too) plus the other unsold liftable rows of the key in the
   scan being read. The sweep is bought only if next_best > fair (+inf with no other offer, which passes).
   Otherwise nothing of that key is bought at that instant. The spec's planned-ask test (0.97 x planned ask >
   price) is then applied to each swept row. If it rejects one, the whole sweep is dropped too, because buying
   the rest would leave that row, which is below fair, on the market (this happened once in the default run).
   Each buy row in trades_default.csv records `fair`, `next_best` and `sweep_rows`. run_log.txt counts quotes
   passing rule 1 (`thr_pass`), those rejected by rule 2 (`nb_rejected`) and those rejected by the planned-ask
   test (`planned_fail`).
5. **Sell-through reporting** (owner): `sellthrough_default.csv` and `time_to_sell_default.csv`, described below.
6. **Volume-depth rule** (owner, the default `buy_rule="volume_depth"`). The owner: "assume a certain number is
   guaranteed to sell no matter what based on historical volume, say minimum 10% of average volume... set the
   sell price to the lower of fair + 1 std or the quote that is the lowest after removing the minimum 10% volume
   of outstanding quotes. If that quote is still below fair, don't buy."
   - **V(key, t)** = vol_frac (0.10) x average units sold per 12 h. It uses ALL sales of the key known before t
     (seen_at < t; every kind and fat fingers included, recorded quantities): units in the trailing 24 h / 2.
     If the key's first known sale is less than 24 h before t, it uses the units since then x 12 h / the covered
     span, with the span at least 6 h (`vol_min_cover_h`). No known sale gives V = 0.
   - **Q\*** (depth quote): sort the offers by price_each. The offers are the market-wide as-of book (other
     sellers, placeholders and our lifted lineages excluded, the rows being bought removed) plus the scan's
     other unsold liftable rows. Walk up past the V cheapest units: Q\* is the price of the first row whose
     cumulative items exceed V, so a row only partly removed is still the level. V < 1 gives the cheapest
     offer; an exhausted book gives +inf.
   - **Buy** (sweep cheapest first within the scan): every row with price_each <= fair x 10^(-a sigma) is
     tentatively taken. Q\* is computed with those rows removed and must be > fair. Then
     planned_ask = min(fair x 10^(b sigma), Q\* - 1) must satisfy 0.97 x planned_ask > price_each. Rows that
     fail that test go back on the book and Q\* is recomputed (it can only fall), until every remaining row
     passes or Q\* <= fair. A partial sweep is allowed here, unlike next_best: a cheap row left on the
     market may sit inside the V units assumed to sell anyway.
   - **Sell**: at the listing and each reprice, ask = max(floor, min(fair x 10^(b sigma), Q\*_t - 1)), with V and
     Q\*_t recomputed at that instant from the book (our own units are never in the book). The fill model is
     unchanged (C2_any), so the queue ahead is the other sellers' units at or below our ask, at least the V depth.
   - Defaults a = 1, **b = 1** (owner: "1 std + fair"; next_best and v1 used 0.5), vol_frac = 0.10. Sensitivity:
     vol_frac 0.05, 0.20, 0.30, plus 0 (a check: it equals next_best at b = 1), and the a x b grid.
   - Buy rows and epochs record `V` (and `vol12h_avg` on buys) and `qstar`. run_log.txt counts the quotes passing
     the price threshold (`thr_pass`), those rejected because Q\* <= fair (`depth_rejected`, plus
     `depth_rejected_instants`), and those rejected by the planned-ask test (`planned_fail`), per group.

## v2 outputs (changes; the v1 descriptions further down still hold otherwise)

- Every file: `universe` is replaced by `group` (Etc, Use, Setup, Cash/NX, Equip). `key` is the item_id; read
  it as text.
- `grid.csv`, `variants.csv`: six rows per run (group = all, Etc, Use, Setup, Cash/NX, Equip). New columns:
  buy_rule, ask_scope, fair_fallback, thr_pass, nb_rejected, nb_rejected_instants, planned_fail,
  planned_sweep_rejected, unpriced_checks, keys_unpriced.
- `items_default.csv`: the same new counters per key. `net_mark_qall`, `net_mark_S` and `net_mark_blend` are
  always marked with the **v1 blend** formula (lifted quotes in, sales only, lifted quotes out). The spec mark
  `net` uses the run's own fair: fair_v3 at T_END, which sees the whole observed book.
- `trades_default.csv`: buy rows add `fair_src` (v3, or blend_fallback), `next_best`, `sweep_rows`, `ask_scope`.
  `scope_min` is renamed `market_min`.
- `epochs_default.csv`: adds `fair_src` and `scope`; `scope_min` is renamed `market_min`.
- `history_fair.csv.gz`: adds `fair_src`. For a fair object, S_log10 and Q_log10 are empty (the object doesn't
  expose them).
- `history_sales.csv.gz`, `history_quotes.csv.gz`: add `key_v1` (the old stat-bucket key) and `group`.
- **`sellthrough_default.csv`** has one row per (group, 2 h buy bucket) plus a bucket 'all'. Columns: lots,
  units_bought, cost_bought, units_sold_by_end, pct_units_sold_by_end, lots_any_sale, pct_lots_any_sale (a lot
  with at least one fill), and for h = 2, 4, 6: pct_units_sold_within_{h}h, within_{h}h_fits and
  units_basis_{h}h. "Sold within h" means the fill's credit time (the sale's seen_at) is at most h hours after
  the buy. A horizon is filled in only when bucket end + h <= 12 h (within_{h}h_fits = 1); otherwise it is
  empty, because part of the bucket couldn't be observed that long. The bucket 'all' row counts each horizon
  over the buckets where it fits (units_basis_{h}h).
- **`sellthrough_by_rule.csv`**, **`time_to_sell_by_rule.csv`**: the same two tables (column `run`) for the
  default, buy_next_best(b0.5) and buy_threshold_only(b0.5).
- trades_default.csv buy rows and epochs_default.csv also carry `V`, `qstar` (and `vol12h_avg` on buys). The
  totals carry depth_rejected and depth_rejected_instants.
- **`time_to_sell_default.csv`** is a Kaplan-Meier curve over units, per group and 'all', on a 0.25 h grid. A
  unit's time is fill credit - buy if it sold, else it is censored at T_END - buy. Columns:
  km_pct_sold = 100 (1 - S(t)), at_risk_units, sold_units_cum, censored_units_cum, units_total. Sales are
  counted before censorings at equal times.

## v2 interpretations

- V1. **A fair object can't know our trades.** fair_v3 (and v2) see the whole observed book, including quotes
  we lifted, and the later sales of a lineage we bought. This matches the v1 `q_keep_lifted` choice, so the v1
  self-impact on Q is gone from the fair price and the spec mark. market_min, the queue and next_best still
  exclude our lifts.
- V2. **next_best uses the liftable book.** Only readings that pass the liftable checks and aren't placeholders
  count: the same book as market_min (v1 interpretation 1). Rows of the scan being read that aren't liftable
  don't count.
- V3. **The sweep is per scan instant.** Rows read at that instant are swept together, and a lineage is bought
  at most once.
- V4. **Under the inventory cap** a row the cap stops is not treated as left over for rule (2). The cap variant
  equals the default here: the most capital held at once in one key is 68,999.
- V5. **The queue matters again under volume_depth.** The ask sits at Q\* - 1, behind at least V units of other
  sellers, and C2_any fills us only from sales beyond them. fill_A_any (no queue) realizes 442,526 against the
  default's 367,557. Under next_best (ask at market_min - 1) the queue was almost always zero. A_any (220,934)
  could then realize less than C2_any (224,094), because FIFO with no queue can hand a sale to an older lot
  already repriced down to its floor.
- V6. **'certain' timing** is again below the default under volume_depth (326,069). Under next_best it was
  slightly above (228,891 vs 224,094): assigning a sale to the epoch of its sold_after can put it in an earlier
  epoch with a higher ask.
- V7. **Data lag** (2 min) changes which instants pass the rule: 220 buys, realized 382,329. It isn't monotone
  in the lag.
- V8. **Q\* under fill_C2_chan uses the channel book** (ask_scope auto = chan). A channel book is thin, so Q\*
  passes far more often: 1,752 buys, 74,118 units bought, 5% sold. That variant is not comparable with the
  market-wide default.
- V9. **V counts every sale kind with its recorded quantity.** That includes first-sight sales whose quantity
  was assumed to be one bundle (a lower bound), so V may undercount. Fat fingers are included, as the owner
  asked for ALL sales.

## v2 known issues

- **fair_v3 inherits a small look-ahead in its book.** It reads quote_events' valid_until, which expires a
  shop found gone from the start of the crawl that missed it, at most 4.6 minutes before that's known (v1
  interpretation 3). The engine's own book uses the hard valid_until. fair_v2 has the same issue. run.py's
  truncation test (12 instants; predict on events truncated at t gives the same value) checks the object's
  causality as the harness defines "known". It doesn't check this crawl-finish detail.
- **fair_v2 can't price item_id equipment keys** (its equipment keys are stat buckets): 173 keys and 33,266
  checks are unpriced under fair_v2, so its Equip line is 0 unless `fair_fallback="blend"`.
- **Small samples, a few big lots.** 214 buys, of which 93 are one-unit equipment lots. Three 100-unit lots make
  up 300 of the 732 units: Iron Ore and Mithril Ore, bought in the last 2 h and mostly unsold, and Red Potion
  (bought at 10, fair 39, sold). The sell-through tables rest on these few lots.
- **Early buys carry the realized result; late buys carry the leftovers.** 94 of the 214 buys are in the first
  6 h. start_6h_into_window realizes only 30,391, mostly because later buys have little time left to sell. In
  the first 6 h about half the rooms hadn't been seen yet. A thinner book makes the depth test easier to pass
  than it would be live, which I have not measured: read the first-hours buys with that in mind.
- **V comes from observed sales**, which undercount true demand (relists clear sold rows; SPEC limits). The
  "guaranteed" V units are an owner assumption, not a measured fill rate.

---

# SPEC v1 reference (the v1 engine's results and documentation; still valid unless the v2 sections above say otherwise)

## v1 headline (default run, after fix round 1; outputs kept in `outputs_spec_v1/`)

| | fungible | equip |
|---|---|---|
| buys (items traded) | 1,350 (146) | 846 (158) |
| units bought / sold (sell-through) | 64,867 / 13,657 (21%) | 846 / 133 (16%) |
| **realized** (the firm number) | **698,247** | **264,687** |
| realized with 'certain' fill timing (lower bound) | 420,311 | 131,181 |
| net, spec mark | 1,124,643 | 499,569 |
| net, mark with our lifted quotes left in the T_END book | 962,125 | 343,623 |
| net, sales-only mark (S) | 721,808 | 422,612 |
| net, liquidity-capped mark | 1,000,931 | 459,073 |
| net, leftovers marked at min(mark, cost) | 478,340 | 129,111 |
| leftover cost at T_END | 4,916,951 | 3,593,259 |

Read **realized** as the result and the 'certain' timing run as its lower bound. Every net figure rests on
marking 4.9M (fungible) and 3.6M (equip) of unsold stock; see **Reading the net** below.

## Run (v1)

```
/Users/sallyliu/MapleMarket/.venv/bin/python /Users/sallyliu/MapleMarket/research/backtest/run.py
    [--no-cache]   rebuild cache/prepared.pkl from the database (about 15 s more)
    [--serial]     run the grid and variants in one process (default: a fork pool of 6)
```

A full run takes about 2.5 minutes on this Mac: about 11 s to load from the cache (about 40 s with `--no-cache`,
which also rebuilds the hard valid_until from the crawls and scans tables), 7-11 s per backtest run, then 16 grid
runs and 18 variant runs in parallel. The run is deterministic: the default run is repeated inside the variants pool,
and `run.py` asserts that both give the same totals.

`cache/prepared.pkl` holds the raw joined frames, seller names included. It is a local cache: don't share it
or commit it. Nothing in `outputs/` contains a seller name.

Files:
- `engine.py`: data loading, the item key and universe, the fair price `f(key, t)` (the blend and the owner's
  literal mean/std), the per-key event-driven simulation, and summaries. `engine.run(data, config)` runs one
  backtest. The config keys and defaults are in `engine.DEFAULT`.
- `run.py`: writes every output. It re-checks invariants and the displaced-sales logic, and hand-checks
  fair prices on three spot-check items.

Reused code, re-checked: `item_identity/item_key.keyed()` (key, stat bucket, flags),
`eligibility.running_median_flags` (fat fingers, recomputed after dropping sales 46676 and 46677),
`quotes/quote_events.pkl` (checked to have the same rows and prices as the database), `quote_book.link_sales`,
and `sales_evidence.csv` (time bounds for first-sight sales). The engine reimplements
`quote_book.displaced_sales` with an index by lineage. `run.py` asserts that it gives exactly the original's
result on the default run's lifts, and I checked 9 variants the same way.

## Outputs (`outputs/`)

Read `key` as text (`dtype={'key': str}`). Equipment keys look like `1442004|+`.

### `items_default.csv`: one row per key that had a liftable quote in the window (1,136 keys; most never traded)
| column | meaning |
|---|---|
| key, item_id, name, category, universe | item key (item_id, plus `|-`, `|0` or `|+` stat bucket for regular equipment); universe `fungible` or `equip` |
| buys | lifted quotes (lots) |
| units_bought, cost_bought | items bought; mesos paid |
| units_sold, sell_through | items filled; units_sold / units_bought |
| proceeds_after_fee | sum of (1 - fee) x ask x units over fills |
| realized | sum over sold units of ((1 - fee) x ask - price paid) |
| leftover_units, leftover_cost | unsold items at T_END and their cost |
| leftover_mark | leftover_units x mark_per_unit_end |
| mark_per_unit_end | conservative mark (spec section 7): (1 - fee) x fair(T_END) x 10^(-sigma_log), fair without our lifted quotes (literal variant: (1 - fee) x max(0, mean - std)) |
| net | realized + leftover_mark - leftover_cost (the spec's net) |
| mark_per_unit_qall, net_mark_qall | the same formula with our lifted lineages left in the T_END book (the book as it would be without our trading) |
| mark_per_unit_S, net_mark_S | the same formula with fair = 10^S (sales only, no book) |
| net_mark_blend | net with the blend formula mark; equals net except in the literal variant (like-for-like comparison) |
| net_mark_le_cost | net with each leftover lot marked at min(mark, cost): mark gains dropped, mark losses kept |
| tape_vol_12h, net_liq_capped | observed sold + partial items of the key in the test window (all channels and sellers); net where leftover units beyond liq_k (1) x tape_vol_12h are marked at min(mark, cost), pro rata over the key's lots |
| largest_trade_pnl, net_ex_largest_trade | P&L of the best single lot (its fills plus its leftover at the mark); net without it, or net unchanged when every lot of the item loses |
| largest_fill_pnl | P&L of the item's best single fill |
| snipe_buys, net_ex_snipes, realized_ex_snipes | lots bought at price_each < 0.25 x fair; P&L without them |
| tape_sales_filled, fills | distinct tape sales that filled us; fill rows |
| max_capital | most mesos at cost held at once for this key |
| fair_end, sigma_end | f at T_END (log10 sigma) |
| buy_checks, eligible_checks, cand_obs, eligible_obs | scan instants with a candidate quote, those where the key had at least K sales, and the quote observations behind each |
| displaced_sales, displaced_items | later recorded sales (and items) removed from the tape because we bought the quote first |

### `trades_default.csv`: every buy (`event=buy`) and every fill (`event=fill`)
Common columns: universe, key, name, lot_id (`key#n`), t (buy time, or the fill's credit time = the sale's
seen_at), hours_into_window, units.
- `cost` is the mesos paid for the row's units on both row types (buy: the whole lot; fill: units x cost_each),
  and `cost_each` is the price paid per item, so sums of `cost` don't mix totals with unit prices.
- Buy rows: ch, room (where we bought; we resell in that channel), price_each, cost, cost_each, fair, sigma (log10),
  threshold (fair x 10^(-a sigma)), scope_min (lowest other ask in the channel, or market-wide for the literal
  variant), planned_ask, floor, snipe, n_sales and n_book (inputs to f), bundle_size, bundles, price_bundle,
  qty_items_listed, quote_id, lineage_id, scan_id, lot_pnl, unit_ambiguous_bundle (1 when the quotes lens found
  this (item, bundle size) unit-ambiguous; flagged, not filtered).
- Fill rows: ask (our ask in that epoch), cost (units x cost_each), cost_each (price paid each), proceeds (after fee), pnl, epoch, sale_id,
  sale_kind, sale_ch, sale_room, sale_pe, sale_sold_after, sale_mid, t_credit.

### `epochs_default.csv`: every listing (epoch 0) and reprice of every lot
fair, sigma, std (literal only), scope_min, target (the market-based ask before the floor), floor, ask,
q_ahead (other sellers' items at or below our ask at the epoch start), q_ahead_left (what the queue still held
when the run ended), remaining_at_start.

### `grid.csv`, `variants.csv`: totals per run, two rows per run (fungible, equip)
Run parameters (a, b, K, fee, delay_min, reprice_min, fill, fill_scale, timing, sofs_tape, cap, buy_start,
buy_end, fair, valid_until, data_lag_min, q_keep_lifted), then: keys_tradable (keys with at least one quote that passed K at its scan), items_traded,
buys, snipe_buys, units_bought, units_sold, sell_through, cost_bought, realized, realized_ex_snipes,
leftover_units, leftover_cost, leftover_mark, net, net_ex_snipes, net_ex_largest_trade_per_item (sum over
items of net without that item's best lot), net_mark_qall, net_mark_S, net_mark_le_cost, net_liq_capped,
net_mark_blend (sums of the item columns above), largest_fill_pnl and largest_fill_key (the universe's best single
fill), realized_ex_largest_fill, tape_sales_filled, fills, sum_max_capital_per_item,
peak_capital_at_once (cost of everything held at once in that universe), items_net_positive,
items_net_negative, seconds.

Variants: default; fill_A_any; fill_A_chan (channel tape, no queue: a reference for C2_chan); fill_C2_any;
fill_C2_chan_x0.5; timing_certain; tape_plus_sofs_le3h; fee_0pct; fee_5pct; K_5; inventory_cap_100k;
buy_cutoff_3h_before_end; start_6h_into_window; owner_literal_mean_std_ruleA (the spec's literal version);
owner_literal_mean_std_C2chan(extra), which is not in the spec (the literal version under the default fill
rule). Added in fix round 1, none of them in the spec: data_lag_2min (every decision input known 2 min after its
scan), q_keep_lifted (Q keeps the quotes we lifted), valid_until_quote_book(v1) (the v1 engine's book timing).

### History files (spec section 1)
- `history_sales.csv.gz`: every universe sale. key, item_id, item_name, category, universe, sale_id, kind,
  t_known (= seen_at), sold_after, seen_at, sofs_bounded_t_lo and sofs_t_lo_source (the first-sight lower
  bound from sales_evidence), price_each, quantity, quantity_assumed, channel, room, fat_finger,
  in_fair (1 = used by f), in_tape_default (sold/partial).
- `history_quotes.csv.gz`: every universe quote observation. key, item_id, item_name, universe, t,
  valid_until (the hard valid_until the engine uses), valid_until_quote_book (quote_events' value, v1), price_each,
  price_bundle, bundle_size, quantity (items), qty_bundles, channel, room, quote_id
  (session_id:position), lineage_id, liftable, placeholder, in_book (1 = can enter the book and be lifted),
  outcome_next_look.
- `history_fair.csv.gz`: every f computed in the default run. key, t, purpose (buy_check / list / reprice /
  end_mark), eligible (buy_check only: 1 = the key had at least K sales, 0 = it had fewer; f is recorded at every
  candidate scan instant with at least one known sale, for the keys with a liftable quote in the window), n_sales, n_book, S_log10, Q_log10 (NaN when the book had fewer than 3 quotes), fair,
  sigma_log10, std_mesos (literal only), lifted_lineages (how many of our lifts were excluded from the book).

### `run_log.txt`
Timings, data counts, invariant results, default totals, buys and fills by hour, top 15 and bottom 5
items, the 10 items whose net rests most on our own lifts (spec mark minus the qall mark), spot checks (buys, fills and epochs printed, with the first buy's fair price recomputed by hand from
the raw frames), the a x b grid tables, the variants table, and a second variants table with the alternative nets and the
largest single fill.

## Interpretations (places where the spec left a choice)

1. **What enters the book.** The book (Q, channel minimum, queue ahead) uses the same readings that can be
   lifted: liftable = 1 and not a placeholder. This leaves out 135 of 178,620 observations: 132 over the meso
   cap, 2 with an unverified name or id, 1 with an unverified price. Their identity or price is not certain.
2. **Planned ask in the buy test.** The test `0.97 x ask > price_each` uses the ask before the floor:
   ceil(min(fair x 10^(b sigma), channel_min - 1)). With the floor (price/0.97 + 1) the test would always
   pass. The literal variant uses ceil(min(mean + b x std, market-wide lowest offer)).
3. **Book details.** A reading is in the book at t if scan time < t (strict), valid_until > t, and
   t - scan time <= 3 h. valid_until is the first moment a live trader knows the reading is stale (fix round 1,
   `engine._hard_valid_until`): the earliest of the shop's next look, the seller's next usable scan anywhere (same
   name), and the finish of the room's next complete crawl if the seller had no scan of any kind before it.
   quote_events' own valid_until (used in v1) expired a shop found gone at the START of the crawl that missed it
   (known only when the crawl finishes, a median 1.3 min and at most 4.6 min later), and kept a shop that had moved
   until its next look elsewhere because it knew such a look existed (17,380 readings; median 4.6 h longer). The
   hard rule is never later than v1's except by those crawl-finish minutes. Each unsold row counts once, so a shop with two rows of the item counts twice.
   Q = numpy's linear-interpolated 20th percentile of log10 price_each, used when there are at least 3 rows.
   The shop being scanned at the decision instant is not in that instant's book (its old reading has
   valid_until = t).
4. **sigma.** n = the number of earlier clean sales (before trimming). Std uses ddof = 1. When fewer than 2
   sales are left after trimming, sigma takes the floor value (0.03) before the sqrt(1 + 1/n) factor.
5. **K rule.** K counts the same clean sales f uses: universe, no running fat-finger flag, sales 46676 and
   46677 dropped. The spec says ">= K sales known before t"; counting fat fingers too changes eligibility at
   only 12 scan instants on 3 keys (audit), so this is about 0 mesos. sigma likewise uses the clean sales; its
   3x trim would remove 10x outliers anyway.
6. **Fat fingers.** I recomputed them after the drop with the reused rule: at least 3 earlier unflagged sales
   of the key, more than 1.0 log10 off their median, so no sale can be flagged before its key has 3 earlier
   sales. An auditor recomputed the flags on universe rows only with a stable (t_seen, id) sort: the same 58
   flags. Flagged sales don't enter the running history. They are
   left in the fill tape because they are real sales; none of them filled us in the default run.
7. **Owner's literal variant.** The mean and std (ddof = 1, mesos) use all earlier sales of the key,
   fat-finger flags included ("all"). Sales 46676 and 46677 stay dropped, since they are double counts. The
   rest of that variant:
   - It buys at price_each <= mean - a x std, with the same K rule (on clean sales).
   - Ask = max(floor, ceil(min(mean + b x std, market-wide lowest offer))), with no -1 meso. I kept the
     floor so it never sells at a loss after the fee.
   - It reprices every 120 min the same way and fills under rule A.
   - Its conservative mark is (1 - fee) x max(0, mean - std). That is not section 7's formula, so for a
     like-for-like comparison with the blend runs read `net_mark_blend` (its leftovers marked with the blend
     formula): 471,448 fungible and 546,133 equip, against 456,646 and 495,284 with its own mark. Compare the
     literal variant with the default on realized.
8. **Queue (C2).** Each lot has a queue-ahead counter per epoch, set at the epoch start from the book at
   that instant. When a tape sale qualifies for several of our lots, it reduces every one of those counters
   by min(counter, what our lots did not take of the sale), because the queue is other sellers' stock and
   shared, and an item a buyer bought from us did not also leave another shop (fix round 1; v1 used the full
   sale quantity, so one sale counted twice). The engine asserts queue used + our fills <= the sale's quantity
   minus displaced items, and run.py re-checks it. Our lots are filled
   FIFO with what passes each lot's own queue. Over all our lots, one sale fills at most its quantity minus
   displaced items. Sales that don't qualify (price below our ask) don't consume the queue. Equal prices sit
   ahead of us.
9. **Epochs.** An epoch runs from its start to the next start: [listing or reprice time, next one). A sale
   belongs to the epoch that contains its midpoint. It is processed at min(max(midpoint, sold_after + 2 min),
   seen_at), so that a lift at the sale's previous look (sold_after is that look's started_at, up to about
   35 s before its scanned_at) is processed first. That matters only for the 'certain' variant. Repricing
   happens only while the epoch start is before T_END, and a lot is listed only if t_buy + 30 min < T_END.
10. **'certain' timing.** The sale belongs to the epoch that contains its sold_after, and it must have
    sold_after >= t_list.
11. **C2_chan x 0.5.** Units are fractional (expected value). We get half of the fill C2_chan would give, and
    the other half of that share of the sale is used up (it went to someone else).
12. **Bounded first-sight sales.** These are sales_evidence rows with t_lo from prev_scan_same_room,
    room_absent or prev_scan_other_room and seen_at - t_lo <= 3 h. Their window is [t_lo, seen_at] and the
    quantity is as recorded, even when it is assumed (1 bundle).
13. **Inventory cap.** The engine buys as many whole bundles as fit under 100,000 at cost. A unit leaves
    inventory when its fill is credited (seen_at). A partially bought lineage still counts as bought, and the
    displaced sales use what the seller had left.
14. **Order inside one scan.** Candidate quotes are taken cheapest first, then by listing_id. This matters only
    under the cap.
15. **Decision windows.** Buys happen at t in [T_START, T_END]. The cut-off variant uses t <= T_END - 3 h and
    the late-start variant t >= T_START + 6 h. Fair prices still use all earlier data.
16. **Snipes** use the fair price at the buy instant: the blend, or the mean in the literal variant.
17. **"Largest single trade"** is the lot (one buy with its fills and leftover mark) with the highest P&L.
    net_ex_largest_trade = net - max(0, that P&L): an item whose lots all lose (18 items) keeps its full net
    (v1 subtracted the least negative lot and so raised those items by 19.5k fungible and 3.1k equip).
18. **Displaced sales** come out of the fill tape only. f keeps the actual observed history, as the quotes
    lens recommends.
19. **Universe.** Universe membership is decided per row:
    - Excluded: Pet, rechargeables, regular equipment without stats, and scrolled copies. They are dropped
      from the history, the book and the tape.
    - Fungible: Etc, Use, Setup, Cash and NX equipment.
    - Equip: regular equipment, keyed by stat bucket.
20. **Most capital at once** is the cost basis of the units held. It rises at the buy and falls when each
    fill is credited.
21. **Rounding band and sub-meso items.** Asks are whole mesos per item and the floor is price/0.97 + 1. The
    buy test 0.97 x planned ask > price lets through buys whose planned ask is below ceil(floor), which then
    list at the floor, above the ask that justified them: 17 fungible lots, all within 1 meso of the test,
    including the arrow lots (bought at 0.35-0.5 each, planned ask 1, listed at 2). Their lot P&L is -157 in
    total (audit). I kept the spec's test rather than tighten it to planned >= floor.
22. **Data lag (variant only).** The spec defines "known" as scan time < t. The data_lag_2min variant delays
    every decision input by 2 minutes (book readings, supersessions, sales and the K count: the inputs are
    evaluated as of t - 2 min, with the current set of our lifts), while the quote we lift is read live. It
    is uniform, so it also delays the deciding PC's own data, which a live trader would see at once: a
    conservative bound. The end-of-window mark uses everything known at T_END.
23. **Q keeping our lifts (variant only).** q_keep_lifted computes Q, and so fair, sigma bands and the end
    mark, from the book with our lifted quotes left in; the channel minimum and the queue still exclude them.

## Reading the net (the mark)

net = realized + (mark - cost) of the leftovers, and 4.9M (fungible) and 3.6M (equip) of stock is still held at
T_END, so the mark decides most of net. Four effects, measured in the default run:

- **Our own lifts raise the spec's mark.** Section 3 takes the quotes we lifted out of Q, also at T_END. Buying
  the cheap side of a thin book leaves only the dearer asks, so fair(T_END) and the mark go up because of our
  trading. With our lifted lineages left in the T_END book (`net_mark_qall`), net falls by 162,518 fungible
  (1,124,643 to 962,125, -14%) and 155,946 equip (499,569 to 343,623, -31%). Example: Event Trophy (4001009),
  8 buys, 21 units, none sold; the mark is 12,444 per unit with our lifts out and 8,625 with them in (the sales
  median is about 10k), so its net is +63,899 under the spec and -16,297 otherwise. The ten items most affected
  are in run_log.txt. The code follows the spec here (a clean-room recompute matched it); the issue is the spec's
  mark, and the choice of mark is the owner's.
- **Our own lifts also raise fair for the next buy.** Each lift removes a cheap quote from Q, which raises fair
  and the buy threshold. The q_keep_lifted variant (Q keeps our lifts; the channel minimum and the queue don't)
  makes 1,238 fungible buys instead of 1,350 and 758 equip instead of 846: realized 687,985 / 245,937 and net
  1,013,055 / 385,603. Red Potion buys 9 times instead of 28. Which rule is right is a spec decision.
- **Liquidity.** 23 fungible and 20 equip keys hold more leftover units than their whole observed 12 h market
  tape (sold + partial, all channels). Marking the units beyond 1x that volume at min(mark, cost)
  (`net_liq_capped`) gives 1,000,931 fungible and 459,073 equip.
- **Mark gains.** Marking every leftover lot at min(mark, cost) (`net_mark_le_cost`: losses count, gains don't)
  gives 478,340 fungible and 129,111 equip, below realized, because some leftovers are marked under cost.

## Reading the fills (timing and the queue)

- **Fill timing decides close to half of realized.** Under the spec's midpoint rule, 301 of the 1,030 default
  fills (216,512 of the 962,934 fill P&L) come from sales whose window opened before we bought (sold_after <
  t_buy), and 569 (469,635) from sales whose window opened before we listed. The rule is roughly unbiased in
  expectation, but the 'certain' timing variant (sold_after >= epoch start) gives 420,311 fungible and 131,181
  equip realized. Read it as the lower bound next to the default.
- **The C2_chan queue is about zero by construction.** The ask is capped at channel_min - 1, so other sellers'
  quotes at or below our ask exist only when the floor is above channel_min - 1: 198 of 5,454 default epochs have
  a non-zero queue. fill_A_chan (channel tape, no queue) gives 698,635 / 1,126,191 fungible and 264,692 / 502,391
  equip, almost the same as the default. So the default's distance from A_any comes from the channel restriction,
  not from queue modelling; undercuts by sellers not in the 3 h book are not modelled.
- **The first-sight variant's uplift is narrow.** tape_plus_sofs_le3h adds 56.6k fungible realized over the
  default, and its single largest fill is 50,267 (Claw Attack Scroll: Intermediate, 2044701, one sale at
  118,888): realized_ex_largest_fill is 704,591 against the default's 684,298. variants.csv lists every run's
  largest fill.
- **K = 5 rests on one snipe.** Its largest fill is 143,999: a Starlight Heart Scepter (1702046) bought at
  49,999 (fair 206k, 8 earlier sales) and sold at 199,998. K_5's realized without that fill is 716,301.

## Known limits and issues

- **The net figure leans on the mark.** With a = 1 a buy is at most fair x 10^(-sigma), and the mark is
  0.97 x fair(T_END) x 10^(-sigma(T_END)). Unless fair falls, leftover inventory is marked at or above its
  cost, so net is above realized whenever stock is left. Sell-through is low (21% of fungible units, 16% of
  equipment units), so most of the bought cost is still held at T_END (4.9M of 6.4M fungible). Read realized
  as the firm number and net as an estimate that depends on the mark. Under a = 0.5 the mark sits below cost
  and net turns negative. Of the spec net's mark gain (426k fungible, 235k equip), 162k and 156k come from our
  own lifts (see **Reading the net**).
- **Spec limits:**
  - One shop per channel is implied, with no store slot limit (12 items per store).
  - Observed sales undercount true demand, because relists clear sold rows.
  - About half the rooms were first seen up to 6 h into the window, so early books are thin. Compare the
    start_6h variant.
  - Fills are known only to within one revisit (about 2.6 h).
  - Sales in the last 2-3 h are mostly not observed yet: see the fills by hour in the log.
- **valid_until look-ahead: fixed** in fix round 1 (interpretation 3). Under v1's valid_until the default gave
  693,662 / 1,131,690 fungible and 262,468 / 495,783 equip (variant valid_until_quote_book(v1), with the queue
  fix): under 1% from the fixed run either way.
- **No upload latency in the default.** The spec counts a reading or sale as known from its scan time. The two
  PCs upload with about 1-2 minutes' latency, and the book and sales history are market-wide. With every input
  delayed 2 minutes (data_lag_2min) fungible makes 1,292 buys, realized 671,436 (-3.8%) and net 1,081,832; equip
  realized 253,641 (-4.2%) and net 498,491. Whether the default should carry a lag is the owner's call.
- **Hindsight rebuilds.** The sales table and the scan exclusions are rebuilt after the fact. 4 scans are
  auto-excluded because they differ from the scans before AND after them; 2 are in the test window (scan 13294,
  one row read at 29999 where its neighbours read 9999; scan 14282, 10 rows, a different stats copy in one slot).
  A live trader would have used those 11 readings until the next scan. Their prices duplicate the neighbouring
  scans, so the effect is negligible.
- **In-sample model choices.** C2_chan's 0.91x ratio was measured on listing intervals inside the test window,
  and the sigma definition was picked on its test-window coverage (72% / 93%). The blend weight 0.6 was fitted on
  pre-test data, and a = 1, b = 0.5 were fixed in SPEC.md before the engine existed. None was tuned on P&L, but
  the fill rule and sigma are validated in-sample, a mild optimism that can't be measured in mesos. I did not
  re-calibrate C2_chan on the first 6 h.
- **Unit-ambiguous bundles are flagged, not removed.** Three buys (Octopus Leg 200 for 35, Horny Mushroom Cap
  10 for 88, an Arrows lot) are (item, bundle) pairs the quotes lens flagged; together +5,932 mesos.
- The single-item, single-lot keys (White Label Ring, Founder's Mystery Fashion Crate, Event Trophy) carry
  large unrealized marks. `net_ex_largest_trade` shows how much each item rests on one lot.

## Changelog

### v2.2 (2026-10-10, code review fixes; details in "Code review fixes" above)

- engine.py: fill "A_rank" + `fill_table`, `load_fill_table`, `p_of_k`, K_BINS / K_DEF; `fill_priority`,
  `list_min_s`, `scan_dedup`, `horizon_end`, `fair_t_fit` config keys and `LEGACY`; `check_config` (refusals);
  `fair_model(name, t_fit)`, `fair_cutoff`, `register_fair_model(..., t_cutoff=)`; duplicates by content;
  sales_evidence by (listing_id, scan_id); stamped caches (`cache_fingerprint`, `load_prepared`); epochs and fills
  carry `k_cheaper` and `p_fill`; results carry `key_start`, `fair_cutoff`, `fill_table`.
- run.py: variants fill_A_rank, fill_A_rank_ask_cap_off, fill_order_fifo, engine_before_review_fixes,
  tape_plus_sofs_le1h, first_6h_scored_at_6h; checks: price priority, A_rank p(k), constant table == A_any,
  refusals, k on every epoch from the raw quotes, scan dedup in the buy book, fair refit truncation test.
- Also changed: research/optimize/fill_check.py (k and the capture table), sell_curve.py (review 1.12 OPT-5),
  deepdive/quotes/quote_book.py (quote_events_path, stamp, no seller names in the CSV exports),
  deepdive/sales_evidence/build_evidence.py (by content, no seller column).

### v2.1 (2026-10-10, owner's volume-depth rule)

- `buy_rule="volume_depth"` is the default (rule 6), and **b = 1**. New config keys: vol_frac (0.10) and
  vol_min_cover_h (6).
- New engine helpers: `volume_at` (V) and `depth_quote` (Q\*). The epoch ask is capped at Q\*_t - 1 under this
  rule (market_min - 1 under the others).
- New engine assertions: the ask is never above its cap unless the floor forces it; Q\* >= market_min; after a
  buy Q\* > fair and every row taken is below fair; Q\* >= next_best.
- run.py checks:
  - `check_market_book` recomputes V from the raw sales and Q\* by brute force from the raw quotes on every
    buy and epoch, and the ask rule with the Q\* cap.
  - `check_invariants` checks Q\* > fair and planned_ask = ceil(min(fair 10^(b sigma), Q\* - 1)).
- Variants:
  - Added: vol_frac 0.05 / 0.20 / 0.30 / 0; buy_next_best and buy_threshold_only at b = 0.5 (the previous
    runs exactly) and at b = 1; fair_v1_blend_next_best(b0.5), fair_v1_blend_threshold_only(b0.5),
    fair_v2_next_best(b0.5), fair_v2_threshold_only(b0.5).
  - spec_v1_rules is pinned to b = 0.5.
- New outputs: sellthrough_by_rule.csv and time_to_sell_by_rule.csv; V, vol12h_avg and qstar on buy rows; V
  and qstar on epochs.

### v2 (2026-10-10, owner decisions; SPEC_v2.md plus the next-best buy rule)

Code changes (engine.py, run.py):
- **Market-wide selling**: the default fill is `C2_any`. The ask cap is market_min - 1 (config `ask_scope`,
  auto = channel only under `*_chan` fills). Lots are no longer tied to a channel. A new engine assertion
  checks that the ask never sits above the scope's lowest other offer - 1 unless the floor forces it.
- **Key = item_id** for everything (`engine._rekey`: key_v1 kept, fat fingers recomputed on the new key with
  a stable order). One universe reported by group; equipment without stats and scrolled equipment are
  included. New build_keys assertions: the key is the item_id, one group per key, no Pet or rechargeables.
- **Pluggable fair price**: `fair` names a fair object (`v3`, the default; `v2`) or a built-in (`blend`,
  `literal`). There are `register_fair_model`, `fair_model`, `warm_fair_model` (warmed before the fork
  pool), and `fair_fallback`. predict is called at the scan instant, the epoch start and T_END.
- **Next-best buy rule** (`buy_rule="next_best"`, default; `"threshold_only"` = v1), with the sweep,
  next_best and sweep_rows on each buy, and counters thr_pass, nb_rejected, nb_rejected_instants,
  planned_fail, planned_sweep_rejected. An engine assertion: after a buy, next_best > fair and every row
  taken is below fair. Under threshold_only the engine reproduces the pre-rule totals exactly.
- **Reporting**: totals by group with an 'all' headline; `sellthrough_default.csv`; `time_to_sell_default.csv`
  (Kaplan-Meier over units); run.py `--fair` and `--out`; the fair-module hash in run_log.txt.
- **New run.py checks**:
  - `check_market_book` recomputes, from the raw quote frame, market_min, the queue ahead and the ask rule on
    every epoch, and market_min and next_best on every buy.
  - `check_fair` checks that every buy and epoch fair equals a fresh predict at that instant, that the
    buy_check records match, and runs a truncation causality test on 12 instants. Max difference 0.
  - Invariants added for the item_id key and universe, and for next_best > fair. The C2_chan same-channel
    check is kept.
- **Variants**:
  - Added: buy_threshold_only, fill_C2_any_x0.5, fill_C2_chan, fair_fallback_blend(_threshold_only),
    fair_v1_blend(_threshold_only, _q_keep_lifted), spec_v1_rules, owner_literal_mean_std_C2any(extra), and
    fair_v2 / fair_v2_threshold_only / fair_v2_fallback_blend.
  - Dropped: fill_A_chan, fill_C2_any (now the default), fill_C2_chan_x0.5.
- The v1 outputs are kept in `outputs_spec_v1/`; the fair_v2-default output set is in `outputs_fair_v2/`.

### Fix round 1 (2026-10-10, after independent audits: look-ahead, fill model, accounting, spec conformance, clean-room recompute)

Code changes (engine.py, run.py):
- **Book timing without look-ahead** (default): readings leave the book at `valid_until_hard` (interpretation 3).
  It fixes both the crawl-start expiry of shops found gone and the moved shops kept until a later look the engine
  knew existed. Effect on the default: fungible realized +4.6k and net -7.0k, equip realized +2.2k and net +3.8k.
  The v1 rule stays available as `valid_until='quote_book'`. The cache gains a `valid_until_hard` column, which
  load_data adds to an older cache on first use.
- **Queue double count fixed**: the queue is consumed only by the part of a sale our lots did not take
  (interpretation 8), with an engine assertion and a run.py invariant that queue + our fills <= the sale. Effect
  under v1 book timing: default fungible realized +126 and equip net -2,404; C2_any fungible realized -29.2k
  (689,709 to 660,464) and equip -9.1k.
- **Alternative marks reported** next to the spec's net: net_mark_qall (our lifts left in the T_END book), net_mark_S
  (sales only), net_mark_le_cost, net_liq_capped (with tape_vol_12h), net_mark_blend (the literal variant's
  like-for-like net). The spec's net is unchanged.
- **net_ex_largest_trade** subtracts max(0, best lot), so an item whose lots all lose is no longer raised.
- **trades_default.csv**: `cost` is now mesos for the row's units on fill rows too (units x cost_each), and both
  row types have `cost_each`.
- **history_fair.csv.gz** records f at every candidate scan instant with at least one known sale, with an
  `eligible` flag (127,845 rows, up from 109,694).
- **New totals**: largest_fill_pnl, largest_fill_key and realized_ex_largest_fill.
- **New variants**: fill_A_chan, data_lag_2min, q_keep_lifted, valid_until_quote_book(v1). New config keys:
  valid_until, data_lag_min, q_keep_lifted, liq_k.
- run_log.txt adds the self-impact table and the alternative-net table for every variant.

Reviewed and documented, no code change: the midpoint fill timing (spec rule; 'certain' is shown as the lower bound),
the near-zero C2_chan queue (A_chan shown as a reference), the SOFS variant's single large fill, the K rule
and sigma on clean sales, the fat-finger warm-up of 3 sales, the rounding band and sub-meso buys (spec-literal, -157
mesos), the auto-excluded scans, the in-sample calibration, and the self-feeding Q (q_keep_lifted variant; a spec
decision for the owner).

Default before and after (fungible realized / net; equip realized / net): v1 693,536 / 1,131,607; 262,470 /
498,187. Fixed 698,247 / 1,124,643; 264,687 / 499,569.

