# Store search speed: notes for the next pass (2026-10-16)

The owner (2026-10-16): "i think shop finding logic is too slow. including the movement path and the shop clicking to
open speed etc." They found a store spot by hand on AMWF while it was recorded, then: "save all this and we will revisit
on next shop finding logic".

## The recording
`captures/moves_20261016_121417/events.jsonl`: AMWF's minimap position about 6 times a second for 3.5 min (514
readings) and 2 clicks. **No key presses and no frames.** `tests/record_moves_live.py` was started from the shell, and
the game runs with higher Windows permissions, so the keys were invisible and no frame was ever triggered. Next time,
run it through the task: task_args.txt `--script tests\record_moves_live.py`, then `schtasks /Run /TN
MapleMarketCrawler`.

## Measured
| Step | Owner | AMWF (2026-10-16 11:41-12:12, searches 1-4) |
|---|---|---|
| Checking a room for space | ~4-5 s: enter, one jump to look, drop out, next portal | ~10 s on average (187 rooms in ~31 min, no spot found) |
| Changing channel | - | ~5 s each (48 changes) |
| Listing one item | - | ~5.5 s each (18 items ~1 m 40 s, plus ~7 s checking the list and ~10 s opening) |

## What the owner showed or said
1. **Judge a room by eye and leave.** AMWF walks to spots, tries the permit, is refused (174 refused tries in that
   run), then walks back to the entrance.
2. **Upper floors by ladder, not portals.** Jump (Shift) and press Up at the right moment to catch the ladder, climb;
   the same from the 2nd floor to the 3rd. The exact key timing wasn't recorded: ask the owner to show it again with
   the recorder run through the task.
3. **Leaving a room: Down + Shift twice is right, but do it faster** (shorter waits between and after the presses).
4. **"do everything faster if you can"**, the store's listing steps included.

## Proposed order of changes (not started; store search is shared code, tell desk1 first)
1. One look per room: no free spot in view -> leave, no permit tries on refused spots, no walk back.
2. Down + Shift exits with minimal waits.
3. Ladders for the upper floors (after a proper recording of the timing).
4. Trim the waits in listing (box waits, read-backs).
