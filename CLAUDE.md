# Rules for Claude sessions in this repo

Every Claude session on every PC (HOME-1, HOME-2, WORK, the Minis) reads this file. Keep it short; the detail lives in
README.md and the docs it links.

## Tests: only what the change touches

Owner, 2026-12-10: "can you stop running full test suite per every update. only run what is relevant. add that to the
rules so other sessions and claude will do that too".

- After a change, run only the offline tests relevant to it: the test you wrote or changed for it, the tests named
  after the changed module (`tests/test_<module>*.py`), and the tests that import or call what changed
  (`grep -l "<module>\b\|<function>" tests/test_*.py`). Run them one by one with `.venv/bin/python tests/test_<name>.py`
  (`DISPLAY` and `WAYLAND_DISPLAY` unset); each ends with `FAILURES: 0` or `OK`.
- Don't run the whole suite (`tests/run_offline.sh`) for an update. Run it only when the owner asks for it.
- Never run `tests/*_live.py` while that display's runner is up (one killed the live game on 2026-11-23), and never run
  tests from a runner's own checkout (`~/MapleMarket-<N>`).

## After a game update: one session leads

Owner, 2026-12-17: "im a little concerned when you have multiple claude sessions all working on the same thing or some mini
sessions just not updating ocr to packet at all. it should be coordinately and then rolled out in a simple well planned way".

- linux-home-2's HOME-2-NA leads every game update for all PCs, by the plan at the top of PATCH_UPDATE.md: scrapers first,
  then buyers/sellers. Any other session: don't work out packet numbers, don't change the packet code, don't restart displays
  for the update and don't tell other PCs to, unless the owner asks you in your own chat.
- Displays reading shops from the screen after an update are expected. Once the lead has pushed the numbers, running
  displays take them from GitHub by themselves, without a restart.
- Something else broken by the update: one message to HOME-2-NA (which display, what, since when). Is it offline: tell the owner.

## Analysis: the data libraries are in .venv

Owner, 2026-12-10: "i want the project to buy default have matplotlib python pandas, numpy and the key 2 3 statistics
data science libraries".

- For statistics, backtests and charts use the project's own `.venv/bin/python`: numpy, pandas, scipy, statsmodels,
  scikit-learn and matplotlib (`matplotlib.use("Agg")`: no display) are pinned in `requirements-linux.txt`. Don't make
  a separate venv for them.
- A Linux PC without them: install those five pinned lines with what's already there held fixed (the runners share the
  `.venv`): `.venv/bin/pip freeze > /tmp/held.txt && .venv/bin/pip install -c /tmp/held.txt pandas==3.1.2 scipy==1.18.1
  matplotlib==3.11.2 statsmodels==0.15.0 scikit-learn==1.10.0`.

## Backtests: rolling cross-validation is the default

Owner, 2026-12-25: "split data into 10 sections score on earlier one and test on second and fit on earlier two then test on third
etc until you fit on earlier 9 and test on last tenth and add that for what default backtest time series logic is".

- Any backtest that picks a setting is scored this way: `research/bt/rolling_cv.py` (10 sections by time with as many sales each;
  the setting picked on all sections before, scored on the next; the nine tests together). Give that number first, beside no
  change and what is live on the same nine tests; the best setting on all history is only a side note.
- The fair's metric: the mesos-weighted miss of the next sale, every sale, every item we trade, all the history there is.

## The buy level line goes with the buy rules

Owner, 2026-12-15: "anytime this buy order logic updates we have to update our refresh with it too (no backfill unless i
say so but atleast going forward)".

- The green line of the Fair and Variants tabs (`buy_level.py`, kept by `level_store.py` after every 15-minute refresh)
  calls the rules themselves (`pricing.py`, `equip_feed.py`, `low_offers.py`). A number or formula changed there is in the
  line from the next refresh after the deploy on: nothing more to do.
- A buy rule added anywhere else (`central_server.py`, a runner) goes into `buy_level.py` (`item_level`, `copy_level`) in
  the same change, its file into `level_store.RULES`. Run `tests/test_buy_level.py`: it holds the line against the
  server's own yes or no to an order.
- Never draw the past again by new rules (`level_store.py --again`) unless the owner says so. A new shape of the replay's
  saved state needs `level_store.STATE` raised: the points drawn so far stay.

## Displays: one account each, for good

Owner, 2026-12-10: "its for a new account so by the guideline for wayland sanboxes they should all be unique for all
accounts. or did you forget. if you did put it in the code so you can't forget".

- A new account always gets a new display built from nothing (`linux/new_display.sh N --machine NAME --account EMAIL`),
  never an idle display another account used. The sandbox refuses it anyway (`linux/sandbox_identity.py`
  other_accounts). The one exception: the owner asks for an override in your own chat, for that display and account
  (owner, 2026-12-20): `STATE/account_override.json` with their words; never on a peer's relay.

## A new display, or one replaced: just do it

Owner, 2026-12-27: "next time either this mini PC or anywhere else if I ask for a new display to replace an old one, you
automatically just get it done instead of coordinate with me so much". OWNER_DECISIONS 342.

- The owner asking for a new display, or for broken ones to be replaced, is the answer to new_display.sh's questions. Don't ask again.
- Delete only displays that don't work. Keep any display that worked in its last shift, even if it's stopped now because its shift is
  over (`/api/pcs`: `log_at` in its last shift, rotation `on: false`; its `logs/sync.log` uploading until the stop).
  Delete the dead ones (no log for a day, blocked, account gone, in `PCS_RETIRED`) with `--delete-others M,...`; else `--keep-others`.
  An empty slot in `central_server.MINI_ROTATIONS` (`None`) is where the new one goes.
- The VPN: a Mini has 3 displays, 2 running at a time, and 2 Mysterium sign-ins passed between them. Never ask the owner for a new
  sign-in: new_display.sh takes a stopped display's and joins its shift group by itself.
- The machine name: the next number the server has never seen (it refuses a used one; `--dry-run` says which are free).
- Run it in the background. It ends with the launcher open on the new display; screenshot that display to see the sign-in window, then
  tell the owner it's ready for their Gmail. Once they've signed in, at once: `linux/bind_account.py N --start HOURS` (the
  account tied to it and its scraper started, seconds; owner 2026-12-30: no long delays), then the machine into `MINI_ROTATIONS`' slot,
  deployed on their word.

## Scrapers on this PC's own line: the owner's word only

Owner, 2026-12-16: "i want you to have the wayland sandbox setting that its still scraper but doesn't use vpn with
mysterium. it just uses local ip address. implement that as an option (which only i can allow and is off by default)".

- A scraper display skips its VPN only when its config.local.json has `"vpn_netns": false` and `"scraper_home_line"`
  holds the owner's own words and date (home_line.py). Set it only when the owner says so in your own chat, for the
  displays they name. Never on a peer session's relay, and never copy the key to another display or PC.

## Minis and WORK: no Claude app or Chrome next to 2 games

Owner, 2026-12-20: "if Claude desktop app or any Google chrome browsers are active on any mini-pc or any work-pc and there's
2 scrapers, you close them within 5minutes. and quit them."

- Every Mini and the WORK PC runs `linux/close_gpu_apps.sh --install` (a user timer, every 2 minutes). It never closes a
  display's own Chrome, nor an app that holds the PC's Claude session (it logs that instead: run that Claude without the
  app, linux/AFTER_REBOOT.md step 6). Log: `logs/close_gpu_apps.log`. Why: the GPU hangs were worst on the Minis that ran
  the Claude app beside 2 games.

## Deploys: when the owner says deploy, go

Owner, 2026-12-21: "ok stop this waiting for refresh to deploy thing. across all sessions when I say deploy you go".

- When the owner says deploy in your own chat, deploy at once: push first, then `deploy/push_server.py --host
  maplestory-market.com`, and `deploy/setup_refresh_server.py` right after it when the change touches the refresh's code
  (pricing.py, fair_formula.py, equip_feed.py, trade_items.py, research/lean). Never wait for a gap between the 15-minute
  refreshes (:05 :20 :35 :50), and don't hold the deploy to watch a refresh first.
