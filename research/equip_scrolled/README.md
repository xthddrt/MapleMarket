# Equipment fair price: scrolled copies and clean rolls (research, 2026-11-16)

> **Update, 2026-11-16 evening:** the scores below are over scrolled copies only. Over every equipment sale the
> formula alone misses by 40.6%, and pricing a copy from identical copies first brings that to 20.9%: see
> ["Identical copies first"](#2026-11-16-evening-identical-copies-first-cellspy-the-formula-only-for-the-gaps) at the
> end. Everything from here to that section is the earlier record, unchanged.

> **The baseline, 2026-11-17 (owner: "Yes, make it baseline"):** `fundamental.py`'s `baseline()`: the first-principles
> formulation (wearer's ladder, fair-bet tree with the best scroll at each step, the ladder's level from the clean
> price; r 1.5, lam 1.0, n0 1) with identical sales and asks weighed as in round two and "better is never cheaper" on
> the gap price only. Over 28,916 equipment sales: **20.4%** price-weighted miss (round two 20.9%), each sale equal
> 30.7%, lean +1.5%, 97% of the mesos priced; scrolled finished 18.6% (round two 17.9%), slots left 32.3% (37.0%),
> clean normal 17.6%, clean unusual 21.5%, no points 44.7%; the later half 19.4% (20.3%). Three chosen numbers.
> Found after the scores were seen, on under two days of full stats: rerun before trusting it. Research only,
> nothing wired into buying. Details: the round-three section at the end.

> **On the website, 2026-11-17 (owner: "merge this into maplemarket fairpricing model for equipments"):** `model.py`
> runs the baseline for every sale and every listed copy (data.build's `queries`, `cells.Data.real`: a copy to price
> never counts as a sale); without the same seller's sales and asks, asks only from 3 on, no location factors: 20.7%
> on the sales (baseline() 20.4%; with single asks 20.5%: one ask can be a 69,696,969 umbrella). It feeds the Fair
> price tab's Stat-adjusted switch and the Equipment deviation tab (`research/optimize/export_equip_deviation.py`;
> the repo README, "Equipment on the website"). Buying is unchanged.

Where this stands, for whoever picks it up next (the owner continues on another computer). Nothing here is wired
into buying, the feed or the website: research scripts only. Pricing is the owner's decision (CLAUDE.md).

## What the owner asked for

- A fair value for **each individual copy** of an equipment, from: the item's base value, its stats above or below
  the base item, scrolls that took, slots left, scrolls that failed, the cost of the scrolls that took and their
  success chance, a premium for perfect copies (2026-11-16).
- "Simple and intuitive and first principled"; "use the fair price of scrolls at time".
- Scored by the **price-weighted average miss, no guards** ("i do care about higher cost equipments"):
  miss = |log10(sold / formula)|, each sale weighted by its price, shown as a percent (10^x - 1).
- "It doesnt accurately model the failed scroll cost on items whos value is their scrolling potential and success
  adds value faster and faster on same copy. i do want you to do a first principles way to formulate the value."
- "Assess all the pieces ... see what is the best fair price formulation for equipments as well."

## The formulation that came out of it: option value (`ov.py`)

A copy is worth what it can still become. Its state is two things only: its **points** E (stats above the item's
typical clean copy, in units of the scroll family's Lesser gain) and its **slots left** L. Which scrolls took and how
many failed don't enter.

```
finished copy (no slots left):   U(E) = u0 + m x (q^E - 1)          u0 = kappa x B
copy with slots left:            V(E, L) = max( U(E),  p V(E + gain, L-1) + (1-p) V(E, L-1) - the scroll's fair price )
the ladder's level m:            solved so that V(0, N) = B   (a clean typical copy, all N slots: a fair bet)
```

- `B`: the item's clean typical price at the sale (below).
- `q = 1.5`: each further point is worth 1.5 times the one before; one number for every item.
- `kappa = 0.6`: a plain copy with no slots left is worth 60% of a clean one.
- `m` is **not fitted**: it comes from the scroll market. Buying a clean copy and scrolling it with the best single
  kind of scroll, at the scrolls' fair prices and odds at that time, is worth exactly B.
- A copy is valued in the scroll family its points are in; points of other stats count through their price per
  point relative to that family's. Details in `ov.py`'s docstring.

Both things the owner named fall out without their own terms: after a failure the jackpot is out of reach, scrolling
on isn't worth the scroll, and the copy drops to its plain value; successes are worth more and more because of the
ladder. Perfect copies need no separate premium.

Examples (sold / model): Work Gloves attack +4, +6, +8, +10: 2.0M / 2.2M, 4.8M / 5.4M, 13.5M / 12.6M, 33M / 29.8M.
Black Napoleon LUK +4, +6, +8: 0.70M / 0.55M, 1.35M / 1.33M, 3.75M / 3.08M. A clean Work Gloves with +1 Crit Rate
(a normal one: 1,500): 450k / 611k.

## Scores (price-weighted average miss; base and scroll prices known before each sale)

2,537 sold copies with used slots that have a base price (of 2,881):

| | miss |
|---|---|
| base price alone | 4,617% |
| base x equip_value's stat factors | 1,688% |
| earlier formulas (`fit.py`, `fit_add.py`, a whole-data base) | 55-64% |
| **option value** | **28.5%** (median 30.6%) |
| - points, finished (86% of the mesos) | 21.3% (median 17.7%) |
| - points, slots left (12%) | 87.8% |
| - no points (2%) | 55-138% |
| identical copies' other sales (same item, stats, slots left; 1,645 copies have one) | 12.7% (the model on those: 26.1%) |

By group: magic weapons 15%, gloves 18%, capes 25%, earrings 26%, weapons 26%; overalls 125%, shoes 98%, 7-slot
armor 57% (those three: 11% of the mesos). q and kappa picked the same (1.5, 0.6) in every fold of a 5-fold by item;
picked on the earlier half of the sales, the later half misses by 30.4%. The optimum is flat (q 1.45-1.55, kappa
0.4-0.8 within about a point).

## The pieces, each assessed

| piece | finding |
|---|---|
| scroll fair prices at the sale | fine as they are: scroll sales land within 5% of the exported fair_simple line |
| base price of an equipment | the current fair line (every copy mixed: scrolled, failed, odd rolls) misses clean typical copies by 51% and sits 41% low. **The median of the item's last 50 clean typical-roll sales** misses by 29% (median 11%); last 20: 29.5%, last 5: 31.4%. Live asks (25th percentile) alone 31%, blends no better: asks only as the fallback under 3 sales |
| sale time | a sale is a row the game shows greyed (sold). 89% of equipment sales were already greyed at the shop's first visit, so the true sale time is unknown; the scan time is used |
| amount of data | effectively **two days** (2026-11-15 and 16, when packet reading started): 23,543 of 25,144 equipment sales with stats |
| which scrolls took, how many failed | not needed any more (`build.py`'s inference was for the earlier formulas) |
| clean copies with an unusual roll | on items people scroll (20%+ of the item's sold copies have used slots) the option model is right and equip_value's factors far off; on rarely scrolled items the factors are better. Switching at a share of 0.15-0.2: 55% price-weighted, 32-34% median (`rolls.py`) |

## Tried and worse (so nobody repeats it)

- Scroll-cost formulas: `B x roll x 0.92^failed + 0.9 x sum(fair / p^0.9)`, x a premium when nothing failed: 55-66%
  (`fit.py`, `fit_add.py`). They can't make a failure cost more on high-potential items or successes compound.
- Final stats as a percent per point, per type and stat (`fit_stats.py`): 274-357%. A point is worth mesos, not a
  percent of the item (+1 Crit Rate adds ~500k to a 1,500-meso glove).
- Each point worth a fixed percent more than the last, starting from the scroll market's price per point: 78-89%.
- A correction per item from its other scrolled sales: worse (76%): the misses are per copy, not per item.
- In the option model: the scroller mixing scroll kinds freely (`mix=True`; 28-30% at q 1.44 but the top of every
  ladder too low: at real prices a mix with the cheap 10% scrolls would be very profitable, so that fair bet puts the
  ladder too low); a margin per scroll (`disc` 0.97: 29.6%, 0.94: 38%); anchoring the ladder on the Intermediate
  scroll alone (41-45%) or the most sold one (38-41%); the highest value over every scroll family (44.8%: one
  mispriced family inflates a copy).
- A growth number per equipment group: 23.2% in sample but 27.3% on held-out items; left out.

## What is left to do

1. **Copies with points and slots left** (12% of the mesos, 88%). The model assumes the buyer keeps scrolling with
   expensive scrolls whenever the maths says so (a LUK +3 overall with 9 slots left: sold 620k, model 4M). The top of
   a 10-slot ladder is never observed (LUK +14 is the most sold; the model extrapolates to +20 and beyond). Ideas not
   tried: a ladder that stops compounding where the marginal price of a stat point reaches what the same point costs
   in another slot (one price per LUK point at the margin: about 4M on both capes and overalls); continuing only
   with the scroll kinds actually sold for that family.
2. **Overalls, shoes, 7-slot armor.** One oddly priced tier sets the whole ladder (Shoes Speed Lesser at 19k puts the
   ladder 4x too low; overalls are scrolled with the 10% tier and want a steeper ladder). Idea not tried: solve q per
   family from two tiers both being fair bets (Lesser and Intermediate) where both are traded; by hand that gave
   1.44 for Cape LUK and 1.55 for Earring LUK (right), 1.87 for Claw Attack (too steep).
3. **Clean unusual rolls** still miss by 55% with the switch; the model overprices positive rolls (bias -22%) and
   underprices negative ones. The switch on the item's scrolled share is in `rolls.py` only, not in `ov.py`.
4. **kappa per item**: the price of the item's own no-point used copies, known before the sale, instead of 0.6
   everywhere (it runs from 0.2 on Blue Sauna Robe to 0.8 on Steel Avarice). Not tried.
5. **The metric.** Weighting each sale by its own price favours a formula that predicts high (a sale above the
   formula weighs more than one below it): clean typical copies show a +15% price-weighted bias against their own
   median. Worth asking the owner whether to weight by the item's base price instead. Not raised with the owner yet.
6. **More data.** Everything rests on two days. Rerun as it grows; the base price and q, kappa should be checked
   again, and asks may start to matter for the base once prices drift.
7. **Listed copies** (asks) as a second test of `ov.py`: not done (the earlier formulas were run on them:
   `build.py --listings`).
8. **Wiring it in** (the owner's decision): `equip_value.py` prices only unscrolled copies with attack, main stats
   and Weapon Def.; the equipment fair line mixes every copy. A live version needs, per item at the time: the clean
   typical price, the typical clean stats, the scrolled share, and the scroll fair prices (all in `data.py`).

## Running it (another computer)

Needs `central/central.db` (`python deploy/fetch_central.py`) and the fair lines `central/fair_web/item/*.json`
(`research/fairprice/export_fair.py`, the Fair price tab's export). numpy for `data.py` / `ov.py`, scipy too for the
earlier fits: the research venv (`research/requirements.txt`).

```
.venv-research/bin/python research/equip_scrolled/data.py /tmp/ov.pkl     # ~35 s: sales, families, base prices
.venv-research/bin/python research/equip_scrolled/ov.py /tmp/ov.pkl       # self-checks, then the scores above (--grid: q x kappa)
.venv-research/bin/python research/equip_scrolled/breakdown.py /tmp/ov.pkl          # misses by points, group, family
.venv-research/bin/python research/equip_scrolled/ladder.py /tmp/ov.pkl "Black Napoleon,Work Gloves"
.venv-research/bin/python research/equip_scrolled/rolls.py /tmp/ov.pkl              # clean rolls by scrolled share
```

| file | what |
|---|---|
| `ov.py` | the option-value model, its self-checks and score report (`Q`, `KAPPA` at the top of its report section) |
| `data.py` | the data for it: every equipment sale's state, the scroll families and fairs at the sale, causal base prices |
| `breakdown.py`, `ladder.py`, `rolls.py` | diagnostics |
| `build.py` | the earlier formulas' rows (infers which scrolls took); `data.py` imports its helpers |
| `fit.py`, `fit_add.py`, `fit_stats.py` | the earlier formulas, kept for the record |

---

## 2026-11-16 evening: identical copies first (`cells.py`), the formula only for the gaps

Still research: nothing here is wired into buying, the feed or the website.

### Why

The scores above count scrolled copies only. Clean copies are half the equipment mesos. Over **every** equipment
sale (27,401 sales, 2.56B mesos, 540 items) the formula alone (`ov.py`) misses by **40.6%** price-weighted, and clean
copies with unusual stats carry 46% of all the error. Owner, 2026-11-16: the 20% of the work that gets 80% of the
result is to price a copy from identical copies first, as scrolls and NX already are.

### The formulation now

A **cell** is the same item, the same final stats and the same slots left. A sale is priced only from what was read
strictly before the scan that saw it sold. The price is one weighted mean (of log prices) of up to three things:

1. **Sales:** the median of the cell's earlier sales. Weighs 1 for each of them.
2. **Quotes:** the 10th percentile of the cell's live asks (unsold listings by serial, read in the last 6 h, their shop
   not read again without them; never the priced copy's own listing). Weighs 2.
3. **Formula:** `ov.py`'s ladder capped at the perfect 60% copy (`ov2.py`), moved half-way by how the 3 nearest
   earlier sales of the same item (by stats and slots, no further than 0.5) sold against it. Weighs 0.5; it stands
   alone where the cell has no sale and no ask (the gaps: 32% of the mesos).

And never above the cheapest **strictly better** copy listed right then (same item, no stat lower, no fewer slots).

Tuned numbers: the asks' percentile (10) and weight (2), the nearest match's count (3), reach (0.5), half move and
weight (0.5), the cap (1.0). `ov.py`'s q 1.5 and kappa 0.6 were not retuned.

### Scores (price-weighted miss; each sale equal; lean, + = sold above the price; share of the mesos priced)

| version | priced | miss | each sale equal | lean |
|---|---|---|---|---|
| 0. the formula alone, as it was | 89% | 40.6% | 68.5% | -7.2% |
| 1. + earlier identical sales | 92% | 24.5% | 38.5% | -0.3% |
| 2. + identical live asks | 93% | 22.8% | 33.2% | -2.9% |
| 3. + the capped ladder moved by the nearest match | 93% | 20.9% | 31.8% | -1.1% |
| 4. + never above a strictly better live copy (**final**) | 93% | **20.9%** | 31.3% | +0.6% |

Before -> after, per kind of copy:

| | share of mesos | miss | each sale equal | lean | priced |
|---|---|---|---|---|---|
| clean, normal stats | 20% | 29.2% -> 20.6% | 24.3% -> 23.6% | +16.0% -> +8.6% | 91% -> 94% |
| clean, unusual stats | 30% | 72.3% -> 21.5% | 217.1% -> 43.3% | -27.4% -> -2.2% | 85% -> 91% |
| scrolled, finished, points | 42% | 22.6% -> 17.2% | 37.2% -> 28.3% | +1.8% -> -0.5% | 92% -> 94% |
| scrolled, slots left, points | 6% | 85.5% -> 44.1% | 98.0% -> 67.4% | -30.2% -> -6.5% | 82% -> 82% |
| scrolled, no points | 1% | 59.1% -> 46.9% | 53.8% -> 41.1% | +7.3% -> +15.3% | 97% -> 97% |
| all | 100% | 40.6% -> 20.9% | 68.5% -> 31.3% | -7.2% -> +0.6% | 89% -> 93% |

Checks on the final version: without the same seller's or the same copy's earlier sales and asks 21.1%; the later
half of the sales 21.0% (the formula 45.1%); the sales since listed copies are known 19.8% (42.9%); by fifth of the
items 32.4 / 22.1 / 19.9 / 24.0 / 17.8% (the formula 70.1 / 41.5 / 35.6 / 44.4 / 37.7%). Still without any price:
1,719 sales, 7.5% of the mesos (mostly items with fewer than 3 clean sales: no base price, so no formula).

### Step 1, earlier identical sales: what was measured

- Alone they price 60% of the mesos with a 14.5% miss (the formula on the same sales: 37.6%).
- **Not flattered:** without the same seller's sales 14.5%, without the same copy's (serial) 14.1%, without either 14.1%.
- **How many are needed:** 1 earlier sale 18.7%, 2: 15.9%, 3-4: 13.7%, 5-9: 12.7%, 20+: 11.3%. Even one beats the
  formula there (42.5%). "Sales only when there are 2 (3) of them, else the formula" is worse: 27.6% (29.9%) overall
  against 24.5%.
- **How recent:** every earlier sale, unweighted, is best (14.5%); the last 1 / 3 / 5 / 10: 19.5 / 15.5 / 15.0 / 14.6%;
  a half-life of 3 h to 48 h: 16.2% to 14.8%. Held-out items pick "all" in all 5 folds.
- **Mixing the formula in beside sales** doesn't help: weight 0.25: 24.5%, 1: 26.1%, 4: 30.0%.

### Step 2, quotes: what was measured

- Listed copies with full stats exist since 2026-11-15 16:40 (179,550 readings); 67% of the sales' mesos come after.
- **Are sales lower than quotes?** A sale lands between the lowest and the 10th-percentile live ask of identical
  copies: lean -1.5% against the lowest, -6.6% against the 10th percentile, -9.8% against the 25th.
- Asks alone: 10th percentile 16.2%, lowest 18.4%, 25th 17.2%, median 20.8%. Leaving the same seller's out changes
  nothing. With one live ask 30.4%; with 3-5: 12.0%.
- Where a cell has both, sales are a little better (14.5% against 15.1%). **Where there are asks and no earlier sale
  (8% of the mesos) asks miss by 22.0% against the formula's 35.5%**: that is the gain.
- In the combination: 24.5% -> 22.8% (each sale equal 38.5% -> 33.2%). The weight is flat (0.5 to 8: within 0.2).
- **Dominance rule:** a strictly better live copy exists for half the mesos; 34% of those sales sold above it anyway
  (7% of the mesos: 40 channels, nobody sees every shop). As a cap: the formula alone 40.6% -> 35.9%, step 2 22.8% ->
  22.5%. Picked in all 5 folds; no gain on the later half (23.8% both).

### Step 3, the gaps (no identical sale, no identical ask: 4,600 sales, 32% of the mesos)

**The formula's two breaks** (`ov2.py`), on the formula alone:

| cap | after a failed slot | all | gaps | slots left | finished | overalls, shoes, 7-slot | clean unusual |
|---|---|---|---|---|---|---|---|
| none | the tree decides (as it was) | 40.6% | 48.7% | 85.5% | 22.6% | 92.3% | 72.3% |
| perfect 10% copy (1.5) | the tree decides | 40.6% | 48.8% | 85.6% | 22.6% | 92.3% | 72.6% |
| **perfect 60% copy (1.0)** | **the tree decides** | **37.6%** | 47.9% | 80.8% | 23.9% | 90.2% | 58.4% |
| 0.8 x that | the tree decides | 46.0% | 53.9% | 79.2% | 39.0% | 87.1% | 63.8% |
| the most points ever sold | the tree decides | 40.5% | 45.1% | 61.6% | 23.9% | 85.0% | 73.8% |
| the same, top from the other items' sales | the tree decides | 56.2% | 83.0% | 77.7% | 56.3% | 142.6% | 73.4% |
| 1.0 | only the 100% scroll, in the bet too | 37.3% | 51.5% | 65.3% | 28.8% | 130.3% | 51.0% |
| 1.0 | nothing more, in the bet too | 39.0% | 54.3% | 67.9% | 29.6% | 130.9% | 55.7% |
| none | only the 100% scroll, failed copies only | 40.9% | 48.7% | 93.7% | 22.6% | 99.7% | 72.3% |
| none | nothing more, failed copies only | 41.0% | 48.7% | 96.3% | 22.6% | 100.1% | 72.3% |

- **The cap:** capping at the perfect 60% copy is the only one that holds (picked in 3 of 5 folds, best on the later
  half). Capping at the most points ever sold looks best for copies with slots left but fails on held-out items
  (56.2%): an item's best copy is priced under a cap set by other items. Kept: 1.0.
- **After a failed slot:** "no more scrolling" or "only the 100% scroll" make copies with slots left *worse* when only
  failed copies are priced that way (85.5% -> 96.3% / 93.7%; the lean does improve, -30% -> -16% / -21%), and when the
  rule also goes into the scroller's bet the ladder rises and finished copies get worse (22.6% -> 28-30%, long items
  92% -> 130-140%). Kept: the tree decides, node by node.
- **An extra discount per failed slot:** none helps (x1 best in all 5 folds).
- **By the copy's roll** (owner: a good roll can still be worth scrolling on after a failure). Sold copies with a
  failed slot and slots left: with no success yet and a **good roll** (202 copies) "nothing more" loses clearly, 77.4%
  against 61.1% for the tree deciding (the tree goes on with 74% of them); with a **normal or poor roll** (888 copies)
  stopping is slightly better, 49.6% against 52.0% (the tree goes on with 40%); with one or more successes (142
  copies) 83.6% against 47.1%. So the owner's reasoning holds: whether to go on depends on the node, roll included.

**A tree fitted to real prices** (`tree.py`; owner, 2026-11-16 evening), head to head with the exponential ladder.
The same lattice and bet; the end values U(E) are read from the finished copies sold (the item's plain value + a
curve per scroll family, or per item), not assumed. Causal: each eighth of the sales from the curves of the sales
before it. On the 8,408 copies it prices (clean normal copies left out):

| | all | clean unusual | finished | slots left | no points |
|---|---|---|---|---|---|
| exponential ladder, as it was | 45.2% | 77.8% | 22.2% | 80.7% | 55.8% |
| exponential ladder, capped (kept) | **42.1%** | **64.5%** | 24.1% | 78.2% | 55.9% |
| fitted tree, family curve, top x1.5 a point | 70.9% | 153.7% | 25.5% | 100.5% | 121.6% |
| ... top flat / linear / the 10% scroll's fair bet | 80.8 / 73.1 / 119.5% | | 44.7 / 35.4 / 48.5% | 91.8 / 66.1 / 123.8% | |
| ... margin d 0.9 / 0.8 | 70.5 / 81.7% | 166.3 / 196.6% | 25.5% | 57.2 / 124.8% | |
| fitted tree, per item | 59.3% | 125.8% | **20.2%** | 96.7% | 103.0% |
| fitted tree, per item, ov.py's shape under the first point, clean price >= going on (best) | 57.3% | 119.9% | 22.7% | 73.1% | **53.5%** |

- **It does not beat the exponential ladder overall** (57.3% against 42.1%; held-out folds pick the ladder 5 of 5).
- **Where it wins:** finished copies with per-item curves (20.2% against 22.2%), and copies with slots left in the
  gaps (38.6% against 45.0% / 44.6%; picked in 5 of 5 folds, and best on the later half too).
- **Where it loses:** clean copies with unusual stats (120-160% against 65-78%): the roll node. A family curve in mesos
  doesn't carry over between items (held-out items: 87.8% against 44.8%); even fitted on every sale it reaches 47.7%.
- **The root:** at the fitted prices scrolling a clean copy is a fair bet for the median item (tree value / clean
  price 1.01 on items people scroll, 0.96 on the others), but it pays on about half the copies, so the inequality
  "clean price >= going on" must be imposed per item (the "root cap" rows).
- **The top:** above the most points ever sold, x1.5 a point (as now) is best for finished copies; a linear top is best
  for copies with slots left (66.1% / 57.4% with the root cap) but hurts finished ones; the 10% scroll's own fair bet
  explodes.
- **After a failed slot** the fitted tree goes on with 38% of the sold failed copies (the ladder's tree with 51%); it
  prices them about as well as the ladder (52.8% against 53.2%).
- Work Gloves hand check: +6 attack with 2 slots left 15.5M (sold 15.0M); after a first failure the tree stops by
  itself; curve +4 / +6 / +8 / +10: 2.2M / 4.9M / 12.5M / 33.0M.
- Simplification, said plainly: the curve is fitted on finished copies only; copies with slots left and clean rolls
  are outputs, not part of the fit.

**The nearest match** (the formula moved by how nearby copies of the same item sold against it), on the gaps:

- Moving the formula all the way is worse than the formula (nearest 3 by formula value 56.7% against 47.6%): the
  misses are per copy. **Half the move helps** (45.3%), most with the 3 nearest by stats within 0.5 (39.1% against
  46.9% on the 77% of the gaps that have one; finished 26.6% against 31.8%, clean unusual 54.8% against 66.3%).
  Picked in 4 of 5 folds; on the later half 50.2%, where the nearest live cells' asks would have been best (43.4%).
- The nearest live cells' asks (ask x formula(copy) / formula(that cell)): 46.5% against 55.0% on the 49% that have one.
- In the combination: 22.6% -> 21.2%; also weighing 0.5 beside the comparables 20.9% (5 of 5 folds).

### Not built: two scroll stats in one tree (owner, 2026-11-16 evening)

The state would be (points in stat A, points in stat B, slots left), one child per scroll kind of either stat and the
shared failure child; end values for a combination additive in mesos (plain + curve A + curve B) or through the
exchange rate as now. Not done in this pass. What is at stake: 210 sold scrolled copies have points in two or more
scroll stats (10.3% of the mesos; Work Gloves attack + crit 57%, Black Napoleon 13%, Emerald Earrings 11%), and the
current shortcut misses them by 17.0%, less than one-stat scrolled copies (32.1%). Clean copies with two rolled stats:
255 sales, 0.7% of the mesos, 168%.

### What is left

1. **Copies with slots left** still miss by 44% (6% of the mesos). The per-item fitted tree is the better gap formula
   there (38.6% against 45%); not wired into `cells.py`.
2. **The 7.5% of the mesos without any price:** items with fewer than 3 clean sales have no base price. A base from
   asks or from like items would give the formula something to stand on.
3. **Clean normal copies** lean +8.6%: the dear ones sell above their cell's median (location? a stat the cell
   doesn't see?). Not looked into.
4. **The two-stat tree** above, and fitting the tree on copies with slots left too (now finished copies only).
5. **Location** (channel and room premium) is still inside every price: taking it out may lower the 14.5% floor.
6. **Two days of data.** Every choice above was checked on held-out items and on the later half, but both are the
   same two days.
7. `data.py` keys a shop by the game's shop id, which repeats (12,126 of 27,666 ids belong to more than one seller or
   place): its live asks for the base-price fallback are thinned. `cells.py` uses seller + channel + room. Left as it
   is so `ov.py`'s numbers stay reproducible.
8. **Wiring it in** needs a live lookup of sales and asks by cell; the feed has neither.

### Running it

```
.venv-research/bin/python research/equip_scrolled/data.py /tmp/ov.pkl      # as above
.venv-research/bin/python research/equip_scrolled/cells.py /tmp/ov.pkl     # self-check, then every comparison (~10 min)
.venv-research/bin/python research/equip_scrolled/ov2.py /tmp/ov.pkl       # self-checks: defaults = ov.py, the rules
.venv-research/bin/python research/equip_scrolled/tree.py /tmp/ov.pkl      # self-checks, the Work Gloves hand check
```

| file | what |
|---|---|
| `cells.py` | the identical-copy lookup (sales, live asks, the strictly better copy), the scores and error table |
| `report.py` | every comparison above, each choice checked on held-out items and on the later half (`cells.py` runs it) |
| `ov2.py` | `ov.py`'s formula with the cap and the failed-slot rules (defaults = `ov.py` exactly) |
| `tree.py` | the tree fitted to real prices |

---

## 2026-11-16 night: round two (`round2.py`): the ceiling, copies with a slot left, sales with no price

Owner: "run the second round on slots-left copies and unpriced items". On top of `cells.py` (round one, unchanged
and still reproducible). Data refreshed first: 28,225 equipment sales, 542 items, 6.0 days end to end, 24,549 of them
read from the game server's data (the last 1.2 days: still under two days of full stats). Research only; nothing wired
in. Every choice checked as in round one: held-out items (5 folds) AND picked on the earlier half -> scored on the
later half; kept only when it holds in both.

### What changed in the formulation (kept)

1. **The strictly-better-copy ceiling lowers the gap price only**, before it is mixed with the identical sales and
   asks; a price that real identical sales or asks give is never lowered (`CEILING = "gap"`). On the refreshed data
   round one's ceiling on the final price made the main number worse (20.9% without -> 21.2% with): a third of the
   sales sell above a strictly better listed copy, so lowering a price real sales support is wrong, while lowering a
   formula price is right (73% -> 37% on those). 21.2% -> **20.5%**, each sale equal 31.3% -> 29.9%; picked in 5 of 5
   folds; picked on the earlier half and the later half's own best (21.0%).
2. **A clean price from any earlier clean normal sale**, 1 or 2 too (round one needed 3): the formula then has
   something to stand on. Priced: 93.0% -> **96.6%** of the mesos. What it newly prices (534 sales, 4.0% of the mesos)
   misses by **37.1%** (each sale equal 140%): finished 30.2%, slots left 18.2%, clean normal 44.6%, clean unusual
   56.1% (each sale equal 230%: the formula on rolls, its known weak spot), no points 73.3%. Earlier half 32.4%, later
   half 80.9% (the later ones are rarer items): **low-confidence prices**.
3. **A scrolled copy with a slot left**, as its gap price: half [the formula counting the copy "as it is" (the same
   stats, no slot left) plus half of what it could still become on top, moved by the nearest match] + half
   [`tree.py`'s per-item fitted tree]. Slots left with points, like for like: 44.3% -> **40.7%**, each sale equal
   67.5% -> 60.1%, lean -6.6% -> +5.6%; picked in 4 of 5 folds over every version tried (the fifth: the same with 0.75) and 5
   of 5 against round one's and the tree's half alone; the later half 37.6% -> 34.0% (picked on the earlier half).
   The two halves are 0.5 and 0.5, not fitted finer: the later half alone would take less of "what it could become".

### Scores (price-weighted miss; each sale equal; lean; share of the mesos priced)

Round one's final -> round two's final, 28,225 sales:

| Kind of copy | mesos | miss | each sale equal | lean | priced |
|---|---|---|---|---|---|
| clean, normal stats | 20% | 20.4% -> 19.3% | 23.7% -> 21.8% | +8.6% -> +5.8% | 95% -> 96% |
| clean, unusual stats | 31% | 22.5% -> 22.4% | 43.3% -> 46.9% | -1.2% -> -4.4% | 91% -> 95% |
| scrolled, finished, points | 42% | 17.2% -> 18.1% | 28.3% -> 29.0% | -0.7% -> -0.5% | 94% -> 97% |
| scrolled, slots left, points | 6% | 44.1% -> 36.8% | 67.2% -> 60.7% | -5.9% -> +7.1% | 83% -> 98% |
| scrolled, no points | 1% | 46.8% -> 45.0% | 41.3% -> 39.7% | +15.5% -> +9.8% | 98% -> 100% |
| **all** | | **21.2% -> 21.0%** | 31.3% -> 31.2% | +0.9% -> +0.1% | **93% -> 97%** |

The overall number barely moves because round two prices 4% more of the mesos, at 37%. Like for like, on the sales
round one priced:

| Kind of copy | miss | each sale equal | lean |
|---|---|---|---|
| clean, normal stats | 20.4% -> 18.9% | 23.7% -> 21.5% | +8.6% -> +5.6% |
| clean, unusual stats | 22.5% -> 20.9% | 43.3% -> 42.7% | -1.2% -> -3.3% |
| scrolled, finished, points | 17.2% -> 17.7% | 28.3% -> 28.6% | -0.7% -> -0.9% |
| scrolled, slots left, points | 44.1% -> 40.7% | 67.2% -> 60.1% | -5.9% -> +5.6% |
| scrolled, no points | 46.8% -> 44.5% | 41.3% -> 39.6% | +15.5% -> +11.1% |
| **all** | **21.2% -> 20.4%** | 31.3% -> 29.6% | +0.9% -> +0.1% |

Step by step (overall): round one 21.2% (93% priced) -> ceiling on the gap price only 20.5% -> the missing clean
price 21.1% (97% priced) -> a slot left 21.0%. Later half, like for like: 22.1% -> 20.4%. By fifth of the items, like
for like: 23.2 / 25.7 / 22.3 / 28.6 / 16.9% -> 22.4 / 25.2 / 21.2 / 27.4 / 16.3%. Still without a price: 1,196
sales, 3.4% of the mesos (items never sold clean normal before).
Finished copies get 0.5 worse like for like: the ceiling on the final price helped them a little (17.4% -> 17.2%; a
ceiling on the final price for finished copies only gives 20.4% overall, 4 of 5 folds: not kept, a rule per kind
for 0.1), and the newly priced sales as nearest-match neighbours cost them another 0.3 (they help the other kinds by
as much; filling only the missing prices instead scores the same 20.5% overall).

### 1. Scrolled copies with a slot left: what was measured

- **1a. The local tree from real prices: lost.** value = max(as it is, best scroll kind of p x price(success cell) +
  (1-p) x price(failure cell) - the scroll), the cells' prices from the lookup, the formula where a cell has none.
  Alone on slots-left copies with points: 83.9% (with the nearest-match move 69.7%) against 59.6% for round one's gap
  price; inside the combination 46.6% against 44.3%; beside the comparables worse still (47-53%). A real price for
  one or more next cells exists for 305 of 726 copies; even there it loses (58.6% against 47.0%).
- **Why: the bet does not hold in real prices.** On the 355 copies whose success and failure cells both have a real
  price (no formula anywhere), the copy sold at **x0.86 of the bet's value** (median; with points x0.71), a quarter
  under x0.51 and a quarter over x1.41. The same relation backwards as a ceiling (a copy can't be worth more than
  what makes scrolling its priced parent a fair bet) is broken by 58% of 1,395 sales; as a cap it takes 20.5% to
  21.7%. So slots-left copies sell well under what scrolling them is worth on paper, and loosely.
- **1d. A margin.** A margin d on the local tree's bet centres the lean at about 0.8 but does not beat round one's
  gap price (62.5% at 0.8). The same idea on the formula works: "as it is + lam of what it could still become" alone
  gives 64.4% at lam 0.5 with no lean, against 79.9% and a -27% lean for the formula (lam 1). Kept at 0.5 (above).
- **1b. The per-item fitted tree** for the slots-left gap price: 42.5%; half of it and half of round one's gap price
  42.3% (each sale equal 64.5%); with the lam 0.5 formula as the other half 40.7% (kept).
- **1c. Why identical slots-left copies sell 28-30% apart** (finished ones 9%): sellers don't agree either. The live
  asks of one cell are x2.18 apart highest to lowest (median; a quarter over x10) against x1.48 for finished copies;
  a sale lands at the lowest ask (-2.5%) but 14.4% under the 10th percentile. It is not failed slots (27.3% without,
  32.8% with), not first-sight sales (28.0% against 33.9% seen listed). The price-weighted number rests on a few
  sales: 8 of the 217 are 1M or more and miss by 45% (lean +33%). The simple fixes did nothing: the lowest ask
  instead of the 10th percentile 44.1%, sales only 46.2%, the last 3 sales 44.4%, more weight on the gap price
  45.7-47.9% (base 44.3%).

### 2. Sales with no price (7.4% of the mesos, 1,730 sales: no clean price for the item yet)

3,112 sales (10.5% of the mesos) have no clean price; 1,382 of them are priced anyway by identical sales or asks
(`cells.py` needs no clean price for those). For the rest, each fallback clean price, simplest first:

| fallback | newly priced | miss | each sale equal | lean |
|---|---|---|---|---|
| **1-2 earlier clean normal sales (kept)** | 534 sales, 4.0% of the mesos | 37.1% | 140% | -0.9% |
| the lowest 10% of the live clean normal asks | 157, 0.3% | 65.7% | 168% | -5.1% |
| the exported fair line (every copy mixed) | 1,730, 7.4% | 53.6% | 116% | +4.8% |
| similar items (same type, level within 10) | 773, 1.9% | 114.6% | 155% | +45.0% |
| similar items, moved by the item's other sales | 773, 1.9% | 94.9% | 204% | +27.3% |
| the item's 3 nearest earlier sales as they are (no formula) | 495 more, 1.6% | 127.5% | 53% | +73.0% |

- As a clean price for clean normal sales themselves, 1-2 earlier sales are as good as round one's (26.2% on the 598
  sales that have only them, against ~29% for the usual clean price); live asks need 3+ to be good (1 ask 69.0%, 2
  asks 29.1%, 3+ 17.9%) and round one already uses 3+; the fair line sits 45% low and misses by 56%.
- Asks after sales add 63 sales (0.2% of the mesos): left out. The fair line and similar items would price everything
  but at 53-115%: left out; those 3.4% stay unpriced.

### 3. Why clean normal copies lean high (+8.6% in round one's final)

- **Mostly the yardstick.** Weighted by the sold price +8.6%; weighted by the model's price -1.7%; each sale equal
  +2.6%; the middle sale +0.1%. A price that is right in the middle still leans when every sale is weighted by its own
  sold price (with this spread a bell-shaped miss alone would show about +17%). 518 sales (3.4%) that sold over 2x the
  price carry 68% of it.
- **Partly round one's ceiling**: without it +5.5%; with it on the gap price only +5.7% (kept).
- What is real: copies seen listed first and then sold go 5.0% above the price at the middle (2,715 sales), and
  "normal" hides stats no scroll of the type raises (55 items have 2+ clean normal cells with 5+ sales each, x1.49
  apart at the median). The lookup already keeps those cells apart; no fix made.

### Tried and lost in round two (so nobody repeats it)

- The local tree as the gap price, beside the comparables, only where a next cell has a real price, with a margin
  0.97-0.8; the parent-cell ceiling.
- For slots-left copies: no asks, the lowest ask, the last 3 sales only, a heavier gap price.
- Fallback clean prices from the fair line, similar items (plain or moved), the nearest sales as they are.
- Not in scope but measured: counting only 0.75 of a clean copy's roll leaves the main number where it is (clean
  unusual 21.0%) and helps the cheap ones (each sale equal 43.0% -> 38.9%); the folds split 3 / 2 for leaving it.

### What is left

1. **Copies with a slot left** still miss by 41% like for like; identical ones sell 28-30% apart, so about 30% is
   the floor today. They are 6% of the mesos.
2. **3.4% of the mesos have no price** (items never sold clean normal); the fallback-priced 4% are low confidence.
3. **Clean copies with unusual stats in the gaps** (7.6% of the mesos, ~55%): the formula on rolls; the 0.75 lead
   above.
4. **Finished copies in the gaps** are the largest gap by mesos (17.6%, ~27%).
5. The two-stat tree, location, and more days of data, as in round one's list. Rerun `round2.py` as data grows: it
   now has about ten tuned choices on under two days of full stats.

### Running it

```
.venv-research/bin/python research/equip_scrolled/data.py /tmp/ov.pkl
.venv-research/bin/python research/equip_scrolled/round2.py /tmp/ov.pkl    # self-check, round one's printout, then round two (~15 min)
.venv-research/bin/python research/equip_scrolled/round2.py                # the self-check alone
```

`round2.py`: the local tree and its ceiling (`Local`, `ceiling`), the combination with the ceiling on the gap price
(`combo`), the fallback clean prices (`no_price`), the three investigations (`spread`, `better_copy`, `lean`) and the
round one -> round two table (`final`). The printout stays local (`round2_report_2026-11-16.txt`).

## 2026-11-16 late night: round three (`fundamental.py`): the first-principles formulation, tested as written

The owner asked for the simplest formulation that is fundamentally right (a wearer or a reseller buys; no arbitrage),
written down BEFORE any test, then tested. Bar: at most 0.9 x round two's miss. **It does not meet the bar: it ties
round two (20.9% -> 20.7%, ratio 0.99) with three chosen numbers instead of about ten.** Data: 28,916 equipment
sales, 546 items, 6.1 days end to end; 25,238 sales with the game server's full stats (the last 1.3 days).

### The formulation (as written before the test)

```
W(E)    = plain value + m x (r^E - 1)       a wearer's price of a finished copy with E points (the roll included)
          above the perfect 60% copy: no more compounding, each point adds what the last one below added
V(E, L) = max( W(E), best scroll kind at this node of  p x V(pass) + (1-p) x V(fail) - the scroll's fair price )
m       : per item, so that V(clean normal copy) = its clean price B        (a fair bet, no fee, no margin)
fair    = W + lam x (V - W)                 lam: the share of the scrolling upside a buyer pays for
```
plain value measured (the item's own used-up no-point sales, else its type's share of B: Outfit 0.26, Hat 0.48,
Shoes 0.66, Bottom 0.82, every other type 0.70 = the all-type median, too few sales of their own). Then real prices,
location taken out first: (1) identical copies: the scroll recipe (half the last 20 sales' median, half the lowest
10% of 3+ live asks; sales alone x 1.05; asks alone as they are); (2) none: the formula moved to the item's nearby
earlier sales by n / (n + n0); (3) better is never cheaper (sale-based prices of the item's other cells). Chosen
numbers: r, lam, n0. Details and the exact rules: the top of `fundamental.py`.

### Scores (price-weighted miss; each sale equal; lean; both price 97% of the mesos, the same sales)

| | round two | round three as formulated (r 1.5, lam 1.0, n0 1) | ratio |
|---|---|---|---|
| clean, normal (20% of the mesos) | 19.1% / 21.8% / +5.6% | 17.5% / 22.3% / +2.7% | 0.92 |
| clean, unusual (31%) | 22.4% / 46.5% / -4.5% | 21.7% / 43.9% / -0.5% | 0.97 |
| scrolled, finished (42%) | 17.9% / 28.7% / -0.5% | 19.1% / 29.9% / +1.9% | 1.07 |
| scrolled, slots left (6%) | 37.0% / 61.4% / +7.0% | 32.8% / 69.9% / +7.9% | 0.88 |
| scrolled, no points (1%) | 45.7% / 39.6% / +7.9% | 54.9% / 44.4% / +13.8% | 1.20 |
| **all** | **20.9% / 31.1% / +0.0%** | **20.7% / 31.0% / +1.9%** | **0.99** |

Later half of the sales 20.3% against 20.3%; by fifth of the items 19.4 / 27.3 / 24.2 / 23.5 / 17.5% against round
two's 20.1 / 27.8 / 24.8 / 26.6 / 16.9%. With the numbers guessed before the test (lam 0.6, n0 3): 21.5% (1.03).

### The three numbers (5-fold by item; picked on the earlier half -> later half)

- **r 1.5**, sharp: 1.4 gives 21.5%, 1.6 21.9%, 1.3 and 1.7 23.6%. Every fold picks 1.5.
- **lam 1.0, the edge of the grid**: 0.6 gives 21.4-21.5%, 0.4 22.2%. 4 of 5 folds pick 1.0 (one 0.9); the earlier
  half picks 1.0. **The "buyer pays a share of the upside" discount is not supported**: with this ladder the formula
  already prices low (sales land above it), so any discount makes it worse.
- **n0** flat: 1 gives 20.7%, 3 20.8%, 10 21.1% (folds 3 for 1, 2 for 3).

### The pieces, one at a time off (all / the gaps, 32% of the mesos / slots left / clean unusual)

| | all | gaps | slots left | clean unusual |
|---|---|---|---|---|
| as formulated | 20.7% | 35.8% | 32.8% | 21.7% |
| lam 0 (the wearer's value alone) | 24.6% | 51.3% | 85.3% | 26.0% |
| top: compounding without end | 20.8% | 36.0% | 33.3% | 21.9% |
| top: flat above the perfect 60% copy | 21.0% | 36.8% | 34.0% | 21.6% |
| one scroll kind from here on (ov.py's bet) | 21.7% | 39.4% | 44.1% | 23.1% |
| location left in | 20.9% | 36.0% | 33.1% | 21.7% |
| without rule 3 (better is never cheaper) | 21.7% | 39.5% | 34.6% | 23.3% |
| rule 1 with round two's weights (sales n : asks 2) | 20.5% | 35.8% | 32.3% | 21.6% |
| without rule 2's move | 21.7% | 39.5% | 32.6% | 22.1% |
| the formula alone, no real prices | 40.3% | 46.2% | 39.1% | 67.6% |

- **Rule 3 and rule 2 each earn a point.** Rule 3 moves 6,196 prices (15% of the mesos): in the gaps 52.9% -> 31.5%
  (963 sales); where identical sales or asks give the price it changes nothing (19.1% -> 19.4%).
- **Location does almost nothing**: the factors are tiny (the middle half of the 800 channel x room cells within
  0.986 - 1.003, extremes 0.970 - 1.047). Leak check on the later half: left in 20.4%, factors from every sale
  20.3%, from the earlier half only 20.2%.
- **The top barely matters** (linear 20.7, compounding 20.8, flat 21.0).
- **The scroll recipe is not better than round two's weights** (20.7% against 20.5%, 5 of 5 folds for the weights).
- **The best scroll kind at each node beats one kind** in the combination (20.7% against 21.7%), mostly on slots-left
  copies (32.8% against 44.1%).

### Slots left and clean unusual (what the owner asked to be accounted for)

- Slots left: overall 37.0% -> 32.8% (lean +7.0% -> +7.9%), in the gaps 43.5% -> 34.9% (each sale equal worse:
  77% -> 90%). Clean unusual: overall 22.4% -> 21.7% (lean -4.5% -> -0.5%), in the gaps 50.1% -> 43.9%.
- One lam serves both, and it is ~1: the best lam in the gaps is 1.0 for slots left (34.9%; 0.6: 50.2%) and 0.9 for
  clean unusual (43.7%; 1.0: 44.0%; 0.6: 46.8%). Both still lean positive at lam 1 (sold 11% and 6% above the
  price): the formula is low there, not high.
- In time the slots-left choice is weak: picked on the earlier half, lam 1.0 scores 43.2% on the later half.

### The anchor (does the fair bet on the clean copy agree with what finished copies sell for?)

**No, not with the best scroll kind at each node.** Finished copies with points sell 17.0% above the formula at
r 1.5 (miss 28.7%; in the gaps +24.1%), at every level of points (+9% to +27%). With ov.py's one kind from here on
the lean is +1.8% (miss 23.4%). Free mixing with the cheap 10% scrolls makes the bet on a clean copy look better than
scrollers treat it, so the fair bet puts the ladder about 15% too low. The move to nearby sales (rule 2) and the
positive lean absorb it, which is why lam 1 wins: the two errors partly cancel. That is a fit, not the principle.

### Post-hoc variants (changed after seeing the scores; NOT the formulation as written)

- **One scroll kind from here on, lam chosen again**: the anchor is right (+1.8%) and lam comes out at 0.6 (3 of 5
  folds), the discount the formulation expected; clean unusual in the gaps likes 0.6 too (44.7%). But overall it is
  worse: 21.4% (ratio 1.02), slots left 45.5%, later half 21.3% against 20.3%.
- **Round two's weights in rule 1 and rule 3 on the gap price only**: 20.4% (ratio 0.97; 4 of 5 folds; later half
  19.4% against round two's 20.3%). Slots left 32.3%, no points 44.7%, finished 18.6%.

### Post-hoc, the owner's follow-up (2026-11-17): the anchor apart from the pricing; the 60% scroll only

Asked: one simple adjustment so "the best scroll at each step" stops pricing finished copies low (19.1% -> round
two's 17.9%), three chosen numbers, the other gains kept. Each version re-picked on the same grids with the same two
checks. Price-weighted miss; finished copies' lean in brackets; anchor = finished sales against the formula alone.

| version (post-hoc unless said) | r / lam / n0 | all | finished | slots left | clean unusual | later half, all | anchor |
|---|---|---|---|---|---|---|---|
| round two | | 20.9% | 17.9% (-0.5%) | 37.0% | 22.4% | 20.3% | |
| as formulated: best scroll at each node | 1.5 / 1.0 / 1 | 20.7% | 19.1% (+1.9%) | 32.8% | 21.7% | 20.3% | +17.0% |
| A. level from the best single kind, pricing as formulated | 1.5 / 0.6 / 3 | 21.2% | 18.7% (-1.9%) | 45.1% | 21.6% | 21.4% | +1.8% |
| A. level from the 60% scroll alone | 1.5 / 0.5 / 1 | 21.7% | 19.0% (-4.8%) | 49.0% | 22.2% | 20.9% | -16.8% |
| A. level from the most sold kind | 1.4 / 0.4 / 3 | 22.5% | 19.9% (-4.6%) | 53.8% | 22.5% | 21.6% | -23.1% |
| B. free mixing over kinds with 10+ sales | 1.5 / 1.0 / 1 | 20.7% | 19.1% | 32.8% | 21.7% | 20.3% | +17.0% |
| C. each item's ladder moved once to its own finished sales | 1.7 / 0.5 / 1 | 31.0% | 36.7% | 59.5% | 26.5% | 24.2% | -19.0% |
| D. the 60% scroll only, the bet and every tree | 1.4 / 0.5 / 3 | 21.9% | 19.3% (-5.8%) | 47.7% | 22.4% | 20.5% | -25.8% |
| rule 1 with round two's weights, rule 3 on the gap price only (above) | 1.5 / 1.0 / 1 | 20.4% | 18.6% (+1.5%) | 32.3% | 21.5% | 19.4% | +17.0% |

- **None of A-D brings finished copies back to 17.9% without giving up the other gains.**
- **A fixes the anchor and breaks the rest.** With the level from the best single kind the ladder is right (+1.8%)
  and lam comes out 0.6, as the formulation expected (clean unusual in the gaps: 0.6, 3 of 5 folds); but the
  best-scroll tree on that higher ladder overprices slots-left copies (45.1%) and the total is worse (21.2%; later
  half 21.4%; folds scattered). The low ladder and lam 1 were cancelling each other.
- **B changes nothing**: every kind that matters has 10+ sales, the 10% scrolls too.
- **C is clearly worse** (the simple version: the item's m x the median sold / formula of its earlier finished
  sales, by n / (n + n0); it differs from rule 2 in moving the ladder itself, so slots-left and clean copies inherit
  it, from finished sales at any distance; it overshoots).
- **D, the 60% scroll only, fits worse than the best scroll at each step and than A** (21.9% against 20.7% and
  21.2%; slots left 47.7%). All 50 families have a 60% scroll; where it has no price at a sale the most sold kind
  stands in.
- **Finished copies don't lose in the tree at all.** In the gaps the formulation equals round two (30.6% against
  30.7%, 578 sales). The loss is in the finished copies that have identical sales or asks (886 sales, 24% of the
  mesos): round two 10.0%, as formulated 11.9%, with round two's weights and rule 3 on the gap price only 11.2%.
  That is rule 1 and rule 3, not the anchor. Dropping the x 1.05 does nothing (19.1%); every earlier sale alone
  19.3%.
- So the one simple change that helps stays the last row: 20.4% overall, finished 18.6%, slots left 32.3%, later
  half 19.4% against round two's 20.3%; three chosen numbers. Finished is closer, not back at 17.9%.

### Honest verdict and what is left

1. The formulation is simpler (3 chosen numbers) and as accurate as round two, not better: 0.99, or 0.97 with the two
   post-hoc changes. The bar of 0.9 is not met overall; only slots left (0.88) meets it, on the price-weighted
   number only.
2. Two thirds of the mesos are priced by identical copies in both rounds; those misses (17-22%) are the sellers'
   own spread and no formula moves them. The gaps (32% of the mesos) miss by 35.8%.
3. Its two ideas did not hold as principles: lam (the share of the upside) is 1, and the fair bet with free choice
   of scroll kinds sets the ladder ~15% low. The version where both hold (one kind, lam 0.6) fits worse.
4. Finished copies (42% of the mesos) are slightly worse than round two (17.9% -> 19.1%): the largest remaining piece.
5. Still under two days of full stats; both checks come from the same days.

### Running it

```
.venv-research/bin/python research/equip_scrolled/data.py /tmp/ov.pkl
.venv-research/bin/python research/equip_scrolled/fundamental.py /tmp/ov.pkl central/central.db /tmp/round2.npy   # ~12 min the first time, ~6 after
.venv-research/bin/python research/equip_scrolled/fundamental.py           # the self-check alone
```

Needs `central/fair_web` (the Fair export) for the location factors. Small changes elsewhere, behaviour unchanged:
`ov.py` (the ladder as a method, W kept beside V), `cells.load` (an optional location table),
`research/rooms/room_tables.py` (`premiums` takes an end time). The printout stays local
(`round3_report_2026-11-16.txt`).

## 2026-11-17: the formula on its own (`standalone/`)

The owner asked for a formula that prices a copy by itself, almost as accurately as the identical copies' median, and
gave the check: fit on all the data, then price each copy as if no identical or similar copy existed. On the 10,706
non-normal sales that have identical copies the identical copies' own price misses by 12.7% (price-weighted), today's
formula alone by 41.9%, a closed-form "ledger" by 26.2% (typical copy 15.9% / 68.3% / 22.9%), and the ledger with each
item's own numbers from its other copies (earlier sales, never the identical ones) by 20.4% (19.8%); today's website
rule on those copies 36.6% (67.5%). Everything is in `standalone/README.md`. Research only.

---

## 2026-11-19: implied pricing (`implied.py`), the owner's chain

Research only: nothing here is on the website or in buying. Owner: a copy is its clean base (the normal clean copy,
or its odd roll's own clean value), its odd stats and its scrolls; states nobody sold are backed out of those that
sold: a success is `(v + s)(1 + m)` with s the scroll's fair price then, a failed slot `(1 - d)`. The formulation,
each choice and the owner's words: `implied.py`'s docstring.

Walk-forward on the sales of 2026-11-15 16:41 to 11-19 08:57: refits every 12 h from day 2 on, 34,249 sales priced
from what sold before them, never from their own state's sales (identical copies are priced apart). Price-weighted
/ typical miss / lean (+: sold above):

| version | all sales | later 3 windows |
|---|---|---|
| one m per scroll, one d per item (the owner's first form) | 52.4% / 14.3% / -3.5% | |
| m and d backed out of sold pairs one step apart only, priced from the nearest sold states | 72.7% / 15.7% | |
| m rising with level (a_x + b j), d split clean / scrolled, a clean d per roll | 37.9% / 14.0% / +6.8% | |
| + the cheapest of all possible paths (owner) | 33.4% / 14.0% / +12.0% | |
| + asks in B (fair_simple's 0.2) | 33.2% / 13.9% / +12.1% | |
| + unsold asks (1 h) as upper bounds in the fit | 34.6% / 13.9% / +20.1% | |
| **cheapest path, no asks (owner: "drop all features incorporating asks"), pull 1** | **33.3% / 13.9% / +11.0%** | **29.5% / 14.3% / +5.4%** |
| the website's formula (model.py, rule 3 included) | 29.0% / 14.7% / +7.6% | 31.7% / 15.8% / +9.2% |

The pull toward the type's values (N0, sales' worth): 0.1 34.0%, 0.25 33.5%, 0.5 33.0%, 1 33.3%, 2 33.4%, 5 34.6%,
10 35.7%, 20 38.6%, 50 43.6%: the type's values sit below the items' own sales (the lean grows with the pull); flat
from 0.25 to 2, 1 best on the later half.

By kind (all sales, implied vs the website's formula): clean odd rolls 33.4% vs 47.1%; copies with 3+ identical sales
(their own hidden) 18.8% vs 22.6%; scrolled copies 41.8% vs 24.5%; copies with 0-2 identical sales 62.1% vs 39.5%.
In the later half (more history) the implied model is better overall and on the typical copy everywhere, and still
worse price-weighted on scrolled copies (34.1% vs 26.1%) and on copies without identical sales (53.0% vs 46.8%).

Findings: a ladder's step isn't one m (Work Gloves attack: below the scroll's cost at the bottom, x2.4 near the top);
a failure on a clean copy with a premium roll wipes most of it (Work Gloves +1 crit: 475k clean, 44k one slot failed)
while one on a scrolled copy costs about 25%; clean + scroll price is no floor (1-success copies with a Lesser or
Intermediate sold at about half of it); unsold asks don't bound value here (89% of equipment sales were already sold
at the shop's first visit: what stands unsold is what was overlooked, not what is overpriced).

The data: 77,945 equipment sales since 2026-11-09 23:00; the 21,471 before 2026-11-15 16:41 have no game server stats
(no success count), so neither formula prices them; 56,394 since (4.17B mesos). The test above scores 34,249 of them
from 11-16 16:41 (the first 24 h only fit), the later half 11,825 from 11-18 04:41. With the first fit 6 h after the
first sale and a refit every 6 h (FIRST=6 STEP=6), 45,810 sales from 11-15 22:41: implied 34.9% / 13.8%, the website's
formula 28.3% / 14.5%; implied better on 11-18 (24.1% vs 26.9%) and 11-19 (31.9% vs 32.5%), worse on 11-16 (44.1% vs
26.3%: little history). By section (price-weighted, implied vs formula): better on odd clean rolls (34.0% vs 46.7%),
copies with 3+ identical sales (18.2% vs 21.7%), scrolled copies whose state sold before (finished 10.4% vs 13.9%),
Hat, Top, Bottom, Earrings; worse on scrolled copies without identical sales (finished 70.6% vs 28.6%, slots left
79.2% vs 44.2%), Gloves, Outfit, Shield, Dagger. Typical miss: implied better nearly everywhere.

    .venv-research/bin/python research/equip_scrolled/implied.py central/research.db out.pkl [N0=1 ...]   # ~2 min

### 2026-11-19 evening: the ladders per equipment type (owner: "implied as a base ... outperform the formula in all categories")

What the formula had that implied lacked, found by reading both (`ledger_price.py`, `fundamental.py`, `model.py`): its
ladder's shape is market-wide and each item only moves its level (the median of its own sales against the ladder,
n / (n + 3)); implied fitted each item's own shape, so thin items (1-9 scrolled sales) got nonsense (100-205% against
26-35%), and one slope per item across its families made Work Gloves' magic attack and crit ladders as steep as its
attack ladder. Changes, each kept only if it scored better (whole stats period, 45,810 sales from 11-15 22:41, the
better/worse-copy guard on; price-weighted / typical):

| step | all | new scrolled finished | scrolled, slots left |
|---|---|---|---|
| per item fits (above) | 34.9% / 13.8% | 70.6% | 61.9% |
| ladders per type, each item a level | 28.6% / 14.3% | 41.2% | 71.6% |
| an item's level per scroll family, a value per open slot | 26.9% / 14.3% | 34.7% | 67.7% |
| the first failure apart from later ones | 26.4% / 14.3% | 34.8% | 55.6% |
| the pull 0.5 (**now**) | **25.9% / 14.3%** | 33.7% | 55.8% |
| the website formula | 28.3% / 14.5% | 28.6% | 41.9% |
| tried, worse: a step per point of the stat (MODE 1) | 32.3% | 56.5% | 72.5% |
| tried, worse: levels counted within a family (LOCAL 1) | 29.0% | 43.4% | 71.1% |
| tried, worse: a scrolled copy's roll as a value per point on top (ROLL 1) | 29.2% | | 57.8% |

Implied now wins overall, every day but 11-16 (26.7% vs 26.3%), on copies with 1-2 and 3+ identical sales, clean odd
rolls (32.1% vs 46.7%), clean copies with failed slots (47.9% vs 53.5%), scrolled copies whose state sold before,
perfect copies (17.5% vs 21.8%), and Gloves, Claw, Earrings, Dagger, Cape, Hat, Bottom, Polearm, Top. Still behind:
scrolled copies of new states (finished 33.7% vs 28.6%, slots left 71.7% vs 44.2%), clean normal copies (18.1% vs
18.0%: B), Outfit (49.5% vs 43.5%), Wand (24.4% vs 14.8%), Shield (28.2% vs 18.8%). The guard (never above the
cheapest better copy's sales, never below a worse one's with 3+) comes from model.py's bounds, not implied.py.

### 2026-11-19 night: ladders at three levels (owner: "whole scroll ladder, whole equipment group ladder, item ladder etc and different pulls between them")

Each switch alone, then together (whole stats period, the guard on; price-weighted overall / new scrolled finished
states / scrolled with slots left):

| version | all | typical | new finished | slots left |
|---|---|---|---|---|
| before (types, each item a level) | 25.9% | 14.3% | 33.7% | 55.8% |
| item ladders pulled to the type's, pull 1 / 4 / 16 | 30.4% / 27.9% / 26.2% | | 55.4% / 43.5% / 35.2% | |
| market ladder the types are pulled to, pull 1 / 4 / 16 | 25.4% / 25.4% / 26.6% | | 31.0% / 31.5% / 36.1% | |
| older sales weigh less, half-life 1 / 2 days | 27.1% / 26.6% | | | |
| B the median of the last 50 (the formula's) | 25.5% | 13.9% | 32.6% | |
| market pull 2 + that B | 25.2% | 13.9% | 31.1% | 58.4% |
| + levels counted up to 5 (**now**) | **25.0%** | **13.9%** | 30.3% | 57.3% |
| tried: open slots by the fair bet on the chain's own m and d | 32.2% | | | 614.7% |
| tried: a separate open-slot value before any failure | 25.1% | | | 60.4% |
| the website formula | 28.3% | 14.5% | 28.6% | 41.9% |

The fair bet on open slots blows up because the chain's m's are fitted to sales, not solved so that scrolling a clean
copy is a fair bet (the formula's); with them scrolling always looks profitable.

Now implied wins overall, every day but 11-15 (24.1% vs 23.9%), copies with 1-2 and 3+ identical sales, clean odd
rolls (31.4% vs 46.7%), clean copies with failed slots, scrolled finished copies overall (22.3% vs 22.8%; those whose
state sold before 10.5% vs 13.9%), clean normal (18.0% vs 18.0%), and Gloves, Claw, Earrings, Dagger, Cape, Hat,
Bottom, Polearm, Top. Still behind: new scrolled finished states (30.3% vs 28.6%), slots left (57.3% vs 41.9%), copies
without identical sales (44.9% vs 43.6%), Wand (24.7% vs 14.8%), Shield (24.9% vs 18.8%), Outfit (44.4% vs 43.5%).

### 2026-11-20: every remaining gap reviewed (owner: "review all the gaps in detail ... what intuitively and simple can improve the fit")

What each gap was, from the copies behind it (`implied.py` at 25.0%):
- **Slots left** (57.3% vs 41.9%): entirely copies with no failure yet (k=1 64%, k=2+ 139%, far too low); copies that
  failed already were won (46% vs 48%, 23% vs 40%).
- **Wand** (24.7% vs 14.8%): one expensive wand's long chain (Cromi, base ~2M: 30M, sold 9.4M) and clean wands with an
  attack roll on top of a magic attack roll (a class nobody sold, fell back to the normal roll).
- **New finished states** (30.3% vs 28.6%): the Wand chains and thin weapon types (Spear, Two-handed Axe, Staff,
  Shield) 30-50% low: the market's ladder mixed gloves' attack (+1 is huge) with a spear's (+1 on 60).
- **Shield** (24.9% vs 18.8%): clean Mystic Shields rising (sold 1.3-1.4M, B ~0.95M) and thin scrolled shields.
- **Outfit**: all of its excess in perfect-so-far robes (Blue Sauna Robe 2 successes, 8 open: 1.9M, sold 6.5M).

Tried (each alone, then the winners together; price-weighted overall / the section it was for):

| change | all | target |
|---|---|---|
| **a roll nobody sold starts from the item's nearest sold roll** (kept) | 24.9% | clean odd 31.4 -> 30.9%, Wand 23.7% |
| **the market ladder apart for weapons and armor** (kept) | with the next: | |
| **an extra m per tier for a success on a copy with no failure yet** (kept) | together **23.9%** | new finished 26.7%, Shield 21.6% |
| the clean base added, not compounded | 26.6% | Wand 20.6% but new finished 37.4% |
| a plain share kappa of the base flat, the rest compounding (per type) | 25.2% | Wand 21.4%, Outfit worse |
| open slots by the expected path of the best kind (all kinds / 100% and 60% only) | 29.5% / 29.7% | slots left 326% |
| open slots as the average over outcomes, capped at the item's dearest sale | 25.8% | slots left 142% |
| an odd roll only in stats the type has scrolls for | 26.8% | clean normal 27.7% |
| B from the last 20 sales | 25.1% | |
| a rise per level per scroll, not per family | 25.3% | |

Open slots can't be priced from the chain: its m's are fitted to sales, so scrolling on looks like free money and any
option value built on it (fair bet, expected path, outcome average) explodes or overprices. The formula's fair bet
works because its ladder is solved so that scrolling a clean copy breaks even.

Now (`implied.py` defaults, 24.0% / 13.9% against the formula's 28.3% / 14.5%): implied wins every day, copies with 0,
1-2 and 3+ identical sales, clean odd rolls, clean copies with failed slots, scrolled finished copies (new states 27.0%
vs 28.6%, seen 9.8% vs 13.9%), Gloves, Claw, Earrings, Dagger, Cape, Hat, Bottom, Polearm, Top; ties clean normal
(18.0%). Behind: copies with slots left (58.7% vs 41.9%), Outfit (46.7% vs 43.5%, its perfect-so-far robes), Wand
(21.9% vs 14.8%), Shield (21.8% vs 18.8%).

### 2026-11-20: item level, classes and the no-arbitrage relation (owner: "reason intuitively ... then try it")

New data first: everything scraped up to 2026-11-19 22:39 (64,707 equipment sales with stats; scored from 11-15 22:41,
the better/worse-copy guard on). Implied as it was: 24.5% / 14.0%, the website formula 28.2% / 14.7%.

Tried, each alone (price-weighted overall; the sections that moved):

| change | all | |
|---|---|---|
| the owner's relation as a pull, value + scroll >= p (value + scroll)(1 + m) + (1 - p) value (1 - d), at every state with open slots (N_ARB 0.25 / 1 / 4) | 25.9 / 26.4 / 26.4% | perfect-so-far copies lower still (k=1: +31% -> +48% sold above) |
| the same at clean copies only, one-sided | 25.4% | new finished 29.4 -> 32.2%, slots left 58 -> 63% |
| the same, the best kind breaking even (the owner's equality; weight 1 / 4) | 25.5 / 25.3% | Outfit 45.8 -> 43.1%, Wand 20.6 -> 19.0%; scrolled copies worse |
| open slots also by one step of stop-or-scroll (no pull) | 25.6% | slots left 100% (too high) |
| an item's default level moved when no class that can wear it uses the family's stat | 24.5% | Gloves 17.4 -> 16.7%, slots left 56.5%; Shield, Claw worse |
| ... by log(classes that can wear it) | 24.7% | |
| ... by its required level | 24.7% | |

Why the relation doesn't help: at the clean copy the market is already near it (Blue Arten + a magic attack
Intermediate, 390k: expected 0.6 x 550k + 0.4 x 15k = 336k; Work Gloves + an attack Intermediate: ~1.5M expected
for 1.7M), and the fitted chain sits there without being told; further up, copies with open slots sell below the
expected value of scrolling them on (lottery tickets: buyers pay less than the expected value for the risk), so forcing
"no free money" there pulls the success values, and the perfect-so-far prices with them, down. Level and classes act
only through an item's default level, and an item's own sales already set it wherever it has any. None kept; the code
with the switches: commit a302315.

## 2026-11-20: the ladder (`ladder.py`), implied pricing's second formulation

Owner: "brainstorm ideas of different modelling methodologies with first principles ... a simpler model is always
preferred ... test those ideas ... the no identical earlier sales [is] an inherent true test". Research only: not on the
website, not used by buying.

**Result** (every sale to 2026-11-19 22:39 that all three priced: 52,615 sales, 3.91B mesos; walk-forward, the same guard;
`ladder_score.py`; price-weighted miss / typical miss):

| | website formula | the ladder | implied, first formulation |
|---|---|---|---|
| every sale | 28.2% / 14.7% | **20.7% / 13.5%** | 24.5% / 14.0% |
| no identical earlier sale (26% of the mesos) | 41.2% / 28.6% | **31.0% / 26.5%** | 43.0% / 28.6% |
| 1-2 identical | 33.1% / 22.2% | **23.2% / 20.0%** | 26.5% / 20.3% |
| 3+ identical | 21.6% / 12.5% | **15.7% / 11.4%** | 16.5% / 11.8% |
| clean, normal roll | 18.0% / 11.1% | 17.7% / 11.1% | 17.8% / 11.1% |
| clean, odd roll | 43.8% / 29.9% | **27.0% / 23.9%** | 30.5% / 25.0% |
| clean, odd roll, never sold | 57.9% / 36.3% | **40.1% / 34.0%** | 47.3% / 36.3% |
| clean, slots failed | 52.1% / 29.2% | **44.7% / 28.2%** | 46.1% / 29.7% |
| scrolled, finished | 22.6% / 18.6% | **16.1% / 13.1%** | 21.2% / 15.4% |
| scrolled, finished, never sold | 33.2% / 35.0% | **24.7% / 28.5%** | 36.3% / 35.3% |
| scrolled, slots left | 41.0% / 46.5% | **31.9% / 38.2%** | 58.0% / 52.3% |
| scrolled, slots left, never sold | 45.6% / 60.9% | **39.4% / 53.3%** | 96.3% / 67.4% |

By type (price-weighted; formula / ladder): Gloves 19.8 / 15.6, Claw 15.2 / 10.9, Earrings 37.1 / 26.3, Dagger 28.9 / 20.0,
Wand 13.8 / 12.3, Outfit 41.4 / 33.5, Cape 25.4 / 20.7, Hat 58.5 / 33.7, Bow 44.0 / 31.7, Shield 18.1 / 17.1, Polearm
33.3 / 18.7, Bottom 33.1 / 21.2, Top 35.6 / 23.1, Shoes 69.8 / 41.9, Spear 41.9 / 21.2. Every day of Nov 15-19 ahead.
**Still behind the formula** (price-weighted): Staff 21.3 / 23.2 (326 sales; its typical miss is ahead, 17.7 / 17.0) and
One-handed Axe 30.7 / 37.9 (281 sales, 0.4% of the mesos). The website's shown price (identical copies and asks on top
of the formula) is 22.0% on these sales, 39.3% where no identical copy sold. The run takes 20 s (the first formulation: 3 min).

**The formulation** (`ladder.py`'s top has every detail): `price = structure(state) x the item's own level near it`.
- *Structure, from first principles.* A wearer pays for the final stats, so the state is the points gained in a scroll
  family's stat, not which scrolls made them. A finished copy: `W(E) = plain + m (g^E - 1)`. Open slots: the fair bet on
  W. The level m: the clean normal copy's own bet is worth its clean price (break-even: no scrolled sale needed). The
  growth per point g, one per type: the weighted median of the slopes between pairs of one item's copies that differ
  in points (finished copies, and clean copies with different rolls), with the prior 1.5. A clean copy's roll: B x the
  item's own growth per roll point (its clean copies' pair slopes; few: its type's).
- *Level, the implied part.* The item's earlier sales of the same kind, each one's miss against its own structure;
  the nearest states count fully, farther ones less; their weighted median, shrunk by how many and how near.
- No path search, no least squares. Knobs: G0 1.5, KT 100, KI 3, KR 3, H_NEAR 0.5, H_FAR 3, N0 0.5, THETA 0.5.

**What the diagnosis found** (in the order it was found):
1. On never-sold finished copies the two models' misses are only 0.64 correlated; their plain geometric mean scores
   29.1% there (implied 36.3%, formula 33.6%): each had what the other lacked.
2. The first formulation lost on thin items and long chains (items with 1-20 scrolled sales: 42-47% against the
   formula's 30-33%; 6+ successes: 47-62% against 26-32%). Its chain prices the path: Steel Pow +10 crit rate by five
   scrolls 0.60M (sold 3.5M) when the same stats by four scrolls had sold 4.0M.
3. The formula's ladder alone, with no item's sales at all, scores 36.7% on never-sold finished copies; it lost on
   copies with a stray roll counted as scroll points (Emerald Earrings +8 DEX with +1 crit damage: 5.1M, sold 1.1M) and
   on a growth per point that is 110^(1/2N) for every type.
4. Prices are a function of the points: Steel Slain +1..+13 attack 0.30, 0.53, 0.70, 0.89, 1.09, 1.62, 2.35, 3.0, 3.8,
   5.3, 7.0, 9.0, 13.0M; and a clean copy with roll r plus 7 100% scrolls costs what the finished +7+r copy sells for
   (within 5%). The growth per point differs by type: gloves, earrings, capes 1.6; claws, daggers, wands 1.4-1.5;
   bows 1.3; polearms 1.25; one-handed swords and axes 1.05-1.15 (a point is a smaller share of their attack).
5. A scroll's price is set by the best items it goes on: a Crescent Polearm scrolled with 60% scrolls returns a third of
   their cost. So break-even gives only the level's start; each item's own sales set it (the level).

**Tried on the way** (finished scrolled copies unless said; price-weighted, all / never sold):
| | |
|---|---|
| a local correction on top of either model's own prices (the item's earlier misses, nearer states heavier) | worse (27-30% overall): what they leave is noise |
| the point ladder, families added, growth 110^(1/2N), no sales at all | 21.9% / 30.0% |
| + the item's own sales nearest in points, + its other rolls' clean premium | 16.3% / 25.6% |
| g per type by the best fit on earlier sales (grid) | unstable (Outfit 91%); with 30+ sales 17.3% / 27.7% |
| g from pair slopes, prior weight 6-20 | 16.6-18.1%; weight 60-100: 15.8% (kept) |
| a clean roll + N 100% scrolls as a sale of the finished copy | worse, 17.5% (it is a ceiling, not a price) |
| slots left: the tree with one kind's break-even m | 50.2%; m from the tree's own break-even 47.4%; at g 1.5 40.2%; + the item's level 30.9% |
| the type's lean (its other items' median miss) before the item's | no gain overall (21.5 -> 21.3% without) |
| clean copies with failed slots by the tree, THETA 0 / 0.5 / 1 | 46.8 / 44.1 / 45.5% (first formulation 46.2%) |
| clean odd rolls by the tree from the roll, + the item's nearest rolls | 28.9% (first formulation 31.0%); by the item's own growth per roll point (kept) 27.0% |
| a WDEF / MDEF / HP / MP roll counts wherever the type's main scroll raises it | Shield 18.9% but Top 29.6%, Bottom 26.7%; by the price slope (kept): Shield only |
Every knob variant of the finished module scored 20.7-22.0% overall.

**Honest limits.** The knobs were chosen on these same 4.3 days (the score barely moves with them, but it is not a
held-out test). The typical clean copy and which stats' rolls count are from all the sales (as in the formula and the
first formulation). Never-sold copies with slots left lean 0.10 high (log10: buyers pay about 20% under the fair bet;
the formula leans 0.08 high). One-handed Blunt Weapon misses by 300%+ in all three (a few sales).

## 2026-11-20: the ladder's settings searched, and a held-out test (`ladder_tune.py`)

Owner: "test used-up values for all equipments and also every single tuneable parameter ... gradient descent sort of
search ... an existing library ... assess if the numbers intuitively make sense, as we don't want to overfit".
**Result: the settings stay as they were; one fix to the level; the ladder holds on sales it never saw.**

**Held out.** The 6,554 sales scraped after the tuning snapshot (2026-11-19 22:39 to 2026-11-20 08:09; nothing was
ever chosen on them), price-weighted / typical miss; the last column is formula minus ladder in points with a 90%
interval (items resampled):
| | sales | formula | ladder | |
|---|---|---|---|---|
| every sale | 6554 | 32.9% / 16.2% | **23.1% / 14.8%** | +9.8 [+7.5, +12.6] |
| no identical earlier sale | 600 | 64.2% / 33.3% | **43.0% / 30.3%** | +21.3 [+9.3, +35.9] |
| 1-2 identical | 564 | 34.4% / 29.3% | **23.5% / 25.9%** | +10.9 [+6.2, +16.4] |
| 3+ identical | 5390 | 25.8% / 14.3% | **18.6% / 13.0%** | +7.2 [+5.2, +9.8] |
| clean, normal roll | 4382 | 20.3% / 12.0% | 20.0% / 11.8% | +0.3 [-0.0, +0.7] |
| clean, odd roll | 1361 | 47.0% / 30.1% | **29.4% / 23.9%** | +17.7 [+11.6, +29.2] |
| clean, slots failed | 386 | 62.5% / 30.2% | 56.7% / 31.6% | +5.8 [-4.8, +18.6] |
| scrolled, finished | 362 | 27.7% / 22.5% | **16.5% / 14.5%** | +11.2 [+7.1, +16.0] |
| scrolled, slots left | 63 | 58.9% / 37.9% | 61.0% / 37.5% | -2.1 [-8.0, +6.4] (too few to tell) |

**The search.** The score is a step function of the knobs (medians, g on a 0.05 grid, the best scroll kind), so there
is no gradient to descend; `scipy.optimize.differential_evolution` (already installed) searches without one, 7 runs at
a time. To see overfitting, the items were split in two halves (by mesos, alternating) and the search ran on each:
13 knobs (G0, KT, TOP, one used-up share for every type, the weight of an item's own used-up sales, KI, KR, CLEANPAIRS,
H_NEAR, H_FAR, N0, THETA, DL), 507 runs each, target: the mean of the miss on every sale and on never-sold copies.
| the best setting found on | its own half | the other half | the held-out sales (against the settings as they are) |
|---|---|---|---|
| half A | 27.18% -> 26.80% | 23.43% -> **24.00%** (worse) | +0.36 [-0.30, +1.17]; never sold +1.5 |
| half B | 23.43% -> 22.41% | 27.18% -> **27.86%** (worse) | +0.48 [+0.05, +0.96]; never sold +2.3 |
| of all 1014 runs, the best on every sale | 20.51% -> 20.47%, never sold 30.39 -> 30.06 | | +0.21 [-0.22, +0.59]; never sold +1.0 |

Of the 20 best settings on one half, 5% (A) and 0% (B) beat the start on the other. The halves agree on G0 (1.48-1.52),
KT (40-275) and the used-up share (0.36-0.63): the values in use (1.5, 100, 0.5). They disagree on the rest (H_NEAR
0.8-1.3 against 0.2-0.5, N0 0.3-0.7 against 0.08-0.17, DL 0.35-1.3 against 2.0-3.5, KI 2.4-5.5 against 0.4-2.2): noise.
One at a time (60 runs), no knob gains more than 0.14 points; B from the last 10 to 1000 normal clean sales: 20.5-20.7%.

**Not run to convergence.** The two searches ran a fixed 12 generations and were still improving slowly at the end (A
26.94 -> 26.80, B 22.52 -> 22.41 over the last three). A third search on every sale, not seeded with the settings in
use (468 runs from random settings), reached every sale 20.63% / never sold 29.95% (in use: 20.60% / 30.71%) and chose
G0 1.49, a used-up share of 0.49 and TOP 2.25 by itself, the other knobs elsewhere (N0 0.16, H_NEAR 1.35, KT 255); on
the held-out sales +0.34 [-0.39, +1.18], never sold +1.23 [-1.61, +4.58]. The held-out night only tells differences
above about half a point apart: no tuned setting is measurably better, which is not the same as none existing.

**Used-up values** (what a copy with nothing gained and no slot left is worth, as a share of B):
| | tuning days (every sale / never sold) | held out |
|---|---|---|
| as it is: 0.5 for a weapon, else the type's measured share | 20.6% / 30.7% | 23.13% / 42.95% |
| each type's share free (10 values, types don't interact): the best on half A | A 22.27 -> 21.77, B 18.84 -> **19.10** | |
| the best on half B (Claw 1.0 where A picks 0.4, Earrings 1.0 / 0.1, Outfit 0.6 / 0.1, Cape 0.1 / 0.9) | B 18.84 -> 18.63, A 22.27 -> **23.56** | |
| 0.5 for every type | 20.55% | +0.12 [+0.03, +0.23] |
| one share for weapons, 0.1 ... 0.7 | best at 0.4-0.6 (0.1: +0.40, clean copies with failed slots +15) | |
| the item's own used-up sales against its type's share (weighing 1) | 20.5% / 30.4% | 23.28% / 43.76% (worse) |
| no more than the item's cheapest finished state | 20.6% / 30.7% (failed slots 45.1%) | |
| the item's own g from its finished pairs (the type's weighing 10 / 30) | 20.8% / 20.6% (slots left 37.3% / 34.6%) | |

The share is an item's property more than a type's (Blue Sauna Robe 0.24 against Outfit's 0.67; Steel Slain's low
points point to 0.15 against 0.5), which is why a type's free share fits one half's items and misses the other's. Where
an item has sold, the level already carries it; where it hasn't, nothing says which way it goes.

**The fix kept.** An earlier sale's miss was measured against the structure at the used-up share of its own time, and
applied to a copy priced at today's; now both are at today's (one yardstick). Tuning days 20.7% -> 20.6%, never sold
31.0% -> 30.7%, clean copies with failed slots 44.7% -> 43.5%; held out 23.32% -> 23.13%, never sold 43.75% -> 42.95%.
The tables above ("the ladder") are from before it; after it: every sale 20.6% / 13.4%, never sold 30.7% / 26.5%,
scrolled finished 16.0% / 12.9% (never sold 24.3% / 28.1%), slots left 31.5% / 38.5%, Cape 19.8, Earrings 26.0,
Outfit 33.3, Shoes 41.5; Staff 21.9 / 23.8 and One-handed Axe 30.7 / 37.9 still behind the formula.

**Do the numbers make sense?** G0 1.5: a point multiplies the scroll part by 1.5 (the formula's 110^(1/2N) is 1.40
for 7 slots; the types' own pairs measure 1.15-1.6). KT 100: a type leaves 1.5 only on a hundred pair-points of its own
(its fit was unstable below 30). TOP 2: the curve turns into a line above 2 points a slot, what the 60% scroll gives on
every slot; beyond are perfect copies, few sold (1.5: +0.7, 3 and up: the same). N0 0.5: one identical earlier sale is
trusted 67%, two 80%. H_NEAR 0.5: a state one point off counts 14% of the nearest. H_FAR 3: the trust falls 28% a
point off. DL 1, THETA 0.5, CLEANPAIRS 1, KI = KR = 3: the neutral values; the halves pull them opposite ways. All
round numbers; the tuned ones (H_NEAR 1.33, N0 0.13, DL 3.07) were the overfitted ones.

**Limits.** The held-out stretch is one night (9.5 hours, 0.61B mesos; 63 copies with slots left). The typical clean
copy, which stats' rolls count and the guard's bounds are computed on all the sales of the database scored, the
held-out ones too, the same for the formula and every setting compared.

    python research/equip_scrolled/ladder_tune.py central/research.db scan | plain | search A [procs [generations]]
    python research/equip_scrolled/ladder_tune.py central/central.db check 2026-11-19T22:39:05-06:00 'current={}' 'N0 0.25={"N0": 0.25}'

**Stopped (owner, 2026-11-20: "if the search is not reaching any improvement lets just stop safely and record the
final results").** A search continued from the unseeded one's 36 best (226 runs, 5 generations) reached every sale
20.56% / never sold 29.91% on the tuning days; held out +0.11 [-0.69, +0.96], never sold -0.43 [-4.02, +3.29]: no
measurable gain. **The champion (owner, same day): the ladder as it is, G0 1.5, weapons' used-up share 0.5.**

## 2026-11-20: the ladder on the website, and the blend with identical copies

The website's equipment model (`model.py`) now prices with the ladder where no identical copy trades (where the
ladder has no price: the first 6 hours, a scrolled copy that gained in no family's stat, the formula before it); a
listed copy is priced like a sale and its ask enters nothing (checked: every sale's price the same with and without
the 425,376 listed copies). Owner: "tune the blend with identical sales with this new formulation". The blend: the
log-mean of the identical sales' median (weight min(n, CAP)), the identical asks' 10th percentile (3 or more; weight
WA) and the ladder (rule 3 applied; weight K); K 0 is the old rule (identical copies first, the formula only without
them). Halves of the items by mesos, then the 9.5 hours after the tuning data (price-weighted, every sale):
| K / WA / CAP | half A | half B | after |
|---|---|---|---|
| 0 / 2 / none (the site until now) | 20.55% | 22.21% | 25.16% |
| the ladder alone | 22.30% | 24.68% | 23.54% |
| **0.5 / 4 / 2 (kept)** | **19.73%** | **21.92%** | **21.97%** |
| the best on A: 0.25 / 4 / 2 | 19.73% | 21.92% | 22.18% |
| the best on B: 0.5 / 4 / 3 | 19.78% | 21.89% | 22.26% |
The halves agree (K 0.25-0.5, WA 4, CAP 2-3; WA 2-8 and CAP 1-5 within 0.1 of a point): one sale's median is noisy,
so the second sale adds little more than the asks and the ladder do. The site's whole price, every sale: 22.5% ->
20.9% (typical 14.5% -> 14.3%); identical copies 15.9% -> 15.6%; the ladder's copies 45.1% -> 38.4%; the 9.5 hours
after: 24.7% -> 21.9%, the ladder's copies 62.5% -> 44.1%. The Equipment tab's sigma for formula prices 50-85% ->
47-80%. `model.run(old=True)` is the formula before (the scorers' benchmark).

## 2026-11-20: the ladder for every copy, the old formula retired from the website

Owner: "make sure all equipment are priced that way. the old formula shouldn't even be used anymore". Where the ladder
had no price the website used the formula before it. In the site's last 24 hours that was 4% of the copies priced by
formula (no B: fewer than 3 earlier clean sales by the ladder's own count); on every sale it was 27,621, mostly clean
normal-roll copies whose identical sales set most of the price. Now `ladder.prices` (the website's run) prices every
copy: the first 6 hours too (`walk(every=True)`), B where the item has 1-2 clean sales or none as the formula had it
(`THIN_B`: their median, else the 25th percentile of 3 or more clean copies listed in the 6 hours before), and a
scrolled copy that gained in no family's stat at its best family's 0 points (teaching nothing). `model.run` builds the
old formula only with `old=True`. The research runs (`ladder.py`, the scorers) are unchanged (checked: the same
prices on research.db).
The site's whole price on central.db, price-weighted / typical miss (old formula / ladder with the fall-back / ladder
everywhere):
| | sales | old formula | ladder + fall-back | ladder everywhere |
|---|---|---|---|---|
| every sale | 72,871 | 21.0% / 14.3% | 19.4% / 14.2% | **19.3% / 14.1%** |
| the ones that fell back | 26,443 | 16.1% / 10.1% | 16.1% / 10.1% | **15.5% / 10.1%** |
| ... of them priced by the formula alone | 175 | 44.5% | 44.5% | **43.1%** |
| after 11-19 22:39 | 7,633 | 23.8% | 21.4% | 21.4% |
Not everywhere better: on research.db's 826 sales only the thin B lets the ladder price, the ladder alone (no blend) is
23.7% against the old formula's 20.2%, all of it in clean normal-roll copies (28.5% against 15.0%: one or two sales'
median against the formula's clean price moved to nearby sales); other kinds even; over all 826 within noise (90%,
items resampled: -0.019 .. +0.032 log10). Those copies' identical sales carry most of the site's price. In the site's
24 hours, 2 listed copies lost a price (no B at all) and 859 gained one.

## 2026-11-20: the asks' weight re-checked, thin items, and three changes tested (NOT on the website yet)

Owner: "identical asks weight is surprisingly high ... double check"; "clean normal rolled copies of items with only
1-2 clean sales: see if there's anything we can fundamentally do better". Switches added, both off (the website and
the research runs unchanged; checked: the same prices): `implied.CLEAN_K0`, `ladder.B_HL`.

**The asks' weight.** Each estimate alone on the 50,791 sales that have all three (central.db, 12:30):
| | typical miss | each sale equal | price-weighted |
|---|---|---|---|
| identical sales' median | 11.8% | 22.3% | 16.3% |
| identical asks' 10th percentile | 13.6% | 23.6% | 13.7% |
| the ladder | 11.7% | 22.0% | 16.0% |
The weight 4 was tuned on the price-weighted miss alone. On the typical sale the asks are the WORST of the three; all
of their price-weighted gain over the sales comes from 8 expensive items. By the copy's price (typical miss, sales /
asks / ladder): under 6k 12.5 / 19.1 / 12.5%; 15-40k 11.1 / 11.7 / 11.1%; 92-764k 10.0 / 9.0 / 9.7%; above 764k
(508 sales, 32% of the mesos) 12.0 / 6.7 / 11.1%. Cheap copies are listed carelessly, dear ones are undercut closely.
Flat weights trade the measures against each other (sales 2 : asks 2 : ladder 2 is the best on the typical sale and
worse price-weighted on the hours after). The asks' weight rising with the copy's price does not: sales min(n, 2),
ladder 2, asks 8 x clip(0.1 + 0.9 (log10 ladder price - 4) / 2, 0.1, 1) (0.8 up to 10k, 4.4 at 100k, 8 from 1M) is no
worse than the site on all nine numbers (three measures x half A, half B, the hours after 11-19 22:39), with 961 other
settings around it (start 10k-100k, floor 0.1-0.25, ladder 1-4, asks 4-16, cap 1-10). A recency-weighted sales median
(half-life 24 h) is better alone (typical 11.8 -> 11.1%, the hours after 14.3 -> 12.5%) and mixed inside the blend: left.

**Thin items.** The ladder's extra miss on clean normal copies of items with 1-2 clean sales was one item for 85%
(Olympus, 2 sales at 2.7M priced from B 1.1M / 1.7M): the ladder left out the 3,717 sales read before the scraper
recorded the scroll count (11-10 .. 11-17), 21 clean Olympus among them, and the old formula did not. A copy with every
slot left has 0 scrolls whatever the reading says (`CLEAN_K0`). With it, on the sales only the thin B prices (769):
old formula 32.5% -> ladder 22.1%; clean normal 22.6% -> 21.1% (was 16.6% against 28.4%). Alone it changes the rest
little (21.22% -> 21.29%: the older sales are stale).

**B by recency.** Prices are falling (Olympus 70 attack: 2.7M on 11-16, 0.8M on 11-20) and B, the median of the last 50
clean sales, lags. `B_HL`: B's sales weigh 0.5 ^ (age / B_HL hours). With CLEAN_K0, the sales all runs price (62,708;
price-weighted, typical 13.7-13.9% in all):
| B_HL | every sale | half A | half B | after 11-19 22:39 |
|---|---|---|---|---|
| none (now) | 21.22% | 20.46% | 20.88% | 23.52% |
| 12 | 21.03% | 20.04% | 21.11% | 23.00% |
| **24** | **21.03%** | **20.26%** | **20.84%** | **23.03%** |
| 48 | 21.11% | 20.40% | 20.85% | 23.13% |
| 96 | 21.21% | 20.45% | 20.86% | 23.52% |

**The three together against the site now** (72,638 sales; price-weighted / each sale equal / typical):
| | every sale | after 11-19 22:39 |
|---|---|---|
| the site now | 19.77% / 27.57% / 14.27% | 21.02% / - / 15.60% |
| CLEAN_K0 + B_HL 24, weights as now | 19.59% / 27.44% / 14.25% | 21.02% / - / 15.60% |
| ... and the asks' weight by price | **19.38% / 26.72% / 13.38%** | **20.37% / - / 14.75%** |
Against now, items resampled, 90%: price-weighted -0.0023 .. -0.0006 log10, each sale equal -0.0036 .. -0.0022. Shares
where all three exist (sales / asks / ladder): under 10k 41 / 17 / 42%; 31-100k 27 / 46 / 27%; above 1M 16 / 67 / 17%.
Waiting for the owner before it changes the website's prices.

## 2026-11-20: ablation, what the formulation can lose (NOT on the website yet)

Owner: "run the ablation and see what can be removed". Each part removed in turn from the ladder with the three fixes
on (CLEAN_K0, B_HL 24, the thin B), research.db, 75,618 sales all 27 runs priced; change in points of the
price-weighted miss (+ = worse; 90% interval, items resampled), half A / half B / after 11-19 22:39, and the kind it
touches. Unbounded prices (rule 3 off, see below); with rule 3 on the picture is the same. The full ladder: 20.45%
(normal 16.3%, odd 25.0%, failed slots 42.2%, scrolled 18.6%), typical 13.37%, each sale equal 26.30%.
| removed | every sale | A / B / after | |
|---|---|---|---|
| the level (structure alone) | **+20.9** | +8.9 / +35.0 / +18.7 | odd +59.9: keep |
| nearest-first in the level (H_NEAR) | **+2.33** [+1.6, +3.1] | +2.0 / +2.4 / +3.1 | keep |
| LOW-stat rolls where prices move (Shield WDEF) | +0.64 [-0.0, +1.6] | +1.3 / +0.1 / +0.5 | odd +2.0: keep |
| the item's own roll growth (rho = g) | **+0.57** [+0.3, +0.9] | +0.6 / +0.5 / +0.8 | odd +1.9: keep |
| at most 3 sales a state in a pair (NCAP) | **+0.52** [+0.2, +1.0] | +0.8 / +0.2 / +0.8 | keep |
| the other rolls' premium of a scrolled copy | **+0.28** [+0.05, +0.6] | +0.2 / +0.5 / +0.1 | scrolled +0.7: keep |
| the level's shrink (N0 0) | +0.28 [-0.3, +0.8] | +0.3 / +0.3 / +0.3 | keep |
| trust falling with distance (H_FAR) | +0.14 [-0.1, +0.4] | 0.0 / +0.2 / +0.3 | keep |
| slots left in the distance (DL 0) | +0.14 [-0.05, +0.4] | +0.2 / 0.0 / +0.3 | keep |
| W linear above 2 points a slot (TOP) | +0.13 [-0.0, +0.2] | +0.1 / +0.1 / +0.4 | keep |
| the type's roll growth (rho: item towards g) | +0.11 [+0.0, +0.2] | +0.1 / +0.1 / 0.0 | keep |
| the roll premium of a failed copy (THETA 0; 1: +0.13) | +0.03 | 0.0 / +0.1 / -0.1 | failed slots +1.8: keep |
| a scrolled copy's second families | +0.03 [+0.01, +0.07] | +0.1 / 0.0 / 0.0 | keep (a sum) |
| **g learned per type (g = 1.5 everywhere)** | +0.04 [-0.07, +0.14] | 0.0 / +0.1 / 0.0 | **goes**: with it KT, CLEANPAIRS, SP_MIN, the grid, the finished copies' pairs |
| **the premium's floor (PREM_FLOOR)** | 0.00 | | **goes** |
| B's last-50 window (the half-life does it) | -0.16 [-0.4, +0.0] | 0.0 / -0.4 / +0.1 | each sale equal +0.06: a number, stays |
| KI (the item's own rho where it has pairs) | -0.07 [-0.2, +0.0] | -0.1 / -0.1 / 0.0 | each sale equal +0.04: a number, stays |
| measured used-up share (0.5 for every type) | -0.10 [-0.2, -0.0] | -0.2 / -0.1 / -0.1 | failed slots +1.3: stays |

**Rule 3 (the bounds) costs accuracy.** On the site's price (central.db, the blend): the ceiling binds on 36.8% of the
sales and the floor on 25.3%; the floor is above the ceiling on 22.9%. Where the ceiling binds the unbounded ladder
misses by 20.3% and the ceiling by 38.4% (sold at 1.12x the ceiling in the median: the cheapest of many better copies'
one-or-few-sale medians is a low price). Where the floor binds: 22.3% against 22.4%. It was made for the old formula
(owner, 2026-11-17: "i need to know my fair price isn't skewed up"). The blend's weights stay the same without it.

**The site's price, the same 72,638 sales** (price-weighted / each sale equal / typical):
| | every sale | after 11-19 22:39 | no identical copy |
|---|---|---|---|
| the site now | 19.77% / 27.57% / 14.27% | 21.02% / 28.56% / 15.60% | 37.6% |
| the three fixes, everything kept | 19.38% / 26.72% / 13.38% | 20.37% / 27.79% / 14.75% | 36.9% |
| the three fixes, g fixed, no floor of the premium | 19.42% / 26.71% / 13.37% | 20.46% / 27.80% / 14.73% | 37.1% |
| ... and no bounds | **18.77% / 25.77% / 13.13%** | **19.62% / 26.85% / 14.52%** | **35.0%** |
Against the three fixes with everything kept, 90%: price-weighted -0.0034 .. -0.0013 log10, each sale equal -0.0051 ..
-0.0019. Lean (sold against fair): now mesos +3.9%, the typical sale -0.8%; simplified, no bounds +3.2%, -1.1%. The new
fair against the site's now: median x1.00, a tenth of the copies above x1.09, a tenth below x0.92.
In the blend: the asks' weight by price stays (flat 4: +0.16 price-weighted, +0.43 typical; two steps at 100k: typical
+0.06), min(n, 2) for the sales stays (flat 2: each sale equal +0.09). Waiting for the owner.

## 2026-11-20: applied to the website (owner: "yes, all of it")

The three fixes, the two removals and no bounds, as tested above. `implied.CLEAN_K0` on; `ladder.py`: `B_HL` 24, g =
`G0` 1.5 for every type (KT, GRID, CLEANPAIRS, SP_MIN, PREM_FLOOR and the finished copies' pairs deleted; `walk` returns
(prices, notes)); `model.py`: `ask_weight()`, `LADDER_W` 2, rule 3 only with `old=True`; the Equipment tab no longer
shows a floor or a ceiling and shows the weight the listings had. Checked: the repo's ladder gives the tested prices
(75,674 sales, largest difference 0) and the repo's model the tested site price on a sales-only run (76,115 sales, 0).
The full site run (listed copies in it; a thin item's B from its clean listings lets 138 more sales be priced and
teach), the same 76,253 sales, deployed -> new:
| | every sale | after 11-19 22:39 |
|---|---|---|
| price-weighted | 19.71% -> **18.89%** | 21.12% -> **19.61%** |
| each sale equal | 27.50% -> **25.92%** | 28.58% -> **26.84%** |
| typical | 14.29% -> **13.24%** | 15.56% -> **14.52%** |
Fair from the formula alone 37.4% -> 35.2%; the tab's sigma: sales 19% -> 18%, asks 30% -> 34%, formula 49% -> 47%.
The 108,038 listed copies seen in the last 24 hours: none lost or gained a price; new fair / deployed fair median x1.00,
the middle half x0.97-1.04, 5% below x0.87, 5% above x1.17 (formula-priced copies: 5% above x1.77, the ones the ceiling
held down). Offers 2 sigma or more below fair 1,203 -> 1,400 (1,050 in both); at or under half of fair 697 -> 780.
The research runs changed with it (the scorers' ladder is this one now; `model.run(old=True)` is still the benchmark).

## 2026-11-20: weapons a higher-base item replaces (`ladder.XCAP`, off: NOT on the website yet)

Owner, on the Equipment tab's formula-only buy triggers: "all of these are structurally too high ... a perfectly
scrolled weapon that is a lower base watk is just not worth more than a perfectly scrolled weapon that has higher base
attack even when clean ... all classes gets an exception like work gloves".
**The cause.** m is set so that scrolling the clean copy breaks even. That holds for an item the market scrolls. A
clean Scimitar (level 30, 53 attack) is 9k and its 60% scroll 207k: 15 points came out at 3.78M with no scrolled
Scimitar ever sold, more than a clean Lion's Fang (level 50, 73 attack, 1.2M). The top tier traded here is level 50;
clean prices by tier, two-handed swords: 9k (30), 13k (35), 39k (40), 80k (45), 1.2M (50).
**In the sales** (scrolled weapons, sold / structure, median): top tier 0.88-1.14; 10 levels below 0.81-1.24; 15 or more
below: under 6 points 0.86, 6-10 points 0.95, 10 or more **0.46** (29 sales; with no nearby sale of the item 0.44).
Mithril Maul +17 sold at 90k against 1.26M, Fireman's Axe +15 125k against 497k, Axe Pole Arm +15 1.1M against 4.49M.
But the low-level items the market does scroll sell at their structure (Meba, level 25, +7: about 400k, 100 sales;
Silver / Dark Guardian, Red Viper, Wizard Wand): the item's own sales have to win.
**Tried** (research.db, 76,955 sales; the rule changes 0.1-0.7% of them; scrolled weapons with a better item, 8+ points,
price-weighted / typical; and the weapons with a better item and no nearby sale of their own):
| the rule | scrolled 8+ | no nearby sale | every sale |
|---|---|---|---|
| none (deployed) | 20.4% / 16.2% | 58.8% | 20.5% |
| hard cap, a strictly better item's clean price (every stat), x1 / x2 / x3 | 19.6 / 18.2 / 18.5% | 83 / 71 / 67% (of 128, from 75%) | same; misses a 70-attack Nakamaki for a 69-attack top spear |
| hard cap, a higher-base item's own structure at the same attack, x1 / x2 / x3 | 36.1 / 23.2 / 19.7% | 125 / 81 / 63% | 21.0 / 20.6 / 20.5% (worse) |
| the same as the starting point only (the item's sales override), x1 / x2 / x3 | 28.3 / 21.5 / 19.2% | 125 / 81 / 63% | 20.7 / 20.5 / 20.4% |
| **a higher-base item's clean price x g per point it is short, starting point only, x1 / x1.5 / x2 / x3** | 20.2 / 19.4 / **19.6** / 20.0% (typical 14.5 / 14.0 / **14.7** / 16.2%) | 72.9 / 60.2 / **57.4** / 54.6% | 20.5% all (x2: -0.0004 .. +0.0001 ln, x3 -0.0003 .. -0.0000) |
The last one is `XCAP`: a scrolled or failed-slot WEAPON copy starts from min(structure, XCAP x the least a higher-base
item of its type costs clean, x 1.5 for each point that item is short of the copy's attack), an item no slower (first
also: fitting the copy's class; dropped, owner: "all class item only benefit if its armor and not weapon as weapons are
inherently class specific": the type is the class; the sales score the same, row above); the item's own nearby sales move it from there as before (`moved`: the level's shrink goes
towards that start instead of the structure). Clean odd rolls: not (their own sales are many; a cap made them worse).
**Listed copies** (central.db, XCAP 2, no class condition): 649 of the 24,525 listed weapon copies change (median x0.95,
a tenth below x0.34). Scimitar +15: 3.78M -> 450k (asked 500k); Ryden +11: 798k -> 116k (120k); Fish Spear +15: 2.76M ->
40k (449k); Blue Axe +15: 2.76M -> 152k (778k); Niam +8 with 4 slots: 1.18M -> 101k (200k); Bamboo Spear +4 with 5
slots: 864k -> 240k (250k); Nakamaki +13: 1.23M -> 941k (300k; a sale of its own nearby). Formula-only offers with a fair
of 500k or more at half of fair or less: 41 -> 20; at a quarter: 10 -> 2. A much-scrolled item is pulled a little too
(Korean Fan +6 with 4 slots, 34 nearby sales: 899k -> 754k: the shrink's share). Unchanged: top-tier copies (Lion's
Fang +3, Serpent's Tongue +4 with 6 slots left).
**Not covered: armour and accessories.** The rule does not hold there as stated (half of the sold armour copies sold
above a "better" item's clean price: defence and looks are not in the comparison), so the earrings, hats, robes and
gloves of the screenshot are untouched. How long a cheap-looking offer stays listed says the same thing for both: for
prices from identical sales, offers under half of fair are gone sooner (14% still listed after 6 hours, 23% near fair);
for formula prices with no nearby sale they are not (33% against 40%).

## 2026-11-20: "a stat is a stat": pricing by total stats across the items of a type (tested, NOT kept)

Owner: "all weapons are grouped and their stats valued including watk, str, dex ... at the end of the day a stat is a
stat ... extended to armor ... only incorporate for good if actual pricing improves ... maybe we don't even need the
earlier adjustment for low level items". **It does not improve pricing; nothing was incorporated** (the test code is
not in the repository; `XCAP` is as it was, off).
**The sales say the opposite.** Finished copies (0 slots) at the SAME total attack, by item (median sold price):
| type, attack | lower level | | higher level |
|---|---|---|---|
| Bow, 67 | Red Viper (35) 1.4M x1 | Vaulter 2000 (40) 405k x30 | Olympus (50) 180k x5 |
| Bow, 72 | | Vaulter 2000 1.21M x1 | Olympus 350k x6 |
| Dagger, 72 | | Bazlud (45) 422k x24 | Shinkita (50) 265k x5 |
| Dagger, 75 | | Bazlud 2.5M x1 | Shinkita 550k x13 |
| Claw, 35 | Silver Guardian (35) 640k x1 | Steel Avarice (40) 450k x243 | Steel Slain (50) 200k x2 |
| Two-handed Sword, 73 | | Zard (40) 850k x2 | Lion's Fang (50) 600k x1 |
The market pays for the points an item gained and for the item, not for the total: at one attack the lower-level item
has more successful scrolls in it and sells for 2-8 times the higher-level one.
**As a starting point where the item's own sales are missing** (in `moved`, as XCAP's; walk-forward, research.db, 76,955
sales; the nearest-first median of the OTHER items' sold scrolled / failed copies of the type, shrunk as the level is):
| | every sale | weapons, no nearby sale of the item | armour, no nearby sale | armour scrolled |
|---|---|---|---|---|
| the ladder as deployed | 20.5% | 37.2% | 47.8% | 21.5% |
| the others' price at the same total stats + slots | 23.0% | 75.1% | 81.9% | 28.8% |
| ... and the same required level (5 levels a point) | 22.4% | 65.1% | 77.5% | 27.4% |
| ... armour grouped by class too | 22.7% | 75.1% | 72.7% | 27.7% |
| the others' sold / structure at the same GAINS + slots | 20.7% | 43.6% | 50.2% | 21.6% |
| XCAP 2 (the earlier weapon rule) | 20.5% | 37.3% | 47.8% | 21.5% |
(90%, items resampled, total stats against deployed: +0.014 .. +0.028 ln price-weighted: worse.)
**Its best case** (a least-squares fit per type ON the very sales it is scored on, scrolled / failed copies, typical /
price-weighted miss): weapons: total stats + slots 36.1% / 64.6%; + level 30.2% / 44.2%; gains + slots + the item's
clean price 20.3% / 26.6%; the ladder's structure, nothing fitted, 22.6% / 24.9%; the ladder's walk-forward fair 12.7% /
15.8%. Armour: 41.3% / 82.5%; 40.4% / 83.3%; 38.7% / 79.2%; the structure 39.1% / 36.8%; the fair 25.4% / 22.6%.
What explains a price is the item's own clean price and the points gained on it, which is what the ladder uses.
For XCAP this means: the higher-base item's CLEAN price does bound a scrolled lower-base copy most of the time (sold
above it 11% of the time), but among finished copies the lower-level one is worth more, so the allowance above 1 is
real and the rule is a guard against never-scrolled items (a 3.78M Scimitar), not a pricing principle.

## 2026-11-20: is m one value, is g 1.5 everywhere, the item's own evidence (`ladder.POOL`, off: NOT on the website yet)

Owner, on a Nakamaki +13 priced 1.23M and asked 300k: "test if m is different for less successful vs more successful
scrolled equipments ... see if the 1.5 should stay consistent or should vary by equipment group, and number of previous
stat points gained ... see if tuning the item's own evidence more leads to a better fit ... individually ... or a
combination". How that copy is made: B 8,888, plain 4,444, m 6,830 (the clean copy's bet = B with scrolls of 18k-167k),
W(13) = 4,444 + 6,830 x (1.5^13 - 1) = 1,326,858; its own 4 scrolled sales sold at 0.81, 0.50, 0.46 and 0.08 of their
structures and only the nearest (+9, 4 points away) counts, 35%: 1,229,464.
**Measured** (finished scrolled sales, one stat, central.db). The m a sale implies / the break-even m, by points:
| | 3-5 | 5-7 | 7-9 | 9-11 | 11-13 | 13+ |
|---|---|---|---|---|---|---|
| weapons, top tier to 10 levels below | 1.13 | 1.09 | 1.01 | 1.01 | 0.93 | 0.83 |
| weapons, 15+ levels below | | 1.13 | 0.96 | 0.78 | 0.63 | 0.27 |
| armour | 0.86 | 1.02 | 1.18 | 1.35 | 1.38 | |
Growth a point between two point counts of one item: weapons near the top x1.58 (2-6 points), x1.39 (6-12), x1.30
(12+); weapons 15+ below x1.40 (6-9), x1.14-1.19 (above 9); armour x1.82, x1.57, x1.47. So m is not one value and g is
not 1.5 everywhere: both points hold in the sales.
**Tested, each alone** (research.db, 76,955 sales, every kind; change in points of the price-weighted miss, 90% interval
items resampled; deployed 20.47%, each sale equal 26.27%, typical 13.45%):
| change | every sale | note |
|---|---|---|
| weapons' g 1.35 / 1.4 / 1.45 | +0.11 / 0.00 / -0.03 | weapons with no nearby sale -3.1 / -3.8 / -2.6; nothing overall |
| armour's g 1.6 / 1.7 / 1.8 | +0.25 / +0.83 / +1.59 | worse (m is re-set by the break-even: the low points fall too far) |
| W linear from 1.5 / 1.3 points a slot (all) | +0.59 / +1.64 | worse |
| ... for weapons 15+ levels below only, 1.3 / 1.0 / 0.7 | -0.01 / -0.06 / -0.03 | nothing; not monotone |
| the level by each sale's own distance, exp(-d / 1, 2, 3) | -0.02 / +0.56 / +1.09 | worse (typical +0.13 at 1) |
| the level starting from the item's all-sales median, k 1 / 3 | +0.02 / -0.12 [-0.4, +0.2] | each sale equal +0.09 / +0.04: no |
| N0 0.25; H_FAR 6 | -0.12 (each sale equal +0.07); +0.03 | no |
| **the pooled sold / structure by group and points (POOL)** | **-0.38 [-0.69, -0.12]** | below |
**POOL**: a scrolled copy starts from its structure x the median sold / structure of the earlier scrolled sales of its
group (armour; weapons; weapons 15+ levels below their type's top traded tier) with as many points (0-2, 2-4, ..., 8-10,
10 and more), once that pool has 8 sales; the item's own nearby sales move it from there as before. It is "m by how
successful the copy is" and "g by group and points" in one table, nothing else changed. The table at the end of the data:
| | 0-2 | 2-4 | 4-6 | 6-8 | 8-10 | 10+ |
|---|---|---|---|---|---|---|
| weapons, top tier to 10 below | 0.64 | 0.75 | 1.10 | 1.02 | 1.00 | 1.02 |
| weapons, 15+ levels below | 1.02 | 0.78 | 0.73 | 0.98 | 0.79 | 0.46 |
| armour | 0.95 | 0.87 | 0.94 | 1.09 | 1.17 | 1.37 |
Half A -0.34, half B -0.48, after 11-19 22:39 -0.25; each sale equal -0.02 [-0.03, -0.01]; typical +0.01; armour scrolled
21.5% -> 20.0%, armour with no nearby sale 47.8% -> 43.9%, weapons with none 37.2% -> 36.2%, scrolled 10+ points 21.9% ->
18.6%; weapons' scrolled -0.13, the other kinds untouched. Its settings: pools from 20 / 8 / 5 / 3 sales -0.14 / -0.24 /
-0.22 / +0.12 (points in twos to 14+); 10+ together -0.38, 8+ together -0.43 but the halves apart (-0.27 / -0.69) and
weapons with no nearby sale +1.4: 8 and 10+ kept. Armour's defence / HP scrolls pooled apart: -0.31 (their 10+ pool is 9
sales at 0.66 against 1.40 for the other scrolls: more sensible for a robe scrolled for defence, a little worse a fit).
With it: + weapons' g 1.45 and the low tier linear from 0.7 a slot -0.39; + XCAP 2 -0.37 (each sale equal -0.04).
**Listed copies** (central.db; now -> POOL -> POOL + XCAP 2): Nakamaki +13 1.23M -> 629k -> 629k (asked 300k); Nakamaki
+14 1.78M -> 889k; Scimitar +15 3.78M -> 1.34M -> 450k (500k); Ryden +11 798k -> 262k -> 116k (120k); Fish Spear +15 2.76M
-> 978k -> 40k (449k); Blue Axe +15 2.76M -> 1.14M -> 152k (778k); top-tier copies unchanged. Armour with many points
RISES, as its sales say: Brown Guiltian +12 ACC 1.01M -> 1.17M (225k), Black Dragon Robe 668k -> 900k (289k). 9,581 of the
109,308 listed copies change, the middle one by nothing, a tenth by -6% or more, a tenth by +4% or more. Formula-only
offers with a fair of 500k+ at a quarter of fair or less: 10 -> 6 -> 2.

## 2026-11-20: the simplest form: the table in six cells, and what else can go (`POOL`, still off)

Owner: "i want the simplest formulation possible that is intuitively correct ... even the table itself can we simplify
it ... minimum variables and minimum things that should be re-tuned when we have more data ... keep the pricing accuracy".
**What the gain is measured on**: all 76,955 sales of research.db (52,067 normal, 16,964 odd rolls, 4,056 scrolled, 3,868
failed slots), each priced from the sales before it; the ladder alone, not yet through the site's blend. The table moves
the scrolled copies only: 3,912 sales, 5.1% of the sales and 38% of the mesos.
**The table simplified** (against the six-range table, +: worse): ranges of 3 points -0.08; of 4 -0.06; of 5 (under 5 /
5-10 / 10+) 0.00 [-0.07, +0.07]; **two ranges, under 10 / 10 and more: 0.00 [-0.09, +0.07]** (each sale equal +0.02);
of 1 point +0.03; by points a slot (1.25-1.5 a slot) +0.06 .. +0.13; under 8 / 8+ -0.06. Pools from 1 / 4 / 8 / 20
sales: +0.43 / -0.02 / 0 / +0.08. The low tier from 10 / 15 / 20 levels below the top / no low tier: -0.09 / 0 / +0.03 /
+0.07 (weapons with no nearby sale +1.6 to +2.1 without it). Kept: `POOL_AT` 10 points, `POOL_MIN` 8, `LOW_GAP` 15. The
six cells at the end of the data (median sold / structure; sales, items):
| | under 10 points | 10 points or more |
|---|---|---|
| weapons, top tier to 10 levels below | 1.02 (1131, 34) | 1.02 (165, 31) |
| weapons, 15+ levels below | 0.94 (255, 30) | **0.46** (29, 13) |
| armour | 1.02 (2389, 186) | **1.37** (94, 34) |
So the whole gain is two facts the sales state: armour with 10 or more points sells above the 1.5 curve, low-tier
weapons with 10 or more below it. Against the deployed ladder: every sale 20.47% -> 20.09% (-0.38 [-0.66, -0.16]), half
A -0.43, half B -0.41, after 11-19 22:39 -0.17; each sale equal 0.00; typical -0.02; armour scrolled 21.5% -> 20.0%.
**With the table on, what else can go** (+: worse without it): the last-50 window on B -0.16 [-0.34, 0.00], typical
-0.12, each sale equal +0.06 [-0.02, +0.14]: goes (table + no window: -0.53 [-0.84, -0.27] against deployed). KI (the
item's roll growth towards its type's) -0.08, each sale equal +0.04: stays. W linear above 2 points a slot +0.08 [-0.03,
+0.20] (the hours after +0.30): stays. THETA +0.03 (armour's failed slots +3.2): stays. H_FAR +0.29, DL +0.10 (weapons'
failed slots +1.7), N0 +0.60, NCAP each sale equal +0.31, the Shield WDEF rule +0.66, KR +0.09: stay. Weapons' used-up
share 0.3: +0.15 (failed slots +13.9): 0.5 stays. g: 1.4 +0.16 [-0.2, +0.5], 1.6 +0.48: 1.5 stays, and the curve
itself is needed (W linear in the points with the table to bend it: +11.7). B's half-life 12 h: each sale equal +0.25;
48 h: -0.09: 24-48 alike. XCAP 2 on top of the table: -0.37 against -0.38: nothing in the sales (it lowers the
never-scrolled items' listings: Scimitar +15 1.34M -> 450k).
**The asks' weight without mesos** (the site's blend, cached inputs, 75,634 sales; against 0.8 at 10k to 8 at 1M): the
same ramp between the 40th and the 99th percentile of the copies' prices 0.00 on every measure and split; **8 x (the
copy's price rank among the sales)^2**: price-weighted +0.01, each sale equal +0.02, typical -0.02: the same, and no
number in mesos to move when the price level does. rank^4 each sale equal +0.07, rank^8 +0.15; two steps at the 90th /
75th percentile +0.03 / +0.05; flat 2 +0.33.
**What is left to look at again with more data**: g 1.5, the weapons' used-up share 0.5, the blend's two weights
(ladder 2, asks 8). The rest is learned from the sales as they come (B, the roll growth, armour's used-up share, the
six cells, the price rank) or a guard the tests above and the ablation show to be flat.

## 2026-11-20: which copies the table reaches, and extending it to the other kinds (tested, not kept)

Owner: "does it apply to all scrolled equipment including ones with a odd roll base? because it should, it should
account for all equipments". **It does**: every copy with a scroll passed (kind "scrolled", k > 0) starts from its
structure x its cell, whatever its base. An odd base enters the structure first: a roll in the scrolled stat is in the
points (the gain is counted from the item's typical clean copy), a roll in another stat is the other rolls' premium;
the cell multiplies all of it. Of the 4,056 scrolled sales the table moves 4,008 (the 48 others are from the first 38
hours, their cell under 8 sales); of the 530 with a roll in another stat, 524; of the 188 with two scroll families, 187.
It does not reach the copies with no scroll passed. Tried, with cells of the same three groups (against the table on
scrolled copies only, -0.38 [-0.66, -0.16], each sale equal 0.00, typical -0.02):
| also on | cells | every sale | each sale equal | typical | |
|---|---|---|---|---|---|
| failed-slot clean copies | every slot failed / slots left | -0.32 | +0.01 | -0.02 | weapons' failed slots 40.8% -> 48.3%: no |
| clean odd rolls | roll above / below normal | -0.50 [-0.82, -0.25] | +0.04 [0.00, +0.08] | +0.05 | armour's odd rolls -1.3 price-weighted, the typical sale worse: no |
| both | | -0.44 | +0.05 [+0.01, +0.10] | +0.04 | no |
Why the scrolled copies only: a normal copy is B itself (68% of the sales); a clean odd roll's growth a point is learned
from the item's own clean sales, not assumed (22%; today sold / structure 1.03 weapons, 1.16 armour, spread wide); a
failed-slot copy's sits between 0.6 and 1.7 of its structure within one cell (5%); the scrolled copy's structure is the
one that rests on assumptions (break-even, 1.5 a point), and it is 5% of the sales and 38% of the mesos.

## 2026-11-20: the table, B without its window and the asks' weight by rank, applied to the website (owner: "Yes, apply it")

`ladder.py`: a scrolled copy starts from its structure x its group's pooled sold / structure (`POOL_MIN` 8, `POOL_AT` 10
points, `LOW_GAP` 15 levels; no switch: POOL_MIN huge is "no table"); B is the weighted median of all the earlier normal
clean sales (`B_N` gone); the weapon rule `XCAP` and its code deleted (left out by the owner: nothing in the sales);
`prices()` also returns the factor. `model.py`: `ask_weight` = 8 x (the copy's price rank among the sales' ladder
prices)^2 (`ASK_LOW`, `ASK_FROM`, `ASK_TO` gone). The Equipment tab shows a scrolled copy's factor.
Checked: the repo's ladder = the approved reference run (research.db, 76,955 sales, largest difference 0); the site's
blend recomputed from its parts (S, A, the ladder, the rank) = the model's price (0).
**The site's price, the full run** (central.db of 14:02, listed copies in it; the same 77,551 sales; live -> new):
| | every sale | after 11-19 22:39 | no identical copy | scrolled copies |
|---|---|---|---|---|
| price-weighted | 18.82% -> **18.52%** | 19.17% -> 19.03% | 35.22% -> 33.72% | 16.79% -> 15.99% |
| each sale equal | 25.89% -> 25.96% | 26.55% -> 26.71% | 45.82% -> 45.82% | 35.33% -> 35.31% |
| typical | 13.24% -> 13.20% | 14.44% -> 14.41% | 25.50% -> 25.44% | 15.10% -> 15.07% |
90% (items resampled, log10): price-weighted -0.0019 .. -0.0004; each sale equal +0.0001 .. +0.0004: a little worse a
sale, from B's window (the asks' weight by rank alone: 18.51% -> 18.52%, 25.95% -> 25.96%, 13.24% -> 13.20%). Sigma
unchanged (18% / 34% / 47%). The 108,633 listed copies of the last 24 hours: none lost or gained a price; new / live
median x1.00, 5% below x0.97, 5% above x1.04. Offers 2 sigma or more below fair 1,385 -> 1,407, at or under half of fair
755 -> 773. Nakamaki +13 1.23M -> 629k (factor 0.35 then); Scimitar +15 3.78M -> 1.34M; Ryden +11 798k -> 262k; Fish Spear
+15 2.76M -> 978k; Blue Axe +15 2.76M -> 1.14M; Brown Guiltian +12 ACC 1.01M -> 1.20M (1.34); Black Dragon Robe 668k -> 889k
(1.36); top-tier copies unchanged.
**A correction to the two earlier site comparisons of today** ("the ladder for every copy" and "three fixes, simplified,
no bounds"): their "deployed" side loaded the committed model.py from a copy but, through the modules' own
sys.path.insert, the working tree's ladder.py: it was the old blend and bounds over the NEW ladder, not the code then on
the website. So "19.71% -> 18.89%" measured the blend and the bounds only and left the ladder's own fixes out of the
gain; the research-level tests (stashed or explicitly imported copies) were not affected. From now: the "before" of a
site comparison is run from the repository with the edits stashed (as here).

## 2026-11-20: the Fish Spear, the cap again, the per-point shape, and 758 sales the ladder left out (`implied.UNKNOWN_K`, off: NOT on the website yet)

Owner: "what happened to the fish spear +15 weapon rule is 40k. theres no way its 978k ... the table factor is inherently
an incorrect methodology ... the structure is scaled up with an exponential function ... the table factor is a one time
multiplicitive function"; then, with the Sales tab open: "there is actually a sale previously before the server era ...
+15 fish spear [438,888] ... see if there are additional sales data we can incorporate ... the fair is probably closer
to ~435k than 935k".
**The weapon rule** was deleted in the last change (left out on my advice: nothing in the sales). **It stays out**: a
Fish Spear with 54 attack sold at 438,888 on 11-15; the rule prices it at 40k (x2) to 60k (x3). On the sales the rule
is flat (table + cap x1.5 / 2 / 3 / 4: +0.02 / 0.00 / -0.01 / -0.02 points); low-tier weapons with 10+ points sold at
0.6 to 5.3 times the higher-base item's price at their attack (median 2.9 at 10-13 points): not a bound.
**The sale was not in the ladder.** `implied.load` took a sale without a scroll count only with every slot left
(CLEAN_K0). 758 sales of 11-11 .. 11-17 have checked stats, slots used and no scroll count (the scrolled and failed
copies of the days before the scroll count was read); the site's identical-copy part already used them, the ladder did
not. With `UNKNOWN_K` such a copy is a scrolled one when a scroll family's stat is `UNK_MARGIN` (2) 100% scrolls or more
above the best roll of the item's clean copies (510 sales, 76 items, 430M mesos; margin 1: 515, the same fit); the 248
others could be clean copies with failed slots and stay out. The same 79,185 sales, live -> with them (research.db of
17:08, walk-forward): every sale 19.90% -> 19.36% (-0.54 [-0.75, -0.30]), half A -0.75, half B -0.53, after 11-19 22:39
-0.12; each sale equal -0.02; typical -0.04; weapons' scrolled -0.6, armour's -1.8, low-tier weapons with 10+ points
54.0% -> 48.8%, weapons with no nearby sale -4.2, armour with none -5.2: nothing worse. The 515 themselves, each from
the sales before it: 23.6% price-weighted, 12.8% typical, sold / fair 1.01.
The site's price (full run, the same 79,779 sales): 18.49% -> 18.11% price-weighted (90%: -0.0022 .. -0.0008 log10), each
sale equal 26.03% -> 26.03%, typical 13.25% -> 13.24%; no identical copy 33.7% -> 31.9%; scrolled copies 15.7% -> 14.8%;
307 more sales priced. Listed copies of the last 24 hours: 3% change by 1% or more (median x1.02).
**The Fish Spear.** The Sales tab counts "+15" from the game's base (39); the Equipment tab from the typical clean copy
(40). The copy that sold has 54 attack; the one listed at 449,001 has 55. With the older sales: the 54-attack copy
listed at 399,999: 512,520 (its identical sale 438,888 and the ladder's 553,847); the 55-attack one: 978,172 -> 735,488
(the structure adds 24% for the point, and a sale a point away is trusted 59%, not 67%). The other low-tier listings
move up about 10% (Scimitar +15 1.34M -> 1.56M, Nakamaki +13 629k -> 695k): the older low-tier sales sold nearer their
structure.
**The per-point shape** (the factor falls inside "10 points and more": low-tier 0.46 / 0.64 / 0.30 at 10-12 / 12-14 / 14+,
armour 1.36 / 1.63 / 1.02; Theil-Sen growth a point against the structure's 1.5: weapons near the top 1.46, low-tier
1.31, armour 1.59). Every way of putting a slope in fits the SALES worse than the flat cell (against the table; low-tier
weapons with 10+ points in brackets, 28-34 sales):
| tried | every sale | [low-tier 10+, typical] |
|---|---|---|
| a line in the points per group, in the table's place | +0.17 | [+2.0]; weapons with no nearby sale +12.2 |
| the 10+ cell with its own slope (from 30 / 20 sales) | +0.02 / +0.10 | [+4.5 / +13.0] |
| the same, the older sales in | +0.06 | [+9.6] |
| the factor in the yardstick too (misses against corrected structures) | +0.06 | [+24] |
| a third range from 12 / 13 / 14 points | +0.02 / +0.08 / +0.05 | [+13 / +6 / +2] |
| low-tier 10+ factor x 0.9 / 0.8 / 0.7 a point | 0.00 / +0.01 / +0.02 | [+7 / +15 / +21] |
| the higher-base item priced by its own roll growth (in the cap) | +0.03 | [+28] |
So the objection is right about the shape and the sales are too few to carry it (34 low-tier sales with 10+ points):
the flat cell and the item's own nearest sales stay; more sales in is what moved the price.

## 2026-11-20: a Scimitar at 1.56M, comparable asks as a ceiling, and how sure a price without the item's own sale is (tested, nothing changed)

Owner: "how does scimitar make sense at 1.56m the other most expensive sold scimitar in all our records is 59999".
**It has no sale behind it.** 252 Scimitar sales, all but one clean (the dearest 29,999; the one with a slot used
9,999); no scrolled Scimitar ever sold. About 20 were listed (asks: +10 100-200k, +12/+13 200-420k, +15 700k, +17 300k
then 500k), none recorded sold. The 1.56M of the +17 (70 attack; "+15" from its typical 55): structure 3.78M (two-handed
sword scrolls at 207k on a 9k item) x 0.41, the low-tier weapons' 10+ factor; no sale of the item to move it.
**Comparable asks as a ceiling** (`scr_walk`, 4,715 scrolled sales, 33,163 listed scrolled copies): a copy at most at
its structure x the median ask / structure of the item's other listed scrolled copies (other sellers, other copies,
within 2 points + slots, 2 or more, seen in the 72 hours before). 81% of the sales have one, it binds on 6%; where it
binds sold / fair 0.78 -> 0.88, typical miss 39% -> 27%; every scrolled sale -0.11 price-weighted, -0.65 each sale equal,
-0.11 typical; low-tier weapons with 10+ points -3.2; nothing worse (the lower quartile instead of the median binds on
23% and is worse price-weighted, +0.5). On the listed scrolled copies of the last 24 hours it binds on 8% (x0.91 in the
median): Blue Axe +15 1.27M -> 1.08M. It does NOT reach the Scimitar: its two comparable asks (+13 at 700k, +11 at 400k)
are at 0.37 and 0.46 of their structures, where the factor already is.
**How sure such a price is.** Sold scrolled and failed-slot copies against the ladder (research.db, the older sales in):
the item's own nearby sale moved the price (7,826 sales): sigma 35%, typical miss 18%, 91% sold within half and double;
NO nearby sale of the item (883): sigma 104%, typical miss 51%, 69% within half and double. The Equipment tab gives
both one sigma by kind (47-80%), so a copy like the Scimitar (asked 500k) shows about 3 sigma under a fair it is not
known within a factor of two.

## 2026-11-20: the older scrolled sales applied to the website (owner: "older scrolled sales yes add it")

`implied.UNKNOWN_K` on: a sale (or listed copy) read without its scroll count and with slots used is a scrolled copy
when a scroll family's stat is 2 or more 100% scrolls above the best roll of the item's clean copies (510 sales), else
left out. Checked: the repo's ladder = the tested run (79,695 sales, largest difference 0). The site's price, the full
run before (the repository's code, the switch off) and after on the same 79,779 sales: 18.49% -> 18.11% price-weighted,
each sale equal 26.03% -> 26.03%, typical 13.25% -> 13.24%; no identical copy 33.7% -> 31.9%; 307 more sales priced.
The Fish Spear with 54 attack listed at 399,999: 628,840 -> 512,520; the one with 55 at 449,001: 978,172 -> 735,488.

## 2026-11-20: the group table restated: an exponential discount, growth per group inside the structure, more weight on the item's own sales (tested, nothing changed)

Owner: "my objection to the table's shape is ... that it is multiplicative ... instead of something like (1+g)^r
exponential formula discount"; then "the scrolled group table ... is just incorrect. The structure ... should just
factor the above grouping automatically ... the level, i think should be weighted more ... even if its a farther away
datapoint". research.db of 19:01, the older scrolled sales in (live), 80,948 sales; change in points of the
price-weighted miss against the live ladder (90%, items resampled; each sale equal, typical):
| | every sale | each equal | typical | low-tier weapons 10+ | armour 10+ | weapons near the top 10+ | no nearby sale, weapons / armour |
|---|---|---|---|---|---|---|---|
| **exponential discount from 8 points**: the group's factor under 8, then x (1 + delta) a point | +0.01 [-0.18, +0.20] | 0.00 | +0.01 | -15.5 (typ -4.4) | -0.1 (typ -2.3) | +0.9 | +1.0 / +1.6 |
| the same from 10 points | +0.29 [+0.01, +0.67] | 0.00 | +0.01 | +1.3 | +6.6 | -0.3 | -1.4 / +0.5 |
| the same from 10, never a premium | +0.11 [+0.01, +0.23] | 0.00 | +0.01 | +1.3 | +2.7 | -0.3 | -1.4 / +0.4 |
| the discount also in the earlier sales' yardstick (from 8 / 10) | +0.01 / +0.48 | 0.00 / +0.01 | | -9.4 / +7.8 | -0.3 / +10.9 | | |
| no table | +0.37 [+0.16, +0.60] | 0.00 | 0.00 | +7.4 | +4.7 | -0.4 | -2.3 / +3.5 |
| **no table, growth a point learned per group** (pairs within items, prior 1.5 weighing 100 / 30 / 10) | +0.50 / +0.48 / +0.53 | +0.03 .. +0.06 | +0.03 .. +0.05 | +7.0 / +7.2 / +6.1 | +3.8 / +2.4 / +1.9 | -0.4 .. -0.2 | -3.7 .. -5.5 / +3.7 .. +7.4 |
| ... and the level weighted more (H_FAR 6 / none; H_NEAR 1.5; N0 0.25) | +0.49 / +0.69; +0.32; +0.31 | | | | | | |
| **level weighted more**, with the table: trust falling slower (H_FAR 6 / none) | +0.08 / +0.26 | +0.03 / +0.08 | +0.01 / +0.02 | -1.3 / -2.2 | -0.1 / +1.5 | +0.8 / +1.5 | 0 |
| ... the shrink halved (N0 0.25) | +0.05 [-0.12, +0.20] | +0.08 | -0.04 | -1.0 | -1.0 | +1.4 | +0.2 / -0.1 |
| ... farther sales weighing more against the nearest (H_NEAR 1.5; and H_FAR none) | +0.16; +0.38 | +0.12; +0.19 | +0.23; +0.24 | +1.1; -1.4 | +0.3; +2.0 | +0.4; +1.2 | |
The learned growth a point: armour 1.60, weapons 1.45, low-tier weapons 1.45 (the low tier has too few same-item pairs
at high points to learn its own rate). With the discount from 8 points: weapons x1.01 under 8 then x0.989 a point (529
sales), low-tier x0.94 then x0.855 a point (94; x0.59 at 10, x0.37 at 13, x0.27 at 15), armour x1.04 then x1.103 a point
(438; x1.39 at 10, x2.27 at 15, where its 7 sales with 14+ points sold at 1.02 of the structure).
Why: the 1.5-a-point curve with its break-even height fits every group to about 8 points (sold / structure 0.94-1.04);
a growth rate per group moves the break-even height and with it the low points, where most scrolled sales are. The
groups differ above 8-10 points only. The item's own farther sales: every heavier weighting was worse (the current
settings were searched on two halves of the items on 2026-11-20 and held).
**The ask ceiling, quantified** (from `scr_walk`: a scrolled copy at most its structure x the median ask / structure
of the item's other listed scrolled copies, other sellers, within 2 points + slots, 2 or more, listed in the 72 hours
before): it exists for 81% of the 4,715 scrolled sales and binds on 6% (about 280); there sold / fair 0.78 -> 0.88 and
the typical miss 39% -> 27%; all scrolled sales -0.11 price-weighted, -0.65 each sale equal, -0.11 typical; all the
sales (scrolled ones are 5% of them, 38% of the mesos) about -0.04, -0.03 and 0.00. Four settings (quantile, distance,
count, window) and the listed copies' asks inside the walk: not worth it for now.

## 2026-11-20: the exponential discount written cleanly, armour split or not, and armour's premium bounded (tested, NOT on the website yet)

Owner: "exponential discount is what makes the most sense ... drop all the other adjustments ... look to see if armor
should be split as well". The discount, clean: a scrolled copy starts from structure x f x (1 + delta)^r, r the points
from the 8th on (0 under 8); per group f = the median sold / structure of its scrolled sales under 8 points, delta = the
median of (ln sold / structure - ln f) / r over its sales with 8 or more (both from 8 sales; walk-forward). Groups:
weapons, weapons 15+ levels below their type's top tier, armour. research.db of 19:01, 80,948 sales; change in points
against the live table (90%, items resampled):
| | every sale | each equal | typical | low-tier weapons 10+ | armour 10+ (price-wtd / typical) | weapons near the top 10+ |
|---|---|---|---|---|---|---|
| exponential discount, armour one group | +0.01 [-0.20, +0.22] | -0.01 | 0.00 | -14.9 / -5.1 | +0.3 / -2.3 | +1.0 |
| ... armour split by tier (15+ below its type's top) | +0.01 | -0.01 | -0.01 | | +0.4 / -3.5 | |
| ... by its scroll (defence / HP apart) | +0.03 | -0.03 | -0.01 | | +0.6 / -4.4 (defence-scrolled +10.4 / -6.5) | |
| ... by slot type (falling back to armour) | +0.05 | -0.01 | -0.01 | | +1.4 / -0.8 | |
| ... tier and scroll; tier, scroll and type | +0.01; +0.01 | | | | +0.1 / -3.0; +0.1 / -1.1 | |
| **armour one group, its premium flat from 10 points** | **-0.13 [-0.27, 0.00]** | **-0.02** | 0.00 | -14.9 / -5.1 | **-2.7 / -2.1** | +1.0 |
| ... flat from 11 points | -0.14 [-0.29, +0.01] | -0.01 | 0.00 | | -3.0 / -2.1 | |
| every group flat after 3 / 5 / 7 points of discount | -0.14 / -0.12 / -0.07 | | | -9.3 / -12.4 / -13.6 (typical +4.6 / +10.6 / +4.5) | | |
| a discount only, never a premium | +0.12 | | | | +2.1 / +0.5 | |
| armour: the median of its 8+ sales, flat | -0.01 | | | | -1.1 / -0.7 | |
**Armour is not split**: its sub-groups learn the same rate (low tier x1.156 a point, top x1.158; defence-scrolled differ,
on 28 and 15 sales). **Armour's premium is bounded**: by points its scrolled sales sold at 1.18 (8-10), 1.35 (10-12), 1.29
(12-14), 1.25 (14-17) of the structure: it rises to 10 points and stays; compounding gave a Black Dragon Robe with 19.5
points 2.48M (asked 289k; 854k now). Learned at the end of the data: weapons x1.02 under 8 then x0.985 a point (0.97 at
10, 0.93 at 13); low-tier weapons x0.97 then x0.842 (0.58 at 10, 0.35 at 13, 0.24 at 15); armour x1.01 then x1.129 to
10 points (1.45) and flat. Listed scrolled copies of the last 24 hours (9,954), the formula's price before the blend,
table -> this: 28% change by 1%+, the middle one by x0.99; weapons near the top x0.99-1.00, low-tier weapons a tenth below
x0.88, armour within x0.98-1.02 for 80%. Fish Spear +15 (55 attack, asked 449,001) 735k -> 598k; Scimitar +15 1.56M -> 944k;
Blue Axe +15 1.27M -> 697k; Nakamaki +13 695k -> 625k, +14 1.00M -> 744k; Ryden +11 283k -> 388k; Black Dragon Robe 854k ->
911k; top-tier copies and armour under 8 points unchanged.

## 2026-11-20: the whole formulation reviewed for what can go (tested, NOT on the website yet)

Owner: "review the entire formulation ... consolidate ... simplify ... reframework ... the most simple formulation
possible that is roughly similar in miss metrics"; then, after some forty single removals: "logic and reason with a new
proposed formulations and then assessing intuitively if they make sense and then choosing the best 3 or 4 to test".
Against the exponential discount with armour flat from 10 points (above). **Every change gets two checks**: the sold
copies (research.db of 19:01, 80,948 sales, walk-forward; change in points, + = worse, 90% by resampling items) and the
listed copies (48,209 odd, failed-slot and scrolled copies seen in the last 24 hours: the formula's price before the
blend). The second one decided twice where the first said "free".

What each piece answers, and what removing it costs (price-weighted [90%] / each sale equal; listed: changed by 5%+,
up / down by 30%+):
| removed or replaced | sold copies | listed copies | |
|---|---|---|---|
| the group's factor under 8 points (f = 1; it learns 1.02, 0.97, 1.01) | -0.02 [-0.10, +0.06] / 0.00 | 0.2%, none by 30% | **goes** |
| the linear part of the ladder above 2 points a slot (TOP) | +0.02 | 17-18 point copies double (Shinkita +18 15.6M -> 31.2M) | stays |
| the tree: one scroll kind in closed form; the 60% scroll alone | +0.93; +1.75 | | stays |
| the other families of a scrolled copy | +0.04 [+0.01, +0.06] / +0.01 | 0.4%, 7 / 57 | stays (a sum over the scrolled stats: no constant) |
| the other rolls' premium on a scrolled copy | +0.40 [+0.08, +0.82] | | stays |
| a roll's growth: the item's leaning on its type's (KI) | -0.05 / +0.05 | 2.7%, 187 / 210 (an odd Bamboo Spear 187k -> 10.9M) | stays |
| ... the type's leaning on 1.5 (KR); the type's alone; a state's 3 sales a pair (NCAP) | +0.10 [+0.02, +0.20]; +0.36; each equal +0.33 | KR: 4.2%, 502 / 376 | stay |
| defence / HP rolls never a roll (LOWSLOPE 0) | +0.58 [+0.01, +1.73] | | stays |
| the used-up share: 0.5 for armour too; measured for weapons too | 0.00 (failed-slot copies +1.2, typical +0.11); +0.08 [+0.01, +0.15] | measured: 2.2%, 194 / 2 | stays |
| B by the weighted median from the first sale (MIN_B 1) | +0.02 [0.00, +0.06] / +0.06 | 3.4%, 121 / 182 | stays |
| the low-tier group; from 7 points; 10 levels; from 3 sales; slots in the distance (DL) | +0.16; +0.20; +0.13; +0.03; +0.14 | | stay |
| refreshing every 24 hours, not 6 | +0.03 | | not a rule |

Reframings set aside on logic and the numbers already there: one scale for every stat point, rolled or scrolled (a roll
on a whole clean copy carries what scrolling can still add: the type's growth alone already costs +0.36); the discount
inside the growth rate (+0.48, above); the group's curve folded into the item's own level (it is what a copy with no
nearby sale starts from; cross-item pricing did not help, "a stat is a stat"); the item's sales entering once, the blend
without its identical-sales part (the website's price: +0.09 price-weighted, typical +0.06, and 24% of the listed copies
move by 5%+); the asks weighing 8 x rank, not squared (typical +0.10).

**The failed-slot rule** (a copy with failed slots only: now its family roll through the tree x the clean roll's premium
^ THETA 0.5). Three rules without a constant, against the rule now:
| | every sale | each equal | failed-slot sales (price-wtd / typical) | listed failed-slot copies: 5%+, up / down 30%+ | priced above the same roll clean by 30%+ / 2x+ (of 5,798 listed) |
|---|---|---|---|---|---|
| now | | | 42.2% / 26.5% | | 109 / 55 |
| as a scrolled copy with no points gained (family rolls in the tree, the other rolls' premium in mesos) | -0.02 [-0.07, +0.04] | -0.02 | -0.93 / -0.09 | 16.9%, 239 / 183 | 112 / 42 |
| ... sharing the scrolled copies' level pool | -0.03 | 0.00 | +0.02 / +0.80 | | |
| the tree's price x (the clean roll's price / the tree's with every slot open) ^ (slots left / slots) | 0.00 [-0.03, +0.05] | -0.02 | +0.06 / -0.07 | 22.3%, 302 / 429 | 24 / 2 |
| the clean roll's price x (k + (1 - k) x slots left / slots), k the used-up share: no tree (FAILLIN 2, earlier) | -0.04 [-0.11, +0.02] | -0.12 [-0.17, -0.08] | -2.48 / -0.85 | 38.1%, 622 / 131 | 30 / 8 |

Of the 4,101 failed-slot sales 3,859 have no roll: the rule for a rolled one rests on 242 sales (156 up, 86 down), every
rule missing them by about half. Typical miss (median sold / price): now up 55% (x0.84), down 50% (x1.16); the power
rule up 77% (x1.34), down 32% (x0.85); clean x share up 53% (x0.90), down 31% (x0.87), and the copies without a roll 25.0%
against 25.5%. The rule now prices a copy with a failed slot above the same roll clean and whole: Cutlus +5 attack, 6 of 7
slots: clean with that roll 10,826, priced 189,772, asked 14,500 (the tree values a rolled point as a scrolled one, which
nobody pays on a low item); Serpent's Tongue +4, 6 of 7: clean 1.25M, priced 2.35M (the power rule 696k, clean x share
1.16M). Earlier the clean x share rule was set aside for raising about 600 listed copies by 30%+; against the clean
prices the rule now is the one out of line in the worst cases, so that no longer rules it out. Its weak point: a used-up
rolled copy (k x its clean roll's price) and a used-up scrolled copy with the same stats (the ladder) are priced by two
rules; a Pink-Flowered Earrings with a +1 roll and 2 of 5 slots (clean with that roll 2.2M, B 596k, asked 220k) goes 418k
-> 1.11M (the power rule 250k).

The website's price (central.db of 19:02, 81,361 sales; the site now 18.58% price-weighted, 26.08% each sale equal,
13.28% typical; change in points; listed: 109,185 copies of the last 24 hours):
| | every sale | after 11-19 22:39 | each equal | typical | listed: 5%+, up / down 30%+ |
|---|---|---|---|---|---|
| the exponential discount, f dropped, the blend as it is | -0.04 [-0.20, +0.07] | 0.00 | -0.02 | 0.00 | 0.5%, 5 / 29 |
| **... identical sales weighing 1 whatever their number (no cap of 2)** | **-0.07 [-0.23, +0.05]** | -0.21 | -0.05 | -0.02 | 3.2%, 64 / 50 |
| ... and the power rule for failed slots | -0.06 [-0.23, +0.07] | -0.24 | -0.05 | -0.01 | 4.3%, 234 / 436 |
| ... or the clean x share rule | -0.10 [-0.29, +0.02] | -0.20 | -0.16 | -0.04 | 4.8%, 529 / 162 |
| (no asks part) | +1.06 [+0.55, +1.49] | | +0.38 | +0.35 | |

**What goes without a cost**: f, the cap on the identical sales' weight, and with the exponential discount the table
(POOL_AT, the two sides of 10 points). **Open, the owner's**: the failed-slot rule (THETA): either rule above is simpler
and no worse on the sales, and each reprices a fifth to two fifths of the listed failed-slot copies. Everything else
earns its place on one of the two checks. Same numbers, fewer names: the three in the roll's growth and B's minimum are
all 3 (KI, KR, NCAP, MIN_B), `level()` is `moved()` towards the structure itself.

## 2026-11-20: the exponential discount and the two trims applied to the website (owner: "Yes, apply those")

`ladder.py`: a scrolled copy with R_FROM (8) points or more starts from structure x (1 + delta)^r, r its points from the
8th on, delta the median of ln(sold / structure) / r over its group's earlier scrolled sales with 8+ points (from
POOL_MIN 8; armour's r capped at ARM_RMAX 3: flat from 10 points); under 8 points the structure itself (the factor f
dropped). The table (POOL_AT, the two sides of 10 points) is gone. `model.py`: identical copies' sales weigh 1 whatever
their number (SALES_CAP gone). The failed-slot rule (THETA) unchanged: still open. Checked: the repo ladder against the
tested lab run on research.db, every one of 80,948 sales the same (largest difference 0); the repo's site run against
the lab's re-blend, the same (0). The site's price on central.db of 19:02 (81,361 sales), before -> after: 18.58% ->
18.51% price-weighted (-0.07 [-0.23, +0.05]), 26.08% -> 26.03% each sale equal, 13.28% -> 13.26% typical; the hours after
11-19 22:39 -0.21; no identical copy trading -0.25. Listed copies of the last 24 hours (109,185): 3.2% move by 5%+, 64 up
and 50 down by 30%+; at or under half of fair 787 -> 767. Fish Spear +15 (55 attack, asked 449,001) 735k -> 582k;
Scimitar +15 1.56M -> 884k; Nakamaki +13 695k -> 608k; Black Dragon Robe 854k -> 919k.

## 2026-11-20: rolls priced from clean-roll sales everywhere (tested; NOT on the website yet)

Owner, on a Cutlus +5 attack with 6 of 7 slots priced 189,772 while a clean +5 with 7 slots sold for 11,111: "the
pricing logic should be consistent for all cases". What a rolled point sells for on clean copies (every slot open)
against what the ladder makes of it (the roll as points, V(roll, N) / B), research.db of 21:26:
| | +1..+2: sold / B, ladder / B | +3..+5 |
|---|---|---|
| top-tier weapons | 1.85, 2.96 (1,296 sales) | 4.97, 8.95 (200) |
| low-tier weapons | 1.29, 8.33 (1,932) | 1.71, 35.6 (374) |
| armour | 1.88, 7.92 (3,940) | 3.38, 37.7 (8) |
(The ladder is calibrated to break even on a clean copy: where the scrolls cost many times the item, starting a few
points up multiplies the scrolled outcomes while their cost stays: armour's plain share taken as 0.3 here.)
One rule tried in parts (`ROLLX`, lab): price = the clean price of the copy's rolls (the odd-roll rule) x the ladder's
value of its scroll points and slots left / B. Change in points against the live ladder (82,732 sales; + = worse):
| | every sale | each equal | typical | failed-slot sales | scrolled armour |
|---|---|---|---|---|---|
| 1. failed slots only: clean-roll price x V(0, L) / B (no THETA) | -0.06 [-0.10, -0.02] | -0.08 [-0.11, -0.04] | -0.01 | -3.32 | |
| 2. and a scrolled copy: its other rolls by the clean-roll ratio (multiplied), not added in mesos | +13.06 | +0.56 | +0.19 | | +58.5 |
| 3. and the roll in its scrolled stat (what k scrolls at the largest gain cannot give) by the clean-roll ratio | +0.58 [+0.08, +1.16] | -0.01 | 0.00 | | +1.6 (slots left +5.5) |
Once a copy is scrolled its stats are final stats: a rolled point there is a point like any other (2 and 3 kept as they
are). The website's price (central.db of 21:28, 83,171 sales; the site 18.50% / 26.01% / 13.27%) with 1: -0.04 [-0.08,
-0.01] price-weighted, -0.05 each equal, 0.00 typical; formula alone -0.18 / -0.46; copies with failed slots and no
gain 38.2% -> 36.4%. Listed (106,486 of the last 24 h): 0.9% move by 5%+, 194 up and 211 down by 30%+, all with failed
slots. Failed-slot sales by bias (median sold / price), live -> 1: no roll x1.00 -> x1.00; rolled up, slots left x0.84
-> x1.14 (price-weighted 54% -> 47%); rolled down x1.23 -> x1.13; rolled, every slot failed 60% -> 57%. Cutlus +5, 6 of
7 slots: 190,207 -> 5,576 (a typical Cutlus loses about half with one failed slot: V(0, 6) / B 0.52, unbiased on 2,777
one-failed-slot sales); Serpent's Tongue +4, 6 of 7 2.35M -> 774k; Bamboo Spear +4, 5 of 7 864k -> 316k.

## 2026-11-20: the failed-slot rule applied to the website (owner: "Yes, apply it")

`ladder.py`: a copy with failed slots only = its roll's clean price (the odd-roll rule) x V(0, L) / B of its best family;
THETA gone (and from ladder_tune.py's search). Checked: the repo ladder against the tested run on research.db, every one
of 82,732 sales the same (largest difference 0); the repo's website run against the tested one, the same (0). The site's
price on central.db of 21:28, before -> after: 18.50% -> 18.46% price-weighted, 26.01% -> 25.96% each sale equal, 13.27%
typical; Cutlus +5 attack, 6 of 7 slots 190,207 -> 5,576.

## 2026-11-20: copies with 3+ identical earlier sales priced from those sales alone (tested; NOT on the website)

Owner: "We will only be trading equipments that have effectively >=3+ identical sales ... the most simple formulation
... minimizing the miss-rate metric for equipments that have >=3+ identical sales ... or is it the best way ...
literally with those sales data of some sort of EWMA and lowest ask lower of both". The site's model on central.db of
22:29 (model.run): 62,601 of 84,961 sales (74%; 57% of the mesos) have 3+ earlier sales of identical copies (same item,
stats, slots left) by other sellers: clean normal 42,011 (85% of its mesos), clean odd 16,235 (65%), scrolled finished
1,855 (39%), scrolled with slots left 534 (26%), slots used with no gain 1,966 (54%). On them (price-weighted / each
sale equal / typical; S = the weighted median of those sales, each weighing half as much as the sale H sales newer;
A = the 10th percentile of 3+ live identical asks by other sellers; q = the copy's price rank among the equipment sold):
| | price-wtd | each equal | typical | 1M+ |
|---|---|---|---|---|
| the site now (ladder 2 + identical sales 1 + asks 8 q^2) | 14.08% | 21.68% | 11.40% | 9.09% |
| A: S only, plain median / H 3 / H 5 / H 10 / 24 h | 17.15 / 15.20 / 15.35 / 15.72 / 15.43 | 22.5-23.0 | 11.4-12.5 | |
| B: min(S, A) ("lower of both"), H 3 / 5 / 10 | 14.93 / 14.89 / 15.01 | 22.6-23.1 | 12.50 (leans low: sold / fair 1.01-1.02) | 9.4-10.7 |
| C: 0.8 S + 0.2 A, H 3 / 5 / 10 | 14.71 / 14.83 / 15.12 | 22.1-22.6 | 11.6-12.0 | 9.7-11.2 |
| S with the same seller's earlier sales too (H 3, 5) | as without (+-0.02) | | | |
| a trimmed recency-weighted mean for S (x2 from the median dropped) | 0.1 worse than the median | | | |
| **S (H 5) weighing 2 + A weighing 8 q^2** | **14.27%** | **22.18%** | **11.68%** | 9.17% |
The asks' weight rising with the copy's price is what closes most of the gap (dear copies carry the price-weighted
miss). Against the site: +0.06 .. +0.34 points price-weighted, +0.42 .. +0.59 each sale equal (90%, items resampled);
after 11-19 22:39 14.70% against 14.77%; by kind the same within 0.6 points but copies with slots used and no gain
31.4% / 24.9% against 29.3% / 22.6% (the ladder's other states). Three numbers instead of the ladder and its 25 or so:
H 5 sales, the asks' 8 against the sales' 2, the power 2 (the 10th percentile and 3 asks as the site has them).
The offers' weight made simple (owner: "this offer ask part ... so unneccesarily complex ... as simple as possible while
still adding real pricing metric benefits"): fair = (1 - share) x S + share x A in logs, S alone with under 3 offers; the
same 62,601 sales, H 5 (H 3 alike): share 0 15.35% / 22.49% / 11.80%; 0.2 14.83 / 22.24 / 11.70; 0.35 14.54 / 22.23 /
11.82; **0.5 14.37 / 22.39 / 12.05** (against the site +0.15 .. +0.48 price-weighted); the copy's rank 14.43 / 22.24 / 11.76;
rank^2 14.35 / 22.16 / 11.63; 8 rank^2 / (2 + 8 rank^2) 14.27 / 22.18 / 11.69. Half and half takes 1.0 of the 1.1
points the offers can give price-weighted, with no rank; the rank's only gain is the typical sale (cheap copies'
offers are careless).
Tuned (owner: "see what tuning gets with weight of prev sales and bottom % of asks"): H 2 / 3 / 5 / 8 / 12 sales x the
offers' 0 (lowest) / 10th / 25th / 50th percentile x their share 0.3-0.8 (120 settings), the same sales. The 10th
percentile is best in every setting near the top (the lowest offer and the 25th / 50th worse). Best price-weighted: H 3,
share 0.6: 14.27% / 22.71% / 12.48% (each equal +0.3, typical +0.4 against H 5, 0.5's 14.37% / 22.39% / 12.05%); best
each equal and typical: H 12, share 0.3: 14.95% / 22.09% / 11.60%. Chosen on half of the items: H 3, 0.6 (half A) and
H 12, 0.5 (half B): the surface is flat and the halves disagree; H 5, 10th percentile, 0.5 kept.
**Applied to the website (owner: "done apply it")**: `model.py` IDENT_MIN 3, IDENT_HL 5; `cells.sales_comp(half_n=)`.
Checked: the repo's model against the tested formula on every row of central.db of 22:29, largest difference 6e-7
(log10, float32 rounding); every other row unchanged. Every sale (83,891): 18.50% / 25.99% / 13.28% -> 18.68% / 26.53%
/ 13.88%; the 3+ set 14.08% / 21.68% / 11.40% -> 14.37% / 22.39% / 12.05%. Listed copies of the last 24 h (107,242):
35% move by 5%+, 856 up and 456 down by 30%+, the middle one unchanged; at or under half of fair 695 -> 705.

## 2026-11-21: the Equipment tab's S-curve buy rule (owner: "1.25% is the curve we set ... and what our buy trigger is for equipments")

The Deviation tab's S-curve study for equipment (research/optimize/fit_equip_scurve.py): copies priced from 3+
identical sales, every sale and the cheapest quarter of each item's offers below fair, each weighing its fair; the
half-way fair and steepness minimizing the mesos-weighted pinball loss at the chosen share, floor and ceiling fixed.
Floor 0, ceiling 0.60: the cheapest 1% half-way 778,962 steepness 5.09 (0.53% of the mesos bought); 1.25% 572,527 /
1.99 (0.65%); 1.5% 210,019 / 0.48 (1.34%); 2% 50,279 / 0.39; 2.5% 9,965 / 0.34. The 1% points are not one S (0.33-0.42
of fair under 30k, a trough of 0.05-0.25 at 100k-700k, 0.46-0.57 from 1m): the fit flips between a step and a gentle
rise as the share moves. The tab (review/equip_deviation.html): a BUY is a copy priced from 3+ identical sales at or
under (0.60 / (1 + (572,527 / fair)^1.99)) x fair.
**2026-11-21, the tab's curve changed** (owner: "1.5% bottom, 0.75 ceiling, 0 floor"): half-way 554,435, steepness 0.77,
buys 1.22% of the mesos (bid 0.03 x fair at 10k, 0.16 at 100k, 0.29 at 300k, 0.46 at 1m, 0.59 at 3m). Copies seen only
sold count as sales alone in the fit (counting them as offers too counted each sold bargain twice). Floor 0, ceiling
0.75, the cheapest 1% / 1.25% / 1.75% / 2%: half-way 1,028,963 / 784,876 / 385,378 / 248,344, steepness 1.29 / 1.00 /
0.63 / 0.50; with ceiling 0.60 the 1% and 1.25% fits are steps at ~600k-800k.

## 2026-11-27: the Equipment tab's S-curve refitted, cheapest 2.5% on a 0.20 floor (owner: "yes implement the 2.5% floor 0.2 fit")

research/optimize/scurve_share_compare.py --part equip (a lean refresh state of 11-15 to 11-27; sales and the cheapest
quarter of each item's copies below fair, priced from 3+ identical sales, fair 40k+; ceiling 0.75). On the 0.25 floor
the live 2% fit of 11-21 now buys 2.36% of the mesos; refits: 1% 2,887,417 / 3.45, 2% 1,778,954 / 2.45, 3% 926,121 /
1.60, 4% 501,899 / 1.22. On a 0.20 floor: 1% 2,632,566 / 3.24, 2% 1,474,415 / 1.97, **2.5% 971,269 / 1.47 (live)**, 3%
705,156 / 1.28, 4% 379,691 / 1.03. The cheapest 1-2% points sit at 0.09-0.25 of fair from 40k to 1m (under any floor) and
0.55-0.75 above 1m. Replay (assess_2026-11-26/eq_q.py, offers of 11-15 to 11-25 judged by the next 5 identical sales,
the 24 h stale cap on): live 39 buys +10.02M; 2.5% / 0.20: 31, +9.75M; 4% / 0.20: 56, +13.18M; one losing buy (a Sai,
-53k) under every curve. OWNER_DECISIONS 60.

## 2026-11-27, later: the cheapest 2%, fitted under a 0.80 cap (owner: "i like the fit of C: fit with the cap in the fit. at 2%")

equip_feed.CURVE = min(0.80, 0.28 + 0.78 / (1 + (3,578,400 / fair used)^1.63)): floor, top, half-way and steepness fitted
for the capped curve on every equipment lot (research/optimize/scurve_cap_fit.py; OWNER_DECISIONS 62). Bid 0.28 x fair to
300k, 0.37 at 1m, 0.61 at 3m, 0.80 from ~5m. Replay (assess_2026-11-26/eq_scurve_replay.py): 41 buys, +8.52M, one losing
buy (the 2.5% / 0.20 curve it replaces: 31, +9.75M; 2.5% under the cap would be 53, +11.05M).

## 2026-11-28: one formula for the equipment buy rule (equip_feed.value / price, research/lean/equip.py, the tab)

Owner: "the formulation should be one clean cohesive simple formula that incorporates the identical sales and offers
data in one clean way"; then "we'll do 4d n+2". The bid, for a copy with 3+ identical sales by other sellers:

    value  = weighted median of those sales, each weighing 0.5 ^ (age in days / 4)      (where the next copy sells)
    N      = those weights summed                                                         (its recent sales)
    base   = min(value, the cheapest identical copy listed in 3 days and not sold) x N / (N + 2)
    bid    = min(0.80, 0.3001 + 0.5460 / (1 + (426,220 / base) ^ 4.912)) x base;  value 60k+

N / (N + 2): even odds at two recent sales, thin groups cut hard (Sai at N 0.9, Serpent's Tongue at N 1.8 no longer
bought). The S-curve: the cheapest 2% of the mesos of price / base under the 0.80 cap, on the lots with a value of 60k+
(every identical sale and the cheapest quarter of each item's offers under the base; fitted on all lots it sat over the
dots where we buy). Replaced: the asks blend, the 5-sale half-life, the 3-day count and demand cut, the rival cap under
10 sales, the 24 h stale rule (in the bid; the list price, store.equip_fair, is as it was, but an ask counts as a bargain
against the new bid).

Chosen from a grid (assess_2026-11-28_listed/: replay2.py every listing and price cut of 10.7 days, lots.py, grid_score.py,
score*.json, scurve_grid*.png), each cell with its own refitted curve. The old rule: 41 buys, +0.80M a day, 1 losing (Sai),
1 never resold. 4 days, N + 2: 39 buys, +10.43M in 10.7 days, none losing or never resold; with bids x 1.5, 2 losing
(0.08M) and 1 never resold (0.40M). N + 0.5 and N + 1 keep Sai or Serpent's Tongue at every half-life; N + 3 and N + 4
avoid the x 1.5 copy for 3% to 12% less. The +10 Work Gloves (5 sales, ~26.5M) 9 days after its last sale: bid 6.0M.

## 2026-11-28 evening: the equipment base on our list fair, as scrolls and NX (equip_feed.price, the tab)

Owner: "the 0.8 cap is suppose to be for what final listed price/buy price minimum discount is"; "i like how in the
scrolls and nx situation it all can be shown in 1 graph"; "yes build it and implement it everywhere". The morning's base
started from the sales' value, so its 0.80 cap sat on a risk-cut sales value: 24-79% of our list price on our 35 buys
(the rule before that day started from our list fair: its cap was right). Now, for a copy with 3+ identical sales:

    N      = those sales' weights summed, each 0.5 ^ (age in days / 4)
    base   = min(our list fair, the cheapest identical copy listed in 3 days and not sold) x N / (N + 2)
    bid    = min(0.80, 0.3001 + 0.5443 / (1 + (419,784 / base) ^ 4.932)) x base;  our list fair 60k+

Our list fair is equip_feed.price's sell: the price our store lists the copy at (÷ 0.98). So the cap means never over
80% of what we expect to get, exactly 80% of our list fair when a group always sells, as for scrolls and NX, and the
whole rule is one chart (price ÷ base against base, the S, the 0.80 line: three_graphs.py, one_axis.py's chart). The
rival cap's "bargain" (an ask we'd buy ourselves) is judged on the bid on fair before that cap (no loop).

assess_2026-11-28_listed/ (agree.py the replay's data with our list price; onegraph.py, onegraph_score.txt): every
listing and price cut of 10.7 days, each base with its own refitted 2% curve, the cap on the base. 36 buys, +10.16M
(+8.83M at our own list prices), none losing or never resold; bids x 1.5: none losing, 1 never resold (0.40M). The
morning's value base: 39, +10.43M; 38 of its 39 buys the same with the floor on the value (the floor on our list fair:
two fewer). Not taken: the cap on our list price with the S on the value base (listcap.py: more mesos, but two
references, no single chart); the sales' spread x (1 - spread) (spread_curves.py: lower gain, a cliff of a curve);
lower quartile, agreement-weighted N, sum of min(sale, cap) (agree.py). Titan and Brown Sonata (thin, and a rising
group) stay unbought, as Sai and Serpent's Tongue.
