# Logic 1: the quest path and its levels (segment 2e, 2026-11-27 14:11:54-14:35:23)

> Written for `new-acc-to-fm/`, the first version, which was folded into `new-to-fm/` on 2026-12-03 (owner: "we have new acc
> to fm and new to fm folder. we should just have one with all the most correct logic"). Its code is `new-to-fm/`'s
> now, under the same names. Its sketches over this recording (`fight_loop.py`, `upkeep.py`, `fight_review.py`) live in
> `new-to-fm/maple_island.py` and `input_review.py`; the old files are in git history (`git show d456c53:new-acc-to-fm/<file>`).

Source: ~/MapleMarket/captures/level15/seg2e-20261127-141154/ (packets-decoded.jsonl cut to the segment).
Plan as data: ~/MapleMarket/new-to-fm/docs/maple_island_quests.json (20 map visits with arrival/leave times,
37 steps: quest accept/complete with NPC, the owner's x,y, level then; level-ups; the Shanks talk).

## Messages (decoded here, not in client-server's docs yet)
- C 0x153 quest_action: u8 action (1 accept, 2 complete, 7 after each), u16 quest, u16 0, u32 NPC id, i16 x, i16 y
  (the owner's spot), u32 0 (accept) / -1 (complete). Server: S 0x2dc (0c, quest, npc, next quest id), on completion
  S 0x7e EXP and S 0x2d7 0f (effect). C 0x2ed (u32 2, x, y) came before the quiz and Biggs only.
- Quests are client-side windows: no NPC script messages, and Rain's quiz answers never reach the server.
- NPC script (Shanks): C 0xf4 talk (u32 NPC object, x, y, -1) -> S 0x55b text -> C 0xf5 answer (03 01 = Yes, then
  Next with the text echoed) -> S 0x7e mesos -150 -> set_field Lith Harbor.
- S 0x7e own_stat_changed masks (u32 at body+5): 0x10000 EXP, 0x40000 mesos, 0x400 HP, 0x1000 MP(?), 0x1fc10 level-up
  block (level at body+9, then HP/MaxHP, MP/MaxMP, AP...), 0x4080 AP + DEX, 0x8000 SP.
- set_field 0x1a5: only 103-byte bodies are map changes (packet_shop.map_id). The 22/26/30/34-byte bodies with the same
  opcode came with no portal and the minimap didn't change (Split Road, Field West of Amherst, Amherst, Lith Harbor):
  another message on the same number; ignore them.
- **packet_shop.map_id reads the login's long set_field (character data) as 0** on this character: the login map was
  Snail Hunting Ground I (40). replay_route.py's "map 0" start was this misread both times, so it matched by luck.

## Maps (by the minimap)
40 Snail Hunting Ground I, 41 II, 42 III, 50 A Split Road, 60 Southperry, 1000 The Field West of Amherst,
1003 a 1 s stop (black screen), 1010 Amherst, 10000000 Lith Harbor (ids as the server sends them).

## The owner's order
| Time | Map | NPC | Quest | Level then (needed) |
|---|---|---|---|---|
| 14:13:11 | 40 Snail HG I | 9 (Sam?) | accept 1006 Sam's Suggestion | 1 |
| 14:13:56 | | | level 2 (killing snails on the way) | |
| 14:14:51-14:15:57 | 40 -> 41 -> 42 -> 50 by portals | | | |
| 14:16:07 | 50 Split Road | 10 Maria | accept 1007 Letter for Lucas | 2 (2) |
| 14:16:25 | 50 | 11 Mai | complete 1006 -> level 3; accept 1009 Mai's Training | 3 (3, needs 1006) |
| 14:17:36 | | | level 4 | |
| 14:18:44 | 1010 Amherst (via 1000) | 17 Lucas | complete 1007, accept 1008 Lucas's Reply | 4 |
| 14:20:43 | 50 (back via 1000) | 10 Maria | complete 1008 | 5 |
| 14:21:22 | | | level 6 | |
| 14:22:45-14:23:47 | 1010 Amherst (via 1000) | 19 Rain | quiz 1013-1019, accept+complete each (level 7 at 14:23:39) | 6 (5) |
| 14:23:50-14:24:27 | 1010 | 18 Pio | accept, break boxes, complete 1012 | 7 (5) |
| 14:27:20 | 50 (via 1000) | 11 Mai | complete 1009 (kills done on the way), accept 1010 Mai's Final Training | 7 |
| 14:27:37-14:30:08 | 60 Southperry, back to 50, 1000 (1003 for 1 s), 50 | | training for 1010 | |
| 14:30:49 | 50 | 11 Mai | complete 1010 -> level 8 | 7 |
| 14:32:44-14:32:50 | 60 Southperry | 12 Biggs | accept + complete 1011 at once (shells and cap from the training) | 8 (3) |
| 14:32:54 | 60 | | equips the reward (C 0x109 to slot -11: logic 3) | |
| 14:33:13-14:33:16 | 60 | Shanks (object 0x45) | 150 mesos, the ship -> Lith Harbor; level 9 arrives with it | 9 |

How the owner did each: walked to the NPC's spot (owner_at in the JSON), double-clicked the NPC (~700,410 on the
display), the quest window opened, Accept/Complete clicked (~840-930, 500-560); the quiz answers clicked in the window.

## Still unknown
- 1006's name and NPC 9 (assumed Sam), 1010's kill list, the level 1008/1010 need; Mai's NPC position (owner stood
  at x 1449, 2095, 2010 on map 50: either Mai moves or the owner talked from different spots).
- Map 1003 (1 s, black) and what the short 0x1a5 bodies are.
- Where Pio's boxes stand in Amherst (37 s; logic 2's pick-up covers the drops).
- The routes between NPCs include fighting (attack key C) and pick-ups (Z): new-to-fm/replay_route.py replays only
  arrows and Shift, so these legs can't be replayed as they are; pure walking legs (e.g. 40 -> 41 -> 42 -> 50,
  50 -> 1000 -> 1010) can, cut from the JSON's map times.
