# Logic 3: SP, AP to DEX, healing, quick slot (segment 2e, 2026-11-27 14:11:54-14:35:23, levels 1-9)

> Written for `new-acc-to-fm/`, the first version, which was folded into `new-to-fm/` on 2026-12-03 (owner: "we have new acc
> to fm and new to fm folder. we should just have one with all the most correct logic"). Its code is `new-to-fm/`'s
> now, under the same names. Its sketches over this recording (`fight_loop.py`, `upkeep.py`, `fight_review.py`) live in
> `new-to-fm/maple_island.py` and `input_review.py`; the old files are in git history (`git show d456c53:new-acc-to-fm/<file>`).

Source: ~/MapleMarket/captures/level15/seg2e-20261127-141154/ (packets-decoded.jsonl, input.jsonl, screen.mkv).
Code: ~/MapleMarket/stat_packets.py (parsers, `python new-to-fm/stat_packets.py` self-check; all 338 S 0x7e of 2e parse with no
byte left), ~/MapleMarket/new-acc-to-fm/upkeep.py --show (rules over the recording, presses nothing). Uncommitted.

## Messages (opcodes as proxy-decode names them; the wire opcode differs per connection)
- S 0x7e own_stat_changed: u8 unlock, u8, u8, u32 mask, stats in bit order, u8 has_d [u8], u8 has_pair [i32 i32].
  Seen masks: 0x10 level (4 bytes here!), 0x80 DEX u16, 0x400 HP u32, 0x800 MaxHP u32, 0x1000 MP u32, 0x2000 MaxMP u32,
  0x4000 AP u16, 0x8000 SP (u8 n, n x (u8 slot, u32 pts)), 0x10000 EXP i64, 0x40000 mesos i64. Level-up = 0x1fc10.
  A beginner's SP value only grows (1, 2, 3 ...) even after spending: don't read "SP left" from it.
  Since level 6 HP is MaxHP + 5 (135/130): some +5 HP not in the MaxHP field; use the most HP seen as the 100%.
- C 0x13b AP spend: u32 tick, u32 n, n x (u32 stat mask, u32 points). Owner: always [(0x80 DEX, 5)].
- C 0x13d skill up: u32 tick, u32 skill id, u32 points (1).
- C 0x110 item use: u32 tick, u16 inventory slot, u32 item id, u32 1. Then S 0x72 inventory_operation, S 0x7e HP.
- C 0x199 key bindings: u16 0, 8 x ff, u8 n, n x (u8 scancode, u8 type, u32 action); type 1 skill, 2 item, 5 action,
  0 cleared. (The 2a set-up's body parses the same way: Ctrl/Alt cleared, Shift jump 0x35, C attack 0x34.)
- C 0x2ee "db34" every 10 s (14:26:16 on): with S 0x7e MP +3 each: the regen tick (not the owner's action).
- C 0x2a8 (4x, 14:28:56-29:12: u32 1, skill 1002/1001, i32 ~9971/-1228...): no key at those times; meaning unknown.

## The owner's rules, as numbers
- AP: at every level-up (2-9), 3-56 s later, all 5 AP to DEX in one message. UI: `s` (Stat window), the double-arrow
  (max) button by DEX at ~(763,474) display -> box "How many AP would you like to use for DEX?" with 5 filled in ->
  OK at ~(745,465) -> `s` closes. STR/INT/LUK untouched (DEX 12 -> 52 at level 9).
- SP: every level-up, 1 point, right after the AP: `k` (Skill window), the double-arrow by the skill (rows: Three
  Snails y~352, Recovery y~394, Nimble Feet y~432, x~748) -> "How many SP would you like to use on the skill X?" with 1
  -> OK at ~(745,465) or Enter. Order: Nimble Feet 1002 (L2, L3, L4), Recovery 1001 (L5, L6, L7), Three Snails 1000
  (L8, L9).
- Quick slot = key bindings (C 0x199), with the Key Bindings window (`\`) open next to the source window:
  14:16:54-17:00 Skill window: Nimble Feet icon (603,425) -> Ctrl key (98,459) -> CONFIRM (606,615);
  14:17:07-17:13 `i` Item window, Use tab (654,179): Egg icon (209,267) -> key 1 (457,307) -> CONFIRM (900,594);
  14:22:01-22:07 Recovery -> ` (grave) -> CONFIRM (912,603).
- Healing: Egg (2010002, +60 HP; quest 1009's 10 Eggs) by pressing 1, never double-click. HP at use: 23/98 (23%),
  34/146 (23%), 76/146 (52%, mid-fight). No potion used (one Red Potion 2000000 picked up at 14:27:31, unused).
  Rule in upkeep.py: HP <= 30% of the most HP seen -> 1; it matches the first two, not the 52% one.
- Ctrl pressed 3x, ` once (Nimble Feet / Recovery); no skill-use message matched yet (C 0x2a8 isn't at those times).

## Not done / open
- upkeep.py has only --show; no live pressing (the windows' places are the owner's on :9 at 1366x768; read them
  before clicking, as setup_character.py does).
- What 0x2a8 is; whether Recovery/Nimble Feet were actually cast (look for a skill-use message at the Ctrl/` times).
