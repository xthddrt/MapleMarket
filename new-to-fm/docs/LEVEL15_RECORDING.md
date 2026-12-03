# Level 1 to 15 by hand, recorded (owner, 2026-11-27)

> Written for `new-acc-to-fm/`, the first version, which was folded into `new-to-fm/` on 2026-12-03 (owner: "we have new acc
> to fm and new to fm folder. we should just have one with all the most correct logic"). Its code is `new-to-fm/`'s
> now, under the same names. Its sketches over this recording (`fight_loop.py`, `upkeep.py`, `fight_review.py`) live in
> `new-to-fm/maple_island.py` and `input_review.py`; the old files are in git history (`git show d456c53:new-acc-to-fm/<file>`).

> "record me along side all the packet data of taking an account from level 1 to level 15. as that is something very
> important. so please watch and see if you can replicate. we'll do it in segments."

The owner plays; we record and press nothing. Six segments, each its own recording, started and stopped by us when the
owner says "start" / "done" in chat.

## Set-up (the same for every segment)

| What | How |
|---|---|
| Display | **:9** (owner, 2026-11-27: "lets do it through wayland :9, i don't want to mix it up. :8 is for the buyer"). Checkout `~/MapleMarket-5` (branch `display-9`), prefix `~/.wine-nexon-5` (a copy of `-4` without the launcher's sign-in, caches and the game's `maple_*` marks), sign-in Chrome `~/.config/google-chrome-maple-9`, identity `~/.config/maple-sandbox-9`, its own VPN since 2026-11-28 (`"vpn_netns"` unset; owner: "Yes, use VPN": the new accounts were played from the buyer's home IP, and three now scrape on other PCs; was this PC's own internet, `"vpn_netns": false`, owner's choice of 2026-11-27). No VPN namespace mm9-mm13 yet: those displays don't start until one is set up (`sudo linux/vpn_netns.sh up N`, `auth N`, `connect N`). |
| Start the game | `cd ~/MapleMarket-5 && MM_DISPLAY=:9 systemd-run --user --scope --quiet --unit=mm-launcher-9 linux/own_display.sh linux/nexon-launcher` ; the owner signs in and clicks PLAY in the "Xwayland on :9" window and plays there. |
| Start a segment | `cd ~/MapleMarket && systemd-run --user --scope --quiet --unit=mm-record-seg<N> -p MemoryMax=1G .venv/bin/python new-to-fm/record_play.py <N>` (display :9) |
| Stop a segment | `touch ~/MapleMarket/logs/record_play_stop` (the video file is closed cleanly, a stop marker written) |
| Add a note mid-segment | append a line to the segment's `markers.jsonl` (e.g. "quest X accepted") |

What each segment saves, in `~/MapleMarket/captures/level15/seg<N>-<time>/` (mode 600, not in git):

| File | Content |
|---|---|
| `screen.mkv` | the whole 1440x900 display, 15 fps, VP8, wall clock burnt in at the bottom right (~1 GB/hour; 35 GB free) |
| `input.jsonl` | every key down/up (name, keycode, modifiers), mouse button down/up and every pointer move, with the display position; `t` = time_ns |
| `markers.jsonl` | start/stop: time, the game window's place on the display, the packet recording's file and byte offset |
| `packets-decoded.jsonl` | made after the segment: `cd ~/client-server && .venv/bin/python -m traffic proxy-decode <file> --out ...`, cut to the segment's times |

The packets themselves are recorded all the time the sandbox runs, by client-server's proxy:
`~/client-server/captures/sandbox-9-<sandbox start>.jsonl` (every byte of every TCP connection; `-other.pcap` for the
rest). `sandbox-keys.service` (active) keeps the TLS keys, so the analytics stream can be read too. packet_proxy.py's own
filtered file is in `~/MapleMarket-5/captures/packets/`.

Privacy: the input log holds what is typed (the character's name, chat). **If the game asks for a PIC or any password,
say so first**; the segment is stopped and started again around it.

## Segment 0: check (1 minute, before segment 1)

- **Starts:** the owner at character select on :9. **Ends:** a minute later.
- **Check:** the video shows the game, the input log has the owner's moves, the decoded packets show `character_list`
  with the right time. Only then segment 1.

## Segment 1: create the character

- **Starts:** character select, before "Create". **Ends:** the new character standing in its first map (set_field
  received).
- **Plan:** choose a name; roll/set the stats to 12 DEX, 5 STR; create; select it; enter the game.
- **To learn:** the create flow's messages (name check and its answer, the create request with the stats, the new
  character in the list); whether each stat roll is a server message or only the final stats go out (and how many
  rolls it took); select_character -> channel_enter -> set_field; where each click lands and the time between steps.
- **Done 2026-11-27 13:34:45-13:35:16, packets only** (played before the screen and input recording started):
  `captures/level15/seg1-20261127-133445/` (packets-decoded.jsonl, markers.jsonl, the character select after).
  What the packets say, in order:

  | Time | Message | What |
  |---|---|---|
  | 13:34:45.520 | S 0xf `character_list` | character select, no character yet |
  | 13:34:47.430 | C 0xa8 `01 00 2e` -> S 0x5f5 `00 01` | not named yet; 2 s after the list, likely "Create a character" |
  | (26 s) | nothing | look, name and the dice: all in the game itself |
  | 13:35:13.744 | C 0x81 name -> S 0x13 name + `00` | the name check; `00` = free |
  | 13:35:16.063 | C 0x8a | create: name; then u32 STR 5, DEX 12, INT 4, LUK 4 (the final roll only); the look: hair 31050, face 21001, top 1040002, bottom 1061002, shoes 1072000, weapon 1322000 (ids to check against game_items) |
  | 13:35:16.196 | S 0x14 `00` + the character | created: Lv 1 Beginner, 5/12/4/4, HP 50, MP 5 |

- **Shown again with screen and input, 13:40:02-13:40:25** (a throwaway character; `captures/level15/seg1b-20261127-133937/`).
  There are no dice: the screen opens with a random spread (this time STR 6, DEX 6, INT 5, LUK 8, 0 points) and each
  stat has ◄/► arrows; ◄ stops at 4 and frees a point, so extra clicks are harmless. The look was left as it came.

  | Time | Owner (display x,y; game window at 4,30) | Packets |
  |---|---|---|
  | 13:40:02.593 | click "Create a character" (1036,315) | C 0xa8 `01 00 2e` +90 ms, S 0x5f5 `00 01` |
  | 13:40:05.3-09.5 | LUK ◄ x6 (891,465), INT ◄ x5 (894,442), DEX ◄ x6 (894,423): all to 4 | none |
  | 13:40:10.8-11.5 | STR ◄ x5 (896,402): 4/4/4/4, 9 points | none |
  | 13:40:12.7-14.7 | DEX ► x10 (937,418): DEX 12, 1 point left (2 clicks did nothing: a cap at 12, or too fast) | none |
  | 13:40:15.4 | STR ► x1 (941,399): 5/12/4/4, 0 points | none |
  | 13:40:17.8-22.6 | click the name box (926,328), type 15 letters; the box keeps the first 12 | none |
  | 13:40:23.758 | click OK (894,580) (no CHECK click: OK checks the name) | C 0x81 name +91 ms, S 0x13 `00` free |
  | 13:40:25.166 | click OK in the "are you sure" box (665,433) | C 0x8a create +67 ms, S 0x14 `00` created |

  Clicks on one arrow come 100-200 ms apart (held 55-100 ms); 23 s from Create to created.

  **To reproduce it:** at character select (S 0xf), click Create (C 0xa8 confirms); click each ◄ until its number
  reads 4 (or 9 times: the most a stat can start at is 13); DEX ► until 12, STR ► once; read the panel for 5/12/4/4
  and 0 points; click the name box, type a name of 12 letters or fewer, OK (S 0x13 `00` = free, else another name);
  OK in the box (S 0x14 `00` = created, its record holds the stats). Segment 1 (13:34:45) took the same path:
  C 0xa8 at 13:34:47.4, C 0x81 at 13:35:13.7, C 0x8a at 13:35:16.1.
- **Reproduced by automation, 13:47:50-13:48:08** (owner: "Yes, try it"): `new-to-fm/create_character.py <name>` on :9,
  recorded as `captures/level15/seg1c-20261127-134743/`. The runner's person-paced clicks and typing; each screen
  checked against the owner's video first; the stats counted on the points counter (a press that changes it moved a
  point; 9 freed, DEX +8, STR +1). Same messages as the owner's: C 0xa8/S 0x5f5, C 0x81/S 0x13 `00`, C 0x8a with
  5/12/4/4, S 0x14 `00`; 21 s (the owner 23 s); 31 clicks (the owner 70, clicking past the floor) and 259 pointer
  moves (the owner ~1,100: the owner's cursor never rests). Three characters on the account now (two throwaways), and the
  Create sign looks greyed: likely no free slot.

## Segment 2: all the Maple Island quests

- **Starts:** the first map. **Ends:** no Maple Island quest left to take or hand in.
- **The quests** (the owner's list; meowdb.com/msclassic/quest-tracker/<id>):

  | Id | Quest | From -> to | Needs | Do | Reward |
  |---|---|---|---|---|---|
  | 1007 | Letter for Lucas (1 of 2; then 1008 Lucas's Reply) | Maria, A Split Road (NPC 10) -> Lucas, Amherst (NPC 17, map 1010) | Lv 2, Beginner | carry Maria's Letter (item 439); Lucas's Letter (440) comes with it | none listed |
  | 1009 | Mai's Training (then 1010 Mai's Final Training) | Mai, A Split Road (NPC 11), and back | Lv 3, 1006 Sam's Suggestion done | kill 10 Blue Snail (mob 3), 10 Shroom (4), 5 Red Snail (5) | 80 EXP, 10 Egg (237) |
  | 1011 | Biggs's Collection of Items | Biggs, Southperry (NPC 12, map 60), and back | Lv 3 | 10 Blue Snail Shell (349, from mob 3), 1 Orange Mushroom Cap (356, mob 9) | 120 EXP, Fruit Knife (559) or Razor (558) |
  | 1012 | Pio's Collecting Recycled Goods | Pio, Amherst (NPC 18, map 1010), and back | Lv 5 | 2 Rusty Screw (441), 2 Old Wooden Board (442), from breaking the wooden boxes around town | 100 EXP, 150 mesos, The Green Relaxer (522) |
  | 1013 | Rain's Maple Quiz 1 (1 of 7; 1014-1019 follow) | Rain, Amherst (NPC 19, map 1010) | Lv 5 | answer the quiz (the key to hang on a ladder or rope: up) | 40 EXP |

  So the maps: A Split Road (Maria, Mai), Amherst (Lucas, Pio, Rain, the boxes), Southperry (Biggs, and the ship of
  segment 3), and the hunting maps between them for the snails, Shrooms and the Orange Mushroom. Each quest's id and
  NPC id should show up in `quest_action` and the NPC dialog messages: the first way to name them.
- **To learn:** NPC click -> dialog (the server's script message, the client's answer per Next/Yes/OK), quest accept
  and complete (`quest_action` C 0x153: quest and NPC ids), items and mesos given and taken, EXP and level-ups
  (`own_stat_changed` S 0x7e), AP spent at each level, portals (`enter_portal` C 0xd3 -> `set_field`), moves
  (`move` C 0xdb), mobs hit and killed, drops and pick-ups; the owner's quest order, route and dialog clicks.

- **2a, the set-up, 13:50:36-13:51:22** (owner: "first part is done. which is getting the set up to exactly what it
  needs to be. record it and code it"): `captures/level15/seg2a-setup-20261127-135032/`; the quests from 13:52:00 are
  `seg2b-*`. Coded as `new-to-fm/setup_character.py [--slot N]` (each click waits for the owner's screen around its point;
  `--selfcheck` passes on the recording; not run live yet: it needs a character's first login, e.g. a throwaway's).

  | Owner | Packets |
  |---|---|
  | character select: the character, "Select a character" | |
  | first-login box "Key bindings default": Classic Style (as it comes), CONFIRM | C 0x78, C 0x79 `select_character` |
  | the game: OK on the Maple Administrator's controls guide | S 0x5f2 `key_bindings` came with the map |
  | chat window minimised (-), quick slots hidden (the arrow at the end of the icon row) | |
  | MENU > GAME OPTION > Graphic: Graphic Quality "Very Low (Faster Performance)", CONFIRM | C 0x2e5 `63c4`: 6 options, 0x2b = 5, 0x2c-0x30 = 0 |
  | \\ (Key Bindings): Jump Alt -> Shift, Attack Ctrl -> C; CONFIRM | C 0x199 `ec69`: 4 keys: 0x1d Ctrl and 0x38 Alt cleared, 0x2a Shift = 5/0x35, 0x2e C = 5/0x34 |

- **2a tested live, 13:57-14:00** (owner: "now and you can click log out and then in character select do it"): MENU >
  LOGOUT > OK, then `setup_character.py --slot 2` on the throwaway's first login (`seg2a-auto-20261127-135731/`).
  The key map C 0x199 went out the same as the owner's (only its per-connection number differs). Learnt:
  the Classic/Modern box came only for the owner's first login (per account, it seems); Graphic Quality was Very Low
  already (the client's, not the character's), so no C 0x2e5; the chat window is the client's too, so the "-" opened it
  again: toggles now click only when the screen clearly matches the owner's (0.9). game_io/linux.py knows "backslash".

- **2c, the route, 14:02:13-14:03:14** (owner: "the goal is to get to the map i did. so you have to follow the route
  exactly. and there are some areas where you need precise jumps and arrow keys"): `seg2c-route-20261127-140121/`
  (from logging back in). Maps by `set_field`: 0 -> 10 -> 20 -> 30 -> 40, each left by its portal (Up, C 0xd3).
  Keys held (Right, Left, Up, Shift = jump): map 0: 7, map 10: 3, map 20: 5, map 30: 21 (two ropes/ladders, foothold
  65532-65534, and jumps between ledges up to y -925), then map 40. 61 s from the first key. Coded as
  `new-to-fm/replay_route.py` (`--show` prints the route): each map's keys at the owner's times after our own set field
  for it, our move messages checked against the owner's (stop at 40 px). Not run live yet.
- **2c tested live, 14:06-14:11** (owner: "Yes, test now"; `seg2c-auto-20261127-140627/`): throwaway slot 2 logged in
  on map 0, **ARRIVED on map 40 in 65.8 s**, at the owner's spot. What it took: (1) the login's spot varies (-189,
  then -94): a walk to the owner's start x first; (2) standing and landing send no move message, and a jump's message
  gives where the jump began: positions are compared on the ground only, from the first key on; (3) by time alone map 0
  was 26 px behind at the first jump and the second hit a ledge's wall: now each ground move message moves the timing
  to when the owner was at that x and height (slopes allowed), so jumps go where the owner jumped. The timing moved by
  11-76 ms a map. The controls guide shows at every login: closed first (OK).

- **2e, 14:11:54-14:35:23: all the Maple Island quests, level 9, and the ship to Lith Harbor** (owner: "i did alot
  in this part. all the quests, getting to level 9 and getting to lith harbor"; so segment 3 is inside it):
  `seg2e-20261127-141154/`. Maps by set_field: 0, 41, 42, 50, 1000, 1010, 1000, 50, 1000, 1010, 1000, 50, 60, 50,
  1000, 1003, 1000, 50, 60, 10000000 (and set fields of 22-34 bytes not read yet). Split by the owner into three
  logics, each analysed on its own: (1) the quest path and the level each step needs; (2) attacking mobs when they
  are close and picking up the drops; (3) SP, AP to DEX, healing when HP is low, potions in the quick slot.
  Segment 4 (to level 10) recording from 14:35:24 (`seg4-*`).

  The three logics, in full in `new-to-fm/docs/` (logic1-quests.md, logic2-fight.md, logic3-upkeep.md):
  1. **Quests:** 1006 (NPC 9, map 40) -> maps 41, 42 -> A Split Road (50): 1007 from Maria, 1006 in, 1009 from Mai ->
     Amherst (1010): 1007 in to Lucas, 1008 -> back to Maria: 1008 in -> Amherst: Rain's quiz 1013-1019, Pio's 1012 ->
     Mai: 1009 in, 1010, trained, 1010 in at level 8 -> Southperry (60): Biggs's 1011 -> Shanks: 150 mesos, the ship
     -> Lith Harbor (10000000) at level 9. C 0x153 quest_action = action (1 accept, 2 complete, 7 follow-up), quest,
     NPC, our x,y; S 0x2dc answers. Shanks: C 0xf4 talk, S 0x55b text, C 0xf5 answers. The owner double-clicks the
     NPC, then Accept/Complete. The plan as data: `new-to-fm/docs/maple_island_quests.json` (37 steps, 20 map visits).
     The short set fields (22-34 bytes) are not map changes; the login's long one reads as map 0 by
     packet_shop.map_id where the minimap says 40 (replay_route.py's "map 0" is that login map).
  2. **Fighting and pick-up:** C 0xe1 attack (hits, facing, our x,y, mob id, damage, mob x,y); mobs S 0x3c4/0x3d0 in,
     C 0x2fc their moves, S 0x3ee HP %, S 0x3cf gone (1 killed); drops S 0x46c / S 0x46f (2 = ours), C 0x329 pick-up
     after Z. The owner walks to a mob, attacks it at the same height from 36-85 px (median 65) holding C (~0.75 s a
     hit, ~3 hits a kill), then picks up the drop ~2 s later within 105 px (Z ~2.7 times). `new-to-fm/mob_packets.py` (parsers,
     selfcheck), `new-acc-to-fm/fight_loop.py --show` (the rules: 71% the owner's choice at each moment).
  3. **SP, AP, healing:** each level-up: `s`, DEX's up arrow, 5, OK (C 0x13b: DEX +5); then `k`, one SP (C 0x13d):
     Nimble Feet 1002 at levels 2-4, Recovery 1001 at 5-7, Three Snails 1000 at 8-9. Healing: the Egg (2010002, +60
     HP) on key `1`, at about 30% HP (C 0x110 item use). Quick slots are key bindings (C 0x199): Nimble Feet on Ctrl,
     the Egg on 1, Recovery on `. `new-to-fm/stat_packets.py` (S 0x7e decoded for every kind seen; selfcheck),
     `new-acc-to-fm/upkeep.py --show` (matches all 8 level-ups).
  Not done: a live loop for fighting/looting, live pressing for upkeep, mob names (the mob's type isn't in plain).

## Building the Maple Island run (from 14:48, on throwaway slot 2, map 40)

`new-to-fm/maple_island.py fight` (live), `new-to-fm/terrain.py` (map file: platforms, ladders, quickest path), `new-acc-to-fm/fight_review.py`
(the owner's numbers next to ours for any stretch). What each round found, by the packets and the video:
- packets alone are ~1 s stale for mobs (a mob's move every ~1.1 s) -> the screen near us: our name tag, snail pictures
  (learnt from our own hits) and the teal shell by colour (found half hidden behind our legs); a dropped shell looks like
  a snail (left out by the drops' exact places); a dying snail too (left out 0.8 s where it died); the minimap hid us
  (hidden with M); a spot missed twice is ignored 20 s;
- facing from the game (the swing's own byte 18, the move fragment), never assumed; a turn pressed during a swing is
  ignored by the game (no turns or presses until the swing ends);
- **a held key sends no repeats through our input, so the game swings once per press** (one swing in 8.8 s held): attack
  is a tap every 0.1 s while a snail is in reach (a swing each 0.8 s);
- start at 65 px (a snail needs 2 hits, 111 of 115; knockback ~27 px; it touches at ~28 px), keep on to 85 px; walking
  to a snail stops at 100 px and lets it come;
- steps up: a running jump, a run-up after two failures; a ladder whose foot is above the floor: jump onto it;
  never fight on a ladder; pick-ups walk to within 12 px, then Z.
Results (5-min runs): swings that hit 93% (several 3-min runs 100%), drops picked up 93-100%, hits taken 0.25-0.53 a
kill (the owner 0.22), kills 6-9 a minute (the owner 5). Throwaway now level 6.
Then (17:22-17:42): the loop decodes only the messages it uses and sleeps 10 ms (was ~6 looks a second, now ~10); walking
to a snail stops at 140 px; attack presses queue only in a swing's last part (0.5 s on). Last runs: swings 87%, hits taken
0.33-0.47 a kill, drops 93-100%, ~9 kills a minute. The owner over all of 2e (fight_review on seg2e): swings 79%, hits
taken 0.51 a kill, drops 99%, 4.1 kills a minute (0.22 a kill was only the first snail stretch, 14:13-14:17).
Then 2-minute rounds (owner: "iterate in shorter intervals like 2min"; 17:58-18:38): another player's mobs move by S 0x3d7
(read now: before, they stood still at their spawn for us and we chased them); one target kept until gone or another is
under 60% of the time away; a target the screen doesn't show where it should be is a ghost (skipped 15 s); a colour-only
detection on a drop is a shell, a picture match is a snail; jumps from the game's physics (555 px/s, 2000 px/s2, reach
~61 px for a 60 px step), take-off 12 px from a step's foot or an edge, never anywhere else; wait before jumping onto a
mob; no step from the wrong platform; no blocking walks; a killed mob's body is left out where our hit found it
(exact). Ladders caught within 15 px. Rounds: hits taken 0.17-0.24 a kill, swings hitting 89-94%, drops 91-100%, kill to
the next mob's first hit 3.2-4.6 s (the owner 5.4 s; longer when another player clears the map).
Packets vs screen near us (logs/island-look-*.jsonl, 1,816 looks): a mob's packet place is off by 22 px (median), 61 px
(p90), and a third of what the screen sees has no packet place within 120 px: contact is ~28 px, so the screen still
decides the last 100 px; everything else (targets, paths, map, hits, kills, drops, facing, stats) is packets.

## The pivot: to the Free Market (owner, 2026-11-27 19:21: "instead of get to level 15, the target is just get to fm")

Recorded 19:21:25-19:27:10 (`captures/level15/segfm-20261127-192125/`: screen, input, markers, packets-decoded),
the throwaway (level 7) from Snail Hunting Ground I; 5 min 32 s to the FM. Map by map (set_field; the portal by C 0xd3
with its name and our place when Up was pressed):

| Time | Map | Left by |
|---|---|---|
| 19:21:25 | 40 Snail Hunting Ground I | east00 at (2683, 395) |
| 19:21:49 | 41 Snail Hunting Ground II | east00 at (2784, 395) |
| 19:22:10 | 42 Snail Hunting Ground III | east00 at (2768, -685) |
| 19:22:36 | 50 A Split Road | east01 at (3042, 365) |
| 19:23:02 | 60 Southperry | Shanks: C 0xf4 talk -> S 0x55b "For 150 Mesos..." -> C 0xf5 Yes -> Next x2 (3 clicks) |
| 19:23:30 | 10000000 Lith Harbor | east00 at (5241, 587) |
| 19:24:08 | 10000010 | east00 at (2445, 395) |
| 19:24:30 | 10000011 | east00 at (2160, 215) |
| 19:24:49 | 10000012 | east00 at (1310, 395) |
| 19:25:00 | 10000013 | east00 at (985, 335) |
| 19:25:12 | 10000020 | east00 at (3181, 335) |
| 19:25:45 | 10001030 | east00 at (1497, -145) |
| 19:26:11 | 10001020 | **died** at 19:26:33 ("You have died." C 0x1e4 u32 1), REVIVE IN TOWN clicked at (639, 451): C 0xd3 with no portal name (byte 1 after the header: 01) |
| 19:26:35 | 10001000 (the town) | in00 at (3028, 334) |
| 19:26:48 | 10001040 | walked right, Up at the FM's door: **C 0x14c "market008"** (not C 0xd3) |
| 19:26:57 | **80002000, the Free Market entrance** | |

Keys: arrows, Shift (jump), Up at portals; 5 clicks (3 for Shanks, 1 revive, 1 at the start). To code it: the route by
replay_route.py-style legs, or the terrain planner to each map's portal (packets give the portal names and spots), Shanks's
dialog by its messages, the FM door by C 0x14c's portal "market008". The death is **on purpose** (owner, 19:28: "On purpose"):
dying on 10001020 and REVIVE IN TOWN is the route's shortcut to the town (10001000), so the automation does it too.

### End to end: `new-to-fm/new_to_fm.py` (owner, 2026-11-27 21:1x: "consolidate the entire flow. from character creation to in fm")

    DISPLAY=:9 MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-to-fm/new_to_fm.py NAME [--slot 1] [--from fm]

Stages, each its own tool; any stop stops it all, `--from` starts again there: **create** (create_character.py: 12/5/4/4,
the name) -> **setup** (setup_character.py --slot N: log in, first-login set-up) -> **route** (replay_route.py: maps 0 -> 40)
-> **fm** (maple_island.py to-fm: snails to 150 mesos, level-ups' AP to max HP, Shanks, the owner's ledges map by map,
the death on 10001020, the town, the FM's door; exit 0 only in the FM). Throwaway 3 reached the FM at 21:04 this way
(from map 40, over several restarts while fixing).

What the 20:30-21:20 runs taught (all in maple_island.py / new-to-fm/terrain.py):
- **Portals:** Up is *tapped* (~every 0.1 s) from 60 px out while still walking in; a held Up is one press here (XTest
  sends no repeats), so a held Up from 60 px out walked over 10000012's portal.
- **One walk per map:** the owner's ledges are via points of ONE planned walk to the portal (no stop at each ledge);
  a stop at every ledge, then a back-up for the next jump's run-up, was the "weird jump back" near portals. A
  sideways jump backs up for a run-up only if we haven't been running toward it ~0.3 s (it used the distance since the
  last stop or re-plan). Right after a portal there's no position yet: it waits for one before choosing ledges (without,
  it skipped the owner's ledges and went up 10000020's upper ledges).
- **Planner fixes:** a fall must land lower (a same-height gap, 10000020's 37 -> 18, is a running jump, not a walk off);
  drops (Down + jump) were never planned (the "below" search found the platform itself) and now are, every 40 px
  (Lith Harbor: 19 -> 30, the owner's way); a ladder's foot up to 60 px above the floor is jumped onto, as a last resort
  (10000012's bottom at x 539, the owner's recovery `segfm-recover12-*`); **rope hops**: a running jump onto a rope in a gap
  with Up held, then arrow + jump off it (10000020: 35 -> 33 by the rope at -270, 33 -> 34 by the one at -3, as the owner).
- **Keys:** a run killed mid-hold left Right down in the X server (Left then did nothing); the runner lets go of every key
  at start and on SIGTERM.
- **Rest:** to full HP only in Southperry/Lith Harbor (not on the way, not in the last town: no mobs from there).
Not yet run live: drops, rope hops, the one-walk portal approach, AP to HP (HP's max button (760, 373) from a screenshot).
**FastandFouri, Lith Harbor -> FM, 21:19:18-21:23:11 (3 min 53 s, one run, no restarts; the owner 3 min 27 s;
`segfm-auto-ff-*`):** the one-walk approach and Up taps took every portal at once; 10000020's first rope hop (35 -> 33)
landed; misses: (1) 10000012 2 -> 5 and 10000020 24 -> 35 both came with a mob's hit at the take-off (S 0x7e HP down):
a jump pressed in a hit's stun is ignored (walked off the end into the bottom: recovered by the ladder in 10 s), and the
place guessed on through the knockback jumped 67 px early -> the guess now pauses 0.4 s after a hit, and a jump still on
its take-off ledge is pressed again; (2) the second rope (33 -> 34) was caught low (y 186, under 34's top) and the jump
off fell onto 27 -> up the rope to 50 px over the landing first (owner: "the second rope you should go a little higher then
jump"); (3) a hop counted as done on a guessed place over the far ledge while still on the rope (a 4 s stall) -> done only
standing on it. The login message's map: at 242 on a new character, 247 on FastandFouri (both read, the real map kept).

## Segment 3: to Victoria Island

- **Starts:** Maple Island done. **Ends:** standing in Victoria Island's first map (set_field of the harbour).
- **To learn:** the ship NPC's dialog, the fare (mesos message), the trip's map changes.

## Segment 4: train to level 10

- **Starts:** arrival on Victoria Island. **Ends:** the level-up to 10.
- **To learn:** the route to the training map(s); mobs appearing, hit and dying (attack messages with target and
  damage), EXP per kill, drops and pick-ups, potions used, AP spent; the attack and movement key rhythm (held or tapped,
  time between attacks); kills per minute.

## Segment 5: Bowman

- **Starts:** level 10. **Ends:** the job is Bowman (the job change in the stats message).
- **To learn:** the way to the Bowman instructor (portals, maps), the advancement dialog, the job change message and
  SP given, any item given, skill points spent, equipping the bow.

## Segment 6: train to level 15

- **Starts:** right after the job change. **Ends:** the level-up to 15.
- **To learn:** the Bowman attacks (ranged attack messages, skill ids, arrows used), buying arrows and potions (shop
  messages we already decode), SP and AP per level, the maps chosen.

## In every segment

- `own_stat_changed` (level, EXP, HP/MP, AP/SP, mesos, job), `set_field` (map), the game's own input reports (keys held
  per 30 ms with each move, the 10-second counts, the key fingerprint; client-server
  `docs/reference/input-reporting.md`) and the analytics stream (every mouse and key event as the game saw it): what
  Nexon sees of a person, to compare with our automation later.
- After each segment: the messages in order next to the owner's actions (same clock), the unknown messages around each
  action named where we can, and the steps an automation would take.
