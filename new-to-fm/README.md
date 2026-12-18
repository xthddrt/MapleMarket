# New account to the Free Market (new-to-fm)

A brand-new character from character select to the Free Market (map 80002000) by itself: create it, set up its first
login, walk the tutorial, snails until 150 mesos, the ship to Victoria Island and on to the FM door. Built from the
owner's own play on 2026-11-27 (the full story: `docs/LEVEL15_RECORDING.md`); this folder is only what
running it needs. Nothing outside git: the recordings it was built from are cut down to `data/`.

## What is here

One folder for a new account to the FM (2026-12-03: `new-acc-to-fm/`, the first version built from the owner's recording,
was folded in; its code was older copies of the files here):
- `new_to_fm.py`: the whole run, in four stages: `create_character.py`, `setup_character.py`, `replay_route.py`, and
  `maple_island.py` (quests, fighting and looting, AP/SP and healing: logics 1-3). Also `terrain.py` (the map file's
  platforms and paths), `mob_packets.py` and `stat_packets.py` (the island's messages), `input_review.py` (how human
  the keys were), `data/` (the reference screens, route, ledges and templates).
- `to_character_select.py`: before it, the display's launcher to character select (the game's first download, PLAY,
  Login, the WINDIA tab, a channel), by the runner's own steps.
- `record_play.py`: records a person's play with every key and the packets (how the recording was made).
- `docs/`: the 11-27 recording and what it taught: `LEVEL15_RECORDING.md`, `logic1-quests.md`, `logic2-fight.md`,
  `logic3-upkeep.md`, `maple_island_quests.json`.

## Before (once)

- A Linux PC set up as [linux/NEW_PC_SETUP.md](../linux/NEW_PC_SETUP.md) parts 1-4 (to 4.5): the code (`requirements-linux.txt`
  in `.venv`), the game in the display's Wine prefix, `config.local.json` (its `wine_prefix` is where the map file is
  read), the display's Chrome signed in.
- This repo's main from this folder's commit on. `packet_numbers.py` there makes the display's packet recording keep the
  island's messages (mobs, drops, attacks, stats). A sandbox started before that pull must start again once:
  `DISPLAY=:9 linux/sandbox.sh --stop` (the next start of the display brings it back).
- No runner on that display while this runs.

## Run

Everything from **the display's own checkout** (its sandbox writes the game's messages to that checkout's
`captures/packets/`, which this reads). Display `:9` here; any free one of `:5`-`:19` works (each needs its own checkout, Wine prefix and Chrome folder).

1. The game on the display, to character select. The launcher signed in once by the owner (Google, and on a new account
   Nexon's create pages: `linux/NEW_PC_SETUP.md` 4.4), then `to_character_select.py` does the rest: the game's first
   download on a new display, PLAY, the sign-in Chrome and the launcher closed, Login, the WINDIA tab, a channel; it
   ends with `AT CHARACTER SELECT`. `new_to_fm.py` runs it first by itself (its `select` stage, 2026-12-06), so step 2
   alone does both; by itself:
   ```bash
   MM_DISPLAY=:9 systemd-run --user --scope --quiet --unit=mm9-tocs-$(date +%H%M%S) linux/own_display.sh .venv/bin/python new-to-fm/to_character_select.py
   ```
2. At character select:
   ```bash
   DISPLAY=:9 MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-to-fm/new_to_fm.py --slot 1
   ```
   No name: a random made-up two-word one (owner, 2026-12-05: "it always chooses a name for me and its a random one"),
   another if it's taken. A name of your own goes before `--slot`: 12 letters at most, no digits (owner, 2026-12-05); or
   `NAME1,NAME2,...`: a taken name is answered in place with the next (then made-up two-word ones). `--slot`: the character's place at character select (1 on a new account).
   It ends with `IN THE FREE MARKET`. Any stage that isn't where it should be stops everything (nothing more is
   pressed); `--from create|setup|route|fm` starts again at a stage. A character already in the game anywhere on the
   way: `--from fm`. The owner types any password or code.

| Stage | File | What |
|---|---|---|
| create | `create_character.py NAME` | 12 STR / 5 DEX / 4 / 4, the name (taken: the next, in place), OK; each screen checked against the owner's (`data/ref/create`) |
| setup | `setup_character.py --slot N` | log in (`data/ref/setup` 00, 01); the first-login set-up, each step read off the screen (OCR; a box by its own button) and checked after: the key layout box's CONFIRM, the controls guide's OK wherever it stands, chat minimized, quick slots hidden, graphics Very Low, Shift = jump, C = attack |
| route | `replay_route.py` | the tutorial maps 0 -> 40 by the owner's own keys (`data/route.json`) |
| fm | `maple_island.py to-fm` | snails to 150 mesos (mesos picked up only; level-ups: AP to HP, no SP), Shanks's ship (any AP left over goes to HP on arriving in a map; a rest to 70% HP (`REST_TOWN_UNTIL`, owner 2026-12-04: not full) only in Lith Harbor, and after a revive anywhere but Southperry: from there straight to Shanks), the owner's ledges to each portal (`data/owner_paths.json`), the planned death on 10001020, the town, the FM's door |

Under them: `terrain.py` (the game's map file: footholds, ladders, ropes, portals, and the path planner),
`mob_packets.py`, `stat_packets.py` (the messages; `python new-to-fm/mob_packets.py` and `stat_packets.py` check
themselves), and from the repo root `packet_shop`, `shop_reader`, `game_io`, `store`, `wz_reader`, `packet_numbers`.
`data/templates/`: the snails and two window title bars the screen is searched for. The fight learns the character's
name tag on its own (`data/templates/tag_<name>.png`, not in git). `MM_TRACE=1` logs every movement step.

The message numbers are the game build of 2026-11-24's: after a game update that renumbers them, nothing is recorded
for the new build and the route stage stops.

## From the runner: end to end

Owner, 2026-12-12: "can you automatically point it to new to fm logic if it doesn't see a character created? so i can just
say run scraper and it gets it done end to end". The runner (through the keeper, as for any display) does it all: the
launcher, the game's first download, the login to character select, and there, on an account with no character, this
run (`new_account.py`): `new_to_fm.py --slot 1 --from create`, its lines in the runner's crawl log as `new-to-fm: ...`,
then the runner's next turn scrapes from the FM. Only the owner's sign-ins come before it (Google, Nexon's pages).

- **When:** Select a character clicked for 45 s with nothing happening (an account with a character goes in at once), on a
  display that never had a character: no crawl log with a room read, no `logs/had_character` (written at every login
  that gets in), no `logs/new_to_fm.done` (written on reaching the FM).
- **Once:** a run that stopped (or was cut off) isn't started again by itself (`logs/new_to_fm.started` without `.done`):
  the runner waits, its log saying so every 5 min and an alert `new_to_fm_stopped`, while the game is left as it is.
  Look as below, then `--from STAGE` by hand; on reaching the FM it writes `logs/new_to_fm.done` and the waiting runner
  goes on. The keeper leaves a runner at this alone (`waits_on_purpose`: `new-to-fm: `).

## When a stage stops

Every stop presses nothing more, and the game stays where it was. From the log line:

- **create: `STR +8 didn't go in` or `the points left don't look like the 0 at the start`.** The stats are read from the
  points counter, not the numbers. Cancel on the creation screen (back to character select) and run `--from create`.
  On a slow PC two counter changes can fall between two looks; STR may count 7 of its 8 (it stops at the cap of 12
  anyway), and the 0-points check before OK is what proves 12/5/4/4.
- **setup: `STOPPED at '<step>': <what it read>`.** Each step from the key layout box on reads the screen and acts only
  when its setting isn't so already, so it can run again from any step, even one done: `DISPLAY=:N MM_NESTED=1
  .venv/bin/python new-to-fm/setup_character.py --slot 1 --from "<step>"`, then `new_to_fm.py NAME --from route`. The
  steps (`STEPS` in setup_character.py): `the character`, `Select a character`, `key layout box`, `controls guide`,
  `chat window`, `quick slots`, `graphics`, `key bindings` (the names of before 2026-12-03, such as `Graphic tab` or
  `Alt (Jump)`, start the step they're part of). A box that stands elsewhere than in the owner's recording is found by its
  own button (the controls guide stood 17 px higher on linux-B and 47 px on mini-4 :8: found by its END CHAT).
  `tests/test_setup_character.py` checks the reading on mini-4 :8's screens.
- **route: `off the owner's way` or `map N didn't come`.** Each map is tried again first: back to where it was entered
  and its keys again, up to `RETRIES` (2) times, and a portal's Up is held at least 0.25 s (the owner's 64 ms tap went
  unseen on a slow PC, work-1 :5 2026-12-03). Stopped all the same, new_to_fm runs the route again from the map it's on
  (`ROUTE_AGAIN`, 2), then once more after a client restart on the same exit, and only then stops for a look (owner,
  2026-12-17: "make the code smarter so it doesn't just stop for no reason"). By hand after that: `--from route` from the
  map it's on (0 to 30); from map 40 on, `--from fm`.
- **The VPN exit moved** (its address changed by itself; the game server then hears nothing): new_to_fm watches the
  display's tunnel. In fm it restarts the client on a new exit, logs back in and plays on, up to 3 times a run
  (`== fm: the VPN exit changed by itself ...`, `back in the game after the restart`). In create, setup and route it
  stops and says so: restart the client, then `--from` that stage.
- **A lossy VPN tunnel** (every Mysterium exit loses some packets, 2026-11-29) makes a dialog's server answer late.
  Setup's checks wait for each screen, so a late answer only slows a step down.
- **`stopped at STAGE for a look (exit N): the game is left as it is, the screen in logs/new_to_fm-STAGE-HHMMSS.png`.**
  The stage stopped on something it doesn't know (owner, 2026-12-10: "not just shutdown everything when you run into an
  unknown. you can just stop pass it to the claude, let them figure it out and save a restart"). Nothing is restarted:
  read the stage's last lines and the screenshot, put it right (a box to close, a number to place, below), and go on
  `--from STAGE`. If the game itself is gone (`Unable to connect to the game server`), restart the launcher and get back
  in first: `login.restart_client(why, log, fresh=True, new_exit=False, force=True)` then `login.ensure_in_game`, with
  the display's `DISPLAY`, `MM_NESTED=1`, `MM_SANDBOX` and `MM_CHROME_DIR`. Only an fm that gets nowhere for 5 min or
  whose server goes silent is still restarted by itself (up to 3 times), and a moved VPN exit, above.

## After a game update

The island's messages (mobs, drops, swings, pick-ups, AP, Shanks's dialog) are read by name from the game build's set in
`packet_numbers.py` (`island_numbers.py`: which names, `REQUIRED` and `OPTIONAL`). A new build moves their numbers; the
bodies keep their layouts. new_to_fm.py handles the rest:

1. **The run records everything.** While the game's build lacks any island number that can be placed
   (`island_numbers.missing`, of those with a shape in `data/island_shapes.json`), new_to_fm turns the proxy's
   `captures/packets/RECORD_ALL` on before each stage (every message of a new connection recorded; off at the run's end).
   Restart the client after it appears if the game was already connected (the proxy checks at each connection).
2. **fm stops at once and probes.** Lacking a required number, the fm stage prints `STOPPED: the game's build ... has no
   island numbers for ...` and, with RECORD_ALL on, first plays a 90 s probe on Snail Hunting Ground I (swings, steps,
   Z): the recording then holds mobs, drops, swings and pick-ups. It exits with 4 and the run stops (no restart).
3. **Place them:** `.venv/bin/python new-to-fm/place_numbers.py captures/packets/proxy-<that run>.jsonl`. Each name's
   body lengths are matched near its last number: `placed`, `unsure` (both shown) or `not seen`. It prints the lines for
   the new set. Check them against the shifts of `PATCH_UPDATE.md` step 2 (a run of numbers moves together; a lone odd
   shift wants a look at its bodies).
4. **Put them in** the build's set in `packet_numbers.py` (the same entry the shop's numbers are in) and run
   `tests/test_island_numbers.py`; then `new_to_fm.py --from fm`.
5. **The optional ones come later.** Shanks's dialog (`npc_talk`) and the level-up's `ap_up` only come where the run gets
   to them: without them the fm stage plays on (Shanks's box clicked on the screen, AP left for the server's word),
   RECORD_ALL catches them, and step 3 on that recording places them. `quest`, `sp_up`, `use_item` have no shape yet
   (no run met them since 11-24): the run does without them and doesn't record for them.
6. **Teach the shapes** from a finished run: `place_numbers.py --learn RECORDING` (lengths and counts only).

12-09's island numbers were placed this way on 12-10 (mini-8 :7): the server's 0x3c4..0x46f -8, Shanks 0x55b -> 0x551,
the client's mob moves and pick-ups -9, AP -4, the swing +0.

## How human the keys were

The fm stage presses keys a person's way (owner, 2026-12-03: "i want humanized inputs ... twitches of keyboard arrows";
`maple_island.py`'s "a person's hands" and `Player.steer()`): a new way to walk only after a reaction (0.14-0.26 s), an
arrow down at least 0.28-0.45 s (0.1 s when it must stop), 0.22-0.4 s between letting go of one arrow and pressing the
other, one walk to a snail (a stop only when it comes at us), taps and their gaps drawn anew each time. Every key down
and up of a run is in `logs/island-keys-<time>.jsonl`; the numbers, from it or from the packets:

```bash
.venv/bin/python new-to-fm/input_review.py keys logs/island-keys-<time>.jsonl
```
```bash
.venv/bin/python new-to-fm/input_review.py moves captures/packets/proxy-<time>.jsonl HH:MM:SS HH:MM:SS
```

mini-4 :8's snails before it (2026-12-03 07:42:54-07:52:14): 336 walks in 9.3 min, 109 under 0.25 s, 19.3 changes of
way a minute (the owner: 0.4). `tests/test_island_hands.py` checks the pace without a game.

Since 2026-12-04: each key in the log says what the run was doing (`"doing"`: approach, attack, turn, loot, travel
walk/jump/fall/climb, ...), and `moves` leaves a hit's knockback out (its fast fragment and the slowing ones after it
were counted as a walk the other way: two changes of way per hit; mini-5 :8's run, 91 hits, 19.8 a minute counted,
14.3 without them). Where mini-5's runs of that day found the twitches: pick-ups (half the arrow presses, a position
from the walk's middle read as where it stopped), and travel (an arrow let go at each step's end and pressed again,
up to 3 taps of 0.04-0.05 s at a ladder); the fixes are in `Player.loot`, `stood`, `stand_at` and `_travel_step`.

Each display's own checkout, prefix, Chrome folder and VPN: [linux/NEW_PC_SETUP.md](../linux/NEW_PC_SETUP.md), part 4
(a display) and part 7 (what is walled off).
