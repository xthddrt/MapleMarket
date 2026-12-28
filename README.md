# Maple Market

A scraper for the Free Market of the owner's MapleStory server (the server allows it), a website with what's for sale, what
sold and a fair price for every item, and buyer/seller accounts that trade on those prices.

---

## Claude: start here

You were probably given only this repository's link. Do this, in order:

1. **Ask the owner which job this PC has. Don't guess.** Then follow its guide step by step; steps marked **Owner** need the
   owner (logins, secrets, admin rights): ask and wait.

   | Job | Guide |
   |---|---|
   | A game PC (scrapers, buyer/sellers): Linux, as all of them are now | [linux/NEW_PC_SETUP.md](linux/NEW_PC_SETUP.md): from nothing to running displays, a new or deleted display, troubleshooting |
   | A scraping PC on Windows or a Mac | [Scraping PC](#scraping-pc) |
   | The website, the central server, research | [Website PC](#website-pc) |

2. Read [CLAUDE.md](CLAUDE.md) (the rules every session follows) and [Working rules](#working-rules) before changing anything.
   What the owner decided, newest last: `research/automation/OWNER_DECISIONS.md` (binding).
3. Before work: `git pull`. After a change: commit and push small changes often (every PC shares this repo).

- **The game was just updated (a patch)?** [PATCH_UPDATE.md](PATCH_UPDATE.md); one session leads.
- **A PC back after a reboot or a power cut:** [linux/AFTER_REBOOT.md](linux/AFTER_REBOOT.md).

The repository is public: no secret, e-mail address or password ever goes in it. Pushing needs the owner signed in to GitHub
on that PC (`gh auth login --hostname github.com --git-protocol https --web`, then enter the code shown at
https://github.com/login/device).

---

## The pieces

```
scraping PC:    game -> packet_shop / shop_reader / room_crawler / room_mover -> market.db (SQLite, one per display)
                sync_client.py, every 60 s while the scraper runs -> HTTPS uploads to the server
central server: central_server.py -> central.db (SQLite); works out the sales; serves the website, the PCs' prices,
                channels and buy orders; works the prices out again every 15 minutes
buyer/seller:   task_runner.py --orders-only: buys on the scrapers' orders, runs our store in between
website PC:     builds the website and the server code; deploys with deploy/push_server.py
```

| File | What it is |
|---|---|
| `task_runner.py` | Entry point of every runner: `--mover ...` scrapes, `--orders-only` buys and sells, `--script FILE` runs one script; starts the uploads |
| `packet_shop.py`, `packet_proxy.py`, `packet_numbers.py` | Shops, rooms and channels read from the game server's own messages; the recorder; the message numbers per game build |
| `shop_reader.py` | Reads a shop window from the screen: seller, title, items, prices, quantities, equipment stats (exact bitmap-font reading, OCR fallback flagged unverified) |
| `room_crawler.py` | Finds the shops in a Free Market room and opens those not read in the last 24 h |
| `room_mover.py`, `channel.py` | Walks between the Entrance and the 20 rooms; changes channel (40; only in the Entrance) and confirms it |
| `login.py` | Back into the game after a disconnect: Login with the game's saved ID, world Windia, CH.18 or another lit channel, Select a character |
| `game_io/` | The game's window, screenshots, mouse and keys: `win.py` (Windows), `mac.py` (macOS), `linux.py` (Linux, the game under Wine); see [MAC_PORT.md](MAC_PORT.md), [LINUX_PORT.md](LINUX_PORT.md) |
| `linux/` | The displays on Linux: building, sandbox, VPN, keepers, shifts ([linux/RUN_ON_OWN_DISPLAY.md](linux/RUN_ON_OWN_DISPLAY.md)) |
| `sync_client.py` | Uploads new and changed rows to the server every minute; deletes old files here |
| `pc_share.py` | Each PC's log and failure screenshots on the server; notes between the PCs' Claude sessions ([below](#watching-the-pcs)) |
| `alerts.py` | Urgent problems at once: `logs/alerts.jsonl` and a desktop notification (at most one per kind every 30 min). Run by itself: a test |
| `schema.py` | The shop data's tables and views (scans, listings, crawls, crawl_shops, sales, current_offers, previous_offers...); shared by scraper and server |
| `sales.py` | The sales: what each read of a shop shows as sold |
| `build_game_items.py`, `wz_reader.py` | The `game_items` table (every item's game data) from the game client's data files; run after a game patch ([PATCH_UPDATE.md](PATCH_UPDATE.md) step 6). `stack_limit` / `stack_limit_source`: how many fit in one slot (slotMax; 100 when the data sets none; equipment and pets 1), checked against every shop stack by `tools/check_stack_limits.py` |
| `pricing.py`, `fair_formula.py`, `equip_feed.py` | The prices and the buy rule ([below](#research-pricing-and-trading)) |
| `buyer.py`, `orders.py`, `traders.py`, `store.py`, `store_policy.py`, `storage.py`, `storage_policy.py`, `npc_trip.py` | Trading ([below](#buy-orders-and-the-buyerseller-accounts)) |
| `central_server.py`, `review_server.py`, `review/` | The server and its pages; standard library only. `review_server.py` run by itself with `MARKET_LISTS=on`: the internal checking tool (`review/review.html`) on a scraping PC's own data |
| `reverify.py`, `regress.py`, `tests/` | Re-checking stored readings against saved screenshots; regression checks |
| `deploy/` | `provision_lightsail.py` (created the server), `push_server.py` (installs/updates the server), `setup_refresh_server.py` (the refresh on the server), `fetch_central.py` (a copy of its data) |

---

## Scraping PC

Every display runs on Linux today: [linux/NEW_PC_SETUP.md](linux/NEW_PC_SETUP.md). Below: Windows (can't get into the
game since 2026-12-17: `packet_numbers.py` imports `fcntl`, which Windows doesn't have), then the Mac, then what is the
same everywhere.

The scraper reads the game's messages and its screen and drives its mouse and keyboard, so a Windows PC or a Mac is
given over to the game while it runs. It pauses whenever another window is in front, and carries on 10 s after the last
keyboard or mouse use.

### 1. The game (**Owner**)
- MapleStory installed and logged in on this PC's own character (one character can't be logged in twice) with the usual
  key settings (M for the minimap, Shift to jump, arrow keys, Esc menu > Change Channel).
- "Save login ID" and the saved password on: after a disconnect the runner logs back in by itself.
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
2. Create `config.local.json` in the `maple-market` folder (see `config.example.json`; never print or commit it):
   ```
   {"machine": "desk2", "server": "https://maplestory-market.com", "token": "<the token>", "interval_s": 60}
   ```
   `machine` must be a name **no PC has uploaded with before** (letters, digits, `-` and `_` only): each PC numbers its own
   rows, and the server tells PCs apart by this name, so a reused name would overwrite that PC's records.
3. Create this PC's database with the game data from the server:
   ```
   .venv\Scripts\python sync_client.py --bootstrap
   ```
   (It refuses if `market.db` already has scans or the name is taken.)

The PC's clock must be right (Windows sets it automatically): the server works out sales from each shop's visits in the
order they happened, whichever PC uploads first.

### 5. Register the scraper task (once; **Owner**, PowerShell as administrator)
The game runs as administrator, so the scraper must too:
```
cd <path to maple-market>
powershell -ExecutionPolicy Bypass -File setup_admin_task.ps1
```

### 6. Run
Pass after pass, the server handing out the channels (below); uploads every minute:
```
Set-Content task_args.txt "--mover --channel 1-40 --next oldest --repeat"
schtasks /Run /TN MapleMarketCrawler
```
- Watch: `logs/crawler.log` (the scrape) and `logs/sync.log` (uploads).
- Stop after the current pass: create an empty file `stop_after_pass.txt` in the folder.
- Stop now: `schtasks /End /TN MapleMarketCrawler`, or `tools/stop_runner.py`, which also lets go of the keys held.
- Code updates: stop, `git pull`, start again.
- One-off runs: `task_args.txt` with e.g. `--mover --channel 6 --rooms 9-11` (rooms route default:
  `17-20,16-13,7-12,6-1`), or `--script tests/<name>.py` for a live test script.
- Scraper fixes are made and tested on a PC with the game. Check: `regress.py` (quick mode).

### macOS (a Mac as scraping PC)
The same scraper with the game's Mac client (CrossOver inside); everything is in [MAC_PORT.md](MAC_PORT.md). In short:
- **Owner**: System Settings > Displays > Color profile > **sRGB IEC61966-2.1** (exact pixels, and ~5 ms less per
  screenshot; with another profile the screenshots are converted to sRGB, within +-1).
- `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-mac.txt` (not requirements.txt).
- **Owner**: System Settings > Privacy & Security: **Screen Recording** and **Accessibility** (and Input Monitoring
  for the F8/F10 hotkeys) for the app Python runs from (Terminal, or Claude), then reopen that app.
- Check: `.venv/bin/python tools/mac_probe.py` (read-only), then `tools/mac_input_test.py --yes` (moves the mouse only).
- Run from Terminal (no scheduled task, no admin):
  `.venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat`; `stop_after_pass.txt` works the same.

### Linux (a Linux PC as scraping PC)
The Windows client under Wine, each game on a display of its own ("Xwayland on :N") in a sandbox, with its own account,
checkout (`~/MapleMarket-N`) and VPN; the PC stays free. Setup: [linux/NEW_PC_SETUP.md](linux/NEW_PC_SETUP.md). How it works, the
keepers, and watching it from away: [linux/RUN_ON_OWN_DISPLAY.md](linux/RUN_ON_OWN_DISPLAY.md). The backend and its settings:
[LINUX_PORT.md](LINUX_PORT.md).
- Python packages: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-linux.txt` (not requirements.txt).
- One look at a checkout's runner: `tools/runner_status.sh`. Check window and templates:
  `DISPLAY=:N MM_NESTED=1 .venv/bin/python tools/linux_probe.py` (read-only).
- Which displays run now: the server's clock (`central_server.py`, "THE SHIFTS"), asked by each PC's timer
  (`linux/shift_follow.sh`).

### How the scraping works, on every PC
- **Shops from the game server's own data** (`packet_shop.py`). On a Linux display `packet_proxy.py` records the channel
  servers' messages to `captures/packets/` (inside the game's sandbox, `linux/packet_redirect.sh`, no sudo); Windows and the Mac
  have no recorder and read the screen. Each shop opened is saved from them instead of scrolling, OCR and hovering: exact
  seller, title, item ids and names, quantities, prices, sold rows and equipment stats (`raw_price` ends "(server data)").
  Anything unsure (no fresh recording, no message after the click, an unknown item or stat) is read from the screen. Settings in
  `config.local.json`: `"packet_shops": false` turns it off, `"packet_capture_dir"` is another folder with
  `proxy-*.jsonl` recordings. Check a recording against what was saved:
  `.venv/bin/python tools/check_packet_shops.py captures/packets/proxy-<time>.jsonl`.
- **A game update can renumber the server's messages.** An unknown game build, or a channel connection that brings no known set
  field in 400 messages, turns packet reading off: everything is read from the screen and the alert `packet_numbers` says so.
  Then [PATCH_UPDATE.md](PATCH_UPDATE.md).
- **The server hands out the channels** (`POST /api/channels/claim`; the rules: `central_server.py` above `CLAIM_S`): one line,
  ordered by when each channel was last taken by a PC that then scraped it. A PC gets the first in line no other PC is in
  (a channel with one busy room or none waits 2 or 3 times as long); a channel that refused entry (tried 10 times) or was
  abandoned keeps its place. While the server is silent each PC walks the line of its last answer by itself
  (`room_mover.walk_line`). Tests: `tests/test_channel_queue.py`, `tests/test_channel_claims.py`, `tests/test_enter_stalest.py`.
- **After a disconnect** the pass in progress ends, and the next one logs back in (`login.py`), walks back to the room's entrance
  if needed (`room_mover.back_to_room_entrance`) and carries on.

### Watching the PCs
The website's PCs tab shows every display. From any PC (`.venv\Scripts\python` on Windows), a display by its `machine` name
(`config.local.json`), not the tab's:
```
.venv/bin/python pc_share.py log mini-4-9 [n] [text]     its last log lines; follow mini-4-9: as they come
.venv/bin/python pc_share.py shots mini-4-9              its failure screenshots; shot mini-4-9 <name>: one of them
.venv/bin/python pc_share.py note mini-4-9 "text"        a note for that PC's Claude ("all": every PC); notes: read them
.venv/bin/python pc_share.py listen                      each new note to this PC as it comes (wait: only the next one)
```
Each PC's Claude acts only on its own PC and answers with `note`.

---

## Buy orders and the buyer/seller accounts

Scrapers never buy. One that sees a buy (`buyer.on_page`, the same rule everywhere) sends a **buy order** to the server;
the server judges it (`central_server._judge_order`) and gives it to a **buyer/seller account** (`traders.py`), which
goes to the channel and room, opens the shop and buys the offer by the game server's list of the shop (the row read on
the screen only when that list can't tell). Between orders those accounts run our store.

- **Per display, in `config.local.json`** (never print it):
  - a scraper: `"scrape_only": true` (scrapes and sends orders, nothing else; it overrides the keys below). Without the key and
    without `money_account` it sends orders too, unless `"send_buy_orders": false`;
  - a buyer/seller: `"scrape_only": false`, `"money_account": true`, `"buy_live": true`,
    `"trade_account": "<the character's name>"`, `"store_slots"` (its permit's; 18 if not given), and if wanted
    `"role": "seller_only"` or `"buyer_only"`. It runs `task_runner.py --orders-only`, the only mode that may buy.
    Without `buy_live` it buys nothing: each order is logged as skipped in `logs/buys.jsonl`.
- **Who gets an order, who sells, the swaps:** `central_server.py`, "buyer/seller accounts". When each account plays:
  the same file, "THE SHIFTS"; the two trader schedules are switched, on the owner's word, by
  `tools/trader_schedule.py`.
- **An offer isn't ordered twice** while its order is open or claimed. An order whose shop closes within a second of the scraper
  being in it is cancelled (`POST /api/orders/closed`), and a buyer already on its way hears it from `GET /api/orders/cancelled`
  and turns back (OWNER_DECISIONS 247). An order's channel is given up after 15 refused tries, 2.25 s apart
  (`room_mover.ORDER_CHANNEL_TRIES`); the store's channel changes go on for up to `"money_channel_retry_min"` minutes
  (default 30).
- **Server:** `POST /api/orders`, `/api/orders/claim`, `/api/orders/result`, `GET /api/orders/pending` (table
  `buy_orders`, the PCs' token).
- **Logs on the display:** `logs/orders.jsonl` (sent, claimed, results), `logs/buys.jsonl` (every attempt and skip with its
  reason), `logs/store_sales.jsonl` (what our store sold), `logs/would_buy.jsonl` (each offer the buy rule takes in a shop read,
  so mostly on scrapers). The website's Buyers tab shows them. Tests: `tests/test_orders.py`, `tests/test_buyer_rules.py`,
  `tests/test_traders.py`, `tests/test_scrape_only.py`.
- **A test order:** `tests/order_test_send.py` on a scraper standing in a room sends an order for one bundle costing under 51
  mesos (`buyer.TEST_MAX_MESOS`), from the machine `<pc>-test`. The server judges it like any order (one that is no buy at our
  prices is closed); a buyer then buys one bundle without its own pricing rules, only with `"accept_test_orders": true`, else
  nothing.
- **The prices:** pulled from the server (`/api/feed`, equipment `/api/equip-feed`). With a feed over 240 min old
  (`buyer.MAX_AGE_MIN`) nothing is bought; the alert is `feed_stale`.

- **Mesos are never traded between our accounts** (each trade loses the fee; OWNER_DECISIONS).

The first design (accounts trading their stock and mesos, `money_swap.py`) was taken out on 2026-12-28 (OWNER_DECISIONS 346;
the code: commit bc4414e): `research/automation/DESIGN.md`.

---

## Website PC

Builds the public website and the central server code. It needs no game and no `config.local.json`.

### 1. Software
```
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id GitHub.cli -e
gh auth login --hostname github.com --git-protocol https --web
git clone https://github.com/xthddrt/MapleMarket.git maple-market
```
The server code uses only Python's standard library, so the website and its deploys need no pip installs (from
requirements.txt: `boto3` for Lightsail changes, `numpy` for `tools/market_tape.py`, the rest for `deploy/verify_central.py`).

### 2. Secret files (**Owner**: copy from the PC that set up the server, by USB stick or a password manager)
- `~/.ssh/maple-lightsail.pem` (`chmod 600`): SSH key for the server (deploying, logs, copies of the data).
- `~/.maple-market-secrets.json`: the upload token and the website's password.
- Only if Lightsail itself needs changing (DNS records, the instance, snapshots): the `[maple]` section of
  `~/.aws/credentials` (IAM user `maple-market-deploy`, Lightsail access only). The `[default]` profile there
  belongs to another project (a Pokémon bot); never use it here.

### 3. The central data on this PC
What the scraping PCs upload lives on the server: shop reads and offers for good, room visits and log lines for a day. For a
current copy (a consistent snapshot, downloaded to `central/central.db`, kept out of git):
```
python deploy/fetch_central.py             # --delta: only the rows added since the last fetch
```
Open it with any SQLite tool, or run the site locally on it, then http://localhost:8765 (no password locally):
`MARKET_ROOT=central python central_server.py --port 8765` (not on Windows, which has no `fcntl`).

For research, only the sales and quotes, without the whole database: `tools/market_tape.py pull` (to `central/tape/`).

Corrections worked out from the uploads (proof only) are sent with `deploy/verify_central.py` (`--apply`; `--machines` and
`MM_READ_AS` in its description) to `POST /api/correct`; the server keeps each one over later uploads of the row (table
`corrections`), unless the PC itself changes the value. No PC has uploaded screenshots since 2026-11-24, so its checks that read
those find nothing newer.

### 4. Deploy
Push first, then:
```
python deploy/push_server.py --host maplestory-market.com
python deploy/setup_refresh_server.py      # too, when the change touches the refresh's code (CLAUDE.md, Deploys)
```
The first copies the files in its list `FILES` (a new file the server needs must be added there) and restarts the service; the
second installs this checkout's committed code for the 15-minute refresh (`--status`: its timer and last run).
Logs: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com "sudo journalctl -u market -n 50"`

---

## The central server

- AWS Lightsail instance `maple-market`, Canada Central (ca-central-1), Ubuntu 24.04, $12/month plan (2 GB RAM; moving to a
  bigger one: [HANDOFF_2026-11-24_SERVER.md](HANDOFF_2026-11-24_SERVER.md), "What's left", 2), static IP **16.55.71.78**
  (scripts use the name), daily automatic snapshots (the backups).
- Domain **maplestory-market.com** (registered through Lightsail, DNS zone in Lightsail: A records for the
  bare domain and www point to the IP). Caddy serves HTTPS (Let's Encrypt, automatic) and proxies to the app on
  127.0.0.1:8765; www redirects to the bare domain.
- On the server: code `/srv/market/app`, data `/srv/market/data`, settings `/srv/market/env` (`MARKET_ROOT`, `INGEST_TOKEN`,
  `REVIEW_PASSWORD`), systemd service `market`, user `market`; the refresh's code `/srv/market/refresh`, what it keeps between
  runs `/srv/market/lean`.
- Switching the server's name: `python deploy/push_server.py --setup --host maplestory-market.com --domain <name>`
  (keeps the token and password).
- Data: `central.db`, the same tables as the scraper's, a shop read, room visit and channel log line also with its PC and that
  PC's row id (`machine`, `local_id`), and `uploads` (last upload per machine). Beside it: `ops.db` (buy orders, channel claims,
  the traders), `money.db` (who was scraping when), `buy_level.db`, `low_history.db`. No screenshots are kept but the PCs' failure
  shots (a week) and the picture of a buy order's row (3 days, in `ops.db`).
- Sales are worked out every 10 minutes from the scans at least 10 minutes old, in visit order, each once; everything again
  only on a start with `MARKET_SALES_REBUILD=1`.
- Every sale of our own stores counts in the market's sales, seen by a scraper or not (`own_sales.py`, OWNER_DECISIONS 255); their
  offers count as any shop's (251); what we buy is no sale.

### The website's tabs
Fair price (`review/fair.html`), Variants (`variants.py`), PCs (`review/pcs.html`), Buyers (`buyers.py`), Whispers
(`whispers.py`). The live site asks for no password; with `REVIEW_PASSWORD` set, every tab but PCs asks for it.
- The server refreshes the Fair and Variants tabs and the buyers' prices by itself every 15 minutes, at :05, :20, :35 and :50
  (`mm-refresh-fair`, `research/lean/refresh.py --feed`).
- Off, their code kept: Sales and Quotes (`review_server.LISTS_ON`, the environment's `MARKET_LISTS=on`), Gear
  (`central_server.GEAR_ON`; OWNER_DECISIONS 339). Their links hidden: Deviation (`/deviation`) and Equipment
  (`/equip-deviation`), refreshed only when asked for from their pages. Backtest and Scalp are retired (`/backtest` and
  `/scalp` go to `/fair`).
- **Don't run the PC refreshes of before**: `refresh_tabs.cmd` / `refresh_tabs.sh`, `refresh_scalp.py --fair` or
  `--feed` with `--push`, and the feed, Fair and feed-backup tasks (`deploy/setup_*_task.cmd`) put the models of before
  2026-12-06 over the live prices; `refresh_lean.sh` publishes `state.db`, the kept state of then, not the
  `sales_fair.db` the server goes on from.

---

## Research: pricing and trading

Everything is under `research/` (code and notes in git; caches, pickles, exports and logs are gitignored and rebuilt
from the data). Which Python and how a backtest is scored: [CLAUDE.md](CLAUDE.md).

**THE PRICES: `pricing.py`** (its docstring has the five steps; every number that differs by kind is one row of
`pricing.KINDS`, but for equipment's `FEW_SHARES`).
- **The fair** (`fair_formula.py`, the Fair tab's): the blend of the sales median and the quote median over its kind's premium,
  smoothed (OWNER_DECISIONS 215, 216, 330 to 332).
- **Our store lists at the fair** and cuts the price by 10% x 250k / (fair + 250k) at the first set-up after every 30
  more minutes in the store (one cut a relist, the timer from 0 again there), with no end to the cuts (an NX piece:
  never under the palette floor); no other seller's offer moves it (OWNER_DECISIONS 227, 233, 282, 308;
  `pricing.list_price`, `pricing.cuts_due`, `store.plan`).
- **Relists** (`store_policy.timed_relist`): a store up for 30 minutes, or sooner once 9 of its items are due a cut
  (OWNER_DECISIONS 237), is closed the moment nobody is in it and set up again in another room (299); when that relist
  would be short of 18 and storage can fill it, it goes to storage first (235; `storage_policy.short`).
- **What we buy on** is the lower of the two medians, every kind (OWNER_DECISIONS 250), by the same five steps for every
  item (fair, list fair, list price, bid, buy line); the list price there is a careful resale price, not the store's.
  The bid is the lower of 0.80 x that list price x the chance it sells and what leaves the kind's minimum profit after
  the fee, never over the formula's fair. The chance: N x fair / (N x fair + 250,000), N = sales N + quotes N / 20
  (OWNER_DECISIONS 222, 224, 226, 308). An equipment copy with 1 or 2 identical sales: 1/2 or 3/4 of the bid. The held
  items have their own rates (`pricing.HOLD_BIDS`, 344).
- Another seller's offer at or under our buy level (0.80 x our list price x chance) is a bargain, no price to go by for the
  list fair (the list price's cut and the buy line count every offer; OWNER_DECISIONS 223).
- The scraper (`buyer.on_page`), the server (`central_server._judge_order`) and the buyer (`buyer.order_units`) ask the same
  functions. Tests: `tests/test_pricing.py`, `tests/test_store_price.py`.
- **What we trade** (`trade_items.py`): NX, stat scrolls, throwing stars and bullets, Etc and Use items, less
  `not_traded.json` and what is time-limited or untradable; no Setup items; equipment copies by `equip_feed.py`.
  Everything is still scraped and stored.

| Path | What it is |
|---|---|
| `research/automation/OWNER_DECISIONS.md` | what the owner decided, numbered |
| `research/lean/` | the server's 15-minute refresh: `sales_fair.py` (the fairs), `feed.py` (the buyers' prices) |
| `research/bt/` | backtests on the market tape (`tools/market_tape.py`); `rolling_cv.py`: how they are scored |
| `buy_level.py` | our buy level, the most we'd pay for one, on the Fair and Variants tabs: now, and the replay of its past (OWNER_DECISIONS 238); `/api/buy-level?key=` |
| `level_store.py` | that line's whole history, saved (`buy_level.db` beside central.db) and gone on with after every 15-minute refresh by a low-priority process of the server; a new buy rule is in it from then on, the past stays as drawn (`--again`: all of it again, on the owner's word; OWNER_DECISIONS 241) |
| `never_sold.py` | the items and equipment variants offered but never seen sold, on the Fair and Variants tabs (OWNER_DECISIONS 315): read from the refresh's state, in none of the files the buyers price by |
| `gear.py` | the Gear tab: the dearest set of equipment each class can wear at each level, by our fair (OWNER_DECISIONS 335); `/api/gear` |
| `research/equip_scrolled/` | the equipment model by stats (below) |

**Equipment on the website.** An equipment copy's group is its item, stats and slots left; its fair comes from the sales and
offers of identical copies by the same formula as every item (`equip_feed.price`, `research/lean/sales_fair.py`). The item's own
line on the Fair tab is the price of its normal copy (the group sold most): each copy's sale counts as what the normal copy
would have sold for. The Equipment tab sets each copy offered in the last day against its own group's fair. The models that
priced copies without identical ones by their stats (the ladder, `research/equip_scrolled/model.py`; before it `equip_value.py`)
no longer run on the website. The formula before the ladder (on the website from 2026-11-17 to 11-20,
`research/equip_scrolled/ledger_price.py`): `research/equip_scrolled/standalone/FORMULA.md`, how it was found
`research/equip_scrolled/standalone/README.md`.

**Records of October and November** (what was tried and why; the refresh still uses
`research/optimize/export_deviation.py`, and `store_policy.py` `mesos_filter_params.json` beside it):
`research/HANDOFF.md`, `research/fairprice/` (fair_v3 and FAIR_V2/FAIR_V3 docs, the scoring harness),
`research/backtest/` (the engine; `README_backtest.md`), `research/optimize/` (`strategy.py`, the Scalp strategy;
`RERUN_RESULTS.md`; `DEVIATION_SCURVE.md`), `research/CODE_REVIEW.md`, `research/automation/DESIGN.md` (the 3-account
trader). `research/mm_paths.py` has their snapshot paths. Their packages: `research/requirements.txt`, in a venv of its
own (`.venv-research`, Python 3.12 or older).

---

## Working rules

- Ask, don't assume; simplest solution first; don't touch unrelated code; say so when unsure.
- **Data accuracy matters most** (it's published and used for trading). Records carry `*_checked` /
  `*_verified` flags: never show or store a reading as verified that wasn't.
- Website: a public page for players is the goal. What becomes public (seller names, shop locations, screenshots, unverified
  records) is the owner's decision: ask.
- Secrets (SSH key, token, password, AWS keys) never go in git or chat.
- **A scraper never moves its character inside a Free Market room** (only clicks and reading from where it
  arrives; jumping in place on arrival in rooms 7-12 and 17-20 is fine). Exception (owner, 2026-10-10): a **shop-hosting**
  account may walk to its store spot. Channels are changed only in the Entrance.
- `regress.py` runs in quick mode (max 5 minutes) unless the owner asks for a full run.
- Owner decisions (2026-10-10), don't change them without asking:
  - A shop unchanged since its last visit reuses that visit's names and stats (no hover) and keeps them
    verified; they're un-verified only if the shop turns out relisted (`shop_reader.unverify_stale_reuse`).
    Accepted risk: a relist of the same items at the same prices with another copy can't be told apart.
  - Seller names read exactly stay verified even though capital I and lowercase l are one shape in the game's
    font (`font_reader.fix_capital_i` guesses which); e.g. "EIPatron" may really be "ElPatron".
