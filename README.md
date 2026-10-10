# Maple Market

A screen-reading scraper for the Free Market of the owner's MapleStory server (the server allows it), and a
website that publishes what's for sale and what sold: the most up-to-date price source for players, and data
for the owner's own trading decisions.

---

## Claude: start here

You were probably given only this repository's link. Do this, in order:

0. If this PC was already set up before 2026-10-09 evening, follow [UPDATE_2026-10-09.md](UPDATE_2026-10-09.md).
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
| `sync_client.py` | Uploads new and changed rows and screenshots to the server every minute |
| `schema.py` | Every table and view (scans, listings, crawls, crawl_shops, sales, current_offers, previous_offers...); shared by scraper and server |
| `sales.py` | How sales are worked out from successive scans of a shop (sold, partial, sold on first sight) |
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
desk2: `10-18`; a lone PC: `1-18`, about 4 hours a pass):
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
python deploy/push_server.py --host 99.79.85.228
```
Copies `central_server.py`, `review_server.py`, `sales.py`, `schema.py`, `review/review.html`,
`review/market.html` (the public page: Sales and Quotes) and restarts the service. A new file the server
needs must be added to `FILES` in `deploy/push_server.py`.
Logs: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@99.79.85.228 "sudo journalctl -u market -n 50"`

---

## The central server

- AWS Lightsail instance `maple-market`, Canada Central (ca-central-1), Ubuntu 24.04, $12/month plan,
  static IP **99.79.85.228**, daily automatic snapshots (the backups).
- Domain **maplestory-market.com** (registered through Lightsail, DNS zone in Lightsail: A records for the
  bare domain and www point to the IP). Caddy serves HTTPS (Let's Encrypt, automatic) and proxies to the app on
  127.0.0.1:8765; www redirects to the bare domain.
- On the server: code `/srv/market/app`, data `/srv/market/data` (`central.db`, `images/`), settings
  `/srv/market/env` (`MARKET_ROOT`, `INGEST_TOKEN`, `REVIEW_PASSWORD`), systemd service `market`, user `market`.
- Switching the server's name: `python deploy/push_server.py --setup --host 99.79.85.228 --domain <name>`
  (keeps the token and password).
- Data: one SQLite database with the same tables as the scraper's, plus `origin` (each machine's row ids ->
  central ids) and `uploads` (last upload per machine). Sales are worked out in visit order: new and
  corrected scans within seconds of arriving; a scan that arrives after later visits were recorded (the other
  PC, a backlog after an outage) makes those be worked out again (at most every 10 minutes when that's more
  than 2,000 scans); everything again after a restart that brings a changed `sales.py` (a deploy).

---

## Working rules

- Ask, don't assume; simplest solution first; don't touch unrelated code; say so when unsure.
- **Data accuracy matters most** (it's published and used for trading). Records carry `*_checked` /
  `*_verified` flags: never show or store a reading as verified that wasn't.
- Website: a public page for players is the goal; the review tool stays password-protected. What becomes
  public (seller names, shop locations, screenshots, unverified records) is the owner's decision: ask.
- Secrets (SSH key, token, password, AWS keys) never go in git or chat.
- Scraping PC: **never move the character inside a Free Market room** (only clicks and reading from where it
  arrives; jumping in place on arrival in rooms 7-11 is fine). `regress.py` runs in quick mode (max 5 minutes)
  unless the owner asks for a full run. Channels are changed only in the Entrance.
- Owner decisions (2026-10-10), don't change them without asking:
  - A shop unchanged since its last visit reuses that visit's names and stats (no hover) and keeps them
    verified; they're un-verified only if the shop turns out relisted (`shop_reader.unverify_stale_reuse`).
    Accepted risk: a relist of the same items at the same prices with another copy can't be told apart.
  - Seller names read exactly stay verified even though capital I and lowercase l are one shape in the game's
    font (`fix_capital_i` guesses which); e.g. "EIPatron" may really be "ElPatron".

---

## Status and next steps

As of 2026-10-09 (evening): **read [UPDATE_2026-10-09.md](UPDATE_2026-10-09.md) first** — what each PC
must do after today's changes.
- **Two scraping PCs**: `desk1` (old PC) scrapes channels **1-9**, `desk2` (new PC) channels **10-18**, both
  `--repeat`, uploading to the server. Repeat mode works live ("pass 1 done ... starting pass 2").
- **2026-10-10, both scraping PCs: `git pull` before the next run.** shop_reader finds tooltips exactly on
  any background (they were cut off over stone and grass: names and stats left unverified), reads the item
  list only from a screenshot showing the cursor parked (desk2 read rows from under a tooltip), and reads a
  name whose end is hidden by its exact start. Website PC: `deploy/verify_central.py` (above) verified 130
  rows from the uploads; the rest have no proof left and wait for the next visit.
- **Scraper**: accurate (a 24-hour audit checked every field; what's still unverified is flagged). On desk2 a
  room takes ~65-90 s to read (OCR threads fixed, 2026-10-09); a 9-channel pass ~2-2.5 hours.
- **Server**: running at https://maplestory-market.com; desk1's history and both PCs' uploads are in.
  **Next: deploy today's server changes** from the website PC ([deploy/DEPLOY_2026-10-09.md](deploy/DEPLOY_2026-10-09.md)):
  sales by visit time, current / previously quoted offers. Until then the PCs must keep to separate channels.
- **Website, next**:
  1. Design the public page with the owner: item search, current offers cheapest first, recent sales and
     price history, channel/room, data freshness, works on phones. The review tool stays as it is, behind
     the password.
  2. Server-side search and paging (the current API returns whole lists).
  3. Monitoring: an alert when no uploads arrive for a while (scraper or game stopped).
  4. Optional: SSH limited to the owner's IP (Lightsail firewall).
