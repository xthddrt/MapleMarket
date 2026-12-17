# After a game update (patch): the checklist

What to do, in order, when Nexon updates MapleStory, so that MapleMarket and client-server keep working. Written from
the two updates done so far: 2026-11-18 (build `0x6AFD0604`) and 2026-11-24 (build `0x6B04BC71`). client-server's own
part is [client-server docs/guides/PATCH-UPDATE.md](https://github.com/xthddrt/client-server/blob/main/docs/guides/PATCH-UPDATE.md);
the steps below say when to run it.

**All of it without asking** (owner, 2026-12-17: "after every patch everything goes back to OCR logic ... you should directly
just fix everything and when it looks good, restart with the packet data. then monitor to see its working fine then done. and
push and merge and save all the work as you do this patch update process ... it should be automatic to the point where I don't
need to prompt you at all"). One session does the numbers (linux-home-2's `NAME-NA`, told by `patch_check.py`); the rest is in
its hands until it is done:

1. Steps 1-4: the new numbers, checked on real shops, their test; pushed to main as soon as step 3 holds for the scrapers'
   messages (the traders' rarer ones can follow in a second push).
2. Step 5: its own PC's displays restarted and watched (`linux/patch_restart.sh N`); every other PC's session told that main
   has the numbers.
3. "What else broke" below, looked at on the first rooms, fixed, pushed.
4. Steps 6-9 and the row in "Done so far". Then the owner told, in plain words: what changed, what is seen working, what not.

**Short rounds** (owner, 2026-12-17: "you don't need that long to know if somethings wrong. i want shorter faster iterations
until the entire workflow is working fully for a new patch"): start on the shops there are after 5 minutes, not on a full
recording. Change, push, restart one scraper, look for 5 minutes, fix, again; the other displays once that one is right. A
trader waits 15 minutes for its store at most. The rounds go on until each of these was seen on the new build: a scraper's
rooms and shops from packets, each shop opened once, a fast buy, a store set up with every row matched, a relist, a storage
visit, our mesos after a buy.

Stop and ask only for what only the owner can do (a sign-in, a password), or before a change of their own rules or numbers.

### What else broke, the last times

| Update | Broke | Fixed by | Look at it now |
|---|---|---|---|
| 12-09 | every sign drawn 6 px further right of its coins: yellow booths opened twice, clicks on nothing at the left edge | 566ced4, the coin-relative numbers in room_crawler.py | the same shop opened twice, "nothing opened" clicks in the first crawl logs; measure the slot icons against the coins |
| 12-09 | the traders' learned room views 6 px off: fast buys missed and read the whole room | every old entry of their `room_views.json` moved by hand once | a room learned after the update against its old entry on a scraper: all moved by one amount = move the traders' old ones |
| 12-09 | a star or bullet set's row in our own store not matched | e22bc01 | the traders' first store: every row matched |
| 12-09 | the launcher shows UPDATE in PLAY's place; restarts in the middle of its download | 5acd0c8, 7286534 (done for good) | the download moving in the log |
| 12-09 | a new kind of booth (Holiday permit, red) not found on screen; seen only 3 days later | 149058a, a coin template of its own | permits in the sign messages that no template knows |
| 12-09 | 884 new items missing on a trader for 6 days | 34c56a0 (done for good: rebuilt by each runner) | `game_items` count the same on every display |
| 12-09 | storage, NPC shop, our mesos: placed by their run only, checked hours later when first used | 12a202a, 89158d1 | the traders' first storage visit, NPC sale, buy and store put |
| 11-24 | the set's start time: the old build ran past midnight | cd42367 | `from_ns` = the end of the last old-build session |
| 12-17 | nothing was renumbered; but buying stood still after the game was back: the pricing feed's age is the newest SALE seen, and after 4.5 hours of maintenance every shop was new | buyer.py feed_age: since the prices were last worked out, not since the newest sale (decision 280) | `feed_stale` on the traders, the server's refresh journal "0 new sales" |
| 12-17 | `linux/patch_restart.sh` waited for a trader's store that had gone with the maintenance | a sign-in after the store's opening counts as its close | - |

Before trusting anything client-server reports about the new build, do its part too (step 8).

## 0. How an update shows

- The launcher updates the game at PLAY (`account fix: the launcher is updating the game (2%)`, then `PLAY again`).
  `MapleStory.exe`, the DLLs beside it and every file under `Data/` get new file times
  (`~/.wine-nexon/drive_c/Nexon/Library/maplestorycw/appdata/`).
- At login the runner raises the alert `packet_numbers`: `the game's build 0x... isn't in packet_numbers.py ...:
  shops, rooms and channels are read from the screen`. That is the fallback working, not a failure.
- Right after the update's maintenance the Free Market is nearly empty: every shop closed. Rooms read `no other player
  on the minimap: an empty room` and `Found 0 shops` for a while; shops come back as sellers reopen (2026-11-24: ch1
  room 6 had 20 signs within minutes, ch20 had none). If you doubt the screen, count the shop signs in the recording
  (step 3's `user_enter_field` usually keeps its number).
- MapleMarket's own proxy keeps **no** messages while the build is unknown, so everything below works on
  client-server's recording (`~/client-server/captures/sandbox-<display>-<time>.jsonl`), which records every byte.

- **The PC's Claude hears of it by itself** (owner, 2026-12-17: "yes build it"): `patch_check.py` starts when the launcher has
  replaced a display's game file (after a maintenance with an update, not in between) and, for a version that
  `packet_numbers.py` doesn't know, here or on GitHub, types one message 5 minutes after the first alert into the session without the desktop app (`NAME-NA`, linux/claude_session.sh). On linux-home-2; one PC is enough,
  the others take the numbers from GitHub. `patch_check.py --install` / `--uninstall` / `--status`.

## 1. Two recordings

- **BEFORE:** the last client-server recording of the old build that has game messages. A short launcher-only one has
  none (`zcat X.jsonl.gz | grep -c '"kind":"message"'`; 2026-11-24's `sandbox-5-20261123-160835` had 0). The first
  ~150,000 message lines of a full run are enough; `.gz` is read directly, but a slice is faster:
  `zcat BEFORE.jsonl.gz | grep '"kind":"message"' | head -n 150000 > before.jsonl`.
- **AFTER:** today's recording, once the screen crawl has **opened at least 10 shops** (the shop messages are only
  checked on real visits): `grep -c '"opcode":"0x181"' AFTER.jsonl` counts the client's visits and leaves.
  Copy it with the recording's own name kept (the remap's `--renumbering` file records the source names).

## 2. Remap: every message's old -> new number

    .venv/bin/python tools/remap_packets.py before.jsonl -- AFTER.jsonl \
        --md tools/packet_numbers_<date>.md \
        --renumbering ~/client-server/traffic/renumbering/<date>.json \
        --from <end of the last old-build session> --build 0x<new build> \
        [--confirm S:0xOLD=0xNEW:"why" ...]

- `--from` is when the new numbering starts for recordings that don't name their build (client-server's): the end of the
  last session that ran the old build, not the update day's midnight. 2026-11-24: the old build ran until 01:32:47 (a
  session started the evening before), so `2026-11-24T01:33:00-06:00`; with 00:00 its last 90 minutes, exit reports
  included, were read with the new numbers. The same time goes in the new set's `from_ns` (step 4).
- The first table is the shift per run (2026-11-24: `S 0x0..0x398 +0`, `S 0x44e..0x62c -1`, `C 0x70..0x2d8 +0`,
  `C 0x406..0x429 -1`); the rest says how each message was placed: `matched` (by content) or `run ...` (by its
  neighbours only). **A message placed by its run only is a guess until step 3 checks its body.**
- A message absent from BEFORE isn't placed even inside a run (2026-11-24: `npc_control`, sent only when this client
  becomes an NPC's controller). client-server's `analysis/decode-check.py` (its guide, step 2) lists them; when a parser
  reads the new body whole, place it with `--confirm` and its reason, and run the remap again.
- A message whose old number no recording has (2026-11-24: `C 0x324`, the NPC controller's action) stays unplaced:
  don't guess it.

## 3. Check every message MapleMarket reads, on real bodies

The numbers in `packet_numbers.py`'s sets, and how each was checked on 2026-11-24:

| Message | Check |
|---|---|
| S `set_field` | `packet_shop.map_id` / `channel_of` of every map load equal the crawl log's room and channel |
| S `user_enter_field` | `parse_shop` reads shop signs (title, permit, position) |
| S `user_leave_field` | `tools/check_shop_layout.py`: an owner leaving is found by the character id |
| S `change_channel_refused` | rare: placed by its run until one is seen |
| S `shop_header` | action 2 on a visit (`parse_header`: title, seller), action 3 the server's close after the client's leave |
| S `shop_item_list` | follows each header; `parse_items` reads to the end |
| S `opcode_table` | the client's numbers decode at all (client-server's recording names them) |
| C `enter_portal` | sent at each portal |
| C `mini_room_action` | action 2 + the shop's object id at byte 6 on a visit, action 3 on a leave |

Then the two whole-recording checks (with the new set added on a branch first, step 4):

    .venv/bin/python tools/check_shop_layout.py AFTER.jsonl          # every list, sign and leave with the set's layout
    .venv/bin/python tools/check_packet_shops.py AFTER.jsonl         # every shop the screen opened vs what was saved

`check_packet_shops` must show the same price, quantity, bundle size and sold for every slot (2026-11-24: 355 of 355).
An item id may differ only where two items share one name on the screen (Green Bennis Chainmail 1041040 / 1040033).

**A number can change meaning between builds** (2026-11-24: `0x578` was the header and is now the item list). That is
safe: the Feed routes each message by name through its own connection's set, and `parse_header` also wants action 2 and
room kind 3. But a test that writes bodies with an old set's numbers at today's time reads them by the new set: such
a test pins its Feed (`feed.numbers = packet_numbers.for_build(0x6AFD0604)`), as `tests/test_packet_shop.py` does.

## 4. Add the set and its test

- `packet_numbers.py`: a new first entry in `SETS`: `name` (the date), `builds` (the new PE stamp:
  `packet_numbers.game_build()`), `from_ns` (the `--from` time of step 2, for recordings without a build record), the
  numbers, `client_table_base`, `layout` (unchanged unless `check_shop_layout.py` says otherwise).
- `tests/test_opcodes_<date>.py` and `tests/fixtures/opcodes_<date>.json`: one recorded visit (the room's set field, the
  owner's sign, the client's visit, header, list, the server's close, the client's leave), read by the parsers and the
  Feed. Copy `tests/test_opcodes_20261209.py`.
- `tests/test_packet_numbers.py`: its list of every set's shop header numbers.
- new-to-fm's island numbers (mobs, drops, swings, pick-ups, AP, Shanks) in the same set: `new-to-fm/README.md`, "After
  a game update" (a new-to-fm run records what's needed by itself, `new-to-fm/place_numbers.py` places them), and
  `tests/test_island_numbers.py`.
- Run the tests for what changed: the ones above and those that import the changed modules, one by one, not the whole
  suite (CLAUDE.md, owner 2026-12-10). **Never** `*_live.py` while a runner is up: one killed the live game on 2026-11-23.

## 5. Restart, and see the packet path come back

The proxy and the runner load `packet_numbers.py` once, at start. For each display that is on, once main has the numbers:

    linux/patch_restart.sh N          # scrapers at once, one after the other; a trader when its store closes by itself
    linux/patch_restart.sh N --check  # only the look: build known, messages kept, shops read from packets

It stops the runner; the keeper starts it again, and `linux/pull_main.sh` pulls main and starts the sandbox anew. Exit 0: the
display reads by the new numbers. Displays that rest take them at their next start. By hand, on a PC without keepers: stop the
runner (tools/stop_runner.py), `linux/sandbox.sh --stop`, start it as always.

- The new proxy recording starts with `{"kind": "build", ..., "known": true, "numbers": "<date>"}`
  (`captures/packets/proxy-<time>.jsonl`).
- One more `packet_numbers` alert at the first login is expected: the Feed's first look at the recording from before the
  restart. Then the crawl log says `the room from the server's list: N shops`, `(the server's map confirms room N)` and
  `(server data)` on every shop.
- On a new VPN exit the owner signs in first (linux/RUN_ON_OWN_DISPLAY.md); restarting the sandbox keeps the exit.
- `tools/runner_status.sh` says SCRAPING in a second.

## 6. The game's item data

Every file under `Data/` is replaced. Rebuild `game_items` into a copy first and compare, then for real:

    .venv/bin/python build_game_items.py --db /tmp/gi_new.db     # compare its game_items with market.db's
    .venv/bin/python build_game_items.py
    .venv/bin/python tools/check_stack_limits.py

2026-11-24: 7,581 items before and after; 14 Use items gained `timeLimited`.

## 7. The screen path

It carried the scrape through the update, so it is checked by step 3's `check_packet_shops` (`titles read exactly`, the
slots). If names stop reading exactly after an update (a font or UI change), relearn the font (MAC_PORT.md,
`tools/learn_mac_font.py` on a Mac; the same idea for the Linux templates) before anything else.

## 8. client-server

Run its guide ([docs/guides/PATCH-UPDATE.md](https://github.com/xthddrt/client-server/blob/main/docs/guides/PATCH-UPDATE.md)):
the renumbering from step 2, `analysis/decode-check.py` on BEFORE and AFTER, the new build's profile
(`analysis/derive-profile.py`), the TLS checks and the key readers.

Each renumbering file maps one update back to the one before, so none may be missing (2026-12-09's was written on 2026-12-17, from
`tools/packet_numbers_2026-12-09.md`). An update that moved no number gets none: a number a file doesn't list has no name.
Still open there since 12-09: its parser stops early on `user_enter_field` (the MapleMarket one reads it) and that build's
profile was never derived.

## 9. Commit, push, and the other PCs

- Commit MapleMarket (`packet_numbers.py`, the test and fixture, `tools/packet_numbers_<date>.md`, any test pins) and
  client-server (the renumbering file, the profile) and push both.
- Every other scraping PC (linux2's `:6`/`:7`, the Mac): `git pull` in both repos, then step 5 there. A PC that hasn't
  pulled keeps scraping from the screen and says so with the `packet_numbers` alert.

## Done so far

| Update | Build | Moved | Notes |
|---|---|---|---|
| 2026-11-18 | `0x6AFD0604` | most server numbers -1..-5 | `tools/packet_numbers_2026-11-18.md`, `tests/test_opcodes_20261118.py (removed 2026-12-03: a superseded build; git history)`; the proxy then recorded nothing and the runner took a login with no map every 11 s, which is why the build check exists |
| 2026-11-24 | `0x6B04BC71` | `S 0x44e..0x62c` -1 (shop header 0x578 -> 0x577, list 0x579 -> 0x578), the rest +0 | `tools/packet_numbers_2026-11-24.md`, `tests/test_opcodes_20261124.py` (removed 2026-12-10: a superseded build; git history); 13 shops checked by hand, then 49 by `check_packet_shops` |
| 2026-12-09 (Maplemas) | `0x6B18B39C` | `S 0xa9..0x188` -1, `0x190..0x239` -2 (set field 0x1a5 -> 0x1a3, signs 0x229 -> 0x227), `0x576..0x5f4` -10 (header 0x577 -> 0x56d, list 0x578 -> 0x56e); `C 0x161..0x1a5` -5 (shop action 0x181 -> 0x17c, buy/put 0x182 -> 0x17d); more runs in the .md | `tools/packet_numbers_2026-12-09.md`, `tests/test_opcodes_20261209.py` (with the store puts); found on WORK and HOME-2 alike; `check_packet_shops` 69/69 slots (WORK) and 52/52 (HOME-2), Brahma's 16 store puts decoded as listed. game_items 7,581 -> 8,463 (116 tradeable items new, Blazing Eyes / Frozen Eye moved to 1027096 / 1027097, 29 renamed, 3 Daydreams tradeable now). After a maintenance the FM is empty: the order runner's store waits for a "roomy" room (ROOMY_ONLY). new-to-fm's island numbers (2026-12-10, mini-8 :7, `new-to-fm/place_numbers.py`): `S 0x3c4..0x46f` -8, Shanks's dialog 0x55b -> 0x551, `C` mob moves and pick-ups -9, AP -4; `tests/test_island_numbers.py` |
| 2026-12-17 | `0x6B22F33C` | nothing: every message +0 (`S 0x0..0x5e8`, `C 0x70..0x419`) | the stamp added to 2026-12-09's set; `tools/packet_numbers_2026-12-17.md`; on :7 and :13's first 5 minutes 81 shops read whole and 403 of 403 slots as the screen read them; game back 11:41, on main 11:48, :7 reading by packets 11:50. game_items the same 8,463; signs, room views and permits as before |
