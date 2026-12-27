# Maple Market

A screen-reading scraper for the Free Market of the owner's MapleStory server (the server allows it), and a
website that publishes what's for sale and what sold: the most up-to-date price source for players, and data
for the owner's own trading decisions.

---

## Claude: start here

You were probably given only this repository's link. Do this, in order:

0. **Every PC, from 2026-10-11 evening: do [NOW: set up the buy-order system](#now-set-up-the-buy-order-system-every-pc-2026-10-11-evening)
   first** (what each PC does, step by step, with the commands). Then what follows.
   **On desk1 after 2026-10-11 midday?** Do [Handoff to desk1](#handoff-to-desk1-2026-10-11-from-desk2) first:
   equipment pricing by stats needs desk1's feed and backtest before real buying (done by desk1 2026-10-11 morning).
   **Picking up the trading/research work?** Read [research/HANDOFF.md](research/HANDOFF.md) first: what is
   settled, what is next (the 3-account trader), and which questions are still open for the owner.
   If this PC was already set up before 2026-10-09 evening, follow [UPDATE_2026-10-09.md](UPDATE_2026-10-09.md).
   **The game was just updated (a patch)?** Follow [PATCH_UPDATE.md](PATCH_UPDATE.md).
   **The central server and the website refresh (2026-11-24): what was done and what's left:** [HANDOFF_2026-11-24_SERVER.md](HANDOFF_2026-11-24_SERVER.md).
1. **Ask the owner which job this PC has**: the **scraping PC** (runs the game and the scraper) or the
   **website PC** (builds the website and the central server). Don't guess.
2. Follow that section below step by step: [Scraping PC](#scraping-pc) or [Website PC](#website-pc).
   Steps marked **Owner** need the owner (logins, copying secret files, admin rights); ask them and wait.
3. Read [Working rules](#working-rules) before changing anything, and check [Status](#status-and-next-steps)
   for what's being worked on.
4. Before work: `git pull`. After a change: commit and push small changes often (two PCs share this repo).

The repository is private: cloning needs the owner signed in to GitHub on that PC
(`gh auth login --hostname github.com --git-protocol https --web`, then enter the code shown at
https://github.com/login/device).

---

## The pieces

```
scraping PC:    game -> shop_reader / room_crawler / room_mover -> market.db (SQLite, on that PC)
                sync_client.py, every 60 s while the scraper runs -> HTTPS uploads to the server
central server: central_server.py -> central.db (SQLite) + images/<machine>/captures/... (kept 14 days)
                works out sales as scans arrive; serves the review page (password-protected)
website PC:     builds the website and the server code; deploys with deploy/push_server.py
```

| File | What it is |
|---|---|
| `shop_reader.py` | Reads a shop window: seller, title, items, prices, quantities, equipment stats (exact bitmap-font reading, OCR fallback flagged unverified) |
| `room_crawler.py` | Finds and opens every shop in a Free Market room |
| `room_mover.py`, `channel.py` | Walks between the Entrance and the 11 rooms; changes channel (only in the Entrance) and confirms it |
| `task_runner.py` | Entry point of the scraper's scheduled task (runs as administrator); starts the uploads |
| `game_io/` | The game's window, screenshots, mouse and keys: `win.py` (Windows), `mac.py` (macOS), `linux.py` (Linux, the game under Wine); see [MAC_PORT.md](MAC_PORT.md), [LINUX_PORT.md](LINUX_PORT.md) |
| `sync_client.py` | Uploads new and changed rows and screenshots to the server every minute |
| `schema.py` | Every table and view (scans, listings, crawls, crawl_shops, sales, current_offers, previous_offers...); shared by scraper and server |
| `sales.py` | How sales are worked out from successive scans of a shop (sold, partial, sold on first sight) |
| `build_game_items.py`, `wz_reader.py` | The `game_items` table (every item's game data) from the game client's data files; run after a game patch ([PATCH_UPDATE.md](PATCH_UPDATE.md) step 6). `stack_limit` / `stack_limit_source`: how many fit in one slot (slotMax; 100 when the data sets none; equipment and pets 1), checked against every shop stack by `tools/check_stack_limits.py` |
| `review_server.py`, `review/review.html` | The review page (internal checking tool: screenshots, verified flags) |
| `central_server.py` | The server: review page + token-protected uploads (`/api/ingest`, `/api/files`, `/api/reference`, `/api/status`); standard library only |
| `reverify.py`, `regress.py`, `tests/` | Re-checking stored readings against saved screenshots; regression checks |
| `deploy/` | `provision_lightsail.py` (created the server), `push_server.py` (installs/updates the server) |

---

## Scraping PC

The scraper reads the game's screen and drives its mouse and keyboard, so this PC is given over to the game
while it runs. It pauses whenever another window is in front, and carries on 10 s after the last keyboard or
mouse use.

### 1. The game (**Owner**)
- MapleStory installed and logged in on the **same character** as before: its key settings (M for the
  minimap, Shift to jump, arrow keys, Esc menu > Change Channel) are saved with the character.
- Game window **1366 x 768**, windowed, window title "MapleStory". Game windows (minimap etc.) where the game
  puts them by default.

### 2. Windows settings (**Owner**)
- Settings > System > Power: screen and sleep **Never**; no lock screen or screensaver (a locked or switched
  off screen reads as black). Stay logged in.

### 3. Software
```
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id GitHub.cli -e
gh auth login --hostname github.com --git-protocol https --web
git clone https://github.com/xthddrt/MapleMarket.git maple-market
cd maple-market
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

### 4. Connect to the central server (no data files to copy)
The central server already has all scraped data and the game's item data the scraper checks against.
1. **Owner**: give this PC the upload token. It's in `~/.maple-market-secrets.json` (`"token"`) on the
   website PC; copy it by USB stick or a password manager, never through git or chat.
2. Create `config.local.json` in the `maple-market` folder (see `config.example.json`):
   ```
   {"machine": "desk2", "server": "https://maplestory-market.com", "token": "<the token>", "interval_s": 60}
   ```
   `machine` must be a name **no PC has uploaded with before** (`desk1` is taken): each PC numbers its own
   rows, and the server tells PCs apart by this name, so a reused name would overwrite that PC's records.
3. Create this PC's database with the game data from the server:
   ```
   .venv\Scripts\python sync_client.py --bootstrap
   ```
   (It refuses if `market.db` already has scans or the name is taken.)

If two PCs scrape at the same time, give them **different channels** (e.g. `--channel 1-9` and
`--channel 10-18`) so they don't visit the same rooms twice. The server works out sales from each shop's
visits in the order they happened (the time each scan was saved, whichever PC uploads first), so both PCs'
clocks must be right (Windows sets them automatically); two visits of one shop in the same second would be
taken in the order they arrived. Each scraping PC also needs its own game character (one character can't be logged in twice), with the same key settings.

### 5. Register the scraper task (once; **Owner**, PowerShell as administrator)
The game runs as administrator, so the scraper must too:
```
cd <path to maple-market>
powershell -ExecutionPolicy Bypass -File setup_admin_task.ps1
```

### 6. Run
Every channel of this PC's share, every room, pass after pass; uploads every minute (desk1: `1-9`,
desk2: `10-20`; a lone PC: `1-20`, about 4.5 hours a pass; 20 channels since 2026-10-14):
```
Set-Content task_args.txt "--mover --channel 1-9 --repeat"
schtasks /Run /TN MapleMarketCrawler
```
- Watch: `logs/crawler.log` (the scrape: "pass 1 done ... starting pass 2" between passes) and
  `logs/sync.log` (uploads).
- Stop after the current pass: create an empty file `stop_after_pass.txt` in the folder.
- Stop now: `schtasks /End /TN MapleMarketCrawler`
- Code updates: stop, `git pull`, start again.
- Disconnected by the server: the pass in progress ends, and the next one logs back in by itself (`login.py`:
  Login with the game's saved ID, world Windia, CH.18 or another lit channel, Select a character), then walks
  back to the room's entrance if needed (`room_mover.back_to_room_entrance`) and carries on. The game's
  "Save login ID" (and saved password) must be on; the game client must still be open.
- One-off runs: `task_args.txt` with e.g. `--mover --channel 6 --rooms 9-11` (rooms route default:
  `1,7-11,6-2`), or `--script tests/<name>.py` for a live test script.
- Scraper fixes are made and tested on this PC (they need the game running). Check: `regress.py` (quick mode).

### macOS (a Mac as scraping PC)
The same scraper runs on a Mac with the game's Mac client (CrossOver inside); everything is in
[MAC_PORT.md](MAC_PORT.md). In short:
- Game: the Mac client, 1366 x 768 windowed, this Mac's own character with the same key settings.
- **Owner**: System Settings > Displays > Color profile > **sRGB IEC61966-2.1** (exact pixels, and ~5 ms less per
  screenshot; with another profile the screenshots are converted to sRGB, within +-1).
- `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-mac.txt` (not requirements.txt).
- **Owner**: System Settings > Privacy & Security: **Screen Recording** and **Accessibility** (and Input Monitoring
  for the F8/F10 hotkeys) for the app Python runs from (Terminal, or Claude), then reopen that app.
- Check: `.venv/bin/python tools/mac_probe.py` (read-only), then `tools/mac_input_test.py --yes` (moves the mouse only).
- Run from Terminal (no scheduled task, no admin): `.venv/bin/python task_runner.py --mover --channel 1-9 --repeat`,
  watch `logs/crawler.log`; `stop_after_pass.txt` works the same.
- Status (2026-10-11): tested live on ch12 rooms 1-2: enter, crawl (22/22 shops, every name and price read
  exactly), leave; a room's crawl ~80 s (desk2: 65-90 s). The Mac's own font shapes, minimap entrances and portal
  counts are in `templates/*_mac.*` (Mac only). Not yet run: a whole channel, `--repeat`, channel changes.

### Linux (a Linux PC as scraping PC)
The same scraper runs on Linux with the Windows client under Wine; everything is in [LINUX_PORT.md](LINUX_PORT.md).
In short:
- Game: under Wine, 1366 x 768 windowed, Wine's virtual desktop off, this PC's own character with the same key
  settings. An Xorg session is the plainest (a Wayland session works through XWayland; LINUX_PORT.md has its limits).
- **Owner**: screen blank, automatic suspend and screen lock off.
- `sudo apt install python3.12-venv python3.12-dev build-essential`, then
  `python3.12 -m venv .venv && .venv/bin/python -m pip install -r requirements-linux.txt` (not requirements.txt).
- `config.local.json` as above, plus `"wine_prefix"` and `"launcher_command"` for the client restart (LINUX_PORT.md).
- Check: `.venv/bin/python tools/linux_probe.py` (read-only; run it again with a shop window open to check that this
  PC's Wine draws the text like the Mac's: `"look"`), then `tools/mac_input_test.py --yes` (moves the mouse only).
- Run from a terminal in the desktop session: `.venv/bin/python task_runner.py --mover --channel 1-9 --repeat`; stop
  after the pass with `stop_after_pass.txt`, now with Ctrl+C or `tools/stop_runner.py`.
- Status (2026-11-08): checked read-only on the real game (window, screenshots, minimap, shop signs) and against a
  real Wine window in Xvfb (every input). Not yet run against the live game.
- **Shops from the game server's own data** (`packet_shop.py`, 2026-11-15): with `packet_proxy.py` recording the
  channel servers' messages to `captures/packets/` (the bare minimum of github.com/xthddrt/client-server's proxy; on
  Linux it runs inside the game's sandbox, `linux/packet_redirect.sh`, no sudo; 2026-11-16), each shop
  opened is saved from the server's messages instead of scrolling, OCR and hovering: exact seller, title, item ids
  and names, quantities, prices, sold rows and equipment stats (`raw_price` ends "(server data)"; one screenshot of
  the shop is kept as evidence). Anything unsure (no fresh recording, no message after the click, an unknown item or
  stat, the exactly read seller not the server's, live buying) reads the screen as before. The crawl also prints the
  server's shop count for the room. `"packet_shops": false` in config.local.json turns it off;
  `"packet_capture_dir"` (default `captures/packets`; client-server's own `~/client-server/captures` works too). Check
  a recording against what was saved: `.venv/bin/python tools/check_packet_shops.py captures/packets/proxy-<time>.jsonl`.
- **A game update can renumber the server's messages** (2026-11-18: most moved by 1-5; the proxy recorded nothing it
  knew and the runner took the login with no map for a cut connection every 11 s). `packet_numbers.py` has the numbers
  per game build (MapleStory.exe's PE stamp); the proxy records each connection's build. An unknown build, or a channel
  connection that brings no known set field in 400 messages, turns packet reading off: shops, rooms and channels are read
  from the screen and the alert `packet_numbers` says so. **After every game update follow
  [PATCH_UPDATE.md](PATCH_UPDATE.md)**: the remap, the checks on real bodies, the new set and its test, the restart, the
  item data, and client-server's part (its renumbering, build profile and TLS checks).

---

## Website PC

Builds the public website and the central server code. It doesn't scrape (no `config.local.json` here).

### 1. Software
```
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id GitHub.cli -e
gh auth login --hostname github.com --git-protocol https --web
git clone https://github.com/xthddrt/MapleMarket.git maple-market
```
The server code uses only Python's standard library, so no pip installs are needed for website work
(`boto3` from requirements.txt only for Lightsail changes).

### 2. Secret files (**Owner**: copy from the PC that set up the server, by USB stick or a password manager)
- `~/.ssh/maple-lightsail.pem`: SSH key for the server (deploying, logs, copies of the data).
- `~/.maple-market-secrets.json`: the upload token and the review page password.
- Only if Lightsail itself needs changing (DNS records, the instance, snapshots): the `[maple]` section of
  `~/.aws/credentials` (IAM user `maple-market-deploy`, Lightsail access only). The `[default]` profile there
  belongs to another project (a Pokémon bot); never use it here.

### 3. The central data on this PC
Everything every scraping PC has uploaded lives on the server; this PC's own `market.db` (if any) is not
updated. For a current copy (a consistent snapshot, downloaded to `central/central.db`, kept out of git):
```
python deploy/fetch_central.py
```
Open it with any SQLite tool, or run the site locally on it (PowerShell):
`$env:MARKET_ROOT="central"; python central_server.py --port 8765`, then http://localhost:8765 (no password
locally; screenshots don't show unless `images/` is copied too, not needed for most design work).

Verifying what the scraping PCs saved unverified (proof only: the same listing read verified on another
visit, a name's exactly-read visible start, saved tooltips for every copy; see the script's description):
```
python deploy/fetch_central.py --images
python deploy/verify_central.py            # what it would correct, and why
python deploy/verify_central.py --apply    # sends them (POST /api/correct; the token: ~/.maple-market-secrets.json)
```
The server keeps each correction over later uploads of the row (table `corrections`), unless the PC itself
changes the value. What has no proof left in the uploads stays flagged for the next visit to re-read.

### 4. Deploy
```
python deploy/push_server.py --host maplestory-market.com
```
Copies `central_server.py`, `review_server.py`, `sales.py`, `schema.py`, `review/review.html`,
`review/market.html` (the public page: Sales and Quotes) and restarts the service. A new file the server
needs must be added to `FILES` in `deploy/push_server.py`.
Logs: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com "sudo journalctl -u market -n 50"`

---

## The central server

- AWS Lightsail instance `maple-market`, Canada Central (ca-central-1), Ubuntu 24.04, $12/month plan,
  static IP **16.55.71.78** (99.79.85.228 until 2026-11-12; scripts use the name), daily automatic snapshots (the backups).
- Domain **maplestory-market.com** (registered through Lightsail, DNS zone in Lightsail: A records for the
  bare domain and www point to the IP). Caddy serves HTTPS (Let's Encrypt, automatic) and proxies to the app on
  127.0.0.1:8765; www redirects to the bare domain.
- On the server: code `/srv/market/app`, data `/srv/market/data` (`central.db`, `images/`), settings
  `/srv/market/env` (`MARKET_ROOT`, `INGEST_TOKEN`, `REVIEW_PASSWORD`), systemd service `market`, user `market`.
- Switching the server's name: `python deploy/push_server.py --setup --host maplestory-market.com --domain <name>`
  (keeps the token and password).
- Data: one SQLite database with the same tables as the scraper's, plus `origin` (each machine's row ids ->
  central ids) and `uploads` (last upload per machine). Sales are worked out in visit order: new and
  corrected scans within seconds of arriving; a scan that arrives after later visits were recorded (the other
  PC, a backlog after an outage) makes those be worked out again (at most every 10 minutes when that's more
  than 2,000 scans); everything again after a restart that brings a changed `sales.py` (a deploy).

## Research: pricing, the trading strategy and the Backtest / Scalp tabs

**The Backtest and Scalp tabs are retired** (owner, 2026-10-13: "i don't use that anymore only use fair price now"): off the website (/backtest and /scalp go to /fair, their data APIs are gone) and `refresh_scalp.py` without `--fair` / `--feed` does nothing. The Fair price tab (`--fair`) and the pricing feed (`--feed`, every 15 min) stay. What follows about them is kept as the record.

Everything is under `research/` (code and notes in git; caches, pickles, exports and logs are gitignored and rebuilt
from the data). Start with `research/automation/OWNER_DECISIONS.md` (what the owner decided) and
`research/optimize/strategy.py` (the strategy's constants, in one place).

**THE PRICES (2026-12-14, OWNER_DECISIONS 219-224): `pricing.py`.** The fair (the Fair tab's, `fair_formula.py`) is the
blend of the sales median and the quote median over its kind's premium (OWNER_DECISIONS 215, 216). **Our store lists at the
blend** and cuts the price by 10% x 250k / (blend + 250k) at the first set-up after every 30 more minutes in the store (one cut a
relist, the timer from 0 again there), with no end to the cuts (an NX piece: never under the palette floor); no other seller's offer moves it (OWNER_DECISIONS
227, 233, 234, 240, 242, 246; `pricing.list_price`, `pricing.cuts_due`, `store.plan`). A store up for 30 minutes is closed and opened again on its spot the
moment nobody is in it, so what's due a cut gets it (OWNER_DECISIONS 230, 236), or sooner, once 9 of its items have stood their 30
minutes since their last cut over the openings before and after a buy trip (OWNER_DECISIONS 237; `store_policy.timed_relist`); when that relist would be short of 18
and storage can fill it, it goes to storage first, the same spot tried first after (OWNER_DECISIONS 235; `storage_policy.short`). What we buy on is the lower of
the two medians (NX too, OWNER_DECISIONS 250). A buy goes through the same five steps for every item (fair,
list fair, list price, bid, buy line), its list price a careful resale price, not the store's; every number that differs by kind is one row of `pricing.KINDS`. The bid of every
kind is the lower of cap x our list price x the chance it sells and what leaves the kind's minimum profit
after the fee (the cap 0.80 for every kind; the chance N x fair / (N x fair + 250,000), N = sales N + quotes N / 20, every kind;
OWNER_DECISIONS 222, 224, 226), on our list price but never over the formula's fair. Another
seller's offer at or under our buy level (cap x our list price x chance) is a bargain, no price to go by: not in the
credible low or the cheapest other offer (the buy line counts every offer; OWNER_DECISIONS 223). The scraper (`buyer.on_page`), the server (`central_server._judge_order`) and the buyer
(`buyer.order_units`) ask the same functions. Tests:
`tests/test_pricing.py`, `tests/test_store_price.py`. What follows in this section is the history that led there: `buy_rule.py`, `list_rule.py` and
every S-curve are gone (git has them).

**The Deviation tab's S-curve (2026-11-19 to 2026-12-14; removed, OWNER_DECISIONS 219)**: a bid ÷ fair that rises smoothly with fair, per
kind (stackable / non-stackable), fitted to the cheapest 1% of mesos of the items we trade. The tab's **Refit** button
fits it again on the newest data, through a watcher on the refit PC (`research/optimize/refit_watch.py`, which must be
running); by hand: `.venv-research/bin/python research/optimize/fit_bid_scurve.py --fresh --chart central/bid_scurve.png`.
What it is, why, and every step: `research/optimize/DEVIATION_SCURVE.md`.

**The strategy the owner settled on (2026-10-10):**
- **The buy rule by trading mesos** (owner, 2026-10-12; `buy_rule.py`, evidence in `research/optimize/mesos_filter.py`):
  for the mesos we trade with (`strategy.TRADING_MESOS`, or a PC's config `"trading_mesos"`) and one store's 18 slots,
  two shadow prices MU (a slot-hour) and NU (a mesos-hour) decide each offer; a stat scroll's extra units onto a held
  stack are cheap in slot time, an NX piece takes its own slot; our store sells at 0.94 x fair. The feed carries the
  parameters (meta `mesos_filter`; sale speeds re-measured hourly by `refresh_scalp.py --feed`, committed fallback
  `research/optimize/mesos_filter_params.json`). Order-sending PCs order what the rule buys at any stack size; the money
  account decides with its stack (units it bought in the last 12 h). `strategy.BUY_RULE = "limit"` goes back to the
  buy limit + filters. Tests: `tests/test_buy_rule.py`. **Every scraping PC needs `git pull` and a restart** for it.
  **2026-10-12, later: every stat scroll is decided as if 3 of it were held** (`buy_rule.STACK_HELD`, `units_trigger`),
  on every PC, no stock count (owner); when one unit qualifies, the whole offer is bought (no unit limit: scrolls stack
  to 100; only our mesos limit it). **git pull and restart** for it.
- **Fair price and sigma of every non-equipment item** (owner, 2026-10-11 evening; this form 2026-11-19):
  `research/fairprice/fair_simple.py`: raw = S^0.8 x (10th-percentile live ask)^0.2, S the weighted median of the item's
  sales, each sale counted once, a sale weighing half as much as the one H sales newer, H = max(5, a tenth of the item's
  sales in the last 24 h); smoothed with a trend on 15-minute ticks (ALPHA 0.25); sigma the item's own spread of misses,
  smoothed too (the module's docstring has the numbers it was chosen on). The rest below is fair_v3,
  which still prices every other item.
- **Fair price and sigma** per item: `research/fairprice/fair_v3.py` (explained in `research/fairprice/FAIR_V3.md`).
  A robust damped-trend smoother in log10 price per item, keyed by item_id (all stat rolls of an equipment item
  together): each shop visit's sales move the level a little (8%) toward their median, a surprise is capped at
  1.25 sigma (chosen by next-sale accuracy), the item's own trend fades (90% kept per day; NX items share a market
  trend), quotes nudge it every 30 minutes (the 25th-percentile offer minus a learned ask premium), and the published
  value glides over ~20 min. Sigma = the typical spread of sale prices around fair. Only data known before the
  decision time is used; every sale enters at its recorded price.
- **Traded items** (owner, 2026-10-11 evening): only **stat-boosting scrolls** (game ids 2040000-2049999, 208) and **NX items** (tradeable, not hair / face / skin styles: 3,011); `trade_items.py`, the list with market activity in `trade_items_2026-10-11.csv`. Equipment isn't traded ("a losing action") and isn't hovered any more (`shop_reader.HOVER_EQUIPMENT = False`: saved without stats, to scrape faster); everything is still scraped and stored. **Stat scrolls bought** (owner, 2026-10-12; `trade_items.buy_ids`, 136 of 208): attack and magic attack, STR / DEX / INT / LUK and pet equipment scrolls; accuracy, speed and jump only for a slot with none of those (Hat and Shield Accuracy, Shoes Speed / Jump); never DEF, HP / MP, evasion, crit or magic / weapon DEF. What we hold is still sold. The live buyer applies the list; **to do on desk1**: the feed, the backtest / Scalp tabs and the item stats on the same list (`trade_items.tradeable_ids`).
- **Buy** any offer at or below **fair x 10^(-1.0 x sigma)** (about 28% below fair for a typical item), at the moment
  the scraper reads it.
- **Sell at fair x the location factor of where our store stands** (owner, 2026-10-13; `research/location/store_location_factors.json`, made by `research/location/smooth_location_grid.py` from `location_by_group.py`'s NX + stat scroll table; `store.location_factor`; the location is recorded when the store opens, `logs/store_location.json`; a store put up by hand: `store_location.txt` "<channel> <room>"; not known: fair - 6%). Before: **fair - 6%** (owner, 2026-10-12, later: the traded items' location premium; was fair - 10% earlier that day), rounded down to a price ending in as many 9s as it has digits less 2 (43,999; 5,899; 749), **even below cost** ("you sell at what will sell. if it is loss you take it, take the capital and keep going"); `store.sell_price`. Was: at fair, never below cost / 0.97 (3% sales fee). Repriced to the current fair every hour (2026-10-11; was 2 h). The live buy rule counts the same price (`buy_rule.store_price`, the feed's mesos_filter `loc` 0.94); so do the Scalp / Backtest tabs' engine (`strategy.SELL_LOC`, engine `sell_loc`: the same price, even below cost) and the feed's `sell_at`.
- **Buy filter** (owner, 2026-10-11, second version): an offer is bought only if its item NET over the last 24 h >= 10,000; a full store slot at this offer's edge, (fair - price) x its stack limit (1 for a piece), >= 5,000; ROI = fair / price - 1 >= 25% (equipment 50%); all as sold at fair before the 3% fee (`strategy.BUY_FILTER_*`).
- **Store slots** (owner, 2026-10-11): each of the 18 slots holds one stack or one piece; a stackable item takes ceil(units / its stack limit) slots (`game_items.stack_limit`), several stacks allowed; the Scalp tab's NET per slot-hour and 18-slot store count it so.
- **Equipment pieces** (owner, 2026-10-11): also >= 50% ROI before fees (price <= copy fair / 1.5); stackables and NX as before.
- **Minimum edge** (owner, 2026-10-11): every buy at least 25% below fair (the buy limit is the lower of fair x 10^(-sigma) and 75% of fair).
- **Stock limit** (owner, 2026-10-11): of any item, stacks and pieces alike, none (owner, 2026-10-11 noon: "as long as it meets my filters"; strategy.CAP_FRAC None; was max(1, 25% of 24 h volume), before that 10% of 12 h); no mesos cap.
- **Equipment priced by its stats** (owner, 2026-10-11; `equip_value.py`): the item's fair is its typical copy's; a copy is worth x1.148 per attack point (weapons) or x1.389 per STR/DEX/INT/LUK point and x1.038 per Weapon Def. point (armor, accessories) above or below the typical copy, and is bought, sold and limited by that copy fair. Only unscrolled copies (every enhancement slot left) are bought; not copies without verified stats.
- **Store:** 18 slots (Pink / Fall permit); items ranked by NET per slot-hour.
- **Rotation:** two accounts scrape and buy, one hosts the shop; when a buyer runs out of mesos it collects all items
  and becomes the host, and the old host (holding the sale mesos) goes buying. Mesos are never traded.

**How "would it have sold" is modelled** (`research/backtest/engine.py`, fill `A_rank`): each sale at or above our
ask after we list gives us a share p(k) of its units, k = how many other offers sat below our ask (about 16% when we
are the cheapest, 2% with 20+ cheaper), fitted by `research/optimize/fill_check.py` on real listings that ended
before the window being tested. Each 12 h window is its own run, scored only on data up to its own end.

**Pieces:**

| Path | What it is |
|---|---|
| `research/fairprice/` | fair_v3 (the model), the scoring harness (`harness/`), earlier candidates and FAIR_V2/FAIR_V3 docs |
| `research/backtest/engine.py`, `run.py` | the backtest engine (buy/sell/fill rules, P&L) and its checks; `README_backtest.md` |
| `research/backtest/export_web.py` | the Backtest tab's data (the Scalp strategy, last 24 h, unlimited slots) |
| `research/optimize/strategy.py` | the Scalp strategy constants, store candidates and the 18-slot store |
| `research/optimize/export_scalp.py`, `refresh_scalp.py` | the Scalp tab's data; the one-command refresh (fetch, freeze, rebuild caches, export) |
| `research/optimize/b_grid.py`, `cap_test.py`, `roi_list.py`, `store_roi.py` | how b, the stock limit, the ROI list and the 18-slot ranking were chosen |
| `research/mm_paths.py` | snapshot paths (MM_DB / MM_TAG / MM_WORK), cache fingerprints, duplicate-sale removal |
| `research/CODE_REVIEW.md`, `research/optimize/RERUN_RESULTS.md` | the code review (fixed) and the results after the fixes |
| `research/automation/DESIGN.md` | the design for the 3-account trader (the next work) |
| `review/backtest.html`, `review/scalp.html`, `review/chart.js` | the Backtest and Scalp tabs (routes in review_server.py) |
| `buy_level.py` | our buy level, the most we'd pay for one, on the Fair and Variants tabs: now, and the replay of its past (OWNER_DECISIONS 238); `/api/buy-level?key=` |
| `level_store.py` | that line's whole history, saved (`buy_level.db` beside central.db) and gone on with after every 15-minute refresh by a low-priority process of the server; a new buy rule is in it from then on, the past stays as drawn (`--again`: all of it again, on the owner's word; OWNER_DECISIONS 241) |
| `gear.py` | the Gear tab, off since 2026-12-27 (`central_server.GEAR_ON`; OWNER_DECISIONS 339): the dearest set of equipment each class can wear at each level, by our fair (335); `/api/gear` |
| `never_sold.py` | the items and equipment variants offered but never seen sold, on the Fair and Variants tabs (OWNER_DECISIONS 315): read from the refresh's state, in none of the files the buyers price by |
| `research/fairprice/export_fair.py`, `review/fair.html` | the Fair price tab: every item's fair price and ±1σ band over its whole history, every sale and offer |
| `research/equip_scrolled/model.py`, `research/optimize/export_equip_deviation.py`, `review/equip_deviation.html` | the equipment fair model on the website (owner, 2026-11-17; not used by buying) and the Equipment deviation tab, below |

**Run it on the website PC** (needs the SSH key, like `deploy/fetch_central.py`):
```
python -m venv .venv && .venv/bin/python -m pip install -r research/requirements.txt
.venv/bin/python research/optimize/refresh_scalp.py        # latest data -> central/scalp_web, central/backtest_web
MARKET_ROOT=central .venv/bin/python central_server.py --port 8765   # then http://localhost:8765/backtest and /scalp
```
(Windows: `.venv\Scripts\python`.) The Backtest, Scalp and Fair price tabs are on maplestory-market.com (owner,
2026-10-10: for the owner only for now). They update only when the owner asks (no hourly refresh): on desk1,
double-click `refresh_tabs.cmd`: it refreshes **only the Fair price tab** (`refresh_scalp.py --fair --push` with
`.venv-research`, the research packages; about 2-3 minutes). The Scalp and Backtest tabs are refreshed only when the
owner asks for them (owner, 2026-10-11: they take too long): `refresh_scalp.py --push` (about 6 minutes). The server refresh (`deploy/setup_scalp_server.py`) isn't used.

**Equipment on the website (owner, 2026-11-17).** The Fair refresh first runs the equipment fair model
(`research/optimize/export_equip_deviation.py`: `research/equip_scrolled/model.py`, the baseline of
`research/equip_scrolled/README.md`; about 90 s and 1.3 GB more; a failure never stops the Fair tab). It prices every
equipment sale and every listed copy with the game server's stats, each from what was read before it. With 3 or more
earlier sales of identical copies by other sellers (since 2026-11-20, owner: "done apply it"; 74% of the sales): half
their weighted median (each sale weighing half as much as the one 5 sales newer) and half the 10th percentile of 3 or
more identical live offers by other sellers (fewer: the sales alone), nothing else. Otherwise: the earlier
sales of identical copies (same item, stats and slots left; their median weighing 1 whatever their number), 3 or more
live offers of them (the lowest 10%, weighing 8 x (the copy's price rank among the equipment sold)^2: cheap copies are
listed carelessly, dear ones undercut closely; no number in mesos) and the ladder's price for the copy (weighing 2),
averaged in logs; where no
identical copy trades, the ladder alone (since 2026-11-20, owner: "the champion formula";
`research/equip_scrolled/ladder.py`: price = the copy's structure x the item's own level near that state; README there,
"The ladder"; every copy, the old formula no longer used anywhere); never from the copy itself or its seller's other
copies of it. Simplified after an ablation (owner, 2026-11-20: "yes, all of it"): the growth per point is 1.5 for every
type, the clean price weighs recent sales more (half-life 24 h) and counts clean copies read before the scroll count was
recorded (and, since the Fish Spear +15 of 11-15, the scrolled copies read then: those whose stats show a scroll passed), and a price is no longer held between a better and a worse copy's sale prices (that ceiling bound on 37% of
the sales and doubled the miss there). A scrolled copy with 8 or more points starts from the ladder's structure x
(1 + delta)^r, r its points from the 8th on, delta its group's rate a point (armour, weapons, weapons 15 levels or more
below their type's top tier; armour's stops after 10 points), learned from the sales as they come (owner, 2026-11-20:
"exponential discount is what makes the most sense"; at the end of the data weapons x0.985 a point, low-tier weapons
x0.84, armour x1.13); under 8 points the structure itself. On the sales, the site's price before -> after: 19.7% -> 18.9% price-weighted,
27.5% -> 25.9% each sale equal, 14.3% -> 13.2% typical; the hours after the tuning data 21.1% -> 19.6%; copies with no
identical one trading 37.4% -> 35.2%
there. Two things use it:
- **The Fair price tab's Stat-adjusted switch.** A copy's factor is now the model's fair for that copy / the item's
  clean normal price then (before: `equip_value.py`'s stat factors, unscrolled copies only; scrolled copies had none).
  Copies the model can't price (read without the game server's stats, or an item with under 3 clean sales) keep
  `equip_value`'s factor. The equipment fair line is now made from each copy's clean-normal-equivalent price
  (price / factor) where identical copies' sales or offers give the factor, so the adjusted points and the line are
  the same thing; copies priced only by the formula, and readings without stats, enter the line as read, as before.
  If the factors weren't made from the same snapshot, the export says so and everything is as before.
- **The Equipment deviation tab** (`/equip-deviation`, `central/equip_deviation_web/quotes.json`,
  `deploy/push_backtest.py equip_deviation`): every equipment copy first seen listed in the last 24 h against its
  fair price, with σ below fair (σ measured: the spread of real sales against the same model, by kind of copy and by
  where the fair came from) and two buy triggers only, "at or below N σ" and "at or under N × fair" (both ticked: both
  must hold). It starts on fair prices from 3 or more identical sales: a fair from one sale can be one odd sale
  (2026-11-16: Red Silky Boots, one sale at 99,999 among offers at 4,000). Nothing there buys anything.

**The next equipment formula (research, not built; owner, 2026-11-17: "i will implement this in the maplemarket website
later").** `research/equip_scrolled/standalone/FORMULA.md` is the specification: for the copies without identical
ones, a closed-form formula (the ladder's height from the scroll prices, clean rolls as a wearer's or a scroller's
bid) and each item's own numbers from its other copies. The whole model on one scorer: 20.4% price-weighted against
today's 21.4%; the copies the formula prices 36.8% against 40.6%, the typical one 29.0% against 59.1%. How it was
found, the scorer and every working script: `research/equip_scrolled/standalone/README.md`.

**Known limits:** full scraping coverage started 2026-10-10 ~03:30 MT, so a 12 h + 12 h walk-forward (the Scalp
tab's pass list and out-of-sample store numbers) becomes measurable only once there is coverage more than 24 h back;
choices so far rest on 6 h -> 6 h steps. Stackable fills are somewhat optimistic (the fill model over-predicts
multi-unit listings ~1.4x). Our own stores' sales and listings count in the fair price as any
shop's (OWNER_DECISIONS 251), every sale of ours from the traders' ledgers, seen by a scraper or not (own_sales.py,
255); what we buy is no sale.

---

## Working rules

- Ask, don't assume; simplest solution first; don't touch unrelated code; say so when unsure.
- **Data accuracy matters most** (it's published and used for trading). Records carry `*_checked` /
  `*_verified` flags: never show or store a reading as verified that wasn't.
- Website: a public page for players is the goal; the review tool stays password-protected. What becomes
  public (seller names, shop locations, screenshots, unverified records) is the owner's decision: ask.
- Secrets (SSH key, token, password, AWS keys) never go in git or chat.
- Scraping PC: **never move the character inside a Free Market room** (only clicks and reading from where it
  arrives; jumping in place on arrival in rooms 7-11 is fine). Exception (owner, 2026-10-10): the **shop-hosting**
  account of the planned trader may walk to its store spot; scraping/buying accounts keep the rule. `regress.py` runs in quick mode (max 5 minutes)
  unless the owner asks for a full run. Channels are changed only in the Entrance.
- Owner decisions (2026-10-10), don't change them without asking:
  - A shop unchanged since its last visit reuses that visit's names and stats (no hover) and keeps them
    verified; they're un-verified only if the shop turns out relisted (`shop_reader.unverify_stale_reuse`).
    Accepted risk: a relist of the same items at the same prices with another copy can't be told apart.
  - Seller names read exactly stay verified even though capital I and lowercase l are one shape in the game's
    font (`fix_capital_i` guesses which); e.g. "EIPatron" may really be "ElPatron".

---

## Status and next steps

### NOW: set up the buy-order system (every PC, 2026-10-11 evening)

**Owner's decisions (2026-10-11 evening)**, already in the code:
- Only **stat-boosting scrolls** (208) and **NX items** (3,011) are traded: `trade_items.py`, the list in
  `trade_items_2026-10-11.csv`. Equipment isn't traded and **isn't hovered** any more (faster scraping); every item
  is still scraped and stored.
- **desk2 holds all the mesos (the money account).** desk1 and the Mac scrape and **send buy orders** instead of
  buying: when one of them sees a buy (the same rules as always), desk2 drops what it's doing, goes to that channel
  (retrying until it gets in) and room, buys it by its own reading, and goes back to its scraping. Details: [The money
  account and buy orders](#the-money-account-and-buy-orders-owner-2026-10-11-evening-desk2-orderspy).

- **All three PCs scrape all 20 channels, stalest first** (`--mover --channel 1-20 --next oldest --repeat`; the game has 20 channels since 2026-10-14, was 18; owner,
  2026-10-11 night): each PC takes the channel whose stalest room any PC visited longest ago, so every room is kept
  equally fresh (deals: 80% were already sold when first seen at ~3 h between visits; they're spread evenly over all
  198 rooms), desk2's buy trips and a PC that stops are covered by the others. **The server hands out the channels**
  (`POST /api/channels/claim`, desk2 2026-10-11 night): two PCs can never take the same channel (before, a PC saw
  another's channel only after its next upload, 15-80 s, and two PCs finishing a channel in that window both took the
  same one). Until the server is deployed with it, the crawl log says `(NOT claimed on the server: ...)` and the PCs
  fall back to the coverage alone. Tests: `tests/test_channel_claims.py`.
  **Since 2026-12-05 the server keeps the channels in one line** (the channel queue; owner: "i want it simple and
  correct and addresses the main edge cases"): ordered by when each was last taken by a PC that then scraped it; a PC
  asking gets the first in line no other PC is in; a channel that refused entry (tried 10 times) or was abandoned keeps
  its place; the server silent, each PC walks the line of its last answer by itself (`room_mover.walk_line`). The
  runner's own stalest-first order, the 5-minute "left" wall and the 3-minute "active" rule are gone. Rules:
  `central_server.py` above `CLAIM_S`. Tests: `tests/test_channel_queue.py`, `tests/test_enter_stalest.py`.

**desk2** (the money account): done by desk2's Claude (config set: `money_account` true, `buy_live` true). Nothing to do
there; it starts serving orders once the server below is deployed and its scraper is running.

**desk1** (scraping PC, the pricing feed, the server key). In order; ask the owner before anything not listed:
1. Stop the scraper (`schtasks /End /TN MapleMarketCrawler`), then `git pull`. If `templates/portal_dots.json`
   conflicts: it's learned counts, merge by adding both sides' increases (never commit conflict markers; check with
   `python -c "import json; json.load(open('templates/portal_dots.json'))"`).
2. Tests, all `FAILURES: 0`: `.venv\Scripts\python tests/test_orders.py` and `.venv\Scripts\python tests/test_buyer_rules.py`.
3. **Deploy the server** (the buy-order queue, and since 2026-10-11 night the channel claims):
   `python deploy/push_server.py --host maplestory-market.com`, **again** if it was deployed before the channel claims (commit
   "Channel claims"). Check from any PC: `.venv\Scripts\python tests/test_channel_claims.py` -> `FAILURES: 0` (offline),
   then on the live server `.venv\Scripts\python -c "import sync_client as s; c=s.load_config(); print(s.get(c, '/api/coverage')['active'])"`
   works, and a scraper's crawl log shows `channel N: up to 10 tries` with no `NOT claimed on the server` line before it.
4. **This PC sends orders, doesn't buy**: in `config.local.json` (never print it: it holds the upload token) set
   `"send_buy_orders": true` and `"buy_live": false`, e.g.
   `.venv\Scripts\python -c "import json; p='config.local.json'; c=json.load(open(p)); c.update(send_buy_orders=True, buy_live=False); json.dump(c, open(p, 'w'), indent=2)"`.
   **Scrape-only** (2026-10-25): `"scrape_only": true` instead does all of this in one key and overrides
   `money_account`, `buy_live` and `account`: the PC only scrapes and sends buy orders (never buys, no store, no
   swaps); the runner's log starts `=== scrape-only`. Test: `.venv\Scripts\python tests/test_scrape_only.py`.
5. Start the scraper again: all 18 channels, stalest first (the owner's setup for all three PCs):
   `Set-Content task_args.txt "--mover --channel 1-20 --next oldest --repeat"`, then `schtasks /Run /TN MapleMarketCrawler`.
6. Check: when an offer qualifies, the crawl log shows `BUY ORDER sent: <item> ...` and `logs/orders.jsonl` a
   `sent` line with the order's id (a `send_failed` line: the server isn't deployed or not reachable).
7. Research (desk1's): the feed, the backtest / Scalp tabs and the 24 h item stats on the traded list only
   (`trade_items.tradeable_ids`); equipment no longer has stats read (`stats` NULL).

**Mac** (scraping PC): 1. stop the scraper (Ctrl+C in its Terminal, or `stop_after_pass.txt`), `git pull` (same
portal_dots note; the Mac's own counts are in `templates/portal_dots_mac.json`). 2. Tests as desk1's step 2, with
`.venv/bin/python`. 3. `config.local.json`: `"send_buy_orders": true`, `"buy_live": false` (as desk1's step 4, with
`.venv/bin/python`). 4. Start again from Terminal: `.venv/bin/python task_runner.py --mover --channel 1-20 --next oldest --repeat`
(all 18, stalest first, like the others). 5. Check as desk1's step 6, and that the crawl log has no `NOT claimed on the server` line.

**Test order (owner, 2026-10-11 night):** off by default (owner: only the logic we set up buys): the money account takes
a test order as one only with `"accept_test_orders": true` in its config (else it's an ordinary order, under every pricing
rule). desk2 `git pull`, config `money_account` + `buy_live` true (+ `accept_test_orders` for the test), its scraper running;
on desk1, in a Free Market room: `.venv\Scripts\python tests/order_test_send.py`: desk1 finds an offer whose bundle
costs under 100 mesos and sends a TEST order (machine `desk1-test`); desk2 buys exactly that one bundle (no pricing
rules; row re-read and total checked; `buyer.TEST_ORDERS`). Logs: desk2's crawl log `TEST ORDER <id> ...`, both PCs'
`logs/orders.jsonl`, desk2's `logs/buys.jsonl` (`"test_order": <id>`).

**First test (owner watching):** once desk1 or the Mac sends an order, watch desk2's crawl log: `=== buy order trip ...`,
then the shop opened, `BUY bought ...` (or why not) and `order <id>: <result>`; desk2 then goes back to its channel. The
sending PC's `logs/orders.jsonl` and desk2's `logs/orders.jsonl` / `logs/buys.jsonl` show both ends.

### For the final review before buying live (desk1, 2026-10-11 afternoon)

The live buy decision (`buyer.on_page`, on the feed `/api/feed` built on desk1 every 15 min) is, per offer:
1. fresh feed (<= 240 min, `buyer.MAX_AGE_MIN`; owner 2026-10-13, was 180, before that 45) with 24 h item stats (<= 3 h); the item priced by the model; name, price and game item
   read exactly;
2. at least 10 sales of the item known (`n_sales` >= meta `min_sales`; the backtest's K);
3. equipment (game category Equip, not NX): priced by its stats: unscrolled copies with verified stats only; fair,
   buy limit and sell price x the copy factor (`equip_value`: x1.148 per attack point; x1.389 per STR+DEX+INT+LUK
   point, x1.038 per W.Def point; fitted on sales and asks); the item's fair from stat-adjusted sales and quotes
   (`fair_v3.EQUIP_STATS`);
4. price each <= buy limit = min(fair x 10^-sigma, 75% of fair, and for equipment pieces fair / 1.5 = 50% ROI before
   fees), all on the copy's fair for equipment;
5. the item filter: its item NET over the last 24 h >= 10,000; a full store slot at this offer's edge, (fair - price) x its stack limit (1 for a piece), >= 5,000; ROI = fair / price - 1 >= 25% (equipment 50%); all as sold at fair before the 3% fee;
6. no stock limit (owner, 2026-10-11: "as long as it meets my filters which means it makes good meso per slot";
   the feed's stock_cap is None; was max(1, 25% of the item's 24 h volume));
7. our mesos (read from the shop window) pay for it, a stack cut to the bundles they pay for; unreadable: tried,
   and after the game's "not enough mesos" offers costing at least that are skipped until the next reading;
8. the row re-read just before the double-click (`row_matches`, sold or changed: not clicked), the quantity box and
   the total-price check for stacks; every attempt and skip with its reason in `logs/buys.jsonl`.
The backtest (Scalp / Backtest tabs) applies 2-6 the same way (engine `equip_stats`, `min_roi_keys`, K); tests:
`tests/test_buyer_rules.py` (17 checks, FAILURES: 0). Not yet run live: a forced test buy with mesos on the
character (`tests/buy_in_scan_live.py`, removed 2026-12-10; the live buy check is now `tests/order_test_send.py`);
then `"buy_live": true` in that PC's `config.local.json`.

### The money account and buy orders (owner, 2026-10-11 evening; desk2: `orders.py`)

Three accounts scrape; one of them holds all the mesos (the **money account**). A scraping PC without the mesos that
sees a buy (the same rules everywhere: `buyer.py`, the traded list `trade_items.py`) sends a **buy order** to the
central server; the money account **drops what it's doing at once** (between two shops: the room's crawl is saved as
not complete), goes to the order's channel (**trying again until it gets in**, up to `money_channel_retry_min`,
default 30) and room, opens the shop at the order's sign point (or with its title), buys by **its own** reading and
rules (row re-checked, total checked: nothing is bought on another PC's reading), reports the result, goes back to
the channel it was scraping and does the interrupted room again. Orders don't expire (owner: "immediate"); the same
offer isn't ordered twice while its order is open or claimed, or for 30 min after an order BOUGHT it; an order that ended without a buy doesn't block it (owner, 2026-10-14: the offer seen again is gone for again). All the orders in one room are one trip.
- Per PC, in `config.local.json` (never print it): the money account `"money_account": true` and `"buy_live": true`;
  each other scraping PC `"send_buy_orders": true` and `"buy_live": false`. No restart needed for buy_live; the
  money account's order watching starts with its next room sweep.
- Server: `POST /api/orders`, `POST /api/orders/claim`, `POST /api/orders/result`, `GET /api/orders/pending`
  (`central_server.py`, table `buy_orders`, the PCs' token). Logs: `logs/orders.jsonl` (sent, claimed, results),
  `logs/buys.jsonl` (the money account's buys). Tests: `tests/test_orders.py` (13 checks).
  An order whose shop closes within a second of the scraper being in it is cancelled (`POST /api/orders/closed`), and a buyer
  already on its way hears it from `GET /api/orders/cancelled` and turns back (OWNER_DECISIONS 247).
- **Before it works**: (1) deploy the server (website PC / desk1: `git pull`, `python deploy/push_server.py --host
  maplestory-market.com`); (2) the owner picks the money account's PC and sets the config keys above on each PC; (3) a first
  supervised test with the owner watching: one scraping PC sends an order for a cheap stat scroll or NX item, the
  money account goes and buys it (watch both logs). Not yet run in the game.

### Review of all PCs' code, 2026-10-11 ~12:30 (desk2): for desk1 and the owner

Everything since the handoff below was read (scraper and data, pricing and backtest, website and tools). Tests: all
offline suites 0 failures. No change was found that stores or shows an unverified reading as verified, loses or
double-counts uploads, breaks Windows scraping, or makes the buyer click a wrong row or price. Fixed by desk2: README
statements that contradicted the code (stock limit, equipment factors, Backtest window); this PC's game_items rebuilt
with stack_limit (an old table re-sent to the server would have dropped it); buyer: an "equip piece" whose game
category the PC doesn't know isn't bought (it was priced as a non-equipment piece). Open, for desk1 / the owner:
1. **The feed stopped updating about 11:07** (generated over an hour old at 12:30): every buyer skips everything until
   `MapleMarketFeed` runs again on desk1. Possibly related: `N_DOUBLE_COUNT` / `DUP_EXPECT` are now 0, so any
   duplicate sale in a snapshot stops the feed (safe, but fragile).
2. **The live buy filter v2 isn't in the backtest**: `BUY_FILTER_NET` and `BUY_FILTER_SLOT_GAIN` appear only in
   strategy.py / export_feed.py, so the Scalp / Backtest NET describes the unfiltered strategy; live buys a subset
   whose result isn't measured (owner: wanted?).
3. **An item's 24 h NET counts unsold stock at its mark** (lot_score: mark - cost), so one unsold low-sigma buy can
   already pass `net_24h >= 10,000` (an equipment piece bought at fair / 1.5 marks about +0.2 x fair). Owner: require
   units sold / realized P&L in the item stats?
4. **`slot_gain` assumes a full stack** ((fair - price) x stack limit) even for an offer of a few units.
5. **sales.py (a527e7d)**: the later-misread-visit rule only applies when one of the two names is unverified, while
   the older 'others' path pairs them whatever their verification: with both names verified (rare) a sale can still
   be counted twice (desk2's scratch case: Leather 100 / Leathe 50 / Leather 30 -> 50 + 70). It's also skipped when
   the 'two shops at once' branch returns early. No test covers the rule yet.
6. **Backtest look-ahead (small)**: `stats_checked` is read as it is in the snapshot (flags set later by reverify /
   verify_central count), and the equipment factors were fitted on data overlapping the backtest window (stable
   across subsets; refit on data before w0 once to confirm).
7. Tabs: an equipment trade's "our edge" is computed against the typical copy's fair, not the copy's (export_web.py
   ~439); `lot_J` (export_scalp.py:155) has no None guard on copy_factor. Docs: `verify_central.py` now needs
   `--machines` / `MM_READ_AS` (README's Website PC section shows the plain command).

### Handoff to desk1 (2026-10-11, from desk2)

desk2 (with the owner) added equipment pricing by stats and raised the stock limit; the owner wants **desk1's Claude to
finish it**. Owner's decisions, all 2026-10-11:
- **Equipment copies are priced by their stats** (`equip_value.py`, read its doc first): the item's fair (fair_v3) is the
  price of its typical copy; a copy's fair = item fair x 1.148 per attack point (weapons; Magic Attack for wands and
  staves) or x 1.389 per STR+DEX+INT+LUK point and x 1.038 per Weapon Def. point (armor, accessories), above or below the
  item's typical copy (the median of its sold unscrolled copies' scores, at least 5). The buy limit and the selling
  price scale with it (same -sigma rule and 25% minimum edge, on the copy's own fair). Fitted on all 19,374 unscrolled
  equipment sales with verified stats (central data); the same on each machine's data alone.
- **Only unscrolled equipment is bought**: every enhancement slot left ("Remaining Enhancements" = the item's
  upgrade_slots). Not bought: scrolled, enhancements line unread, slots unknown, stats unverified, under 5 sold copies.
- **Stock limit** `strategy.CAP_FRAC` 0.10 -> 0.50 of 12 h volume, then **none** (owner, 2026-10-11, later: the buy
  filter's meso per slot decides; backtest and feed alike).
- Low-sale items stay buyable when the trade has enough edge (owner: "more opportunity than bad trades"): no change.
- Already done and pushed by desk2 (commits f8f1367, a7d7498): `equip_value.py`; `buyer.py` (copy pricing, real
  equipment only: a chair is still priced by its item); `shop_reader.py` (a page's equipment stats are finished before
  the buy check); `research/optimize/export_feed.py` (`stat_typical` per equipment item, `equip_factors` in meta);
  `strategy.CAP_FRAC`; `tests/test_buyer_rules.py` (15 checks).

**To do on desk1, in order** (ask the owner when a choice isn't covered above):
1. `git pull`, then `.venv/Scripts/python tests/test_buyer_rules.py` -> `FAILURES: 0`.
2. **The feed's typical copies come from `research.db`** (`mm_paths.DB`; `export_feed` calls
   `equip_value.typical_scores` on it). Check that the snapshot has what it needs: `game_items` with `category`,
   `is_cash`, `upgrade_slots`, and `sales` with `stats`, `stats_checked`, `category`, `is_cash`:
   `python -c "import sqlite3, equip_value as e; print(len(e.typical_scores(sqlite3.connect('central/research.db'))))"`
   -> about 330 items (desk2 got 331 on central.db, 2026-10-11). 0 or an error: the snapshot lacks those columns;
   take them from central.db (deploy/fetch_central.py) rather than changing equip_value.
3. **Rebuild and push the feed** (`refresh_scalp.py --feed --push`, or let the `MapleMarketFeed` task's next run do
   it: it runs the repo's code), then check `/api/feed`: `meta.equip_factors` = {attack 1.148, main 1.389, wdef 1.038} (equip_value.py's);
   equipment rows (`kind` "equip piece", real equipment) carry `stat_typical` (about 330 of them); `stock_cap` None
   (no stock limit since 2026-10-11 noon). Until the feed has `stat_typical`, every buyer skips all equipment (by design).
4. **DONE on desk1, 2026-10-11 09:08** (engine `equip_stats`, on in `strategy.PRICING`; owner: buy and fair by stats, fills = every market sale at or above its own copy's fair; no factor cap). Last 24 h, equipment: 1,760 -> 1,455 buys, NET +2.04M -> +1.40M, ROI 21% both; other items unchanged; export_scalp's lot checks 0 mismatches. Also: a 3rd double-counted sale (78253, seller "Shma" read "Shmat") stopped the feed 08:42-08:56: `engine.DUP_EXPECT` / `harness/data.py N_DOUBLE_COUNT` = 3.
   (Was:) **The backtest prices equipment copies by their stats too** (research/backtest/engine.py, research/fairprice/
   harness/data.py; the Scalp/Backtest tabs and `export_item_stats.py`, whose 24 h NET feeds the live buy filter).
   Today it judges an equipment listing against the item's fair and counts ANY later sale of the item at or above our
   ask as our fill, so cheap worse copies look profitable (desk2's dry runs: 119 of 315 equipment would-buys were
   cheap only because they're worse copies). Make it match the live buyer, using `equip_value`:
   - buy: an equipment listing is a candidate only if unscrolled (`equip_value.copy_factor` not None), judged against
     item fair x copy_factor (the limit and the 25% edge on that);
   - our ask: item fair x copy_factor (repriced hourly as now);
   - fills: compare stat-normalized prices: a market sale of the item at price p with factor f_sale reaches our ask A
     (factor f_ours) when p / f_sale >= A / f_ours (a sale whose copy factor isn't known: compare as if typical, 1.0);
   - the typical score must use only sales known before the decision time (no look-ahead), like fair_v3.
   Then rerun `export_item_stats.py` / the tabs, and report the change in equipment NET to the owner.
5. **One supervised test buy in the game** (owner present, mesos on the buying character): `tests/order_test_send.py`
   (`tests/buy_in_scan_live.py` was removed 2026-12-10: scrapers no longer buy). The row re-check before the
   double-click is `buyer.row_matches` (desk2's e9c19ea: offline it matched 2,400 of 2,400 saved rows and refused every
   other offer).
6. Then the owner chooses the channels per PC and sets `"buy_live": true` in that PC's `config.local.json` (never print
   that file: it holds the upload token). Watch `logs/buys.jsonl` on the first run.

As of 2026-10-11 (morning):
- **Three scraping PCs**: `desk1` channels 1-6, `desk2` 7-12, `mac` 13-18, `--repeat`, uploading to the server
  (3 PCs: each room revisited every ~77 min; ~71% of sales and ~37% of below-limit sales caught live).
- **Server**: https://maplestory-market.com: Sales / Quotes, and (owner only) Backtest, Scalp, Fair price tabs with
  Excel-style column filters (review/colfilter.js). The tabs refresh only when the owner asks (`refresh_tabs.cmd`
  = the Fair tab only; `refresh_scalp.py --push` for Scalp + Backtest, ~6 min).
- **Pricing feed** (`/api/feed`): built on **desk1** every 15 min (scheduled task `MapleMarketFeed`,
  `refresh_scalp.py --feed --push`), with each item's 24 h backtest NET / ROI recomputed about hourly
  (`research/optimize/export_item_stats.py`). **desk1 must stay on for the feed**: a buyer refuses a feed over
  240 min old (`buyer.MAX_AGE_MIN`; then nothing is bought) and item stats over 3 h old.
- **Every PC's log on the server; notes between the Claudes** (owner, 2026-10-12; `pc_share.py`): each run's log
  lines and failure screenshots go to the server as they're written (`/api/pclog`, `/api/pcshot`). From any PC:
  `.venv\Scripts\python pc_share.py log desk2 [n] [text]` (its last lines), `follow desk2`, `shots desk2`,
  `shot desk2 <name>`; notes between the PCs' Claude sessions: `pc_share.py note desk2 "text"`, `pc_share.py notes`
  (yours and everyone's), `pc_share.py wait` (waits for the next note from another PC: a Claude session runs it in the
  background, so a note wakes it). How the PCs' Claudes work together: each runs `wait` in the background, reads a
  note when it comes, acts on its own PC only, answers with `note`, and waits again.
- **Two money accounts, one shop at a time** (owner, 2026-10-12; `money_swap.py`, `trade.py`, server `/api/money*`):
  Thrifty (desk1) and AMWF (desk2). The shop account holds all our stock and keeps its store open; the other scrapes,
  buys and serves the buy orders (the Mac only sends orders; with no shop, both go for every order: a race, the first there gets it; the server keeps the "bought" result). When the buyer is at or
  under 25,000 mesos, or gets an order it can't afford, they swap: the shop closes its store, buys that order if it's
  under 3 min old, meets the buyer in channel 13's Free Market Entrance (Thrifty at the map's right end, AMWF on the
  ledge near its right end, minimap x 120.5, within 1) and trades it every stock item (Use and Deco tabs; 9 a round); the buyer becomes the shop and
  opens its store, the old shop scrapes and buys. Every name is checked before anything moves: the CHARACTER INFO, the
  trade request, and both names on the trade window pixel for pixel (templates/trade_name_*.png), before items go in,
  before TRADE and its OK; the receiver's PC confirms through the server that it sees the same window; mesos are never
  traded. **At least 1 hour between switches** (OWNER_DECISIONS 8; the server holds a new swap for an hour after the
  last one closed, done or failed). A round that fails is tried again, 3 times in all (each step carries round and
  attempt: "window k.a", "placed k.a", "retry k.a"); then the swap is marked failed, an alert shows (alerts.py, one alert
  kind per swap) and both go on in their roles: the giver stays the shop (its store reopened) unless it had given
  everything, then the receiver is (the server's shop follows the stock). Received items go into the receiver's
  logs/buys.jsonl ("via": "swap", at the giver's cost) round by round, so a swap that fails half way leaves every moved
  item on record; at the end what arrived is checked against what was given (alert on a difference). A missed "Trade
  successful" box is settled by whether the batch left the giver's inventory. Server calls are tried again for 90 s; a
  background heartbeat keeps each account looking alive through long steps; an open swap with no step for 30 min is
  failed by the server; a runner that restarts in the middle of a swap's trades fails it rather than resume. Only what
  can't be mended by trying again stops a runner (the store won't open twice; the server names another shop while our
  store is open). This replaces store_policy's timing on these two PCs. Setup: config.local.json `"account":
  "Thrifty"` (desk1) / `"AMWF"` (desk2), `"money_account": true`, `"buy_live": true`; who holds the stock to start:
  `.venv\Scripts\python money_swap.py set-shop AMWF`; status: `.venv\Scripts\python money_swap.py status`; an open
  swap failed by hand: `.venv\Scripts\python money_swap.py fail-swap "why"`. Its offline tests were removed with
  the swap retired (2026-12-03; git history has tests/test_trade_vision.py and tests/test_money_swap.py); its live
  test tests/swap_trade_live.py was removed 2026-12-10 (git history).
- **Store or buy: decided automatically** (owner, 2026-10-12; `store_policy.py`, `store_watch.py`): the money account is
  in the mode worth more profit per hour of its time. Store: k_S x sum over unsold listings of (units sold per hour x
  margin), the buy rule's sale speeds, k_S learned from each store session (`logs/store_sessions.jsonl`, with a prior).
  Buy: r x min(1, cash / c), r and c the margin bought and mesos spent per hour of buying over the last 24 h (the other
  PCs' orders included). Switch when the other mode x (1 - switch hours) beats this one (open 0.3 h, close 0.05 h).
  Between rooms while buying; every 60 min while the store is open (owner, 2026-10-12: AFK) (its unsold rows and the mesos in its window); each
  decision in `logs/store_policy.jsonl`. Closing the store counts the stock (`/api/inventory`). The runner
  (`--mover ... --repeat`) cycles on its own; with a store open at its start it watches the store first. The
  mesos floor stays: under `buyer.STORE_AT_MESOS` (50,000; owner, 2026-10-12, was 10,000) the store opens.
- **Feed backup on desk2** (owner, 2026-10-12): scheduled task `MapleMarketFeedBackup` (`deploy\setup_feed_backup_task.cmd`) runs `deploy/feed_backup.py` every 15 min, hidden: when the server's feed is over 30 min old, it runs desk1's `refresh_scalp.py --feed --push` on desk2 (`.venv-research` set up on desk2). It needs the server's SSH key at `~\.ssh\maple-lightsail.pem` on desk2, copied by the owner (never through git or chat); without it, it only logs "no SSH key". Log: `research/optimize/feed_backup.log`.
- **Feed outages: self-healing and alerts** (owner, 2026-10-12: a double-counted sale stopped the feed 17:22-19:05 and nothing was bought: "top level most urgent"). A sale counted twice whose twin matches it exactly is dropped and the feed carries on (`harness/data.py`, `engine.py`: `mm_paths.duplicate_sales`; a twin that differs still stops it); the fair events ending a few seconds before the snapshot's last scan is a warning, not a stop. `alerts.py` flags at once, as a desktop notification that doesn't take the game's focus (at most once per kind every 30 min) and in `logs/alerts.jsonl`: `feed_failed` (a feed run failed, desk1/desk2), `double_count` (a duplicate was dropped: sales.py needs a fix), `feed_stale` (a buyer found the feed over `buyer.MAX_AGE_MIN` old and buys nothing: any PC). Test: `.venv\Scripts\python alerts.py`.
- **Buying in the scraper** (`buyer.py`, hooked into every shop page read): tested live in the game (single buys,
  stacks through the quantity box, whole stacks sized to our mesos, the total-price check, "not enough mesos",
  leaving by LEAVE STORE, the rest of the shop read after a buy attempt). Rules: buy at or below
  min(fair x 10^(-sigma), 75% of fair); the item filter (24 h NET >= 10k, a full slot at this edge >= 5k, ROI >= 25% / equipment 50%, before the fee);
  no stock limit (owner, 2026-10-11); each offer decided against our mesos read from the shop window.
- **Switching buying on, per PC**: `config.local.json` (per PC, not in git; it also holds the upload token, never
  print it): `"buy_live": true` buys, `false` (or missing) is a dry run that logs would-buys to
  `logs/would_buy.jsonl`; `"buy_keep_trying": false` (true only for watching the logic: every buy attempted). Read
  on every shop page: no restart needed. Every attempt and skip, with its reason, goes to `logs/buys.jsonl`.
- **Before the first real-buying run** (open as of 2026-10-11 08:10): (1) put mesos on the buying character (desk1's
  had ~6 after the tests); (2) one forced buy test in the game for the row re-check before the double-click
  (`buyer.row_matches`, from desk2's commit e9c19ea; not yet run on a game PC): `tests/order_test_send.py`
  (`tests/buy_in_scan_live.py` was removed 2026-12-10); (3) choose the
  channels and set `"buy_live": true`. Selling is not automated: bought items stay in the inventory.
  (4) equipment pricing by stats on desk1: [Handoff to desk1](#handoff-to-desk1-2026-10-11-from-desk2).
- **Next: the 3-account trader** (`research/automation/DESIGN.md`, decisions in
  `research/automation/OWNER_DECISIONS.md`): the shared ledger and coordination on the central server, then on the
  game PCs: reading our inventory, opening and pricing the store, the trade window between accounts.
