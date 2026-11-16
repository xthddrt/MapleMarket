# Equipment fair price: scrolled copies and clean rolls (research, 2026-11-16)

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
