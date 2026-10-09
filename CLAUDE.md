# Maple market: project notes for Claude

A scraper for the Free Market of the owner's MapleStory server (the server allows it), and a website that
publishes what's for sale and what sold, for players and for the owner's own trading decisions.

## Two computers, two jobs
- **Scraping PC** (a second Windows PC): runs the game and the scraper, all 18 channels in a loop
  (`--mover --channel 1-18 --repeat`), and uploads its data to the central server every minute.
  Setup: SCRAPER_SETUP.md. Scraper fixes are tested there (they need the game running).
- **Website PC** (Richard's desktop, where this project started): builds the website and the central
  server. It doesn't scrape any more (its config.local.json is removed once the scraping PC takes over).
- Both push to the same GitHub repo (private: https://github.com/xthddrt/MapleMarket). `git pull` before
  starting work, commit and push small changes often, so the two don't collide.

## How the data flows
```
scraping PC: game -> shop_reader / room_crawler / room_mover -> market.db (SQLite, local)
             sync_client.py (every 60 s, started by task_runner.py) -> HTTPS uploads
central server: central_server.py -> central.db (SQLite) + images/<machine>/captures/... (14 days)
             sales worked out there as scans arrive (sales.record_for_scan; full sales.rebuild after corrections)
             serves the review page (review_server.py + review/review.html), password-protected
```
- `schema.py`: every table and view (scans, listings, crawls, crawl_shops, sales, item_kinds, channel_log,
  game_items, nx_boxes...). Shared by the scraper and the server, so a schema change must be pulled and
  deployed on both.
- `sales.py`: how sales are worked out from successive scans of a shop (sessions, sold, partial,
  sold_on_first_sight). `current_offers` (a view in schema.py) is "everything for sale now".
- `review_server.py`: the current page's API (`/api/sales`, `/api/quotes`, `/api/scan?id=`, `/img?p=`).
  It's an internal checking tool (screenshots, verified flags); the public site is still to be designed.
- `central_server.py`: the review server plus uploads (`/api/ingest`, `/api/files`, `/api/reference`,
  token-protected) and `/api/status`. Standard library only (no pip installs on the server).

## The central server
- AWS Lightsail instance `maple-market`, Canada Central (ca-central-1), Ubuntu 24.04, $12/mo plan,
  static IP 99.79.85.228, daily automatic snapshots (the backups).
- Domain: maplestory-market.com (registered through Lightsail; DNS zone in Lightsail). Caddy serves HTTPS
  (Let's Encrypt, automatic) and proxies to the app on 127.0.0.1:8765. www. redirects to the bare domain.
- On the server: code in /srv/market/app, data in /srv/market/data (central.db, images/), settings in
  /srv/market/env (INGEST_TOKEN, REVIEW_PASSWORD), service `market` (systemd), user `market`.
- Deploy code changes: `python deploy/push_server.py --host 99.79.85.228` (copies central_server.py,
  review_server.py, sales.py, schema.py, review/review.html; restarts the service). New files the server
  needs must be added to FILES in deploy/push_server.py.
- Logs: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@99.79.85.228 "sudo journalctl -u market -n 50"`
- Copy of the live data to work on locally (consistent snapshot, then download):
  ```
  ssh -i ~/.ssh/maple-lightsail.pem ubuntu@99.79.85.228 "sudo sqlite3 /srv/market/data/central.db '.backup /tmp/central.db' && sudo chmod 644 /tmp/central.db"
  scp -i ~/.ssh/maple-lightsail.pem ubuntu@99.79.85.228:/tmp/central.db central/central.db
  ```
  Then run the site locally on it: `MARKET_ROOT=central python central_server.py --port 8765`
  (screenshots won't show unless images/ is copied too; not needed for most design work).

## Secrets (never in git, never pasted into chat)
- `~/.ssh/maple-lightsail.pem`: SSH key for the server (deploying, logs, data copies).
- `~/.maple-market-secrets.json`: the upload token and the review page password.
- AWS profile `maple` in `~/.aws/credentials` (IAM user maple-market-deploy, Lightsail only): only needed
  for Lightsail changes (DNS records, instance, snapshots). The `[default]` profile belongs to another
  project (a Pokémon bot); don't use it here.
- `config.local.json` (scraping PCs only): machine name, server URL, token. See config.example.json.

## Working rules the owner has set
- Ask, don't assume; simplest solution first; don't touch unrelated code; say so when unsure.
- Data accuracy matters most (it's published and used for trading): never show a reading as verified that
  wasn't verified. Records carry *_checked / *_verified flags; keep them meaningful.
- Website: a public page for players is the goal; the review tool stays password-protected. What becomes
  public (seller names, shop locations, screenshots, unverified records) is the owner's decision: ask.
- Scraper only (scraping PC): never move the character inside a Free Market room; regression runs
  (`regress.py`) are quick mode, max 5 minutes, unless the owner asks for a full run.

## Status (2026-10-09)
- Scraper: accurate (audit of the last 24 h: every field checked; remaining unverified items are flagged).
  A full 18-channel pass takes ~4 h.
- Central server: running; first upload from the scraping PC (machine "desk1") pending DNS propagation of
  the new domain, then the review page is live (password-protected).
- Next for the website: design the public page (item search, current offers cheapest first, recent sales
  and price history, channel/room, data freshness, mobile). Then server-side search/paging (the current API
  returns whole lists), monitoring (alert when no uploads arrive), optionally SSH limited to the owner's IP.
