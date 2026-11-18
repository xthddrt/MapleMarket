# Equipment fair price: the formula the website uses (built 2026-11-17)

**Status (2026-11-17): built into the website's equipment model (`research/equip_scrolled/ledger_price.py`, called by
`model.py`): the Equipment deviation tab and the Fair tab's equipment lines. Not used by buying.** It is the simpler
version of the ledger below (owner: "simpler intuitive models"): 3 tuned numbers, no wearer's table. The research
candidate is `cand_simple.py`; the tests that led to it are in `simplify.py` and README.md ("Simplified").

A copy is priced by identical copies first (unchanged). Without them:

```
g        = P^(1 / 2N)                                          P = 110: a perfect copy is worth ~110 steps' unit
plain    = 0.5 x B for a weapon; the type's measured plain share x B otherwise
E        = pts_s / unit_s + sum over other stats j of pts_j x ppp_j / (ppp_s x unit_s)
G_k      = (1 - p_k) + p_k x g^(steps_k)
m        = the lowest over the scroll kinds k of (B - plain + N c_k) / (G_k^N - 1)       (no scroll kind makes scrolling pay)

finished, under 10 slots   plain + m (g^E - 1)          (E < 0: plain x g^E)
clean, unusual roll        scroller = B + (g^x - 1) m G^N  (x < 0: B x g^x);  w = share / 0.15 (at most 1)
                           price = B x (scroller / B)^w     (the item never truly scrolled: B)
nothing gained             the type's plain value
slots left, 10 slots       the old tree
clean, normal              B moved to the nearby sales (as before)
```

Layer 2: n = the item's earlier sales of OTHER copies of the same kind (never identical ones). A clean roll above
normal: S = the median share of the scroller's premium they were paid, P1 = B + S (g^x - 1) m G^N (not under 0.2 B),
price = P1^(n/(n+3)) x layer1^(3/(n+3)). Every other kind: Q = the median of sold / formula, price = formula x
Q^(n/(n+3)) (slots left and 10 slots: against the tree). Then rule 3 (never above a better copy's / below a worse
copy's sale-based price), as before.

The three tuned numbers: P 110, the weapons' plain share 0.5, the share at which the scroller's bid is full 0.15.
Measured, not tuned: the plain share by type (2026-11-17: Earrings 0.223, Outfit 0.422, Hat 0.622, Bottom 0.824, Gloves
0.833, Shoes 0.883, the rest 0.70).

How it scores (2026-11-17 22:05 data, 43,591 sales; price-weighted / typical; earlier sales only):

| | old website rule | the ledger as written below | **this** | identical copies |
|---|---|---|---|---|
| formula only, copies with identical ones | 38.0 / 70.1 | 21.2 / 19.7 | **22.0 / 19.3** | 13.3 / 15.8 |
| copies without identical ones | 38.6 / 69.3 | 35.2 / 28.6 | **37.6 / 28.7** | |
| the same, fitted on the earlier half, later half | 39.0 / 71.1 | 37.7 / 30.1 | **39.1 / 30.1** | |
| items never seen (layer 1) | | 38.1 / 25.2 | **33.1 / 25.4** | |
| stale listings priced over 2x the ask | 20.3% | 3.5% | **4.0%** | |
| the website model (rule 3 included), sales it prices by formula | 37.3 / 57.9 | | **36.9 / 29.5** | |

Weak spot: clean copies with an unusual roll, price-weighted, in the website model 51.0% (old) -> 57.2%; the typical
copy 72.8% -> 25.2%. The scrolled share is counted from 2026-11-10 only, so early sales of heavily scrolled items look
unscrolled (a Work Gloves +1 crit priced at its clean price sold for 539,999): it improves as history builds up.

---

# The ledger as first written (2026-11-17, superseded by the version above)

**Status (2026-11-17): research. Not in the website, not in buying. The owner will build it into the website's
equipment model later; this file is the specification.** The code it describes: `ledger.py` (the closed form),
`cand_ledger.py` (the formula, its fit), `anchor.py` (the item's own numbers), `explain.py` (one copy, piece by piece).
How it was found and how it scores: `README.md`. Fitted on 35,994 equipment sales with a clean price, 2026-11-10 21:44
to 2026-11-17 11:57 (almost all of them from the last two days), and 182,476 listed copies.

## 1. Where it sits

A copy = an item with its own stats and its own slots left. The website prices a copy in this order:

1. **Identical copies** (same item, same stats, same slots left) sold or listed before: their price. Unchanged, and
   still the best there is (it misses by 12.7% price-weighted where this formula misses by 20.4%).
2. **No identical copy: this formula.** It replaces today's "tree moved to the nearby sales".

A clean copy with normal stats is the commodity: its price is the item's clean price B.

The formula has two layers:
- **Layer 1, the ledger:** a price from the item's clean price, the copy's stats and slots, and the scroll prices.
- **Layer 2, the item's own numbers:** that price moved by what the item's OTHER copies (never identical ones) sold
  for against the formula.

## 2. What it needs for a copy (everything known before the copy was seen)

| | what | where it is today |
|---|---|---|
| B | the item's clean price: the median of its last 50 earlier sales of clean normal copies, else the 25th percentile of 3+ live asks of them | `fundamental.clean_price` |
| N, L | the item's slots, the copy's slots left | `game_items.upgrade_slots`, the copy's stats |
| x | the copy's stats minus the item's normal clean copy's (the median of each stat over its clean sold copies) | `data.build`'s `typ` |
| kind | clean normal / clean with an unusual roll / finished (scrolled, no slot left, with points) / slots left (scrolled, with points) / nothing gained (scrolled, no points). "Points": a stat that a scroll of the item's type raises differs from the normal clean copy's | `cells.Data.seg` 0-4 |
| scrolls | for each scroll family of the type (a family raises one stat): unit = the points a 100% scroll adds; its kinds (100%, 60%, 10%; Chaos left out) with success rate p, points, and fair price c at that time | `data.families`, `build.Fair.at` |
| ppp | per stat: mesos per point = the cheapest fair / (rate x points) over that stat's scroll kinds | computed from the above |
| plain share | per type: what a used-up copy with nothing gained sells for, as a share of B | `fundamental.plain_value`'s measured table |
| tree | today's formula's price of the copy (r 1.5, lam 1, the best scroll at each step) | `fundamental.Fund` |
| market use | counts over the item's copies seen before (section 3.5) | new |
| the item's sales | its earlier sales of other copies of the same kind (layer 2) | the sales table |

## 3. Layer 1: the ledger

### 3.1 The ladder

```
g      growth per step: 1.4 for a weapon, 1.6 for everything else
plain  the ladder's floor: 0.5 x B for a weapon, the type's share x B for everything else
E      the copy's points in steps of the stat s its points are in:
         E = x_s / unit_s  +  sum over the other stats j of  x_j x log_g( 1 + (g - 1) x ppp_j / (ppp_s x unit_s) )
       (a step = what a 100% scroll adds; a point of another stat counts for what its mesos buy of s's first step;
        stats no scroll of the type raises count 0)
G_k    = (1 - p_k) + p_k x g^(steps_k)         for scroll kind k: what one slot of it multiplies the ladder by, on average
m      = 0.9 x the lowest over the kinds k of  (B - plain + N x c_k) / (G_k^N - 1)
```

m is the ladder's height in mesos. It says: scrolling a clean copy through all N slots with one kind of scroll
returns 90% of what goes in (the clean copy and the scrolls), and the kind that makes that easiest sets the height.

"The stat its points are in" = the stat with the largest |points| x ppp.

### 3.2 The price by kind of copy

| kind | price |
|---|---|
| clean, normal | B |
| finished | `plain + m x (g^E - 1)`; if E < 0: `plain x g^E`. **An item with 10 slots: today's tree.** |
| slots left | today's tree |
| nothing gained | the type's share x B (a weapon here: 0.74 x B, not 0.5) |
| clean, unusual roll | section 3.3 |
| anything that comes out without a number (no priced scroll of the type) | today's tree, else B |

### 3.3 A clean copy with an unusual roll: two bids

```
wearer   = B x product over the stats of (multiplier_stat)^(points)                    the table in section 5
x        = the roll in steps (3.1's E) of the stat the market scrolls the item in (3.5); 0 if it scrolls it in none
m, G     = 3.1's, for that stat; G of the kind that set m
scroller = B + (g^x - 1) x min( m x G^N , 4 x the item's typical scrolled copy's value )      if x >= 0
         = B x 1.6^x                                                                           if x <  0
w        = (share - 0.02) / (0.15 - 0.02), kept within 0 .. 1          share: 3.5

in log prices:
x >= 0:  price = the higher of  wearer  and  (1 - w) x wearer + w x scroller
x <  0:  price = (1 - w) x wearer + w x (the lower of scroller and wearer)
```

m x G^N is what the finished outcomes of a clean copy are worth together (about the scroll outlay): a roll worth x
steps makes every outcome g^x times better, so a scroller pays up to (g^x - 1) of that for it. A wearer pays a little
more of the clean price per point. Which of them sets the price depends on how much the market scrolls the item.

### 3.4 Why 10 slots and slots left stay on today's tree

- 10-slot outfits: their high copies sell at about a third of the one-kind fair bet (13-16 steps: 0.37).
- Slots left: nothing tried beat today's tree (README, "What was measured", 5).

### 3.5 How the market uses the item (counts only, no prices)

Over the copies of the item seen strictly before the copy: every sale, and every listed copy once (one per serial
and stats, at its first reading).

```
n_before        how many
truly scrolled  a copy with used slots and points, whose stat s (the one its points are in) is above the item's clean
                roll range: its value > the 95th percentile of that stat over the item's clean copies, + 0.5
n_scrolled      how many of those
share           = n_scrolled / (n_before + 10)
main stat       the stat most of the truly scrolled ones were scrolled in (none: the item has no scroller's bid)
typical scrolled copy's value
                the median, over the truly scrolled copies in the main stat (3 or more, else no cap), of
                plain + m (g^E - 1) with g 1.5, the types' usual plain share and no 0.9 (a rough cap, as built)
```

## 4. Layer 2: the item's own numbers

From the item's **earlier sales of other copies**: the same item, the same kind (below), sold before the copy, and
**not identical** to it (different stats or different slots left). n = how many there are. With none, layer 1's
price stands.

| the copy | the other copies used | the number each of them gives | the item's number | the price |
|---|---|---|---|---|
| finished (not 10 slots), E >= 0.5 | finished, points in the same stat, E >= 0.5, sold above plain | r = (sold - plain) / (m x (g^E - 1)) | R = the median of r (in logs) | `plain + R^(n/(n+3)) x m x (g^E - 1)` |
| clean, roll x >= 0.1 in the main stat | clean, x >= 0.1 | s = (sold - B) / ((g^x - 1) x m x G^N) (no cap) | S = the median of s | P1 = `B + S x (g^x - 1) x m x G^N` (not under 0.2 x B); price = P1^(n/(n+3)) x layer1^(3/(n+3)) |
| clean, roll x <= -0.1 in the main stat | clean, x <= -0.1 | d = log10(sold / B) / x | D = the median of d | P1 = `B x 10^(x x D)`; price = P1^(n/(n+3)) x layer1^(3/(n+3)) |
| clean, any other roll | clean, any other roll | q = sold / layer 1 | Q = the median of q | `layer1 x Q^(n/(n+3))` |
| slots left; finished with 10 slots | slots-left copies and, on a 10-slot item, finished ones; points in the same stat | q = sold / today's tree | Q | `tree x Q^(n/(n+3))` |
| nothing gained | nothing gained | q = sold / layer 1 | Q | `layer1 x Q^(n/(n+3))` |

Each other copy's number uses ITS OWN clean price, scroll prices and counts at its own time.

A clean normal copy without identical ones is priced as today (B moved to the nearby sales).

## 5. The numbers (fitted 2026-11-17; `cand_ledger.fit`)

Tuned, each on the kind it prices, by a search over a small grid (twice round), least (price-weighted miss + each-sale
miss):

| number | value | grid | what it is |
|---|---|---|---|
| g, weapons | 1.4 | 1.4, 1.45, 1.5 | growth per step |
| g, everything else | 1.6 | 1.5, 1.55, 1.6 | growth per step |
| h | 0.9 | 0.8 .. 1.0 | the share of the outlay scrolling returns |
| weapons' plain share in the ladder | 0.5 | 0.5, 0.74 | |
| share from / to | 0.02 / 0.15 | 0.02 .. 0.08 / 0.1 .. 0.3 | where the scroller's bid starts / is full |
| cap | 4 | 2, 4, 8, none | x the item's typical scrolled copy's value |
| below normal, per step | 1.6 | 1.2 .. 1.8 | the scroller's discount |
| theta | 1.0 | 0.5 .. 1.5 | the share of the scroller's value paid (1: all; left out of 3.3) |
| open slots of a copy with nothing gained | 0 | 0 .. 1 | (0: such a copy is its plain value) |
| n0 (layer 2) | 3 | 0, 1, 3 tried | how fast the item's number takes over |

Measured tables:

- **The wearer's multiplier per point** (least absolute deviations on the 5,894 clean unusual sales of items with a
  share under 3%; a stat with under 25 such copies: 1.0):
  weapons: WATK 1.141, MATK 1.129.
  everything else: CR 2.244, LUK 2.157, DEX 1.718, STR 1.529, INT 1.396, ACC 1.179, EVA 1.037, WDEF 1.025, MP 1.014,
  MDEF 1.013, HP 1.007.
- **The plain share by type** (`fundamental.plain_value`: the median of sold / B over the type's used-up copies with
  nothing gained, 5 or more, else every type's): Earrings 0.223, Outfit 0.358, Hat 0.644, Shoes 0.818, Bottom 0.824,
  Gloves 0.835, every other type 0.738.

Slots by type in this data: Cape, Earrings, Gloves, Shoes 5; Outfit 10; every weapon, Hat, Top, Bottom, Shield 7.

## 6. Worked examples (`explain.py`'s output, 2026-11-17 data)

The results are the code's; the inputs are shown rounded, so recomputing from them lands within about half a percent.

**Work Gloves, +6 attack, no slot left** (sold 4,600,000). B 1,799, 5 slots, g 1.6, plain 0.835 x B = 1,501, E = 6.

```
60% scroll: 1,745,345, 2 steps: G = 0.4 + 0.6 x 1.6^2 = 1.936, G^5 = 27.20, (1,799 - 1,501 + 5 x 1,745,345) / 26.20 =   333,126
10% scroll:   745,198, 3 steps: G = 0.9 + 0.1 x 1.6^3 = 1.3096, G^5 = 3.85,                                          1,306,524
m = 0.9 x 333,126 = 299,813
layer 1 = 1,501 + 299,813 x (1.6^6 - 1) = 1,501 + 299,813 x 15.777 = 4,731,722           (today's tree: 5,008,527)
layer 2: 29 earlier other finished attack copies, R = 0.959 -> 1,501 + 0.959^(29/32) x 299,813 x 15.777 = 4,554,122
```

**Work Gloves, clean, +1 crit rate** (sold 489,000). B 1,998; 4,208 copies seen before, 583 truly scrolled: share
0.138, w = (0.138 - 0.02) / 0.13 = 0.91; main stat attack.

```
wearer   = 1,998 x 2.244 = 4,485
x        = 0.163 attack steps (crit rate through its scroll price per point);  m = 300,428;  m x G^5 = 8,170,852
           (the cap, 4 x 2,500,536, is above it)
scroller = 1,998 + (1.6^0.163 - 1) x 8,170,852 = 651,000
layer 1  = 4,485^0.09 x 651,000^0.91 = 414,608                                             (today's tree: 95,803)
layer 2: 33 earlier other rolled-up clean copies were paid S = 0.692 of the scroller's value
         P1 = 1,998 + 0.692 x 649,002 = 451,000;  price = P1^(33/36) x 414,608^(3/36) = 448,201
```

**Steel Slain (claw, B 1,794,494, 7 slots, g 1.4), clean.** The 100% scroll (64,316) sets m = 127,101; m x G^7 =
1,339,814; share 0.40, w = 1.

```
+2 attack (sold 3,550,000): scroller = B + (1.4^2 - 1) x 1,339,814 = 3,080,715 = layer 1   (today's tree 3,832,942)
                            layer 2: 17 copies, S = 1.361 -> 3,470,872
-2 attack (sold   455,555): scroller = B x 1.6^-2 = 700,974 = layer 1  (the wearer's bid, B / 1.141^2 = 1,377,442, is higher)
                            layer 2: 15 copies, D = 0.227 (x1.69 a step) -> 641,448
```

**Steel Avarice (claw), +7 attack, no slot left** (sold 465,000). B 67,999, plain 34,000; the 100% scroll sets
m = 0.9 x 50,726 = 45,653; layer 1 = 34,000 + 45,653 x (1.4^7 - 1) = 469,595; layer 2: 14 copies, R = 1.016 -> 475,183.

**Red Avenger (outfit), clean, +1 STR** (sold 14,199). B 8,000; share 0.021, w = 0.01: the wearer's bid, 8,000 x
1.529 = 12,229; layer 1 12,563 (today's tree: 65,261); layer 2: 71 copies were paid 0.001 of the scroller's value ->
12,899.

**Triangular Zamadar (level 10 dagger), clean, +4 attack** (a listed copy). B 999; 41 copies seen, none scrolled:
the wearer's bid, 999 x 1.141^4 = 1,696 (today's tree: 950,577).

## 7. How it scores (README.md has every table)

Price-weighted miss / the typical copy's, earlier sales only, never the identical copies:

| | today's rule (tree + nearby sales) | old formula + A + B | layer 1 alone | **layers 1 + 2** | identical copies |
|---|---|---|---|---|---|
| the whole model, every sale | 21.4 / 14.7 | 20.8 / 13.8 | 21.4 / 13.8 | **20.4 / 13.6** | |
| the copies without identical ones | 40.6 / 59.1 | 38.4 / 32.0 | 40.5 / 31.7 | **36.8 / 29.0** | |
| the formula only, on the copies that have identical ones | 36.6 / 67.5 | 35.7 / 26.9 | 26.2 / 22.9 | **20.4 / 19.8** | 12.7 / 15.9 |

## 8. Weak spots

- Price-weighted it is still 1.6 times the identical copies' miss: clean rolls 26.6% against 15.7%, finished 13.4%
  against 8.3%, slots left 36.8% against 26.2%.
- On an item layer 1 has never seen, what a roll is worth is not knowable: on held-out items the fifth with Work
  Gloves in it misses by 67% price-weighted, the other four by 29-36%. Layer 2 is what fixes that, once the item has
  sales.
- With the formula's numbers from the earlier half of the sales, the later half's copies without identical ones miss
  by 40.1% price-weighted against today's 40.4%: no gain there; the typical copy 29.5% against 73.4%.
- Slots left and 10-slot finished copies are today's tree. Nothing gained is a flat share of B.
- Two days of data. 39 fitted numbers (27 in the two measured tables), the weapon / not-weapon growth among them:
  growth 1.6 on 5 slots and 1.4 on 7 is one perfect copy (1.6^10 = 1.4^14 = 110), but that single number misses the
  cheap 7-slot armor (README).

## 9. Notes for building it into `model.py`

Today `model.run` does: rule 1 (identical copies) -> else `X.formula` (the tree) -> `moved` to the nearby sales
(rule 2) -> rule 3 (never above a better copy's sale price, never below a worse one's) -> sigma by kind and source,
and keeps F, G, the nearby sales and the bounds for the Equipment deviation page.

- Layer 1 takes `X.formula`'s place for the kinds in 3.2; the tree is still needed (slots left, 10 slots, the
  fall-back), so `fundamental.Prep` stays. Layer 2 takes `moved`'s place.
- Both layers must price **listed copies** too. `anchor.py` is a test over the sales: it prices each sale from the
  earlier sales in its group. A listed copy needs the same from every earlier SALE of its item (the listed copies
  give counts only, 3.5).
- The research scorer's tree takes the plain value from the type's share only; the website's takes the item's own
  used-up sales first (3 or more). Small, but the two trees differ.
- Not tested with this formula: rule 3, the shops' location factors, the "Conservative fair" cap. The comparison in
  section 7 has none of them on either side.
- sigma (the spread the deviation page shows) is measured from the sales' misses, so it only needs recomputing:
  expect it to fall most for clean copies with an unusual roll.
- The evidence the page shows per price changes: the ladder's pieces (B, plain, m, E, the scroll that set m) and the
  item's number (n, the median) instead of the nearby sales. `explain.py` prints exactly those.
- Refit: `cand_ledger.fit` on all the sales to date (seconds). The tables and tuned numbers above are from two days;
  refit when there is more.
- A check for the build: `explain.py`'s examples in section 6, and `python std.py cand_ledger.py` (the scorer).
