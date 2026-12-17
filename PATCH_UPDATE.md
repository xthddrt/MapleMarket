# After a game update (patch): the checklist

What to do, in order, when Nexon updates MapleStory, so that MapleMarket and client-server keep working. Written from
the two updates done so far: 2026-11-18 (build `0x6AFD0604`) and 2026-11-24 (build `0x6B04BC71`). client-server's own
part is [client-server docs/guides/PATCH-UPDATE.md](https://github.com/xthddrt/client-server/blob/main/docs/guides/PATCH-UPDATE.md);
the steps below say when to run it.

Nothing here is urgent: the scraper keeps working through an update by reading the screen. Do it the same day so the
faster packet path comes back, and before trusting anything client-server reports about the new build.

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

- **The PC's Claude hears of it by itself** (owner, 2026-12-17: "yes build it"): `patch_check.py` looks every 5 minutes for a
  game version that `packet_numbers.py` doesn't know, here or on GitHub, and 15 minutes after the first alert types one
  message into the session without the desktop app (`NAME-NA`, linux/claude_session.sh). On linux-home-2; one PC is enough,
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

The proxy and the runner load `packet_numbers.py` once, at start:

    .venv/bin/python tools/stop_runner.py
    DISPLAY=:5 linux/sandbox.sh --stop
    setsid nohup linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat \
        > logs/run_own_display.out 2>&1 < /dev/null & disown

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

**2026-12-09 was never done there** (found 2026-12-17): client-server has no `traffic/renumbering/2026-12-09.json`, so its names
are the 11-24 build's for every message that moved. Each file maps one update back to the one before: write that one first,
from `tools/packet_numbers_2026-12-09.md`, then the new one. `remap_packets.py` itself doesn't need it (it compares the
recordings' own numbers; only its `name` column comes from there).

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
