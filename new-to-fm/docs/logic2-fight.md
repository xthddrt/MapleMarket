# Logic 2: attacking mobs close by, picking up after (owner's Maple Island run, seg2e 14:11:54-14:35:23)

> Written for `new-acc-to-fm/`, the first version, which was folded into `new-to-fm/` on 2026-12-03 (owner: "we have new acc
> to fm and new to fm folder. we should just have one with all the most correct logic"). Its code is `new-to-fm/`'s
> now, under the same names. Its sketches over this recording (`fight_loop.py`, `upkeep.py`, `fight_review.py`) live in
> `new-to-fm/maple_island.py` and `input_review.py`; the old files are in git history (`git show d456c53:new-acc-to-fm/<file>`).

Source: ~/MapleMarket/captures/level15/seg2e-20261127-141154/ (packets-decoded.jsonl, input.jsonl). Keys per the 2a
set-up: C = attack, Shift = jump, Z = pick up. Code: ~/MapleMarket/mob_packets.py (parsers, `python new-to-fm/mob_packets.py`
selfcheck on real bodies: ok), ~/MapleMarket/new-acc-to-fm/fight_loop.py --show (rules over the recording; presses nothing).
Bodies below are whole messages, the 2-byte opcode first (client: wire opcode). Build 2026-11-24 numbers.

## Messages

| Message | Layout | Confidence |
|---|---|---|
| S 0x3c4 mob enter (313 B) | u8@2, u32 mob id@3, u8 kind@8 (small per-map number: 2,3,4,5,9), x,y int16@206, move action@210, foothold u16@211 | confirmed (ids reappear in every mob message; positions match the first mob move) |
| S 0x3d0 mob control (313 / 7 B) | same layout; u8@2 = 1 we control it; 7 B = control taken away | confirmed |
| C 0x2fc mob move (we control it) | u32 mob id@2, path as our own move: x,y@53, u16 count@61, 21-B fragments@63 (cmd 0: x,y@+1) | confirmed (15,736 moves: each starts where the last ended, 99% exactly) |
| S 0x3e2 (28 B, 15.8k) | u32 mob id@2: the server's answer to each C 0x2fc | supported (1:1 count) |
| S 0x3ee mob HP (11 B) | u32 mob id@2, u8 HP left %@6 after a hit (53, 11, 0...) | confirmed (follows hits) |
| S 0x3cf mob leave (16 B) | u32 mob id@2, u8@6: 1 killed (96), 0 gone (141) | confirmed (killed ids = ids hit) |
| C 0xe1 melee attack | u8@3 mobs hit (0 = swing at nothing, 75 of 352); u8@18 1 = facing left (276/277); our x,y@36; mob id@125, damage u32@136 (17-34), mob x,y@148; text "User Melee" | confirmed for 1 mob x 1 hit (all here) |
| S 0x46c drop enter (126 mesos / 134 item) | u8@3 1 = dropping now; drop id u32@4; u8@8 1 = mesos; u32@21 mesos or item id; owner char id@25; x,y@30; source mob id@42. Each drop came twice (byte 3 = 1, then 0) | confirmed |
| S 0x46f drop leave (11 / 7 B) | drop id@2, u8@6 = 2 picked up by the char id@7; 7 B: gone | confirmed |
| C 0x329 pick up (36 B) | our x,y@11, drop id@15 | confirmed (94/94 within 0.4 s of Z) |
| S 0x85 (6 B) | u32@2 mesos picked up | supported (57 = the 57 meso pick-ups) |
| S 0x7e EXP-only (19 B) | bytes 3-8 = 00 01 00 00 01 00, EXP so far u32@9 | supported (+2,+4,+6,+8 a kill) |
| not read | S 0x43c (mob id + our char id, 638), S 0x448 (mob id + char id, 96; maybe a mob touching us), S 0x3d7 (mob moves by another controller), S 0x484, the mob's template id (not plain anywhere in the spawn) | unknown |

## The owner's rules, as numbers

- 352 attacks, 277 hit; 94 mobs hit, 93 killed (+3 killed by others' or quest scripts: 96 kill messages).
- First hit: |dx| min 0, p10 36, median 65, p90 85, max 111 px; dy 0 for 88 of 94 (rest 7-19). Facing the mob.
- Walking toward the mob in the second before the first hit: 84 of 94 (10 standing, 0 away).
- Hits to kill: 3 for 72, 2 for 15, 4/6 for 3 each; damage 17-34 (median 24); first hit to kill median 2.0 s (0.8-10).
- C is held, not tapped: 126 holds, median 1.6 s (0.05-9.9); 1-3 attacks a hold; attacks every 0.73-0.77 s
  while held (the game's own pace; the 5,817 C key-downs are the keyboard's repeat).
- Pick-ups: 89 of the 90 drops from our kills (left: one meso pile); mesos 57, items 4000001-4000004 (shells, caps,
  liquid), quest items 4031003/4031004, 4010000, 4000009, a potion 2000000. Kill to pick-up median 2.0 s (1.55-17);
  the drop lay |x| 4-105 px (median 68) from where we stood at the kill; Z pressed 252 times for 94 pick-ups (~2.7).
- EXP a kill: 2, 4, 6, 8 (mob kinds), 15 and more for a few.

## new-acc-to-fm/fight_loop.py --show

Rules: attack a mob on our height within 85 px (face it, hold C); else pick up our drops within 120 px (walk to it,
Z until S 0x46f); else walk toward the nearest mob on our height within 400 px. Over the recording, leaving out
travel moments: agrees with the owner 71% (reach 55: 64%, 65: 69%, 75-100: 71-72%). The rest is timing: positions
every ~0.5 s, the owner holds C a moment before or after the mob is in reach, and walks a little closer than 85.

Not done: a live loop (key holds, Z repeats, the mob's height by foothold), mob template ids (names), mobs controlled
by another player (S 0x3d7), being hit (S 0x448?) and HP (logic 3's).
