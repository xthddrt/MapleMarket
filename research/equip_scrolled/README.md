# Equipment fair price: scrolled copies and clean rolls (research, 2026-11-16)

> **Update, 2026-11-16 evening:** the scores below are over scrolled copies only. Over every equipment sale the
> formula alone misses by 40.6%, and pricing a copy from identical copies first brings that to 20.9%: see
> ["Identical copies first"](#2026-11-16-evening-identical-copies-first-cellspy-the-formula-only-for-the-gaps) at the
> end. Everything from here to that section is the earlier record, unchanged.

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
