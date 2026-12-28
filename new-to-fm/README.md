# New account to the Free Market (new-to-fm)

A brand-new character from character select to the Free Market (map 80002000) by itself: create it, set up its first
login, walk the tutorial, snails until 150 mesos, the ship to Victoria Island and on to the FM door. Built from the
owner's own play on 2026-11-27 (`docs/LEVEL15_RECORDING.md`); what the run needs of those recordings is in `data/`.

## What is here

- `new_to_fm.py`: the whole run, in five stages (table under "Run"): `to_character_select.py`, `create_character.py`,
  `setup_character.py`, `replay_route.py`, `maple_island.py`.
- Under them: `terrain.py` (the game's map file: footholds, ladders, ropes, portals, and the path planner),
  `mob_packets.py` and `stat_packets.py` (the island's messages; run alone, each checks itself), and from the repo root
  `packet_shop`, `shop_reader`, `game_io`, `store`, `wz_reader`, `packet_numbers`.
- `data/`: the owner's screens (`ref/`), route and ledges, the messages' lengths (`island_shapes.json`), and
  `templates/`: the snails and pieces of the game's windows the screen is searched for. The fight learns the
  character's name tag on its own (`data/templates/tag_<name>.png`, not in git).
- `island_numbers.py`, `place_numbers.py`: the message numbers ("After a game update"). `input_review.py`: how human the
  keys were. `record_play.py`: records a person's play with every key and the packets.
- `docs/`: the 11-27 recording and what it taught: `LEVEL15_RECORDING.md`, `logic1-quests.md`, `logic2-fight.md`,
  `logic3-upkeep.md`, `maple_island_quests.json`.

## Before (once)

- A Linux PC set up as [linux/NEW_PC_SETUP.md](../linux/NEW_PC_SETUP.md) parts 1-4 (to 4.5): the code (`requirements-linux.txt`
  in `.venv`), the game in the display's Wine prefix, `config.local.json` (its `wine_prefix` is where the map file is
  read), the display's Chrome signed in. Part 7 there: what is walled off between displays.
- No runner on that display while this runs by hand.

## Run

Everything from **the display's own checkout** (its sandbox writes the game's messages to that checkout's
`captures/packets/`, which this reads). Display `:9` here; any free one of `:5`-`:19` works (each needs its own checkout, Wine prefix and Chrome folder).

The launcher signed in once by the owner (Google, and on a new account Nexon's create pages: `linux/NEW_PC_SETUP.md`
4.4), then:
```bash
DISPLAY=:9 MM_NESTED=1 systemd-run --user --scope -p MemoryMax=2G .venv/bin/python new-to-fm/new_to_fm.py --slot 1
```
- **The name:** none given: a random made-up two-word one, another if it's taken. One of your own goes before `--slot`:
  12 letters at most, no digits (owner, 2026-12-05); or `NAME1,NAME2,...`: a taken name is answered in place with the
  next (then made-up two-word ones).
- `--slot`: the character's place at character select (1 on a new account).
- It ends with `IN THE FREE MARKET`. `--from select|create|setup|route|fm` starts at a stage (a character already in the
  game anywhere on the way: `--from fm`). The owner types any password or code. `MM_TRACE=1` logs every movement step.

| Stage | File | What |
|---|---|---|
| select | `to_character_select.py` | from the launcher: the game's first download on a new display, PLAY, the sign-in Chrome and the launcher closed, Login, the WINDIA tab, a channel; ends with `AT CHARACTER SELECT` |
| create | `create_character.py NAME` | 12 STR / 5 DEX / 4 / 4, the name (taken: the next, in place), OK; each screen checked against the owner's (`data/ref/create`) |
| setup | `setup_character.py --slot N` | log in (`data/ref/setup` 00, 01); the first-login set-up, each step read off the screen (OCR; a box by its own button) and checked after: the key layout box's CONFIRM, the controls guide's OK wherever it stands, chat minimized, quick slots hidden, graphics Very Low, Shift = jump, C = attack |
| route | `replay_route.py` | the tutorial maps 0 -> 40 by the owner's own keys (`data/route.json`) |
| fm | `maple_island.py to-fm` | snails to 150 mesos (every drop picked up; level-ups: AP to HP, no SP), Shanks's ship (any AP left over goes to HP on arriving in a map), the owner's ledges to each portal (`data/owner_paths.json`), the planned death on 10001020, the town, the FM's door. Outside the fight, a rest to 70% HP (`REST_TOWN_UNTIL`; owner, 2026-12-04: not to full) only in Lith Harbor and after a revive, but never in Southperry (straight to Shanks) or Henesys (no mobs from there on) |

The first stage alone (the launcher to character select):
```bash
MM_DISPLAY=:9 systemd-run --user --scope --quiet --unit=mm9-tocs-$(date +%H%M%S) linux/own_display.sh .venv/bin/python new-to-fm/to_character_select.py
```

## From the runner: end to end

The runner (through the keeper, as for any display) does it all (owner, 2026-12-12): the launcher, the game's first
download, the login to character select, and there, on an account with no character, this run (`new_account.py`):
`new_to_fm.py --slot 1 --from create`, its lines in the runner's crawl log as `new-to-fm: ...`; then the runner's next
turn scrapes from the FM. Only the owner's sign-ins come before it (Google, Nexon's pages).

- **When:** at once at character select (owner, 2026-12-16), on a display that never had a character: no crawl log with a
  room read, no `logs/had_character` (written at every login that gets in), no `logs/new_to_fm.done` (written on reaching
  the FM). Marks of another account (the display was given to this one) don't count.
- **Again by itself** only where no second character can come of it, each up to 3 times: the VPN exit moved in create
  before any name was taken (the client restarted on a new exit, then create); and a run cut short or stopped in setup,
  route or fm, once the runner is restarted and meets character select (`logs/new_to_fm.stage`; `new_to_fm.py --resume`:
  setup, then the stage it was at).
- **Until then a run that stopped is held**, and one stopped in create, or resumed 3 times, for good
  (`logs/new_to_fm.started` without `.done`): the runner waits, its log saying so every 5 min and an alert
  `new_to_fm_stopped`, while the game is left as it is. Look as below, then `--from STAGE` by hand; on
  reaching the FM it writes `logs/new_to_fm.done` and the waiting runner goes on. The keeper leaves a runner at this alone
  (`waits_on_purpose`: `new-to-fm: `).

## When a stage stops

A stage that isn't where it should be stops everything: nothing more is pressed, and the game stays where it was. From
the log line:

- **create: `STR +8 didn't go in` or `the points left don't look like the 0 at the start`.** The stats are read from the
  points counter, not the numbers. Cancel on the creation screen (back to character select) and run `--from create`.
  On a slow PC two counter changes can fall between two looks; STR may count 7 of its 8 (it stops at the cap of 12
  anyway), and the 0-points check before OK is what proves 12/5/4/4.
- **setup: `STOPPED at '<step>': <what it read>`.** Each step from the key layout box on reads the screen and acts only
  when its setting isn't so already, so it can run again from any step, even one done: `DISPLAY=:N MM_NESTED=1
  .venv/bin/python new-to-fm/setup_character.py --slot 1 --from "<step>"`, then `new_to_fm.py --from route`. The
  steps (`STEPS` in setup_character.py): `the character`, `Select a character`, `key layout box`, `controls guide`,
  `chat window`, `quick slots`, `graphics`, `key bindings`. `tests/test_setup_character.py` checks the reading.
- **route: `off the owner's way` or `map N didn't come`.** By itself it tries each map again up to `RETRIES` (2) times,
  then new_to_fm runs the route again from the map it's on (`ROUTE_AGAIN`, 2), then once more after a client restart on
  the same exit, and only then stops for a look (owner, 2026-12-17). By hand after that: `--from route` from the map
  it's on (0 to 30); from map 40 on, `--from fm`.
- **The VPN exit moved** (its address changed by itself; the game server then hears nothing): new_to_fm watches the
  display's tunnel. In fm it restarts the client on a new exit, logs back in and plays on, up to 3 times a run
  (`back in the game after the restart`). In create, setup and route it stops and says so: restart the client on a new
  exit (as below, with `new_exit=True`), then `--from` that stage; before any name was taken the runner does it itself.
- **A lossy VPN tunnel** (every Mysterium exit loses some packets) makes a dialog's server answer late. Setup's checks
  wait for each screen, so a late answer only slows a step down.
- **`stopped at STAGE for a look (exit N): the game is left as it is, the screen in .../logs/new_to_fm-STAGE-HHMMSS.png`.**
  The stage stopped on something it doesn't know, and nothing is restarted (owner, 2026-12-10): read the stage's last
  lines and the screenshot, put it right (a box to close, a number to place, below), and go on `--from STAGE`. If the
  game itself is gone (`Unable to connect to the game server`), restart the launcher and get back in first:
  `login.restart_client(why, log, fresh=True, new_exit=False, force=True)` then `login.ensure_in_game`, with the
  display's `DISPLAY`, `MM_NESTED=1`, `MM_SANDBOX` and `MM_CHROME_DIR`. Only an fm that gets nowhere for 5 min, or whose
  server sends nothing for 60 s, is restarted by itself (up to 3 times), besides the route and the moved exit above.

## After a game update

The island's messages (mobs, drops, swings, pick-ups, AP, Shanks's dialog) are read by name from the game build's set in
`packet_numbers.py` (`island_numbers.py`: which names, `REQUIRED` and `OPTIONAL`). A new build moves their numbers; the
bodies keep their layouts. On a build with no set at all the route stage stops already (`STOPPED: no fresh packet
recording in ...`).

1. **The run records everything.** While the game's build lacks any island number that can be placed
   (`island_numbers.missing`, of those with a shape in `data/island_shapes.json`), new_to_fm turns the proxy's
   `captures/packets/RECORD_ALL` on before each stage (every message of a new connection recorded; off at the run's end).
   Restart the client after it appears if the game was already connected (the proxy checks at each connection).
2. **fm stops at once and probes.** Lacking a required number, the fm stage prints `STOPPED: the game's build ... has no
   island numbers for ...` and, with RECORD_ALL on, plays a 90 s probe on Snail Hunting Ground I (swings, steps, Z): the
   recording then holds mobs, drops, swings and pick-ups. It exits with 4 and the run stops (no restart).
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

## How human the keys were

The fm stage presses keys a person's way (owner, 2026-12-03; `maple_island.py`'s "a person's hands" and
`Player.steer()`): a new way to walk only after a reaction (0.14-0.26 s), an arrow down at least 0.28-0.45 s (0.1 s when
it must stop), 0.22-0.4 s between letting go of one arrow and pressing the other, one walk to a snail (a stop only when
it comes at us), taps and their gaps drawn anew each time. Every key down and up of a run is in
`logs/island-keys-<time>.jsonl` with what the run was doing (`"doing"`: approach, attack, turn, loot, travel
walk/jump/fall/climb, ...). The numbers, from it or from the packets (`moves` leaves a hit's knockback out):

```bash
.venv/bin/python new-to-fm/input_review.py keys logs/island-keys-<time>.jsonl
```
```bash
.venv/bin/python new-to-fm/input_review.py moves captures/packets/proxy-<time>.jsonl HH:MM:SS HH:MM:SS
```

To compare with: the owner changed way 0.4 times a minute. `tests/test_island_hands.py` checks the pace without a game.
