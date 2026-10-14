# Store-spot finding, learned from the crawl data (research, 2026-10-13)

**Question (owner, 2026-10-13):** we've scraped thousands of rooms. In any room snip, take one store out and its place
is a spot. Learn from all that data where a store can open, with **no existing spot rules**: figure it out from the data
itself.

## Data
- `data.py`: every complete room crawl's store sign points from the entrance view (`crawls` + `crawl_shops`). Snapshot
  of 2026-10-13 05:35: **5,161 crawls, 102,855 store sightings**, from all 3 PCs. The PCs' views line up exactly
  (x correlation 0.94-0.98 at no shift).
- Layouts: rooms 1-6 are one map, rooms 7-11 another (their x occupancy correlates 0.86 / 0.94 room to room), so
  each layout's crawls are pooled.
- Floors come from the data: peaks of the sign heights.
  - Rooms 1-6: y 39, 249, 310, 489 (third floor, second floor, the tree's step, ground).
  - Rooms 7-11: y 4, 211, 451, 541 (top floor, middle floor, rock, bottom floor).
  - Each crawl's camera shift (median 2 px) is taken out first.
- **The top floor of rooms 7-11 is censored**: its signs pile up at the screen's top edge, and stores whose signs are
  above the screen aren't recorded. It's left out of training and scoring.
- `external/`: both PCs' permit tries (`logs/store_spots.jsonl`: 41 tries, 30 with the stores seen from the entrance),
  as an outside test set.

## What the data shows
1. **The spacing rule, learned from pairs** (`model.pair_ratio`, `learn_exclusion`). Stores seen together in one crawl
   are compared with pairs from different crawls, which is what chance alone would give.
   - Two stores less than ~150 px apart in height are never closer than **120 px sideways**: the ratio is 0.00
     under ~115 px and jumps to 1-2.5 just past 120 px, because stores pack as tight as allowed.
   - From ~150 px apart in height there's **no spacing at all**: the ratio is ~1 at every sideways distance.
   - Exception: 0.7% of same-height pairs stand 40-80 px apart, all different sellers. Likely another kind of store
     (balloon vs booth) that the game spaces differently. Kept as an open lead.
   - The store search's hand rule is 130 px / 150 px. The data says **120 px**, so the hand rule is 10 px too strict.
2. **Where stores stand, and how readily** (`model.Places`). On each floor, along x in 5 px steps:
   - how often a store stood within ±6 px;
   - how often the place was free, meaning no store inside the learned spacing;
   - the take rate = stood / (stood + free).
   Some places are taken almost whenever free (0.8-0.9); others are free hundreds of times and rarely taken. The
   middle floor's far right (x ~1161), where our permit did nothing 5 of 5 times, is 0.12, and **no store has ever
   stood within ±2 px of it**.

## Models compared (`model.py`, `evaluate.py`)
| model | what it says is free |
|---|---|
| **Spacing** | no store inside the learned exclusion, at a place stores have stood; score = the take rate |
| SeenIt | a store has stood at this exact place with every floor's nearest neighbour at least as close as now (a dominance test) |
| Support (baseline) | the take rate only, ignoring the stores there now |

Trained on the earlier 80% of crawls (by time), tested on the later 20%
(`results/evaluation_2026-10-13.txt`):

| test | Spacing | SeenIt | Support |
|---|---|---|---|
| Take one out: a store's own place, with the others staying, called free | **99.4%** | 84.6% | 100% |
| Taken next: of the places called free, how many had a new store at the same room's next crawl (within 60 min) | **5.7%** | 7.9% | 0.15% |
| ... of the places called blocked | 0.105% | 0.114% | (none blocked) |
| Our 30 permit tries: opened ones called free | 17/17 | 17/17 | 17/17 |
| Our 30 permit tries: refused ones called blocked | 0/13 | 5/13 | 0/13 |

**Best: Spacing**, with a take-rate floor of 0.15.
- It finds a free place in almost every crawl where one existed (99.4%).
- A place it calls free is **55× likelier to be taken soon** than a place it calls blocked.
- SeenIt is too strict (it misses 15% of real spots).
- Its few correct blocks are the 5 "permit did nothing" tries, which the take-rate floor catches too.

**The refusals aren't explained by any model**, because they happened at popular places (take rate 0.8-0.9) with
nothing blocking them from the entrance. What refused them can't be seen from the entrance: a player, a hidden store
(today 9 of 9 top-floor walk-overs found one, its sign above the screen), or the walk landing ±16 px off. The fix
for those is looking again from the spot itself, which the search already does; it's not a better rule.

## Free places in all past crawls (`results/free_places_by_crawl_2026-10-13.csv`)
- With the learned model (120 px, take rate ≥ 0.15, the censored top floor left out): **a free place in 52.9% of
  crawls**, against 50.8% with the 130 px hand rule.
- Rooms 1-6: 61-82% of crawls; rooms 7-11: 25-36%.
- Rooms 1-6's free places are mostly on the ground floor:
  - **x 930-1030**: desk1's space test opened a store at x 1003, so real.
  - **x 730-830**: under the ladder / cave entrance; often free, rarely taken, and no try has tested it. Test it
    live.
- By channel: 14, 16, 12, 11 are the best (63-68%), 2, 6, 1 the worst (27-40%).
- The search's hand-made chances said rooms 1-6 have space only 5-25% of the time. **That was wrong**, and the search
  barely looks there.

## What to do with it (not wired into the live search: the owner's call)
1. Use the learned spacing: **120 px**, not 130 px, within 150 px in height.
2. Score places by take rate, and skip anything under 0.15 (the dead places), such as the middle floor's far right.
3. Search rooms 1-6's ground floor too (x 930-1030 first), not just room 1 and rooms 7-11.
4. Treat the top floor of rooms 7-11 as unseen from the entrance: last, and only after a look from the floor itself.
5. Test live: the x 730-830 stretch in rooms 1-6; and whether a store fits 120-129 px from another (the hand rule
   never tried it).

## Files
- `data.py` (data, floors, camera shift), `model.py` (spacing, places, the three models), `evaluate.py` (the
  tests).
- `results/evaluation_2026-10-13.txt`, `results/spot_model_2026-10-13.json` (the learned spacing, each floor's take
  rate along x), `results/free_places_by_crawl_2026-10-13.csv`.
- Run: `MM_DB=<snapshot> .venv-research/Scripts/python.exe research/spotfind/evaluate.py` (about 20 s).
