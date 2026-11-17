# The equipment formula on its own (research, 2026-11-17)

Research only. Nothing here is used by the website or by buying.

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
| **the ledger (`cand_ledger.py`), fitted on every sale** | **26.2 / 39.3 / 22.9** | 39.9 / 39.8 / 22.6 | 13.3 / 21.0 / 11.4 | 36.8 / 61.2 / 44.7 | 36.3 / 48.9 / 33.5 |

About half the gap closes. The formula alone does not get "almost as accurate" as the identical copies, and the
measurements below say it cannot from the clean price and the scroll prices alone.

Guards (std.py prints them all):
- Fitted on every sale and scored by half of the period: earlier half 30.3% against today's 40.3%; later half 21.8%
  against 43.7% (price-weighted, ID). Finished copies 13.7% / 12.9%.
- Fitted on the earlier half, scored on the later: every non-normal copy 31.4% / 25.1% typical (today's: 44.3% / 76.8%).
- **Held-out items** (5 folds by item, the formula never saw the item): 40.0% / 48.1% / 26.3% against today's 42.4% /
  112.6% / 71.9% and the roll table's 41.8% / 56.5% / 30.6%. By fold 66.9, 35.4, 33.5, 31.7, 29.2 against today's 57.3,
  47.4, 66.5, 37.1, 23.6. The typical copy keeps its gain. The price-weighted gain mostly does not: with Work Gloves
  held out, what a roll is worth on them is not knowable from the other items. Finished copies hold (22.6% against
  27.3%).
- Listed copies seen unsold for a day or more (9,141): the formula is over 2x the ask on 3.4%, over 5x on 0.5%
  (today's: 19.6% and 7.7%).

## The formula (`ledger.py`, `cand_ledger.py`)

B the item's clean price then, N its slots, E the copy's points in steps of a 100% scroll (other stats' points count
through their scroll price per point), c / p / steps a scroll kind's fair price / success rate / steps.

```
ladder       G = (1 - p) + p g^steps                      what one slot of that scroll multiplies the ladder by, on average
             m = h x the lowest, over the scroll kinds, of (B - plain + N c) / (G^N - 1)
             (scrolling a clean copy with one kind of scroll, every slot, returns h of what is put in)
finished     plain + m (g^E - 1)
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

## What was measured on the way (`main` scripts are not kept; the numbers are)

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

## What would close the rest

The identical copies know two things per item that the clean price and the scroll prices do not hold: how far its
ladder sits from the fair bet, and what a roll is worth on it. Both are tight inside an item. A formula that takes
them from the item's OTHER copies (not the identical ones) is the next thing to test; the owner's check above leaves
those out on purpose.

## Running it

```
nice .venv-research/bin/python research/equip_scrolled/standalone/build_std.py        # the data, ~12 min, ~120 MB, not in git
.venv-research/bin/python research/equip_scrolled/standalone/std.py research/equip_scrolled/standalone/cand_ledger.py
```
`MM_STD_DATA=<folder>` puts the .pkl files and `results/` somewhere else. `std.py`'s docstring has the candidate
interface (`fit`, `predict`); a candidate gets prices hidden when it predicts. Groups: NC every sale that is not a
clean normal copy, ID those with identical copies, GAP those without.
