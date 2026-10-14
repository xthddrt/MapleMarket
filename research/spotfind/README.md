# Store-spot finding, learned from the crawl data (research, 2026-10-13; v2 the same evening)

**Question (owner, 2026-10-13):** we've scraped thousands of rooms. In any room snip, take one store out and its place
is a spot. Learn from all that data where a store can open, with **no existing spot rules**: figure it out from the data
itself.

**The owner's correction (2026-10-13, v2):** "the thing is there is space that counts as can't overlap as well. where it
is not just the other store. it includes portals. So you need to look at all the rooms 1-6 and 7-11 grouping as there
are only two formats. and identify absolutely never a shop near those space as those must be respected as well. i
expect you think rooms 1-6 has more slots is your not factorign that in right"

## The answer in short (v2)
- **The owner was right: rooms 1-6 don't have more free places.** Rooms 7-11 have one about twice as often:
  **31.5% of crawls against 15.7%** (v1 said 32.7% against 70.5%).
- **What inflated rooms 1-6 most wasn't the portals.** It was two small floors by the cave that v1 threw away as misreads:
  - the ledge at the cave mouth (sign y ~429), with a store on it in 59% of rooms 1-6 crawls;
  - the step above it (y ~368), with one in 8.5%.

  v1 never saw those stores, so it called the ground under them free. Counting them takes rooms 1-6 from 70.5% to 17.4%.
- **The no-store zones are real and now explicit** (`model.Zones`).
  - Nine zones, each ~139 px of sign x, plus the floor ends. Over thousands of crawls no store ever stood in one,
    although nothing blocked it in 57-327 crawls each (median over the zone).
  - Each one is centred on a portal, a portal's landing spot, or the entrance where our character arrives. No store's
    owner stands within ~69 px of one.
  - v1 already offered places only where stores had stood, so it mostly respected them, with two exceptions:
    - it let a place sit up to 6 px inside a zone;
    - it pooled rooms 1-6's edges, although their portals sit up to ~12 px apart from room to room.
  - v2 uses each room's own edges. That takes rooms 1-6 from 17.4% to 15.7% and rooms 7-11 from 32.8% to 31.5%.
- **Booths and balloon shops** can be told apart on the room shots, but they keep the same 120 px spacing and the same
  zones. So v2 keeps one spacing.
- **One open question weighs on rooms 7-11: the middle floor's slot at x 1151-1154.**
  - It's free in 20.8% of their crawls, and in 9.1% it's the only free place.
  - Other stores stand there in 79% of crawls, but our permit did nothing there 5 times out of 5 (logged at 1161).
  - Without that slot, rooms 7-11 are free 22.4% of the time: still more than rooms 1-6.

## Data
- `data.py`: every complete room crawl's store sign points from the entrance view (`crawls` + `crawl_shops`). Snapshot
  of 2026-10-13 05:35: **5,162 crawls, 104,727 store sightings** (v1: 5,161 / 102,855), from all 3 PCs. The PCs' views
  line up exactly (x correlation 0.94-0.98 at no shift).
- Layouts: rooms 1-6 are one map, rooms 7-11 another (their x occupancy correlates 0.86 / 0.94 room to room), so
  each layout's crawls are pooled. Zone edges are kept per room (below).
- Floors come from the data: peaks of the sign heights holding at least 0.3% of the layout's signs (v1: 3%; 0.1% gives
  the same floors). Each crawl's camera shift (median 2 px) is taken out first.
  - Rooms 1-6: y 39, 249, 309, 368, 429, 489 (third floor, second floor, the tree's step on the right, the step above
    the cave ledge, the cave ledge, ground). v1's 3% cut lost the 368 and 429 floors: 1,874 signs.
  - Rooms 7-11: y 4, 211, 451, 541 (top floor, middle floor, rock, bottom floor).
  - Each floor's signs sit at two heights 8 px apart: balloon signs above, booth signs below. Same floor.
- **The top floor of rooms 7-11 is censored**: its signs pile up at the screen's top edge, and stores whose signs are
  above the screen aren't recorded. It's left out of training and scoring.
- **Signs cut off at the left screen edge** (x under 30, 3,507 sightings: `data.CUT_X`) are not where a store stands.
  The crawler's point is then the slot icon or a click point, 66-86 px right of the real sign (seen on room shots). They
  still block, but they never count as a place. They are what v1 took for "0.7% of pairs only 40-80 px apart".
- `external/`: both PCs' permit tries (`logs/store_spots.jsonl`: 41 tries, 30 with the stores seen from the entrance),
  as an outside test set.

## What the data shows
1. **The spacing rule, learned from pairs** (`model.pair_ratio`, `learn_exclusion`). Stores seen together in one crawl
   are compared with pairs from different crawls, which is what chance alone would give.
   - Two stores less than ~150 px apart in height are never closer than **120 px sideways**: the ratio is 0.00
     under ~115 px and jumps to 1-2.5 just past 120 px, because stores pack as tight as allowed.
   - From ~160 px apart in height there's **no spacing at all**: the ratio is ~1 at every sideways distance.
   - **The same for every kind**: booth-booth, booth-balloon and balloon-balloon all give 120 px within 150 px in height.
     This is from 71,876 sightings whose kind came from the room shot or from the seller's other shots (`MM_KINDS`,
     section 6 of the evaluation).
   - The store search's hand rule is 130 px / 150 px. The data says **120 px**, so the hand rule is 10 px too strict.
2. **Where stores stand, and how readily** (`model.Places`). On each floor, along x in 5 px steps:
   - how often a store stood within ±6 px;
   - how often the place was free, meaning no store inside the learned spacing;
   - the take rate = stood / (stood + free).
   Some places are taken almost whenever free (0.8-0.9); others are free hundreds of times and rarely taken.
3. **The no-store zones** (`model.Zones`, v2). On each floor, the layout's real store signs at 1 px:
   - **Strays** are set aside first: fewer than 10 signs with 20 px of nothing on both sides. There are 8 groups, 19 signs
     in all: double or false detections, cut-off points, and one booth seen once 29 px from rooms 1-6's entrance.
   - The rest form stretches. A gap between two stretches is a **no-store zone** when its places had a chance in at
     least 30 crawls (median) and no store ever took one. A chance means no store inside the spacing.
   - At a take rate of 0.15, 30 chances with no store happen by luck 0.8% of the time. The real zones had 57-327
     chances.
   - Each room gets its own zone edges (from its nearest store on each side) and its own floor ends (its first and last
     store).
   - A place is allowed only inside the room's floor, outside its zones, and within ±6 px of a real store sign.

   **Rooms 1-6** (the per-room edges are in `results/spot_model_v2_2026-10-13.json`, "zones")

   | floor (sign y) | stores stand at x | no-store zones (all rooms; each room's own edges) | what's there | owner circled |
   |---|---|---|---|---|
   | third floor (39) | 42-1109 | **57-182** (room 1: 45-182 ... room 2: 57-195); **916-1048** (906-1055 by room) | where the second floor's up arrow lands (nothing drawn); the yellow down arrow | no; no |
   | second floor (249) | 113-127 to 658-662, by room | the floor's ends | the yellow up arrow at its left end, the down arrow at its right end | yes (both) |
   | tree's step (309) | 987-1304 | the floor's ends | | |
   | step above the ledge (368) | 931-988 | the floor's ends | | |
   | cave ledge (429) | 808-876 | the floor's ends | | |
   | ground (489) | 97-104 to 1304, by room | **667-797** (660-805 by room); **1030-1167** | where the second floor's down arrow lands, in front of the cave; the entrance where our character arrives (x 1141) | no; no |

   **Rooms 7-11** (the five rooms agree within 1-3 px wherever the data is dense)

   | floor (sign y) | stores stand at x | no-store zones | what's there | owner circled |
   |---|---|---|---|---|
   | top floor (4, censored) | 300-1001 | the floor's ends | an arrow's landing at the left end, the yellow down arrow at the right end | yes (both) |
   | middle floor (211) | 244-1154 | **1013-1150**, then a 4 px slot at 1151-1154 (taken 79% of the time) | the yellow up arrow before 244; the yellow down arrow (x 1123) | yes (both) |
   | rock (451) | 481-789 | **572-709** | the exit portal where our character arrives (x 682) | yes |
   | bottom floor (541) | 30-1349 | **89-221**; **572-710**; **1052-1189** | the yellow up arrow (x 194); under the exit portal on the rock, 90 px above; where the middle floor's down arrow lands | yes; no; no |

   - **They are one rule.** Where the data is dense, every zone is 138-141 px wide. Its middle sign x + 42 px (where a
     store's owner stands) falls on the portal's x in the game's map file to within 1-2 px (156-168 / 1018-1028 /
     770-778 / 1141 in rooms 1-6; 1123 / 682 / 194 / 682 / 1162 in rooms 7-11). That means no store owner within ~69 px
     of a portal.
     - The map file was read by the zone investigation, read only, as a check; nothing here uses it.
   - **Rooms 1-6's zones move from room to room** by up to 13 px (the third floor's first zone: 45-182 in room 1,
     57-195 in room 2), as their portals do. That's why each room gets its own edges.
   - **The owner's 8 circles** (two room shots, rescaled to 1366×768) each fall on one of these zones or floor ends.
     The data adds 6 the owner didn't circle: in rooms 1-6, both third-floor zones and both ground zones; in rooms
     7-11, the bottom floor under the rock and the bottom floor's right-hand landing.
   - **Booths and balloons keep out of the same zones** (within 1-3 px). Ladders don't block: stores stand at ladder
     feet and tops all the time. Against the map file, the zone in front of the cave is the down arrow's landing spot,
     not the cave itself (the zone investigation's check).

## Models compared (`model.py`, `evaluate.py`)
| model | what it says is free |
|---|---|
| **Spacing v2** | no store inside the learned exclusion, every floor's stores counted, inside the room's own stretches (no zone, not past the floor's end), at a place real stores have stood; score = the take rate |
| Spacing v1 | the same with v1's floors (it never sees the stores on rooms 1-6's two small floors) and no zones: a place within ±6 px of where any room of the layout had a store |
| SeenIt | a store has stood at this exact place with every floor's nearest neighbour at least as close as now (a dominance test) |
| Support (baseline) | the take rate only, ignoring the stores there now |

Trained on the earlier 80% of crawls (by time), tested on the later 20% (`results/evaluation_v2_2026-10-13.txt`;
v1's own run is `results/evaluation_2026-10-13.txt`):

| test | v1 | every floor, no zones | **v2** | SeenIt | Support |
|---|---|---|---|---|---|
| Take one out: a store's own place, with the others staying, called free (v1's floors / the 2 small floors) | 99.4% / 0% | 99.4% / 100% | **99.3% / 98.4%** | 81.6% / 78.8% | 100% |
| Taken next: of the places called free, how many had a new store at the same room's next crawl (within 60 min) | 5.7% (15 of 262) | 18.8% (12 of 64) | **22.0% (11 of 50)** | 20.7% (6 of 29) | 0.13% |
| ... of the places called blocked | 0.090% | 0.097% | 0.100% | 0.112% | (none blocked) |
| Our 30 permit tries: opened ones called free (score ≥ 0.15) | 16/17 | 16/17 | 16/17 | 17/17 | 16/17 |
| Our 30 permit tries: refused ones called blocked (score < 0.15) | 5/13 | 5/13 | 5/13 | 5/13 | 5/13 |

**Best: Spacing v2.**
- **Taken next.** A place it calls free had a new store at the next crawl 22% of the time, against 5.7% for v1: **220×**
  likelier than a place it calls blocked (v1: 64×).
  - Counting the small floors' stores alone drops 198 of v1's 262 free calls in the test.
  - The counts are small (44 test crawls had a next crawl within 60 minutes).
- **Take one out.** It still finds 99.3% of real places. It misses 23 of 12,700 test stores. Each of them stood 1-8 px
  past its room's edge as learned from the earlier crawls. The edges are good to a few px and settle as data comes in.
- **Permit tries.** No better and no worse than v1:
  - The 5 "permit did nothing" tries at x 1161 on rooms 7-11's middle floor are now blocked because no store has ever
    stood past 1154 there, not only because of the take rate.
  - The one opened try it calls blocked (desk2, 2026-10-12 10:01, room 11, x 704 on the rock) is logged inside the
    exit-portal zone 571-710. Its shot shows our character about 80 px from the portal, so the logged x is ~16 px off.
    v1 gave it 0.12, under the take-rate floor, too.

**The refusals still aren't explained by any model.** They happened at popular places (take rate 0.8-0.9) with nothing
blocking them from the entrance. What refused them can't be seen from the entrance: a player, a hidden store, or the
walk landing ±16 px off. The fix is looking again from the spot itself, which the search already does.

## Free places in all past crawls (`results/free_places_by_crawl_v2_2026-10-13.csv`)
With every floor counted, the zones, 120 px, take rate ≥ 0.15 and the censored top floor left out (models trained on
all crawls; v1 re-run here gives its published 52.9%):

| | v1 | every floor | **v2** | crawls |
|---|---|---|---|---|
| rooms 1-6 | 70.5% | 17.4% | **15.7%** | 2,765 |
| rooms 7-11 | 32.7% | 32.8% | **31.5%** | 2,397 |
| all | 52.9% | 24.6% | **23.1%** | 5,162 |
| room 1 / 2 / 3 / 4 / 5 / 6 | 61 / 68 / 68 / 69 / 75 / 82% | 7 / 13 / 17 / 19 / 23 / 27% | **7.4 / 9.7 / 15.1 / 16.4 / 21.1 / 25.5%** | |
| room 7 / 8 / 9 / 10 / 11 | 25 / 35 / 37 / 32 / 36% | 25 / 35 / 37 / 33 / 36% | **23.3 / 34.7 / 35.0 / 32.3 / 32.5%** | |

- **By channel (v2):**
  - best: 14 (37.1%), 15 (35.6%), 16 (35.5%), 12 (35.4%), 10 (34.8%), 11 (34.0%);
  - worst: 1 (3.9%), 2 (5.2%), 3 (8.2%), 4 (8.3%), 5 (10.7%).
- **By floor:** share of the layout's crawls with a free place there, v1 → v2.
  - Rooms 1-6: ground 68.2% → 7.2%, third floor 8.0% → 7.5%, second floor 3.8% → 3.8%, tree's step 7.9% → 2.5%,
    cave ledge 0% → 0.7%, step above it 0% → 0.3%.
  - Rooms 7-11: middle floor 25.8% → 25.4%, bottom floor 18.7% → 18.1%, rock 8.2% → 8.0%.
- **Where (v2):**
  - Rooms 7-11:
    - the middle floor's slot at x 1151-1154 (20.8% of crawls);
    - then the middle floor at x 1000-1049 (6.3%) and 244-249 (5.8%);
    - the bottom floor at x 222-249 (5.6%);
    - the rock at x 550-571 (5.2%).
  - Rooms 1-6: spread thin. The third floor at 2-3% per 50 px, the ground at x 650-666 (1.9%) and 1000-1029 (1.5%),
    the tree's step at x 987-999 (1.5%).
- **The 130 px screen margins** (places are only scored at x 130-1236) hide some places in both layouts. Without them:
  rooms 1-6 21.1%, rooms 7-11 36.2%. But near the left edge a store just off screen can't be seen.

### What v2 removed, and why (`results/free_places_removed_v2_2026-10-13.csv`)
v1 called 15,366 places free (counted per crawl and 5 px place, in 2,574 crawls) that v2 doesn't:
- **12,869 (84%): a store on rooms 1-6's small floors blocks it.** A ledge store at x 808-876 blocks the ground from
  about x 690 to 995.
  - The ground at x 800-849 (the cave mouth) was v1's top free place, free in 59.9% of rooms 1-6 crawls (7,786 places
    in 1,638 crawls). In v2 it's free in 0.7%.
  - With the ledge stores counted, its take rate is 0.94-0.95 (v1: 0.16-0.20). It isn't a quiet place nobody takes.
  - Also the ground at x 900-1049 (4,377 places) and the tree's step at x 950-1049 (657). v1's "x 930-1030 first":
    the ground at x 950-1049 was free in 9.8-9.9% of crawls per 50 px, now 1.3-1.5%.
- **The zones and floor ends** (every floor, no zones → v2: 2,102 places in 991 crawls):
  - **v1's 6 px reach into a zone.** For example, rooms 7-11's middle floor at x 1145 and 1015 (658 places), just
    inside the down arrow's zone. The real slot is at 1151-1154, and v2 keeps it.
  - **A room's own edges** (and v1's 6 px reach):
    - rooms 1-6's third floor at x 180-190 (the first zone ends at 182-195 by room: 195 in room 2) and x 910-1050;
    - rooms 1-6's ground at x 660-665 and 800, where that room's cave-side zone reaches;
    - rooms 7-11's middle floor at x 240, the rock at x 475-490 and 785-790: just past that room's first or last
      store.
  - Only **85 crawls lost their last free place to the zones**: 49 in rooms 1-6, 36 in rooms 7-11. Most such places sat
    next to a free place that stays.
- **Added:** v2 calls 1,246 places free that v1 didn't, of which:
  - the small floors themselves (the ledge and the step);
  - the ground by the ledge when the ledge is empty;
  - places 1-2 px off the 5 px grid that clear a neighbour by exactly 120 px.

## What to do with it (not wired into the live search: the owner's call)
1. Use the learned spacing: **120 px**, not 130 px, within 150 px in height, for booths and balloons alike.
2. Count every store the crawler sees, **including rooms 1-6's cave ledge and the step above it**.
3. **Never put a store in a no-store zone or past a floor's end**, with that room's own edges
   (`results/spot_model_v2_2026-10-13.json`, "zones"). The zones are the 9 gaps above. No store's owner within ~69 px
   of a portal, an arrow's landing or the entrance.
4. Score places by take rate, and skip anything under 0.15.
5. **Rooms 7-11 have a free place about twice as often as rooms 1-6** (31.5% vs 15.7%; room 1 is the worst at 7.4%).
   This takes back v1's "search rooms 1-6's ground floor too, x 930-1030 first".
6. Test live:
   - the middle floor's slot in rooms 7-11 at x ~1152, not 1161;
   - whether a store fits 120-129 px from another (the hand rule never tried it).

   v1's "test x 730-830 in rooms 1-6" is withdrawn: 667-797 is a no-store zone, and 800-850 sits under the cave ledge's
   store.
7. Treat the top floor of rooms 7-11 as unseen from the entrance: last, and only after a look from the floor itself.

## Files
- `data.py` (data, floors, camera shift, cut-off points), `model.py` (spacing, places, zones, the models), `evaluate.py`
  (the tests, the free-place counts, the zones; section 6 only with `MM_KINDS`).
- v2: `results/evaluation_v2_2026-10-13.txt`, `results/spot_model_v2_2026-10-13.json` (floors, spacing, take rate
  along x, the zones with each room's edges, the strays), `results/free_places_by_crawl_v2_2026-10-13.csv` (per crawl:
  free in v1 / every floor / v2, and v2's best place), `results/free_places_removed_v2_2026-10-13.csv` (v1's free places
  that v2 drops, by room, floor, x and reason).
- v1 (kept as published, superseded): `results/evaluation_2026-10-13.txt`, `results/spot_model_2026-10-13.json`,
  `results/free_places_by_crawl_2026-10-13.csv`.
- Run: `MM_DB=<snapshot> [MM_KINDS=<sighting_kind csv: crawl_id, x, y, kind, kind_source>]
  .venv-research/Scripts/python.exe research/spotfind/evaluate.py` (about 100 s). The kinds CSV is the store-kind
  investigation's (labels from the room shots and the sellers' other shots); it isn't in the repository, and it has no
  kinds for the two small floors.

## Checks on v2 (adversarial verifier and completeness critic, 2026-10-13)
- **Reproduced exactly:** evaluate.py re-run from scratch gives byte-identical results. No train/test leakage found: a
  model trained on the earlier crawls only gives the same free shares on the later 20%.
- **The cave ledge is real:** a ledge store and a ground store at x 795-855 never stand together (0 pairs under 100 px,
  669 by chance). When the ledge is empty, that ground place is taken 90% of the time.
- **The zones:**
  - They are learned from the crawl data only (the code never imports store.py), and they come out the same from the
    earlier crawls alone.
  - Investigation 2 also read the game's installed map file, read-only, to check them: every zone lands on a portal
    within 0-3 px. That file was used to check only, not to build anything.
  - The one exception is a real booth seen once 13-29 px from the rooms 1-6 entrance, room 2, ch 15, by seller
    Henehoes.
- **Qualifier 1, time:**
  - Rooms 7-11's lead varies by day, same channel, within 30 min: Oct 10 53% vs 23%, Oct 11 24% vs 9%, Oct 12 22% vs
    16%, Oct 13 (night only) 3.1% vs 7.9%.
  - On the latest 20% of crawls the two are about level: 13.2% vs 12.4%.
- **Qualifier 2, the middle-floor slot:**
  - Much of rooms 7-11's lead is the slot at the middle floor's right end (sign x 1151-1154). It's real: a store stands
    there in 79% of rooms 7-11 crawls, and our own AMWF booth opened at sign x 1152 there (room 11, ch 12, 2026-10-11
    14:27, mac's scan).
  - But the map leaves only a ~4 px window: the platform ends at 1195 and the portal's zone starts at 1192. Our 5
    "nothing" tries logged at 1161 stood inside the down arrow's zone; by eye our character was 57-63 px from the
    arrow, and the rule is 69 px.
  - Counting only free stretches at least 10 px wide: rooms 1-6 14.2%, rooms 7-11 19.6%.
- **Still open:**
  - Where our own character lands: the walk is off by up to ±16 px (one minimap pixel), about 25 px at a floor's end.
  - 8 of the 24 tries the model calls free were still refused. 5 of those were refused after naming with no store
    under 134 px; the reason is unknown.
  - Players who aren't selling are not in the model.
  - The cut-off top floor of rooms 7-11 isn't scored.
  - Rooms 1-6 have only 4 permit tries ever.
  - 120-129 px from a store is supported by 6,700 pairs in the data but hasn't been tried in the game.
