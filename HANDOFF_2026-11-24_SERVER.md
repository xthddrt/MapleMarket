# Handoff, 2026-11-24 evening: a lean central server and the website refreshed on the server

For the next Claude session (owner continuing at home). Read this, then `git pull` in MapleMarket and client-server.

## What the owner asked for

1. **The server stores only what is needed.** No shop screenshots on the server, and none taken by the scrapers. Packet data checks the scraped rows now.
   The one picture kept is a minimal reference image on each buy trigger, for the buying account. Owner: "check all areas and redesign what goes into the server and make it as lean and efficient as possible."
2. **The server refreshes the website itself:** the Fair price, Deviation and Equipment deviation tabs every 6 hours. The pricing feed, stale since 2026-11-17, refreshes automatically too.
3. **A bigger Lightsail plan** to make the refresh faster. The 2 GB plan swaps.

## Done (pushed to main: MapleMarket `0ee8733` and the commit with this file)

| What | Where |
|---|---|
| Deleted the server's 47 GB of screenshots and an 833 MB stale snapshot (owner approved). The disk went from 98% to 14% full, 50 GB free. | server `/srv/market/data/images/*/captures`, `/tmp/mm_snap.db` |
| The server keeps no screenshots. `/api/files` counts and drops whatever an old PC still sends. | `central_server.py` `store_files` |
| PC failure shots kept 7 days (they were kept forever). central.db's WAL (it was 1.2 GB) is size-limited to 64 MB (`journal_size_limit`), with an hourly PASSIVE checkpoint that takes no lock. (2026-11-25: the first version, a TRUNCATE checkpoint under write_lock, held up every upload 12:03-12:17 CST.) | `central_server.py` `open_db`, `cleanup_images`, `PC_SHOT_DAYS` |
| Each buy order carries `ref_image`: the offer's row, about 204×38 px, base64 WebP, a few KB, at most 64 KB. The server empties it after 3 days. Clients get it in the claimed order (`SELECT *`). | `buyer.py` `_row_ref`; `central_server.py` `ORDER_COLS`, `REF_IMAGE_DAYS`, column added in `open_ops_db` |
| The scrapers take no room shots, shop crops or tooltips. Failure shots are still taken (the server keeps them a week). `--learn-tooltips` still saves tooltips. | `shop_reader.py` `SAVE_SHOP_IMAGES = False`; `room_crawler.py`; buy trigger traces keep text only (`buyer.py` `Trace`) |
| The PCs no longer send screenshots, and prune room shots whether sent or not. | `sync_client.py` |
| Server-side refresh: `mm-refresh-fair.timer` runs at 00:20, 06:20, 12:20 and 18:20 UTC (`refresh_scalp.py --fair --push --equip-every 0`). `mm-refresh-feed.timer` runs hourly at :05 (`--feed --push`). The same code a PC runs, pointed at the server itself (`MM_SERVER_HOST=localhost`, key `/home/ubuntu/.ssh/mm_local`). Capped at 850 MB RAM plus a 4 GB swapfile, one CPU, lowest priority. One lock, so the two never overlap. Code: `git archive HEAD` in `/srv/market/refresh`. | `deploy/setup_refresh_server.py`; `deploy/fetch_central.py` and `deploy/push_backtest.py` read `MM_SERVER_HOST` / `MM_SSH_KEY` |
| `refresh_tabs.sh` runs beside a scraper: RAM capped below what's free, its own pages may swap, low priority. | `refresh_tabs.sh` |
| Tests updated: `tests/test_prune.py`, `tests/test_trigger_trace.py`. | |

Update the server's refresh code after a commit: `python deploy/setup_refresh_server.py`. Check its runs: `python deploy/setup_refresh_server.py --status`. Deploy the central server: `python deploy/push_server.py --host maplestory-market.com`.

## What's left

1. **Check that the first server refresh finished.** It was interrupted twice: by the pause for the snapshot, and before that during its one-time whole build of the quote store, which took 3.1 GB on a PC and swaps on 2 GB.
   The timers retry by themselves: Fair at the next 00/06/12/18:20 UTC, the feed hourly. Run `python deploy/setup_refresh_server.py --status` and look for `=== feed done` / `=== fair done`.
   Then check the dates: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com 'ls -la /srv/market/data'`. `feed_web` was 11-17. `fair_web`, `deviation_web` and `equip_deviation_web` were 11-24 14:44 UTC.
   If a run fails, the log is `/srv/market/refresh/research/optimize/refresh_scalp.log`. Once the stores exist, a run should take a few minutes.
2. **Upgrade Lightsail to 4 GB** (about $24/mo, 2 CPUs; the owner's choice). The owner started a snapshot at about 00:10 UTC with the server paused, then resumed the server. **Don't build the new server from that snapshot**: it lacks everything uploaded since.
   To do it:
   1. `sudo systemctl stop mm-refresh-feed.timer mm-refresh-fair.timer mm-refresh-feed.service mm-refresh-fair.service market.service`
   2. `sudo sqlite3 /srv/market/data/central.db "PRAGMA wal_checkpoint(TRUNCATE);"`, then `sync`.
   3. Take a NEW snapshot (console: instance `maple-market`, Snapshots).
   4. Create a new instance from it on the 4 GB plan, zone ca-central-1a.
   5. Under Networking, detach static IP `maple-market-ip` and attach it to the new instance.
   6. Check `market.service` and the timers. Then stop the old instance and delete the stale snapshot.

   The PCs hold their rows and resend them while the server is down. This PC has no AWS credentials (no `maple` profile, no boto3), so the owner does the console part.
   After the upgrade, the refresh units' `MemoryMax=850M` and `CPUQuota=100%` in `deploy/setup_refresh_server.py` can go up. Then rerun the setup.
3. **desk1 still has its own feed (15 min) and Fair (6 h) Windows tasks** (`deploy/setup_feed_task.cmd`, `deploy/setup_fair_task.cmd`). They only duplicate the server's work now. Remove them there once the server's runs succeed.
4. **Update the other scraper PCs** (linux, linux2, linux3, the Mac): `git pull` and restart their runners, so they stop taking and sending screenshots and send `ref_image` on buy orders. Until then the server drops their screenshots, and they keep them locally until pruned.
   This PC's `:5` runner restarted at 18:08 CST on the new code. A stop script ends it at 02:06 and shuts down Wayland `:5`.
5. **Confirm a buy order arrives with `ref_image`.** On the server: `sqlite3 /srv/market/data/ops.db "select id, length(ref_image) from buy_orders order by id desc limit 5"`. The money account doesn't show the image anywhere yet. A small viewer (the website's orders view, or `orders.py` saving it next to its log) is the open part.
6. **The website's scan detail view still looks for screenshots.** It already says "No … screenshot". Reword `review/market.html:405`.
   Retire `deploy/verify_central.py` and `fetch_central.py --images`, and drop the image path rewrite (`central_server.py` `IMAGE_COLUMNS`, around lines 70 and 233), since the images folder is gone.
7. **A leaner central.db: owner decision needed, nothing done.** The history is never trimmed: `listings`, `origin` (one row per uploaded row), `scans`, `sales`, `crawl_shops`, `nx_trade_reads`, and `pc_log`'s kept buy lines.
   central.db also keeps old copies of `buy_orders`, `channel_claims`, `inventory`, `money_*`, `swaps` and `notes`, which live in ops.db / money.db now.
   Options: drop the old copies, trim `origin` and `nx_trade_reads`, then `VACUUM`. Ask first which history the Sales/Quotes lists and the research need.
8. **`refresh_tabs.sh` (the PC refresh) hasn't been run to completion with its new limits.** Its first try failed only because the server's disk was full.
9. **Tests that already failed before today:** `tests/test_server_integrity.py` (L8: a database connection left open) and `tests/test_buy_rule.py` (3 checks: the 10-sale minimum, the sigma trigger). Not looked into.
10. **Sandbox checks from earlier today, to read in the first recording after a sandbox restart** (`:5` restarted at 18:08; client-server `docs/CATEGORIES.md`, "Sandbox tells"):
    - no C 0x194 DirectSound error;
    - the exit report's `release_id` reads 2009;
    - C 0x96 carries the account's own `InstallDate|InstallTime`, not `1273299354|0`;
    - after an account switch, C 0x71's marker and the first C 0xb9's account number differ from the other account's.

## Where things are

- **Server:** maplestory-market.com (Lightsail `maple-market`, ca-central-1a, 2 CPUs, 1.9 GB RAM, 58 GB disk, static IP `maple-market-ip`). SSH: `ssh -i ~/.ssh/maple-lightsail.pem ubuntu@maplestory-market.com`.
  Services: `market.service` (central server), `caddy`, `mm-refresh-{feed,fair}.{service,timer}`.
- **Data:** `/srv/market/data` holds central.db, ops.db, money.db, `pcshots/`, and the `*_web` folders the tabs read.
- **Refresh code and its frozen copies:** `/srv/market/refresh`.
