# The equipment formula on its own (research, 2026-11-17)

**The simpler version is built into the website's equipment model (`../ledger_price.py`; FORMULA.md, top). Not used by
buying.** This file is how the formula was found and how it scores.

| file | what |
|---|---|
| `FORMULA.md` | the formulation: every input, both layers, the fitted numbers, worked examples, notes for the build |
| `build_std.py` | makes the data set (every equipment sale, every listed copy, each scroll's fair price then) |
| `std.py` | the one scorer every formula goes through |
| `ledger.py`, `cand_ledger.py` | layer 1: the closed form, the formula and its fit |
| `anchor.py` | layer 2: the item's own numbers from its other copies, and the tables |
| `explain.py` | one copy's price piece by piece (FORMULA.md's examples) |
| `compare.py` | four versions side by side |
| `cand_tree.py`, `cand_roll.py`, `sim.py` | today's formula alone; today's + the roll table; "similar copies" |
| `work/` | every script that was run on the way, archived, with an index |

## What the owner asked

> take all the data we have for equipment sales and quotes and all scroll costs and find a formula-price that with
> just itself (even if there is say previous sales price of exact same item you don't use that data) and find the
> formulation that is both simple as in not that many variable and intuitive as in fundamentally models the correct
> relationship and low miss rate.

> to clarify with just itself really just means i want formula pricing to be almost as accurate as if we just did
> median of previously sold identical items. right now its very off. so the way to cross validate is estimate its value
> assuming there is no identical or similar copies even after using all data to get to formula to check how good the
> formula is.

So: a formula's numbers may be fitted on all the data. A copy is then priced by the formula alone, as if no identical
or similar copy of its item had ever been seen (similar: the website's "nearby sales", reach 0.5 by stats and slots,
`sim.py`). The yardstick is the identical copies' own price on the same copies.

## The answer in one table

The 10,706 sales that are not clean normal copies and have identical earlier sales or asks ("ID", 63% of those
mesos). Miss = |log10(sold / price)|: price-weighted / each sale equal / the typical (median) copy.

| | all ID | clean, unusual roll (46% of the mesos) | finished (48%) | slots left (4%) | nothing gained (1%) |
|---|---|---|---|---|---|
| identical copies' own price (the target) | 12.7 / 28.1 / 15.9 | 15.7 / 28.7 / 16.4 | 8.3 / 15.4 / 7.5 | 26.2 / 38.5 / 23.7 | 36.9 / 33.6 / 24.4 |
| today's formula alone (`cand_tree.py`) | 41.9 / 108.4 / 68.3 | 68.6 / 131.5 / 86.8 | 20.8 / 26.8 / 15.9 | 36.8 / 61.2 / 44.7 | 41.0 / 51.2 / 40.0 |
| today's + the roll table (`cand_roll.py`) | 40.1 / 51.1 / 28.0 | 64.0 / 53.9 / 28.1 | 20.8 / 26.8 / 15.9 | 36.8 / 61.2 / 44.7 | 41.0 / 51.2 / 40.0 |
| **the ledger (`cand_ledger.py`), fitted on every sale** | **26.2 / 39.2 / 22.9** | 39.9 / 39.8 / 22.6 | 13.4 / 20.9 / 11.5 | 36.8 / 61.2 / 44.7 | 36.3 / 48.9 / 33.5 |
| today's website rule there: tree + nearby sales, earlier only, never the identical ones | 36.6 / 111.4 / 67.5 | 60.4 / 136.7 / 89.2 | 16.7 / 24.4 / 15.2 | 44.3 / 57.9 / 43.7 | 39.8 / 49.4 / 38.0 |
| **the ledger + the item's own numbers from its other copies, earlier only (`anchor.py`)** | **20.4 / 34.4 / 19.8** | 26.6 / 35.2 / 19.8 | 13.4 / 20.2 / 11.8 | 36.8 / 50.5 / 38.1 | 31.1 / 37.3 / 28.3 |

The formula alone closes about half the gap, and the measurements below say it cannot close the rest from the clean
price and the scroll prices alone. With each item's own numbers taken from its OTHER copies (next section) it comes
within 6 points for each sale equal and 4 for the typical copy; price-weighted it stays at 1.6 times the target.

Guards (std.py prints them all):
- Fitted on the earlier half, scored on the later: every non-normal copy 28.9% / 25.0% typical (today's: 44.3% / 76.8%).
- **Held-out items** (5 folds by item, the formula never saw the item): 39.9% / 47.9% / 26.4% against today's 42.4% /
  112.6% / 71.9% and the roll table's 41.8% / 56.5% / 30.6%. By fold 67.0, 35.5, 33.4, 30.2, 29.2 against today's 57.3,
  47.4, 66.5, 37.1, 23.6. The typical copy keeps its gain. The price-weighted gain mostly does not: with Work Gloves
  held out, what a roll is worth on them is not knowable from the other items. Finished copies hold (22.3% against
  27.3%).
- Listed copies seen unsold for a day or more (9,141): the formula is over 2x the ask on 3.3%, over 5x on 0.5%
  (today's: 19.6% and 7.7%).

## The formula (`ledger.py`, `cand_ledger.py`)

B the item's clean price then, N its slots, E the copy's points in steps of a 100% scroll (other stats' points count
through their scroll price per point), c / p / steps a scroll kind's fair price / success rate / steps.

```
ladder       G = (1 - p) + p g^steps                      what one slot of that scroll multiplies the ladder by, on average
             m = h x the lowest, over the scroll kinds, of (B - plain + N c) / (G^N - 1)
             (scrolling a clean copy with one kind of scroll, every slot, returns h of what is put in)
finished     plain + m (g^E - 1); an item with 10 slots: today's tree (below, "10 slots")
slots left   today's tree (fundamental.py: the best scroll at each step, r 1.5, lam 1)
nothing gained   plain (a weapon: 0.74 x B, the types' usual share)
clean, unusual roll   two bids:
   wearer    B x (a measured multiplier per point of each stat)^points
   scroller  roll above normal: B + (g^x - 1) x min(m G^N, 4 x the item's typical scrolled copy's ledger value)
             roll below normal: B x 1.6^x              x = the roll in steps of the stat the market scrolls the item in
   price     the wearer's bid, moved to the scroller's by w = 0 .. 1 as the share of the item's copies the market has
             scrolled goes from 2% to 15% (above normal never under the wearer's bid, below never over it)
plain value  in the ladder: weapons 0.5 x B; other types their measured share of B (Outfit 0.36, Earrings 0.22, Hat 0.64, Gloves 0.83,
             Bottom and Shoes 0.82, the rest 0.74)
```

Fitted on every sale: growth g 1.6 for armor and accessories, 1.4 for weapons; h 0.9; the roll table: weapon attack
1.14, magic attack 1.13 (weapons); LUK 2.16, crit rate 2.24, DEX 1.72, STR 1.53, INT 1.40, accuracy 1.18 (armor);
evasion 1.04, WDEF 1.02, HP, MP and MDEF 1.01. 39 numbers in all, of which 27 are the two measured tables.

It uses, flagged: counts of how the market uses the item, seen before the copy (how many of its copies were listed
or sold, how many were scrolled beyond what a clean roll gives, in which stat). No prices of the item's other copies
beyond the clean price.

## What was measured on the way (the scripts are in `work/`)

1. **The ladder's level comes out of the scroll prices.** Per item and stat with 3+ finished sales (104), the level
   the sales imply against the closed form's: weighted median 0.94. On items scrolled in that stat by 25%+ of their
   copies the two agree within a spread of x1.09; 12-25%: x1.34; under that x1.5 (Gephart 0.68, Korean Fan 0.83, Blue
   Sauna Robe 0.25-0.49: lesser bases sell under the fair bet). Today's tree, which lets the cheap 10% scrolls into
   the bet, is 1.6x low for Black Napoleon LUK and 2x for several weapons; the one-kind closed form is not.
2. **The shape is nearly right once the level is.** With each item's own level taken from its other configurations
   (not the identical ones), finished copies miss by 15.1% at growth 1.5 (target 8.0% on those rows): weapons 13.5%
   with 1.3-1.4, armor 11.6-12.6% with 1.6. Magic attack, INT, STR and LUK then sit within 2 points of the target.
   So the formula's finished miss is mostly each item's level, off by 10-50% on the lesser bases.
3. **A level measured on other items is worse than the fair bet** (one ladder per type and stat from the other
   items: 31.4% against the tree's 20.8%). So is the item's own level from only its NOT-similar copies (27.0%): it
   has to reach across 5 steps.
4. **What a clean roll is worth on an item the market scrolls is the item's own.** Paid premium against the
   scroller's value of the roll, (g^x - 1) x m G^N: Work Gloves 0.76 (0.73-0.81), Emerald Earrings 1.6, Steel Slain
   1.5, Shinkita 1.1, Bazlud 1.1, Olympus 0.36, Korean Fan 0.40, Meba 0.23, The Nine Dragons 0.19. Tight inside an
   item, a spread of x4-5 between items, against any yardstick tried (the ledger's M, the item's scrolled copies'
   median or mean value). Under about 6% scrolled it is nothing: the wearer's table prices those.
5. **Slots left**: neither the copy as it is (212%) nor the tree at the right level (62-74% for lam 0.2 to 1) beats today's
   tree (39.3%; identical copies 26.2%). The closed form with every open slot scrolled: 62-70%. Left as today's.
6. Tried and lost before this: r per stat and per (stat, steps) (no pattern, worse held out); the roll table on
   scrolled copies; "the middle" for defense copies.

## With each item's own numbers from its other copies (`anchor.py`; owner: "Yes, test that")

The identical copies know two things per item that the clean price and the scroll prices do not hold: how far its
ladder sits from the fair bet, and what a roll is worth on it. Here the formula takes them from the item's OTHER
copies, never the identical ones (so a copy is still priced as if that exact copy had never been seen):

- finished: the item's ladder level against the ledger's, from its other finished copies in the same stat
- clean, roll above normal: the share of the scroller's value of the roll its other rolled-up clean copies were paid
- clean, roll below normal: the discount per step its other rolled-down clean copies sold at
- the rest (other clean rolls, slots left, nothing gained): its other copies of the same kind against the formula

each moved toward the item's number by n / (n + 3), n = how many such copies. The formula's own numbers stay fitted on
every sale. Price-weighted / each sale equal / typical:

| | copies WITH identical ones (10,706) | copies WITHOUT (4,628: what the website prices by formula) |
|---|---|---|
| identical copies' own price (the target) | 12.7 / 28.1 / 15.9 | |
| today's website rule: tree + nearby sales, earlier only | 36.6 / 111.4 / 67.5 | 38.5 / 108.4 / 69.2 |
| the ledger alone | 26.2 / 39.2 / 22.9 | 37.3 / 58.1 / 32.0 |
| **the ledger + the item's numbers, earlier sales only** | **20.4 / 34.4 / 19.8** | **34.6 / 51.5 / 28.5** |
| the same from every other copy in the data | 18.8 / 32.5 / 19.1 | 32.9 / 47.9 / 26.5 |

(today's rule here = the tree moved to the item's nearby sales, reach 0.5, n0 1, without the better-is-never-cheaper
rule.)

- The gain is the clean rolls: 39.9% -> 26.6% (target 15.7%). Nothing gained: 36.3% -> 31.1%. Slots left gains for
  each sale equal only (61.2 -> 50.5; price-weighted 36.8% both).
- **Finished copies gain nothing from the item's level** (13.4% with or without): once the level comes from the fair
  bet, what is left is per configuration, not per item. A line (level and growth) through the item's other finished
  copies gave about 12% on the copies with identical ones and was worse on those without (before the 10-slot rule).
- 74% of the non-normal copies had 3 or more earlier other copies of their kind, 15% one or two, 11% none.
- The check with the formula's numbers from the EARLIER half only, the later half scored (`ANCHOR_FIT=early`): with
  identical ones 18.9 / 34.7 / 20.3 (target 13.3 / 28.9 / 16.3; today's rule 38.8 / 117.4 / 73.4); without 40.1 / 53.0 /
  29.5 (today's 40.4 / 110.4 / 73.4). So on the copies the website prices by formula the typical copy's miss falls
  from about 70% to about 29% either way, and the price-weighted miss by 0 to 4 points.

### 10 slots, and the growth

- On items with 5 and 7 slots the sales' ladder level is the ledger's (weighted median 1.00 and 1.06, spread x1.34).
  On 10-slot outfits the high copies sell at a third of it (13-16 steps: 0.37): a +18 DEX Blue Sauna Robe sold 18M,
  the ledger 30.7M, today's tree 14.3M. With the formula's numbers from the earlier half that alone cost 5 points on
  the later half's copies without identical ones (45.0% against today's 40.4%), so finished 10-slot copies stay on
  today's tree.
- Growth 1.6 on 5 slots and 1.4 on 7 gives the same perfect copy: 1.6^10 = 110 = 1.4^14. One number, g = 110^(1 / 2N),
  fits the same price-weighted (26.0% with identical ones) but misses the cheap 7-slot armor (finished, each sale
  equal 27.8% against 20.9%) and the 10-slot outfits' low copies (3x over). Kept: 1.4 weapons, 1.6 the rest.

## Four versions side by side (`compare.py`; owner: "the formula right now vs without item level and roll value vs A+B with old formula")

One scorer, earlier sales only, never the identical copies, no better-is-never-cheaper rule. today = the tree moved to
nearby sales; old + A + B = the tree with the roll table on clean copies (A), moved to nearby sales of the same kind
(B); new alone = the ledger, no item numbers, no nearby sales; new + item = `anchor.py`. Price-weighted / typical.

| | sales | today | old + A + B | new alone | new + item | identical copies |
|---|---|---|---|---|---|---|
| **the whole model** (identical copies first), every sale | 35,994 | 21.4 / 14.7 | 20.8 / 13.8 | 21.4 / 13.8 | **20.4 / 13.6** | |
| - clean, unusual roll | 11,284 | 24.0 / 23.2 | 23.2 / 18.8 | 23.8 / 18.6 | 22.7 / 18.3 | |
| - finished | 1,843 | 17.2 / 13.1 | 16.8 / 13.0 | 17.0 / 13.6 | 16.3 / 12.6 | |
| - slots open | 935 | 38.9 / 42.3 | 35.7 / 38.4 | 35.8 / 41.5 | 33.9 / 37.7 | |
| - nothing gained | 1,272 | 49.8 / 26.5 | 49.6 / 26.5 | 52.3 / 27.7 | 53.9 / 26.1 | |
| - clean, normal | 20,660 | 20.0 / 11.1 | 20.0 / 11.1 | 21.5 / 11.1 | 20.0 / 11.1 | |
| **the copies without identical ones** (the formula prices them) | 5,838 | 40.6 / 59.1 | 38.4 / 32.0 | 40.5 / 31.7 | **36.8 / 29.0** | |
| - clean, unusual roll | 2,850 | 57.4 / 97.3 | 52.8 / 30.4 | 56.2 / 27.7 | 50.3 / 25.2 | |
| - finished | 830 | 30.1 / 29.9 | 29.1 / 28.7 | 29.4 / 32.4 | 27.6 / 28.0 | |
| - slots open | 594 | 45.2 / 60.7 | 40.3 / 51.5 | 40.5 / 61.6 | 37.7 / 50.5 | |
| - nothing gained | 354 | 73.9 / 36.4 | 73.5 / 36.6 | 81.9 / 40.9 | 86.9 / 34.4 | |
| - clean, normal | 1,210 | 74.2 / 30.5 | 74.7 / 28.6 | 97.5 / 30.0 | 74.2 / 30.5 | |
| **the formula only, on the copies that have identical ones** (not clean normal) | 10,706 | 36.6 / 67.5 | 35.7 / 26.9 | 26.2 / 22.9 | **20.4 / 19.8** | 12.7 / 15.9 |
| - clean, unusual roll | 8,434 | 60.4 / 89.2 | 58.9 / 27.7 | 39.9 / 22.6 | 26.6 / 19.8 | 15.7 / 16.4 |
| - finished | 1,013 | 16.7 / 15.2 | 16.6 / 15.3 | 13.4 / 11.5 | 13.4 / 11.8 | 8.3 / 7.5 |
| - slots open | 341 | 44.3 / 43.7 | 37.8 / 33.8 | 36.8 / 44.7 | 36.8 / 38.1 | 26.2 / 23.7 |
| - nothing gained | 918 | 39.8 / 38.0 | 40.0 / 38.8 | 36.3 / 33.5 | 31.1 / 28.3 | 36.9 / 24.4 |

(new + item prices clean normal copies without identical ones as today does.) As a formula the new one is clearly
ahead (26.2% alone, 20.4% with the item's numbers, against 35.7%). In the whole model the old formula with A + B gets
most of it: 20.8% against 20.4%, and 38.4% against 36.8% on the copies the formula prices, because two thirds of the
mesos are priced by identical copies and its nearby sales do part of what the item's numbers do.

## What is left

Price-weighted the formula with the item's numbers is still at 1.6 times the target (20.4% against 12.7%): clean
rolls 26.6% against 15.7%, finished 13.4% against 8.3%, slots left 36.8% against 26.2%. Not built into the model:
`anchor.py` is a test over the sales, not a pricing function for a listed copy.

## Running it

```
nice .venv-research/bin/python research/equip_scrolled/standalone/build_std.py        # the data, ~12 min, ~120 MB, not in git
.venv-research/bin/python research/equip_scrolled/standalone/std.py research/equip_scrolled/standalone/cand_ledger.py
```
`python research/equip_scrolled/standalone/anchor.py` prints the tables of the item's-numbers test (a few minutes).
`MM_STD_DATA=<folder>` puts the .pkl files and `results/` somewhere else. `std.py`'s docstring has the candidate
interface (`fit`, `predict`); a candidate gets prices hidden when it predicts. Groups: NC every sale that is not a
clean normal copy, ID those with identical copies, GAP those without.

## Simplified (2026-11-17 evening; owner: "can it be simplified without losing its accuracy")

`simplify.py` (each piece switched off, refitted, scored with layer 2; resampling whole items for the noise) and
`cand_simple.py` (the result) on the 2026-11-17 22:05 data:
- Growth 1.4 weapons / 1.6 the rest is one number by slots, g = P^(1/2N): P 60-110 alike, 80 best on unseen items.
- h 0.9, the separate 1.6 below normal, the cap: no gain. Other stats through a log: a plain mesos ratio does as well.
- The wearer's table: +2 points in-sample on copies without identical ones, nothing on the later half, 2.6 worse on
  unseen items, entries moving up to 10% between refits: dropped. It never priced a listing above 5x the clean price.
- Layer 2: only the clean-roll-above-normal rule beats plain sold / formula.
- Weapons' plain 0.74 in the ladder costs ~2 points: kept at 0.5 (not understood).
- The scrolled share from every copy of the item (what a long history gives): -2.2 points (0.4-4.1) on copies without
  identical ones; the causal count is used.
Differences under ~1.5 points are noise (resampling whole items).
