"""Refresh the Scalp and Backtest tabs on the newest data, end to end, with no manual steps.

This PC (the default):
  1. fetch     deploy/fetch_central.py: a consistent copy of the server's database -> central/central.db
  2. freeze    central/central.db -> central/research.db (SQLite backup, journal_mode DELETE), the previous one kept
               as central/research_prev.db; a copy with the same content (mm_paths.fingerprint) keeps research.db as
               it is (central/research_s1.db and the *.s1 caches are never touched)
  3. caches    rebuilt in order, each from the one before (each is stamped with the snapshot's fingerprint):
                 research/deepdive/quotes/quote_book.py           the quote events' store (+ its csv exports): frozen
                                                                  chunks, never built again, and the live part
                 research/fairprice/harness/data.py --rebuild     harness/cache/events.pkl (fair_v3's events)
                 harness evaluate.build_queries(rebuild=True)     harness/cache/queries.pkl (the harness's scoring queries)
                 engine.load_data(use_cache=False)                research/backtest/cache/prepared.pkl
                 research/optimize/fill_check.py (x2)             fill_table_T-12h.json, fill_table_T-24h.json: the
                                                                  A_rank capture tables of the two windows (only
                                                                  full-coverage hours; a table that cannot be fitted
                                                                  is written as not valid and its window is exported
                                                                  as not measurable)
               (research/deepdive/sales_evidence/sales_evidence.csv is not rebuilt: the engine uses it only for
               first-sight time bounds in the sofs_tape variant, which the scalp doesn't use)
  4. export    research/optimize/export_scalp.py -> central/scalp_web, then research/backtest/export_web.py ->
               central/backtest_web (the same Scalp strategy on the latest 12 h); each written to a temporary
               folder, checked, then swapped in
     then research/fairprice/export_fair.py -> central/fair_web (the Fair price tab: every item's history)
  5. push      only with --push (and the default outputs): deploy/push_backtest.py backtest scalp fair
  --fair: only the Fair price tab (fetch, freeze, fair events, export fair, push fair: ~10-12 minutes); what
  refresh_tabs.cmd runs (owner, 2026-10-11: the Scalp and Backtest tabs take too long; the Fair tab is what matters)

    <repo>/.venv/bin/python <repo>/research/optimize/refresh_scalp.py
        [--push] [--no-fetch]   (--no-fetch: freeze the central/central.db already here)
        [--out DIR]             (the scalp_web folder; backtest_web goes next to it)

  Timings, each step's peak memory and every step's output go to research/optimize/refresh_scalp.log (MM_WORK/ when
  MM_WORK is set).

The server (--source-db; research/optimize/SERVER_REFRESH.md, run hourly by systemd market-scalp.timer):
  1. freeze    --source-db (the live central.db) -> MM_WORK/research.db with the SQLite backup API (a consistent
               copy, taken while uploads go on; no SSH), then everything older than T - --keep-days (default 3)
               is deleted from that copy only (scans, listings, sales, crawls, crawl_shops, channel_log and their
               bookkeeping rows; game_items and the other reference tables stay), then VACUUM
  2. caches    as above, in MM_WORK, without the csv exports and the harness's scoring queries (the scalp uses
               neither); lean (MM_LEAN=1: the caches keep only the columns the steps read; --no-lean: full caches,
               more memory). fill_check.py reads outcome / next_t / next_qty_items, which the lean caches must keep
               (quote_book.LEAN_COLS and engine.LEAN_EV; until they do, the fill-table step fails under MM_LEAN)
  3. export    -> --out (default MM_WORK/scalp_web) and --backtest-out (default: backtest_web next to --out): a new
               version folder next to each, then its symlink switched to it in one rename (the website never reads
               half a copy)

    MM_WORK=/srv/market/research-work /srv/market/research-venv/bin/python \\
        /srv/market/research/research/optimize/refresh_scalp.py --source-db /srv/market/data/central.db \\
        --out /srv/market/data/scalp_web --keep-days 3 [--force]

  Nothing is done when the source's content is the same as at the last finished refresh (mm_paths.fingerprint:
  counts, max ids and content sums of scans / listings / sales, the corrections and exclusions; code review 2.5:
  MAX(scanned_at) alone missed late batches and corrections) and both outputs are there (--force: refresh anyway).
  Output (timings, each step's peak memory, the steps' own output) goes to stdout: journalctl -u market-scalp.

Every heavy step runs as its own child process, one after the other (memory is returned between steps). Any
failing step stops the refresh with a non-zero exit; the published folders are then left as they were. One refresh
at a time: an flock on MM_WORK/refresh_scalp.lock (held while running, released when the process ends however it
ends; the file itself stays). SIGTERM stops the running step and exits 143.
"""
import argparse
import json
import os
import signal
import sqlite3
import subprocess
import sys
try:
    import fcntl          # macOS / Linux
except ImportError:       # Windows (the desk PCs): msvcrt's lock on the same file instead
    fcntl = None
    import msvcrt
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402  (REPO, MM_WORK)

REPO = mm_paths.REPO
CENTRAL = os.path.join(REPO, "central")
WORK = mm_paths.WORK or CENTRAL               # research.db lives here (this PC: central/, as before)
LOG = os.path.join(mm_paths.WORK or HERE, "refresh_scalp.log")
LOCK = os.path.join(mm_paths.WORK or HERE, "refresh_scalp.lock")
STAMP = os.path.join(WORK, "refresh_scalp.done.json")   # server mode: what the last finished refresh was made from
PY = sys.executable
HARNESS = os.path.join(RESEARCH, "fairprice", "harness")
BACKTEST = os.path.join(RESEARCH, "backtest")
REQUIREMENTS = os.path.join(RESEARCH, "requirements.txt")
TABLE_HOURS = (12, 24)                        # the fill tables the two windows use (strategy.WINDOWS)
STATS_EVERY_MIN = 60   # --feed: the item stats (export_item_stats.py) about every hour (strategy.STATS_EVERY_MIN)
SAME_DATA_SKIP = ("realpath", "lean")         # fingerprint fields that say where a copy is, not what is in it
_to_file = True                               # this PC: the log file; server mode: stdout only (journald)

# Server-mode trim: tables keyed by time (deleted before the cutoff) and the reference tables kept whole. A table
# in neither list is kept and named in the log, so a new table gets a decision.
TRIM = (
    ("scans", "DELETE FROM scans WHERE julianday(scanned_at) < :cut"),
    ("listings", "DELETE FROM listings WHERE scan_id NOT IN (SELECT id FROM scans)"),
    ("sales", "DELETE FROM sales WHERE julianday(seen_at) < :cut OR scan_id NOT IN (SELECT id FROM scans)"),
    # a crawl that started before the cutoff stays while it has a scan kept (its channel_confirmed decides
    # whether those scans are usable)
    ("crawls", "DELETE FROM crawls WHERE julianday(started_at) < :cut "
               "AND id NOT IN (SELECT crawl_id FROM scans WHERE crawl_id IS NOT NULL)"),
    ("crawl_shops", "DELETE FROM crawl_shops WHERE crawl_id NOT IN (SELECT id FROM crawls)"),
    ("channel_log", "DELETE FROM channel_log WHERE julianday(at) < :cut"),
    ("auto_exclusions", "DELETE FROM auto_exclusions WHERE scan_id NOT IN (SELECT id FROM scans)"),
    ("origin", "DELETE FROM origin WHERE (tbl = 'scans' AND central_id NOT IN (SELECT id FROM scans)) "
               "OR (tbl = 'listings' AND central_id NOT IN (SELECT id FROM listings)) "
               "OR (tbl = 'crawls' AND central_id NOT IN (SELECT id FROM crawls)) "
               "OR (tbl = 'crawl_shops' AND central_id NOT IN (SELECT rowid FROM crawl_shops)) "
               "OR (tbl = 'channel_log' AND central_id NOT IN (SELECT id FROM channel_log))"),
)
KEEP_WHOLE = {"game_items", "item_kinds", "nx_boxes", "nx_box_items", "sales_rules", "uploads", "corrections",
              "deleted"}


def log(msg):
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    if _to_file:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def _peak_mb(ru):
    return ru.ru_maxrss / (1 << 20 if sys.platform == "darwin" else 1 << 10)   # bytes on macOS, KiB on Linux


def run(name, cmd, env=None):
    """A step as a child process (its output to the log file, or to stdout in server mode); logs its time and
    peak memory (resident set). Raises on a non-zero exit; the child is stopped if this process is (SIGTERM)."""
    t = time.time()
    log(f"[{name}] {' '.join(os.path.relpath(c, REPO) if c.startswith(REPO) else c for c in cmd)[:300]}")
    out = open(LOG, "a", encoding="utf-8") if _to_file else None
    p = None
    try:
        p = subprocess.Popen(cmd, cwd=REPO, stdout=out or sys.stdout, stderr=subprocess.STDOUT, env=env)
        if hasattr(os, "wait4"):
            _, status, ru = os.wait4(p.pid, 0)       # (wait4: this child's own resource use)
            p.returncode = os.waitstatus_to_exitcode(status)
        else:                                    # Windows: no per-child resource use
            p.wait()
            ru = None
    except BaseException:
        if p is not None and p.returncode is None:   # stopped while the step ran: stop the step too
            p.terminate()
            try:
                p.wait(30)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        raise
    finally:
        if out:
            out.close()
    if p.returncode:
        raise RuntimeError(f"{name} failed (exit {p.returncode}); see {LOG if _to_file else 'the output above'}")
    log(f"[{name}] done in {time.time() - t:.0f} s" + (f"; peak memory {_peak_mb(ru):.0f} MB" if ru else ""))


def _connect_source(src):
    a = sqlite3.connect(src, timeout=60)   # (not mode=ro: a WAL file without its -shm can't be opened read-only; only read)
    a.execute("PRAGMA query_only = 1")
    return a


def same_data(fp_a, fp_b):
    """Two fingerprints of the same content (wherever the copies are)."""
    if not fp_a or not fp_b:
        return False
    keys = (set(fp_a) | set(fp_b)) - set(SAME_DATA_SKIP)
    return all(fp_a.get(k) == fp_b.get(k) for k in keys)


def trim(db, keep_days):
    """Server mode: delete everything older than T - keep_days from the frozen copy (never from the source)."""
    t_end = db.execute("SELECT MAX(julianday(scanned_at)) FROM scans").fetchone()[0]
    cut = t_end - keep_days
    gone = {}
    for table, sql in TRIM:
        gone[table] = db.execute(sql, {"cut": cut}).rowcount
    db.commit()
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    other = sorted(tables - {t for t, _ in TRIM} - KEEP_WHOLE)
    first = db.execute("SELECT MIN(scanned_at) FROM scans").fetchone()[0]
    log(f"[freeze] kept {keep_days:g} days (from {first}): deleted "
        + (", ".join(f"{t} {n:,}" for t, n in gone.items() if n) or "nothing")
        + (f"; not trimmed (no rule yet): {', '.join(other)}" if other else ""))
    db.execute("VACUUM")


LOCK_WAIT_S = 10 * 60   # how long freeze waits for research.db to be let go (Windows: a file open elsewhere can't be renamed)


def _replace_waiting(a, b, wait_s=LOCK_WAIT_S):
    """os.replace(a, b), waiting while Windows says the file is in use (a reader holds it open: the money account's
    store search reads research.db for a few minutes after a store opens, store.space_chances; 2026-10-16 10:28 and 4
    times before, the feed failed on it). PermissionError after wait_s."""
    end, told = time.time() + wait_s, False
    while True:
        try:
            return os.replace(a, b)
        except PermissionError:
            if time.time() >= end:
                raise
            if not told:
                log(f"[freeze] {os.path.basename(a)} is in use by another program: waiting (up to {wait_s // 60} min)")
                told = True
            time.sleep(5)


def freeze(src, dst, keep_prev=True, keep_days=None):
    """src -> dst as one consistent file in rollback-journal mode (read-only users open it with mode=ro).
    keep_prev (this PC): the previous dst becomes research_prev.db, and a copy with the same content as dst
    (mm_paths.fingerprint) keeps dst as it is. keep_days (server): the copy is trimmed to the last keep_days days.
    Returns dst's last scan."""
    t = time.time()
    new, prev = dst + ".new", os.path.join(os.path.dirname(dst), "research_prev.db")
    for p in (new, new + "-journal", new + "-wal", new + "-shm"):
        if os.path.exists(p):
            os.remove(p)
    a = _connect_source(src)
    b = sqlite3.connect(new)
    try:
        a.backup(b)                         # one step: a consistent snapshot (WAL: uploads go on meanwhile)
        b.execute("PRAGMA journal_mode=DELETE")
        if keep_days is not None:
            trim(b, keep_days)
        ok = b.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        b.close()
        a.close()
    for side in (new + "-wal", new + "-shm"):   # left from the WAL mode the backup copied (DELETE mode needs neither)
        if os.path.exists(side):
            os.remove(side)
    if ok != "ok":
        os.remove(new)
        raise RuntimeError(f"the frozen copy failed quick_check: {ok}")
    old_fp = mm_paths.fingerprint(dst) if os.path.exists(dst) else None
    cur_fp = mm_paths.fingerprint(new)
    if keep_prev and same_data(old_fp, cur_fp):   # the same content: keep research.db and research_prev.db as they are
        os.remove(new)
        log(f"[freeze] research.db already holds this data (last scan {cur_fp['last_scan']}, same fingerprint): kept "
            f"as it is; {time.time() - t:.0f} s")
        return cur_fp["last_scan"]
    if keep_prev and os.path.exists(dst):
        _replace_waiting(dst, prev)
    for side in (dst + "-wal", dst + "-shm", dst + "-journal"):   # the old file's, if any (the new one has none)
        if os.path.exists(side):
            os.remove(side)
    os.replace(new, dst)
    old = old_fp["last_scan"] if old_fp else None
    log(f"[freeze] {dst}: last scan {cur_fp['last_scan']} (was {old}); {cur_fp['scans_n']:,} scans, "
        f"{cur_fp['sales_n']:,} sales{'; the previous one kept as research_prev.db' if keep_prev and old else ''}; "
        f"{os.path.getsize(dst) / 1e6:.0f} MB; {time.time() - t:.0f} s")
    if old_fp and cur_fp["last_scan_jd"] < old_fp["last_scan_jd"]:
        log("[freeze] warning: the new snapshot ends before the previous one")
    return cur_fp["last_scan"]


def source_fingerprint(src):
    """The live source's content fingerprint (read only; no copy)."""
    a = _connect_source(src)
    try:
        return mm_paths.fingerprint(a, lean=False)
    finally:
        a.close()


def pinned():
    """{package: version} from research/requirements.txt."""
    out = {}
    for line in open(REQUIREMENTS, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if "==" in line:
            k, v = line.split("==", 1)
            out[k.strip().lower()] = v.strip()
    return out


VERSIONS = ("import json, sys, numpy, pandas, scipy; print(json.dumps({'python': sys.version.split()[0], "
            "'numpy': numpy.__version__, 'pandas': pandas.__version__, 'scipy': scipy.__version__}))")


def check_versions(env):
    """Log the research stack's versions (review 2.12) and say which differ from research/requirements.txt."""
    r = subprocess.run([PY, "-c", VERSIONS], capture_output=True, text=True, env=env)
    if r.returncode:
        raise RuntimeError(f"the research packages don't import: {r.stderr.strip()[-300:]}")
    v = json.loads(r.stdout)
    want = pinned()
    off = {k: f"{v[k]} (pinned {want[k]})" for k in ("numpy", "pandas", "scipy") if k in want and v[k] != want[k]}
    log(f"[versions] python {v['python']}, numpy {v['numpy']}, pandas {v['pandas']}, scipy {v['scipy']}"
        + (f"; NOT the pinned versions of research/requirements.txt: {off}" if off else " (as pinned)"))


class Locked(Exception):
    pass


def normal_priority():
    """Windows: this process and the steps it starts at normal priority. Task Scheduler starts its tasks at priority 7,
    below normal: beside the game and the runner every step took about twice as long (owner, 2026-10-15: the feed as
    fast as possible; quote_events 212 s in the task, 131 s at normal). The steps inherit it."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x20)   # (this process, NORMAL_PRIORITY_CLASS)
    except Exception:   # noqa: BLE001  (slower, not wrong)
        pass


def take_lock():
    """The refresh's lock: an exclusive flock on a file kept open for the whole run (the kernel releases it however
    the process ends; the file is never deleted, so there is no stale lock to take over). Returns the open file."""
    fh = open(LOCK, "a+")
    try:
        if fcntl:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)   # (the first byte; released when the process ends)
    except (BlockingIOError if fcntl else OSError):
        try:
            fh.seek(0)
            pid = fh.read().strip()
        except OSError:   # (Windows: the locked byte can't be read)
            pid = ""
        fh.close()
        raise Locked(pid or "?")
    fh.seek(0)
    fh.truncate()
    fh.write(str(os.getpid()))
    fh.flush()
    return fh


def _sigterm(signum, frame):
    raise SystemExit(143)


def main(argv=None):
    global _to_file
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="also copy central/backtest_web and central/scalp_web to the server")
    ap.add_argument("--no-fetch", action="store_true", help="freeze the central/central.db already here")
    ap.add_argument("--source-db", help="server mode: freeze this local SQLite file (the live central.db) instead "
                                        "of fetching one over SSH")
    ap.add_argument("--out", help="where the scalp_web folder goes (default: central/scalp_web, MM_WORK/scalp_web "
                                  "with MM_WORK; server mode: MM_WORK/scalp_web, published as a symlink switched in "
                                  "one rename)")
    ap.add_argument("--backtest-out", help="where the backtest_web folder goes (default: next to --out, or the "
                                           "exporter's default)")
    ap.add_argument("--keep-days", type=float, help="server mode: keep only the last N days in the frozen copy "
                                                    "(default 3)")
    ap.add_argument("--force", action="store_true", help="server mode: refresh even if the source is unchanged")
    ap.add_argument("--no-lean", action="store_true", help="server mode: full caches (MM_LEAN unset; more memory)")
    ap.add_argument("--feed", action="store_true", help="only the pricing feed (fetch, freeze, fair events, "
                                                         "research/optimize/export_feed.py; with --push: copied to the "
                                                         "server's /api/feed): run every 15 minutes on desk1")
    ap.add_argument("--fair", action="store_true", help="only the Fair price tab (fetch, freeze, fair events, "
                                                         "research/fairprice/export_fair.py; with --push: copied to the "
                                                         "server): what refresh_tabs.cmd runs")
    ap.add_argument("--equip-every", type=float, default=0, metavar="MIN",
                    help="--fair: run the equipment model only when its last run is older than MIN minutes (default 0: "
                         "every time). Between runs the Fair tab keeps the factors of the copies it priced; copies read "
                         "since wait for the next run, and the Equipment deviation tab stays as it was (owner, 2026-11-22: "
                         "the refresh in a minute; the model is 5 of its 12)")
    ap.add_argument("--freeze-only", action="store_true", help=argparse.SUPPRESS)   # (the refresh's own freeze step)
    ap.add_argument("--wait-lock", type=float, default=0, metavar="MIN",
                    help="another refresh running: wait up to MIN minutes for it to finish (default: stop at once); "
                         "the 6-hourly Fair tab task waits for the 15-minute feed run (deploy/setup_fair_task.cmd)")
    args = ap.parse_args(argv)
    if not (args.fair or args.feed or args.freeze_only):
        # (the Scalp and Backtest tabs are retired, owner 2026-10-13: "you can just retire backtest and scalp update
        # and the tabs from the webpage themselves. i don't use that anymore only use fair price now")
        print("refresh_scalp: the Scalp and Backtest refresh is retired; --fair (the Fair price tab) and --feed (the "
              "pricing feed) still run", flush=True)
        return 0
    if args.freeze_only:
        _to_file = False
        freeze(args.source_db, os.path.join(WORK, "research.db"), keep_prev=False, keep_days=args.keep_days)
        return 0
    server = args.source_db is not None
    if server and (args.push or args.no_fetch):
        ap.error("--source-db (server mode) takes no --push / --no-fetch")
    if not server and (args.keep_days is not None or args.force or args.no_lean):
        ap.error("--keep-days / --force / --no-lean go with --source-db (server mode)")
    if args.feed and server:
        ap.error("--feed runs on a PC (it fetches the server's data): no --source-db")
    if args.fair and (server or args.feed):
        ap.error("--fair runs on a PC, on its own (no --source-db, no --feed)")
    if args.push and (args.out or args.backtest_out or mm_paths.WORK):
        # push_backtest.py copies central/scalp_web and central/backtest_web: an export elsewhere would push old data
        ap.error("--push copies central/scalp_web and central/backtest_web: it goes only with the default outputs "
                 "(no --out / --backtest-out / MM_WORK)")
    keep_days = (3.0 if args.keep_days is None else args.keep_days) if server else None
    if keep_days is not None and keep_days <= 0:
        ap.error("--keep-days must be > 0")
    out = os.path.abspath(args.out) if args.out else (os.path.join(WORK, "scalp_web") if server else None)
    bt_out = (os.path.abspath(args.backtest_out) if args.backtest_out
              else os.path.join(os.path.dirname(out), "backtest_web") if out else None)
    _to_file = not server
    os.makedirs(WORK, exist_ok=True)
    normal_priority()
    wait_end = time.time() + 60 * max(0.0, args.wait_lock)
    while True:
        try:
            lock = take_lock()
            break
        except Locked as e:
            if time.time() >= wait_end:
                log(f"another refresh is running (pid {e}); stopping"
                    + (f" (waited {args.wait_lock:g} min)" if args.wait_lock else ""))
                return 2
            time.sleep(30)   # (the feed run ends within ~10-20 min; the Fair tab's run waits its turn, owner 2026-10-15)
    signal.signal(signal.SIGTERM, _sigterm)
    t0 = time.time()
    log("=== refresh_scalp start" + (" (--push)" if args.push else "") + (" (--no-fetch)" if args.no_fetch else "")
        + (f" (server mode: {args.source_db} -> {out}, {bt_out}, keep {keep_days:g} days)" if server else "")
        + (f" (outputs {out}, {bt_out})" if out and not server else ""))
    research_db = os.path.join(WORK, "research.db")
    env = dict(os.environ, MM_DB=research_db)            # every step reads the snapshot frozen here
    if server:   # the working files in MM_WORK, lean caches (the same results, less memory), one core
        env.update(MM_WORK=WORK, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
        if args.no_lean:
            env.pop("MM_LEAN", None)
        else:
            env["MM_LEAN"] = "1"
    extras = None
    try:
        check_versions(env)
        if server:
            src_fp = source_fingerprint(args.source_db)
            done = json.load(open(STAMP)) if os.path.exists(STAMP) else {}
            outs_there = all(os.path.isfile(os.path.join(o, "items.json")) for o in (out, bt_out))
            if (not args.force and same_data(done.get("source_fp"), src_fp) and done.get("out") == os.path.realpath(out)
                    and done.get("backtest_out") == os.path.realpath(bt_out) and done.get("lean") == (not args.no_lean)
                    and outs_there):
                log(f"=== nothing new since the last refresh (the same data: last scan {src_fp['last_scan']}, "
                    f"{src_fp['scans_n']:,} scans, {src_fp['corrections_n']} corrections); --force refreshes anyway")
                return 0
            # (a child process too: SQLite's backup and VACUUM leave ~200 MB in the process that ran them)
            run("freeze", [PY, os.path.abspath(__file__), "--freeze-only", "--source-db", args.source_db,
                           "--keep-days", f"{keep_days:g}"], env)
        else:
            central_db = os.path.join(CENTRAL, "central.db")
            if not args.no_fetch:   # (--fair: only the rows added since the last fetch, into research.db too: 7-11 s, was 68-198)
                run("fetch", [PY, os.path.join(REPO, "deploy", "fetch_central.py")]
                    + (["--delta", "--also", research_db] if args.fair else []), env)
            sys.path.insert(0, os.path.join(REPO, "deploy"))
            import fetch_central
            if args.fair and os.path.exists(research_db) and fetch_central.same_rows(central_db, research_db):
                log("[freeze] research.db holds central.db's rows already (the fetch brought it along): not copied")
            else:
                freeze(central_db, research_db)
        # (the feed and the Fair tab: from the last build, only what's new built again (owner, 2026-10-15 / 10-17;
        # quote_book.OVERLAP_H; anything that doesn't match builds it all); the other runs build it all)
        qe_cmd = ([PY, os.path.join(RESEARCH, "deepdive", "quotes", "quote_book.py")]
                  + (["--pkl-only"] if server or args.feed or args.fair else [])
                  + (["--incremental"] if (args.feed or args.fair) and not server else []))
        # (one after the other: beside the equipment model they took ~2.5 + 4.9 GB at once and the Fair tab's refresh
        # was killed for memory with a scraper running, 2026-11-22)
        run("quote_events", qe_cmd, env)
        if not args.fair:
            run("fair events", [PY, os.path.join(HARNESS, "data.py"), "--rebuild"], env)
        if args.feed:   # the pricing feed only (the tabs stay as they were)
            stats = os.path.join(CENTRAL, "item_stats.json")
            extras, failed = None, []
            if not os.path.exists(stats) or time.time() - os.path.getmtime(stats) > (STATS_EVERY_MIN - 5) * 60:
                # about every hour: each item's NET / ROI over the last 24 h, for the buyer's filter (owner, 2026-10-11).
                # Beside the export, not before it (owner, 2026-10-13: the feed as fast as possible): this feed uses the
                # last hour's stats (export_feed.item_stats: within strategy.STATS_MAX_AGE_MIN), the next one these
                def _extras():
                    try:
                        run("engine cache", [PY, "-c", f"import sys; sys.path.insert(0, {BACKTEST!r}); import engine; "
                                                       "d = engine.load_data(use_cache=False); print(len(d['keys']), 'keys')"], env)
                        path = run_table_path(env, 24)
                        run("fill table T-24h", [PY, os.path.join(HERE, "fill_check.py"), "--cutoff-h-before-end", "24",
                                                 "--no-pickle", "--out", path], env)
                        run("item stats", [PY, os.path.join(HERE, "export_item_stats.py")], env)
                    except Exception as e:   # noqa: BLE001  (raised after the feed is out)
                        failed.append(e)
                        return
                    try:   # the buy rule's sale speeds, measured again (never stops the feed: the last good file stays)
                        run("mesos filter params", [PY, os.path.join(HERE, "mesos_filter.py"), "params",
                                                    os.path.join(CENTRAL, "mesos_filter_params.json")], env)
                    except Exception as e:
                        log(f"  (mesos filter params not refreshed: {e}; the feed uses the last good ones)")
                import threading
                extras = threading.Thread(target=_extras, name="feed extras")
                extras.start()
            run("export feed", [PY, os.path.join(HERE, "export_feed.py")], env)
            # (the Deviation tab: with the Fair tab since 2026-11-19, below; it needs the feed no more)
            if args.push:
                run("push", [PY, os.path.join(REPO, "deploy", "push_backtest.py"), "feed"], env)
            log(f"=== feed {'pushed' if args.push else 'made'} in {time.time() - t0:.0f} s"
                + ("; the hourly item stats still running" if extras is not None and extras.is_alive() else ""))
            if extras is not None:
                extras.join()
                if failed:
                    raise failed[0]
            log(f"=== feed done in {time.time() - t0:.0f} s")
            return 0
        if args.fair:   # the Fair price tab only (the Scalp and Backtest tabs stay as they were)
            # the equipment step first (owner, 2026-11-17): its factors and labels for the Fair tab's equipment lines and
            # Stat-adjusted switch, the Equipment deviation tab and the buyer's table, identical-copy prices only (~1 min,
            # 0.9 GB since 2026-11-24); it never stops the Fair tab (without it the Fair export draws equipment as read)
            equip = False
            factors = os.path.join(CENTRAL, "equip_fair.pkl")
            age = (time.time() - os.path.getmtime(factors)) / 60 if os.path.exists(factors) else None
            whole = os.path.join(CENTRAL, "central.db.whole")   # (fetch_central: when the whole file was last copied)
            # (not across a whole copy: it is fetched when rows changed in place, e.g. the server worked every sale out
            #  again under new ids, 2026-11-22; the factors are by sale id)
            since_whole = os.path.exists(factors) and (not os.path.exists(whole) or os.path.getmtime(factors) > os.path.getmtime(whole))
            if (args.equip_every and age is not None and age < args.equip_every and since_whole
                    and mm_paths.earlier_state(factors, mm_paths.fingerprint(research_db))):
                log(f"[equipment model] its last run is {age:.0f} min old (--equip-every {args.equip_every:g}): kept; the "
                    "copies read since have no factor yet")
            else:
                try:
                    run("equipment model", [PY, os.path.join(HERE, "export_equip_deviation.py")], env)
                    equip = True
                except Exception as e:   # noqa: BLE001
                    log(f"  (the equipment model and the Equipment deviation tab not refreshed: {e})")
            run("export fair", [PY, os.path.join(REPO, "research", "fairprice", "export_fair.py")], env)
            dev = False   # the Deviation tab (the last 24 h) on the Fair tab's lines just made; never stops the Fair tab
            try:
                run("export deviation", [PY, os.path.join(HERE, "export_deviation.py"), "--db", research_db], env)
                dev = True
            except Exception as e:   # noqa: BLE001
                log(f"  (the Deviation tab not refreshed: {e})")
            if args.push:
                run("push", [PY, os.path.join(REPO, "deploy", "push_backtest.py"), "fair"] + (["equip_deviation"] if equip else [])
                    + (["deviation"] if dev else []), env)
            log(f"=== fair done in {time.time() - t0:.0f} s")
            return 0
        if not server:
            run("harness queries", [PY, "-c", f"import sys; sys.path.insert(0, {HARNESS!r}); import data, evaluate; "
                                              "evaluate.build_queries(data.load_events(), rebuild=True)"], env)
        if server:   # the cache only (load_data's per-key structures are built again by the export)
            run("engine cache", [PY, "-c", f"import sys; sys.path.insert(0, {BACKTEST!r}); import engine; "
                                           "print('%d sales, %d quote readings' % engine.write_cache())"], env)
        else:
            run("engine cache", [PY, "-c", f"import sys; sys.path.insert(0, {BACKTEST!r}); import engine; "
                                           "d = engine.load_data(use_cache=False); print(len(d['keys']), 'keys')"], env)
        for h in TABLE_HOURS:   # the windows' A_rank capture tables, fitted before each window's start
            path = run_table_path(env, h)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            run(f"fill table T-{h}h", [PY, os.path.join(HERE, "fill_check.py"), "--cutoff-h-before-end", str(h),
                                       "--no-pickle", "--out", path], env)
        run("export scalp", [PY, os.path.join(HERE, "export_scalp.py")]
            + (["--out", out] if out else []) + (["--swap", "link"] if server else []), env)
        run("export backtest", [PY, os.path.join(BACKTEST, "export_web.py")]
            + (["--out", bt_out] if bt_out else []) + (["--swap", "link"] if server else []), env)
        run("export fair", [PY, os.path.join(REPO, "research", "fairprice", "export_fair.py")]   # the Fair price tab
            + (["--out", os.path.join(os.path.dirname(out), "fair_web")] if out else []) + (["--swap", "link"] if server else []), env)
        if args.push:
            run("push", [PY, os.path.join(REPO, "deploy", "push_backtest.py"), "backtest", "scalp", "fair"], env)
        snap = mm_paths.fingerprint(research_db)
        if server:
            with open(STAMP + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"source_fp": src_fp, "last_scan": src_fp["last_scan"], "snapshot": snap["last_scan"],
                           "lean": not args.no_lean,
                           "out": os.path.realpath(out), "backtest_out": os.path.realpath(bt_out),
                           "finished": datetime.now().isoformat()}, fh)
            os.replace(STAMP + ".tmp", STAMP)
        try:
            import resource
            peak = f"; this process's peak memory {_peak_mb(resource.getrusage(resource.RUSAGE_SELF)):.0f} MB"
        except ImportError:   # Windows
            peak = ""
        log(f"=== refresh_scalp done in {time.time() - t0:.0f} s; snapshot {snap['last_scan']}{peak}")
        return 0
    except SystemExit as e:   # SIGTERM (the running step was stopped too)
        log(f"=== refresh_scalp stopped (exit {e.code}) after {time.time() - t0:.0f} s; the published folders are as "
            f"they were")
        raise
    except Exception as e:   # noqa: BLE001  (any failure: say what, exit non-zero)
        log(f"=== refresh_scalp FAILED after {time.time() - t0:.0f} s: {type(e).__name__}: {e}")
        try:   # (owner, 2026-10-12: a stopped feed is the most urgent problem: flagged at once, alerts.py)
            if REPO not in sys.path:
                sys.path.append(REPO)
            import alerts
            alerts.record("feed_failed", f"{'feed' if args.feed else 'refresh'} run failed: {type(e).__name__}: "
                                         f"{str(e)[:150]} (research/optimize/refresh_scalp.log)")
        except Exception:   # noqa: BLE001
            pass
        return 1
    finally:
        if extras is not None:   # (a failure after they started: they finish under the lock, as on success)
            extras.join()
        lock.close()


def run_table_path(env, hours):
    """Where the fill table for `hours` goes for the steps' environment (strategy.fill_table_path's rule:
    MM_WORK/optimize or research/optimize, + .MM_TAG)."""
    work = env.get("MM_WORK")
    tag = env.get("MM_TAG")
    return os.path.join(os.path.join(os.path.abspath(work), "optimize") if work else HERE,
                        f"fill_table_T-{hours:g}h.json" + (f".{tag}" if tag else ""))


if __name__ == "__main__":
    sys.exit(main())
