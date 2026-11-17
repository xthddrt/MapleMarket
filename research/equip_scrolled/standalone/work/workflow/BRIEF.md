# The standalone equipment formula: brief for every agent

Work folder: the session's scratch folder (now `research/equip_scrolled/standalone`) (called HERE below).

## What the owner asked (2026-11-17, his words)

> take all the data we have for equipment sales and quotes and all scroll costs and find a formula-price that with
> just itself (even if there is say previous sales price of exact same item you don't use that data) and find the
> formulation that is both simple as in not that many variable and intuitive as in fundamentally models the correct
> relationship and low miss rate.

### The owner's clarification (later the same day): THE TARGET

> to clarify with just itself really just means i want formula pricing to be almost as accurate as if we just did
> median of previously sold identical items. right now its very off. so the way to cross validate is estimate its value
> assuming there is no identical or similar copies even after using all data to get to formula to check how good the
> formula is.

So: the formula's numbers may be fitted on ALL the data; a copy's price must then come from the formula as if no
identical or similar copy had ever been seen; and the yardstick is the identical copies' own price on the SAME copies.
std.py now has the group **ID** (the 10,706 NC sales that have identical earlier sales or asks, 63% of the NC mesos)
and prints the target beside it:

| on the ID copies | price-weighted | each equal | typical |
|---|---|---|---|
| the identical copies' own price (THE TARGET) | 12.7% | 28.1% | 15.9% |
| today's tree alone | 41.9% | 108.4% | 68.3% |
| tree + roll table (cand_roll) | 40.1% | 51.1% | 28.0% |

By kind, target against cand_roll (price-weighted / typical): clean unusual 15.7 / 16.4 against 64.0 / 28.1; finished
8.3 / 7.5 against 20.8 / 15.9; slots left 26.2 / 23.7 against 36.8 / 44.7; no points 36.9 / 24.4 against 41.0 / 40.0.
The biggest gap is the clean copies with an unusual roll (the rolls on items the market scrolls), then finished.
Report the ID line of your best candidate. The held-out-items block stays the guard against overfitting: a formula
with few market-wide numbers scores about the same fitted and held-out; one that doesn't is memorising items.

MapleStory-like game, Free Market shops. An equipment COPY is an item (say Work Gloves) with its own stats and its own
number of upgrade slots left. Scrolls use up a slot: a 100% scroll ("Lesser") adds 1 step of a stat, a 60% scroll
("Intermediate") 2 steps, a 10% scroll ("Greater") 3 steps or more, a Chaos scroll more still and destroys the item on
half its failures; a failed scroll uses the slot and adds nothing. A clean copy has every slot left; its stats vary a
little from copy to copy (the "roll").

Today's website price for a copy: (1) identical copies' earlier sales and live asks if there are any; (2) otherwise a
formula (the option-value tree below), moved toward the item's nearby sales. The owner wants the FORMULA to stand on
its own and be good: so here it prices EVERY copy by itself, also the copies that have identical sales.

## The rules: what a formula may use for the copy it prices

Allowed:
1. The item's fixed facts: type, level, job, slots, base and normal clean stats, the range of its rolls (`T.ITEM`).
2. The copy: its stats (`T.final`, `T.x` = stats above the item's normal clean copy) and slots left (`T.L` of `T.N`).
3. The item's CLEAN PRICE at that time, `T.b` (log10 mesos): the median of the item's last 50 earlier sales of clean
   normal copies (else the 25th percentile of 3+ live asks of them). This is the one market price of the item itself a
   formula gets. A clean normal copy's formula price is `T.b` itself.
4. Every scroll's fair price at that time (`T.sp`, `T.ppp`, `T.unit_price`), and anything computed from 1-4
   (`T.F_tree`, `T.V0_tree`, `T.tree_*`, `T.E_dearest`, `T.dom`, `std.tree(...)`).
5. Numbers fitted on the training sales (and training asks): the formula's parameters. FEW of them. They are
   market-wide: one value for everything, or one per stat / per type at the very most (every table entry counts as a
   fitted number in N_PARAMS).
6. Allowed but you must say so if you use it ("flagged"): how the market uses the item, as COUNTS seen before the
   copy: `T.n_before` (copies of the item seen: sales and listed), `T.n_scr` (of those, scrolled with points),
   `T.n_scr_stat` (scrolled in the stat this copy's points are in), `T.share_scr`, `T.share_scr_stat`
   (= n / (n_before + 10)). Also `T.ITEM["b_med"]`, each item's clean price over the whole data (not causal; for
   comparing ACROSS items only).

Not allowed:
- Any price of the same item's other copies beyond the clean price: identical copies, similar copies, the item's own
  scrolled sales. So: no parameter per item or per (item, stats); no "move toward nearby sales"; no lookup tables keyed
  by item. (The 5-fold check holds out whole items, so such a thing cannot help there anyway.)
- The copy's own price, its asking price, what became of it. `predict` gets these hidden (NaN), and the `ref_`
  columns always.
- Anything from after the copy was seen, except the fitted market-wide numbers.

## How every formula is scored: `std.py` (read its docstring; do NOT edit it or the .pkl files)

```python
import sys; sys.path.insert(0, HERE)
import numpy as np, std
T = std.load("sales")      # 37,743 equipment sales; T.ok (35,994) have a clean price
Q = std.load("quotes")     # 182,476 listed copies (one per serial and stats, at its first reading)
g = std.groups(T)          # masks: "NC", "GAP", "clean unusual", "finished", "slots left", "no points", "ALL"
print(std.score(T, T.F_tree, g["NC"]))
std.worst(T, T.F_tree, g["finished"], 20)     # the copies a formula misses most
```

A candidate is ONE python file (see `cand_tree.py`, `cand_roll.py`):

```python
N_PARAMS = 4                       # fitted numbers, counted honestly
DESCRIPTION = "one line"
def fit(T, train):  ...            # -> params. Prices are visible only on the rows in `train`. (Optional 3rd argument Q.)
def predict(T, params): ...        # -> log10 price for EVERY row of T (sales or quotes table). Prices hidden.
```

`nice -n 10 /home/richard/MapleMarket/.venv-research/bin/python HERE/std.py your_folder/cand_name.py` prints the
standard evaluation and writes `HERE/results/cand_name.json`:

- miss = |log10(sold / formula)|. Three averages, each as a percent: **price-weighted** (each sale weighs its price:
  the project's main number), **each equal**, and **typical** (the median copy's miss). lean: + means sold above the
  formula.
- Groups: **NC** = every sale that is not a clean normal copy (15,334 sales, 79% of the mesos): this is what the
  formula is for. Its kinds: clean unusual (a clean copy with an unusual roll; 11,284 sales, 37% of NC mesos),
  finished (scrolled, no slot left, with points; 1,843; 54%), slots left (scrolled, slots open, with points; 935; 8%),
  no points (scrolled, nothing gained; 1,272; 1.5%). GAP = NC without identical copies (4,628).
- Three fits: on every sale; **HELD-OUT ITEMS** (5 folds by item: fitted on four fifths of the items, scored on the
  fifth; THE honest number); the later half of the sales, fitted on the earlier half.
- Listed copies ("quotes"): of the asks seen unsold for a day or more (9,141), the share the formula puts at over 2x
  and over 5x the lowest ask. A real bargain doesn't sit for a day, so there the formula is too high. Also the share of
  all asks at or under 0.75 x the formula (the website flags those as cheap), and the median ask / formula.

**What "good" means, in this order:** (1) held-out items, NC: price-weighted miss AND typical miss both low: don't buy
a point of one with a much worse other; (2) few fitted numbers, each one meaning something; (3) the quotes check not
worse than `cand_roll`'s; (4) later half no worse than fitted. 63% of the NC mesos are in 12 items (Work Gloves 15%,
Steel Slain 8%, Emerald Earrings 8%, Black Napoleon 5%, ...), so the price-weighted number moves on a few items: look
at the folds, not only the total.

## The bar (same harness)

| | fitted numbers | held-out NC price-weighted | each equal | typical | clean unusual | finished | slots left | no points | stale asks over 2x / 5x |
|---|---|---|---|---|---|---|---|---|---|
| `cand_tree`: today's tree alone | 14 | 42.4% | 112.6% | 71.9% | 67.4% | 27.3% | 39.3% | 55.7% | 19.6% / 7.7% |
| `cand_roll`: tree + clean rolls by a measured table | 33 | 41.8% | 56.5% | 30.6% | 65.6% | 27.3% | 39.3% | 55.7% | 3.2% / 0.5% |
| the floor: identical copies' own earlier price (where there is one) | | 12.7% | 28.1% | 15.9% | 15.7% | 8.3% | 26.2% | 36.9% | |

(clean unusual ... no points: price-weighted.) Both lean low: sold 13-18% above the formula. No formula beats the
floor: two identical copies sell that far apart.

## Today's formula (the tree), so you can build on it or replace it

```
finished copy:            W(E) = plain value + m x (r^E - 1)          E = points in Lesser steps; r = 1.5
                          (above the perfect 60% copy, E > 2 a slot: linear, each further point adds what the last added)
copy with L slots left:   V(E, L) = max( W(E),  best scroll now:  p V(E + gain, L-1) + (1-p) V(E, L-1) - scroll's price )
ladder level m:           solved per item and scroll family so that V(clean normal copy) = B  (scrolling is a fair bet)
price:                    W + lam (V - W), lam = 1
plain value:              B x a measured share by type (Outfit 0.36, Earrings 0.22, Hat 0.64, Gloves 0.83, Bottom and
                          Shoes 0.82, every other type 0.74)   [T.u0_type, log10]
points of other stats:    converted through their scroll price per point; the copy is valued in the family its points
                          are in (by mesos)
```
Code: `/home/richard/MapleMarket/research/equip_scrolled/fundamental.py` (class Fund) and `ov.py` (class Pairs: the
tree). `std.tree(T, mask, r=, lam=, top=, mixed=, tier=, u0=, final=, L=, b=)` runs it with other settings or on
changed copies (15 s on the sales; on the quotes 3-7 minutes and over 1 GB: give it a mask, e.g. the stale asks only).
History of everything tried: `/home/richard/MapleMarket/research/equip_scrolled/README.md` ("Tried and worse"
sections: read them before repeating an idea).

## What is already measured (2026-11-17; build on it or overturn it with evidence)

1. **Scrolled copies follow the scroll ladder, on cheap items too.** Dark Cleave gloves (clean 41,000) +6 attack sold
   4.9M, tree 4.6M. Work Gloves (clean 1,500) are THE gloves everyone scrolls. A point is worth mesos set by the scroll
   market, not a percent of the item.
2. **A clean copy's roll is not worth a head start on the ladder, except on items the market scrolls.** The tree prices
   a Triangular Zamadar (level 10 dagger, clean 999) with +4 attack at 973,020; it is listed at 1,900. But a +1 Crit
   Rate roll on Work Gloves sells for 457,000 (288x clean; tree 97,000), +1 LUK on a Black Napoleon cape 10x clean, +1
   Crit Damage on Emerald Earrings 16x. The same +1 Crit Rate on Steel Fingerless Gloves: 1.5x. What separates them is
   whether the market scrolls that item (share of its copies scrolled: Work Gloves 26%, Emerald Earrings 24%, against
   0-3% for most items), not the clean price and not the tree's ladder / clean price.
3. **Roll value per point on items the market doesn't scroll** (x clean price): crit damage 3.9, crit rate 2.3, LUK
   2.2, DEX 1.7, INT 1.6, speed 1.6, STR 1.5, accuracy 1.29, weapon attack 1.14 and magic attack 1.15 (on weapons);
   WDEF 1.03, MDEF 1.01, HP 1.01, MP 1.02, evasion 1.03, jump 1.05: about nothing. Roll sizes differ a lot by stat (a
   weapon's attack rolls +-5, an armor's main stat +-1): `T.ITEM["roll_p05"/"roll_p95"/"roll_min"/"roll_max"]`.
4. **Same item, finished copies: one more step multiplies the price by about the same factor at every step count**:
   weapon attack 1.2-1.4, magic attack 1.4-1.5, main stats 1.6, accuracy 1.25-1.4, speed 1.6-1.7. So compounding is
   the right shape. One r for everything is best at 1.5; r per stat or per (stat, steps) did NOT help on held-out
   items (cells scatter 1.3-1.6, no trend).
5. **The tree's ladder is too low for some stats** (finished copies sell above it): LUK about 1.4x, STR 1.3x, accuracy
   1.4x, speed 2x, magic attack 1.17x; weapon attack is right. Known cause (README): with the best scroll at each step
   the cheap 10% scrolls make the fair bet look too good. "One scroll kind from here on" fixes the level but then
   slots-left copies are overpriced.
6. **Defense**: scrolled defense copies sell above clean, growing about linearly (0.6x clean at 0-3 steps, 1.0x at
   3-6, 2.4x at 6-9, 3.3x at 9+), not compounding; the tree gives 6.1x at 9+ and 74x for a Red Avenger with +27 WDEF
   (clean 8,000, listed 11,111 and unsold). Few sales (63 finished).
7. **Slots left** is the noisiest kind: even identical copies miss each other by 26% (price-weighted).
8. The listed copies carry information the sales don't: 5x more copies, rare stat combinations, and a copy that sat
   unsold for a day at a price is evidence the fair price is not far above it.

## Columns (arrays over rows; T = sales, Q = quotes; same columns)

- `id, item, item_ix` (row in T.ITEM), `name, type, weapon` (one scroll family: a weapon), `level, job`, `t` (ms),
  `price` (the sale price; for Q the ask at the first reading), `y` = log10 price, `N, L, used` (= N - L),
  `seg` (0 clean normal, 1 clean unusual, 2 finished with points, 3 slots left with points, 4 scrolled without points),
  `fold` (0-4 by item), `late` (the later half in time), `ok` (has a clean price), `first_sight`.
- `b` log10 clean price then; `u0_type` log10 plain value (b + the type's share).
- `final` [n, 16] the copy's stats; `x` [n, 16] = final - the item's normal clean copy. Order `T.STATS`:
  WATK, MATK, STR, DEX, INT, LUK, CR, CD, ACC, EVA, SPD, JMP, HP, MP, WDEF, MDEF.
- `sp` [n, 7, 4] every scroll's fair price then: [row, family of the copy's type, tier], NaN = no price. The families
  of a type are `T.FAMS[type]`: a list of `{"fam", "stat", "unit" (points a Lesser adds), "step", "tiers": [(tier name,
  success rate, points, scroll id, destroys on failure)]}`, in the same order as `sp`'s axes.
- `ppp` [n, 16] mesos per raw point of each stat = the cheapest fair / (rate x points) over the stat's scrolls (no
  Chaos); NaN = no scroll of the type raises it. `unit_price`: the type's dearest family, mesos per Lesser step.
  `dom`: the stat the copy's points are in, by mesos (index into STATS; -1 none). `E_dearest`: the copy's points, every
  stat through its `ppp`, in steps of the dearest family.
- `F_tree` log10 of today's tree (r 1.5, lam 1; a clean normal copy: b; NaN: the type has no priced scroll family),
  `tree_W` (the same copy with no slot left), `tree_m` (ladder level, mesos), `tree_E` (points, Lesser steps of the
  family it is valued in), `tree_stat` (that family's stat), `V0_tree` (the same copy without its points: failed
  slots only; a clean copy: b).
- flagged: `n_before, n_scr, n_scr_stat, share_scr, share_scr_stat` (see the rules).
- quotes only (hidden in `predict`): `ask_min` (the lowest ask over its readings), `n_read`, `hours_listed` (first to
  last unsold reading), `hours_to_end` (last reading to the end of the data), `sold_later` (1: a sale of that serial was
  seen afterwards; 6,920), `sold_price`, `sold_same`.
- `T.ITEM`: arrays over items: `id, name, type, weapon, level, job, slots, npc_price, typ` [items, 16] (normal clean
  stats), `base` (the game's base stats), `roll_min, roll_p05, roll_p95, roll_max` [items, 16] (clean copies' stats),
  `b_med` (flagged), `n_sales, n_scrolled_sales` (whole data: not causal, prefer the causal counts).
- `T.share`: {type: log10 of the plain value's share}.
- hidden reference columns (never inputs): `ref_ident` (identical copies' price), `ref_ident_sales`, `ref_ident_asks`,
  `ref_u0_own`, `ref_cell`, `ref_seller`.

## Working rules

- Write only inside your own folder under HERE (and `HERE/results/` through std.py). Do not touch
  `/home/richard/MapleMarket` (read only), git, the game, the scraper or the website. No network.
- This PC also runs the game and the scraper: 4 cores, about 1.3 GB of free memory. ONE python process at a time, always
  `nice -n 10`, keep each run under about 2 minutes and under 1 GB. No multiprocessing. numpy, scipy and pandas are
  installed; sklearn is not.
- Name files `cand_<your angle>_<variant>.py` so results don't collide. Keep a short `NOTES.md` in your folder: what
  you tried, each with its numbers, what failed and why.
- Be honest: report the standard evaluation's numbers as printed. A simple formula that is 2 points worse than a
  complicated one is the better answer. Say plainly when an idea did not work.
