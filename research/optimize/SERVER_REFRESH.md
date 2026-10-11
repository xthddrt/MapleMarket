# The Scalp and Backtest tabs' refresh on the central server

Draft, 2026-10-10 (updated for the code review fixes). Nothing below has been run on the server yet: the owner
approves `deploy/setup_scalp_server.py` first. The whole server mode was run on this Mac from a copy of exactly the
files the setup installs, with a copy of `central.db` as the source (see "Checked on the Mac").

## What runs where

| | Before | With this |
|---|---|---|
| Where | the website PC (Mac), by hand or scheduled | the central server, `market-scalp.timer`, every hour |
| Source | `deploy/fetch_central.py` (SSH copy of `central.db`) | the live `/srv/market/data/central.db`, copied with SQLite's backup API (consistent; uploads go on) |
| Working files | `central/research.db`, caches next to the code | `/srv/market/research-work` (`MM_WORK`) |
| Output | `central/scalp_web` and `central/backtest_web`, then `push_backtest.py backtest scalp` | `/srv/market/data/scalp_web` and `backtest_web`, each a symlink switched in one rename |
| Log | `research/optimize/refresh_scalp.log` | `journalctl -u market-scalp` |

`research/optimize/refresh_scalp.py` in server mode (`--source-db`), one step after the other, each heavy step in
its own child process (memory goes back between steps; no process pools):

1. **freeze**: backup of `--source-db` into `MM_WORK/research.db.new`; then everything older than
   T − `--keep-days` (default 3; T = the last scan) is deleted from that copy only: scans, listings, sales,
   crawls (a crawl stays while one of its scans does), crawl_shops, channel_log, auto_exclusions and their
   `origin` rows. `game_items` and the other reference tables stay whole; a table with no rule is named in the log.
   Then VACUUM, `quick_check`, and the copy replaces `research.db`.
2. **quote_events**: `research/deepdive/quotes/quote_book.py --pkl-only` (no csv exports).
3. **fair events**: `research/fairprice/harness/data.py --rebuild`.
4. **engine cache**: `engine.write_cache()` (the cache only; the export builds the per-key structures).
5. **fill tables**: `research/optimize/fill_check.py --cutoff-h-before-end 12` and `24` (the A_rank capture tables
   p(k) of the recent and previous windows, each fitted on listing intervals that ended before its window's start,
   inside full-coverage hours (>= 1,000 scans in the clock hour) and at least the censoring lag (~1.4 h) before it).
   Until the server has a full-coverage day before the previous window (the scraper's first hours were a partial
   pilot), the T-24h table is written as not valid and the Scalp tab shows the previous window, the pass rule and
   the store as not measurable; the recent window and the Backtest tab are unaffected. It fills in by itself once
   the data is long enough.
6. **export scalp**: `research/optimize/export_scalp.py --out … --swap link` (the two windows, each its own run).
7. **export backtest**: `research/backtest/export_web.py --out …/backtest_web --swap link` (the same Scalp strategy on
   the latest 12 h, unlimited slots: the Backtest tab and the Scalp tab's recent window are the same run).

Every cache is stamped with the snapshot's `mm_paths.fingerprint()` and rebuilt or refused when it does not match. An
export is written to a temporary folder, checked (J per lot against the engine, the chart's fair line against the
values each run recorded, every item file carrying the export's `generated_ms`), and only then switched in; a failed
step or check leaves the published folders as they were.

Server mode can set `MM_LEAN=1` (the caches keep only the columns the export reads: same results, less memory) but
`fill_check.py` also needs `outcome`, `next_t` and `next_qty_items`, which the lean caches drop today, so the
installed command runs with `--no-lean` (full caches) until `quote_book.LEAN_COLS` and `engine.LEAN_EV` keep them.
One BLAS thread. The harness's scoring queries (`queries.pkl`) and `sales_evidence.csv` aren't used by these tabs and
aren't built there.

**When it does nothing**: when the source's content is the same as at the last finished refresh and both outputs
exist. "The same" is `mm_paths.fingerprint()` of the live source (counts, max ids and content sums of scans,
listings and sales, the corrections count and latest time, the excluded scans), not `MAX(scanned_at)`: a late
batch from the other PC with earlier scan times, or a correction, now refreshes the tabs. `--force` refreshes anyway;
`setup_scalp_server.py --update` clears the stamp.

**One at a time**: an `flock` on `MM_WORK/refresh_scalp.lock`, held while the refresh runs and released by the kernel
however it ends (the file stays; there is no stale lock to take over). `SIGTERM` (systemd stop, the 20 min timeout)
stops the running step and exits 143. An export started after a killed one removes the killed one's leftovers
(`scalp_web.tmp<pid>`, `.old<pid>`, `.link<pid>` of a pid that no longer runs).

The same code runs on this PC as before (no environment variables: the same paths, caches and output), now with the
fill tables and the Backtest export as steps too. Paths: `research/mm_paths.py` (`MM_REPO`, `MM_WORK`, `MM_DB`,
`MM_TAG`, `MM_LEAN`). The research stack's versions are pinned in `research/requirements.txt`; the refresh logs the
versions it runs with and says when they differ.

## Install, update, check, disable

From the website PC (needs `~/.ssh/maple-lightsail.pem`); every mode prints its plan and asks first:

```
python deploy/setup_scalp_server.py               # install (code, venv, work folder, units, timer on)
python deploy/setup_scalp_server.py --swap        # the same, plus a 2 GB /swapfile if the server has none
python deploy/setup_scalp_server.py --update      # new research code only (also after push_server.py brings a new sales.py)
python deploy/setup_scalp_server.py --status      # timer, last log lines, scalp_web / backtest_web, memory, swap
python deploy/setup_scalp_server.py --disable     # stop the hourly runs
python deploy/setup_scalp_server.py --uninstall   # remove units, code, venv, work folder (scalp_web, backtest_web stay)
```

On the server: `sudo journalctl -u market-scalp -n 100` (each step's time and peak memory are in the log),
`sudo systemctl start --no-block market-scalp` (a run now), `systemctl list-timers market-scalp.timer`.

Installed: code `/srv/market/research` (root-owned: `sales.py`, `schema.py`, `research/requirements.txt` and the 14
research Python files the refresh imports or runs), venv `/srv/market/research-venv` (`pip install -r
research/requirements.txt`: numpy 2.0.2, pandas 2.3.3, scipy 1.13.1, python-dateutil 2.9.0.post0, pytz 2026.5,
tzdata 2026.5, six 1.17.0; cp312 manylinux x86_64 wheels exist for all), work folder `/srv/market/research-work`
(market), units `market-scalp.service` (oneshot, User=market, Nice=19, IOSchedulingClass=idle, MemoryMax=1200M,
MemorySwapMax=2G, TimeoutStartSec=20min) and `market-scalp.timer` (hourly, RandomizedDelaySec=120, Persistent=true).

Once the timer runs, the PC must not push these folders any more: `deploy/push_backtest.py` refuses a folder that is
a symlink on the server (the server's own output) unless `--force`, and `refresh_scalp.py --push` only goes with the
default outputs (`central/scalp_web`, `central/backtest_web`).

## Checked on the Mac (2026-10-10, the 19:43 snapshot: 33k scans, 398k listing rows, 54k sales)

A copy of exactly the setup's file list, `MM_WORK` and the source in a scratch folder, `--no-lean`:

| Step | Time | Peak resident |
|---|---|---|
| freeze | 1 s | 187 MB |
| quote_events | 31 s | 390 MB |
| fair events | 6 s | 572 MB |
| engine cache | 6 s | 738 MB |
| fill tables (x2) | 8 + 7 s | 674 / 729 MB |
| export scalp | 65 s | 775–815 MB |
| export backtest | 31 s | 674–721 MB |
| total | 154–157 s | (the refresh itself 22 MB) |

Then: a second run with nothing changed did nothing (1 s); one listing's price changed in place in the source (no new
scan, like a correction) and the next run refreshed; `SIGTERM` during a step stopped it (exit 143, the step's child
gone, the published links unchanged); a second refresh started during one stopped with "another refresh is running"
(exit 2); the leftovers of a "killed" export were removed; the second link switch kept the version before and removed
nothing else. With `MM_LEAN=1` the run stops at the fill tables (the missing columns above) and publishes nothing.

## Resources and risks

- **Memory at a full 3-day window**: today's data is 2.9 days (`--keep-days 3` trims almost nothing). The steps peak
  at about 0.82 GB on the Mac with full caches; a real 3-day window at the two-PC rate (~1,700 scans and ~20,000
  listing rows an hour) is ~1.5x bigger, likely 1.1–1.3 GB for the exports, close to `MemoryMax=1200M`. Over it the
  kernel either swaps (only with `--swap`: slower) or kills the step (the refresh fails, the tabs stay as they were;
  the website itself is not affected). Options: the lean caches once they keep the fill-table columns, `--keep-days
  2`, or a bigger plan. The export makes eight engine runs (two windows x two b values, main and optimistic p(k)),
  one after the other.
- **Trim changes results once the data is longer than `--keep-days`**: fair_v3 fits its constants on everything
  before each window's start and runs each item's filter from its first sale, the fill tables use every listing
  interval before their cutoff, and the engine wants 10 sales of an item before it buys. Measured earlier by
  trimming: dropping the first 0.9 day moved total J by +6%; trimming to 1.5 days by −29% (earlier strategy). So the
  server's numbers are those of a model that sees the last 3 days; they can't equal a full-history run.
- **The previous window's fill table is thin**: it is fitted on listing intervals that ended before T − 24 h, about
  5,000 intervals today; its bins with 3 or more cheaper offers have fewer than 100 intervals each (the page flags
  them). It gets better as the data grows.
- **CPU**: ~2.5–3 min of one core an hour (more as data grows), at Nice 19 / idle I/O; it uses burst credit next to
  the website.
- **Code drift**: the research code is copied from this checkout as it is (`research/` is not in git yet), and
  `sales.py` must match the app's (`--update` after `push_server.py`).
- **First run**: `/srv/market/data/scalp_web` and `backtest_web` are real folders today; the first run moves each
  aside and puts the symlink (a moment without it); later runs switch atomically. The version before the current one
  stays for requests already reading it; older ones are removed.
