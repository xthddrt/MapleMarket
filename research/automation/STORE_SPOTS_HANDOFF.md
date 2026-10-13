# Store spot finding: handoff from desk2 to desk1 (2026-10-13 morning)

The owner is moving the store-spot work to desk1, where an account can walk around (AMWF on desk2 has its store open
and can't move). Below: everything desk2 learned and built, and what's left. Ask the owner which desk1 account may walk
in Free Market rooms for these tests. CLAUDE.md allows only the shop-hosting account to walk to its store spot.

## What happened

- Swap 11 at 01:36: Thrifty gave AMWF 23 items, all arrived and checked, so AMWF became the shop.
- AMWF's store search (`store.open_somewhere`, run from `tests/store_open_live.py`) ran two full passes, 01:36-02:07
  and 02:07-02:38. Together that was 386 room looks over all 18 channels x 11 rooms. The only spot it found was
  Ch 4 room 7 on the bottom floor: refused after naming the first time, a store 128 px aside the second.
- Then it stopped ("the store didn't open (twice)"). No store was open until the owner found a spot at 06:28. Also, the
  PC went into standby at 04:38 (screen timeout 2 h, Modern Standby); the owner should set the screen timeout to Never.
- Rooms not assessed in those passes:
  - "couldn't get into room 3": Ch 12 room 3 (both passes), Ch 8 room 3, Ch 10 room 3;
  - "our name tag isn't in view": Ch 2 room 7 (both passes), Ch 1 room 6, Ch 8 room 9, Ch 5 room 2, Ch 1 room 2.

## How the search works today (store.py)

1. `try_here` tries where we stand, then `try_last_spot` the last spot opened at (if under 12 h old).
2. Rooms 7-11 of every channel are swept left to right. Channels go best first by their past chance of space
   (`next_place`, `CHANNEL_RATE`). Rooms 1-6 come after, by chance of space per second (`best_place`).
3. In each room, from the entrance view (`look_for_space`), it checks these floors (`floors()`):
   - the floor we arrive on: signs at y 490 in rooms 1-6, 455 (the central rock) in rooms 7-11;
   - in rooms 7-11 only, also the bottom floor (signs at 548).
4. Candidate spots are only places where stores stood at least 3 times in the crawls (`known_spots`, `SPOT_MIN_SEEN`),
   kept on screen with `MIN_GAP` to spare.
5. A spot is blocked by any store sign within `MIN_GAP` 130 px aside and `VERT_GAP` 150 px up or down (`blocks_now`;
   farther up or down, by the crawls' co-occurrence). Players only push a spot later in the order (`player_gap`).
6. Up to `SPOTS_TRIED` = 4 spots per room. For each one it walks there, re-measures from the spot (`measure_here`),
   steps away from a store 90-130 px aside, then uses the permit. Every try is logged to `logs/store_spots.jsonl`,
   and `learn_rule` / `bad_places` learn from them.
7. After the last room: "no channel or room had space"; `store_open_live` runs once more, then stops.

## The owner's review of the 386 looks (Store spots tab)

- The tab is https://maplestory-market.com/spots, behind the site password. (Not sslip.io any more:
  `push_server.py` still prints that old address.)
- Code:
  - `deploy/export_spots.py --day YYYY-MM-DD` writes `central/spots_web` from `captures/store_space` and the day's crawl
    logs;
  - `deploy/push_backtest.py spots` copies it to the server;
  - the page is `review/spots.html`, with routes in `review_server.py`.
- The marks are saved in `/srv/market/data/review/spot_feedback.json`. A copy from 06:13 is in
  `research/automation/spot_feedback_2026-10-13.json`: mark coordinates in game-window pixels, plus the owner's notes.
- Owner's verdict: "there wasn't many spots at all but a few possible maybes". 10 of 386 looks marked.

| Look | Mark (screen x, y) | Floor | Owner's note |
|---|---|---|---|
| Ch 12 room 11 | 1146, 584 | bottom (checked) | "maybe free. did we check this." |
| Ch 10 room 9 | 1154, 567 | bottom (checked) | "probably not free. but worth a check" |
| Ch 1 room 3 | 773, 519 | ground (checked) | "maybe spot here" |
| Ch 3 room 6 | 232, 70 | top, rooms 1-6 | "spot here. i'm pretty sure of it ... walking left until yellow jump button then press up and up and it'll take you to the 2nd row then 3rd row" |
| Ch 6 room 2 | 932, 83 | top, rooms 1-6 | "maybe spot here." |
| Ch 14 room 1 | 200, 93 | top, rooms 1-6 | "maybe spot here" |
| Ch 12 room 10 | 693, 59 | top, rooms 7-11 | maybe; a person there may have a balloon shop with its sign above the screen |
| Ch 17 room 11 | 830, 50 | top, rooms 7-11 | "this might be free." |
| Ch 6 room 11 | 1014, 53 / 1014, 244 / 323, 248 | top / middle | maybe; you'd have to go to the floor to see |
| Ch 5 room 8 | 976, 42 | top, rooms 7-11 | "if theres a baloon then probably not. so not worth checking." |

- Why the 3 marks on floors the search already checks were never tried (desk2's analysis):
  - each sits in a gap of 260-276 px between two store signs. The 130 px rule needs about 260, and walking lands
    within about ±16 px, so these are borderline;
  - no store had stood at the gap's middle 3+ times in the crawls, so `known_spots` never offered it;
  - in Ch 1 room 3 there's a ladder in the gap.
- **Owner's rule for the top floor**: a person standing on the top floor with no sign in view probably has a balloon
  (text-box) shop whose sign is above the screen. Treat them as a store and don't bother checking.

## Every floor by the portals (owner's demo, 06:19-06:21)

- Owner: "actually ignore ladders there are portals which are super simple to use".
- How the portals work: stand on a yellow arrow and press Up. Up arrows at the left end of a floor lead up a floor; down
  arrows at the right end lead down one.
- The recording is in `research/automation/moves_2026-10-13_owner_demo.jsonl`: every key press and release with how
  long it was held, and our dot on the room's minimap about 6 times a second. desk2's frames stay in
  `captures/moves_20261013_061941`, which isn't in git.
- `tests/record_moves_live.py` is the recorder. It presses nothing; create `logs/record_stop.txt` to stop it early.
- In the dot table below, room minimap positions are desk2's. **desk1 may see them shifted** (the Mac does,
  `room_dots_mac.json`): record a short demo on desk1 first, or check `FLOOR_MAP` against desk1's dot.

| Layout | Floor: dot y | Up portal (left): dot x -> lands at | Down portal (right): dot x -> lands at |
|---|---|---|---|
| Rooms 7-11 (arrive on the rock at 70.5, 72.5) | bottom 78.5, rock 72.5, middle 57.5, top 44.5 | bottom 39.5 -> middle 41.5; middle 40.5 -> top 44.5 | top 95.5 -> middle 97.5; middle 97.5 -> bottom 100.5 |
| Rooms 1-6 (arrive on the ground at 102.5, 74.5) | ground 74.5, second 59.5, third 46.5 | ground 36.5 -> second 37.5; second 38.5 -> third 40.5 | third 93.5 -> second 79.5; second 80.5 -> ground 79.5 |

- More from the demo:
  - rooms 7-11: from the rock, walking left drops you to the bottom floor. Back up onto the rock is the ladder at
    `UPSTAIRS_LADDER`, already used by `back_to_room_entrance`;
  - rooms 1-6: on the right, by the tree, there are raised steps (dot y 70.5, then 65.5, then 62.5-63.5) that the owner
    jumped up: arrow plus Shift. Signs on that part show in the crawls at screen y about 300-315 and 420-430;
  - from the entrance view, the crawls see the upper floors' signs: rooms 7-11 middle at y about 200-215 and top at
    about 0-10 (cut off at the screen's top); rooms 1-6 second at about 230-255 and third at about 20-45. Standing on
    an upper floor, the camera follows us, so its stores show in full.
- Code, in `room_mover.py`:
  - `FLOOR_MAP`, `layout`, `floor_of`, `take_portal` (walk to the portal, Up, nudge 0/+1/-1/+2/-2 if it didn't take us);
  - `go_to_floor(hwnd, room, target)`: up by the up portals, down by the down portals; from the rock it drops to the
    bottom first, onto the rock by the ladder.
  - **NOT live-tested.** `tests/floors_live.py` with `logs/floors_test.json {"rooms": [3, 9]}` goes up floor by floor,
    then back down, with a screenshot on each. It was started once, paused waiting for the game window, and was
    stopped before moving. Nothing calls `go_to_floor` yet.

## What the owner decided, and what's still open

- **Decided (2026-10-13): do upper floors with the portals** ("ok lets do upper floors with portal"), then work on
  the shop-finding logic on desk1 with a movable account.
- Proposed by desk2, **not decided yet**:
  - A: no spot found -> back to orders and scraping, and search again every 30-60 min, instead of stopping;
  - B: on floors already checked, also try the middle of any gap of at least 260 px between two signs, without
    needing crawl history (a refusal is remembered by `bad_places`).
- One way the upper floors could fit in (a suggestion, not built):
  - add the upper floors' entrance-view sign heights to `floors()`, so `look_for_space` finds candidates there from
    the entrance view, with the top floor under the balloon rule (players with no sign block like stores);
  - for an upper-floor candidate, `go_to_floor` first, then `walk_to_x` (screen x maps to dot x as for the other
    floors), then `measure_here` from the floor itself (the camera shows its stores whole) before using the permit;
  - back down with the down portals before `back_to_room_entrance`.
- `store.open_right_here` with `store_here_only.txt` (used once) tries the permit where we stand: no rule, no walking,
  and the try is saved so the rules learn from it. Meant for a spot the owner picked. (At 06:28 the owner had already
  put the store window up themselves, so `store_open_live` just filled and opened it.)
