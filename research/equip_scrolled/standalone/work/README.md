# The working scripts behind `standalone/` (2026-11-17)

Everything that was run on the way to `../FORMULA.md`, in the order it was run. **Archived, not maintained.** Each
script's paths were made relative to the repo (the header at its top); the numbers they printed are in `../README.md`.
They read and write `.pkl` / `.npy` files in their own folder (or `$MM_WORK`), none of which is in git.

## `explore/`: on the website model's own data (before the shared scorer)

`python prep.py dx.pkl` first (the model's rules on every sale: D, X, the identical copies' price, the formula), then:

| script | what it asked | what came out |
|---|---|---|
| `an1.py` | the formula's miss by stat, by scroll cost against the clean price, by level (writes `diag.pkl`) | clean rolls on items whose scrolls dwarf the clean price are overpriced up to 100x |
| `an2.py` | the owner's two examples in the data | Triangular Zamadar +4 attack 973,020 against a 999 clean price; Red Avenger rolls |
| `an3.py` | sold / clean against formula / clean, by points and ladder size | finished copies track the formula at every ladder size; clean rolls do not |
| `an4.py` | scrolled sales of cheap items | Work Gloves, Dark Cleave: a point is worth scroll money on cheap items too |
| `an5.py` | the error by kind and by identical / formula-priced | Work Gloves +1 crit rate: 457,000 on a 1,550 clean price |
| `common.py`, `roll.py` | shared loader and scoring; the roll table (change A) | |
| `exp1.py`, `exp2.py` | every clean roll as clean price x g^points | the typical copy gains, the mesos lose: the big items' rolls are worth ladder money |
| `exp3.py` | per item: a +1 roll's price against how much the item is scrolled | the roll carries ladder value only on items the market scrolls |
| `feat.py` | per sale: the stat its points are in, the item's scrolled share before it, the tree without the points (`feat.pkl`) | |
| `exp4.py` | the switch: roll on the clean price unless the market scrolls the item | holds the price-weighted miss, cuts the each-sale miss by a third |
| `exp5.py` | scrolled copies' miss by stat, points, slots, evidence | the tree leans low by stat; nearby sales hurt slots-left copies |
| `exp6.py`, `exp7.py` | what a roll point of each stat is worth; scroll-price weights against a measured table | defense, HP, MP, evasion about nothing; the measured table wins held out |
| `exp8.py` | the roll table on scrolled copies too | far worse: scrolled copies follow the scrolls |
| `exp9.py` | real sales of finished defense copies | they sell above clean, roughly linearly |
| `exp10.py` | with A in: r, lam, n0 again; the level from one scroll kind; nearby sales of the same kind (B) | the three numbers stay; B helps slots left |
| `exp11.py` | scrolled copies in stats nobody scrolls: the middle | no gain on the sales |
| `exp12.py` | A + B scored; the examples | 20.9% -> 20.5% (that scorer) |
| `rgrid.py`, `rgrid2.py` | the tree solved at r 1.05 .. 4 (`rgrid.pkl`, `rgrid2.pkl`) | |
| `exp13.py`, `exp14.py` | r per stat; defense by r; the top rule; the ladder's height per stat | r per stat does not hold held out; a height per stat gains a little |
| `exp15.py`, `exp16.py` | the real step multiplier inside an item; the best r per (stat, steps) cell | flat in steps; the grid scores worse |

## `ledger/`: on the shared scorer (`../std.py`, data from `../build_std.py`)

| script | what it asked | what came out |
|---|---|---|
| `d1.py` | finished copies: a ladder measured on OTHER items; the item's own level | the other items' ladder is worse than the fair bet (31.4% against 20.8%) |
| `e1.py`, `e1b.py` | the shape apart from the level (the item's own level from its other configurations) | 15.1% at growth 1.5; weapons want about 1.4, armor 1.6 |
| `f1.py` | the closed form's level against the level the sales imply, per item and stat | weighted median 0.94; within x1.09 on the items the market scrolls most |
| `f2.py` | finished: growth by class, weapons' plain value, the top | 17.2% -> 15.6-15.8% |
| `g1.py` | clean rolls: the paid premium against the scroller's value of the roll, by scrolled share (`usage.pkl`) | nothing under 6% scrolled, about all of it above 20% |
| `g2.py` | where the clean rolls' error sits under version 1 | Work Gloves, the below-normal rolls on top weapons |
| `g3.py` | the roll against three yardsticks per item (`mitem.pkl`) | tight inside an item, x4-5 between items |
| `s1.py` | slots left: the paid share of the upside; the one-kind tree at any lam; the copy as it is | none beats today's tree |
| `cand_ledger1.py` .. `cand_ledger4.py` | the formula's versions: 1 closed form for everything; 2 today's tree for slots left, a cap, a rule below normal; 3 growth by weapon / not, the 0.9, weapons' plain 0.5; 4 one growth number by slots (110) | the final one is `../cand_ledger.py` (3 + the 10-slot rule) |
| `run1.py` | a version against the target, the tree and the roll table on the copies with identical ones | |
| `anchor_v3.py`, `anchor2.py`, `anchor3.py` | the item's own numbers on version 3; a per-item line for finished copies; the earlier-half check | the line: about 12% with identical ones, worse without |
| `lvl.py`, `lvl4.py`, `anchor4.py` | the ladder's level by slots and type (versions 3 and 4) | 5 and 7 slots right; 10-slot outfits' high copies at a third |
| `anchor5b.py` | the earlier-half check on the final | 18.9% with identical ones; 40.1% against today's 40.4% without |

## `workflow/`: the multi-agent search that was stopped

`BRIEF.md` (what its researchers were given), `workflow_script.md` (the script), `tree/` (one researcher's notes and
scripts: the cheap 10% scrolls in the fair bet put the ladder low; one scroll kind fixes finished copies and overprices
slots left), `cost/` (another's first scripts, unfinished). Why it was stopped: `workflow_script.md`.
