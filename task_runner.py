"""Entry point for the MapleMarketCrawler scheduled task (runs as administrator, no console window).
On macOS and Linux it is started by hand (see MAC_PORT.md, LINUX_PORT.md): python task_runner.py --mover --channel 1-9 --repeat

Runs the room crawler and writes everything it prints to logs/crawler.log, ending with a
FINISHED line so whoever started the task knows it's done.
"""
import faulthandler
import os
import shlex
import sys
import time
import traceback
from datetime import datetime

# The image library on one thread, set before it loads: its 16 idle worker threads spun through a core a runner and
# sped nothing up (HOME-1 :6, 2026-12-08: the runner 90-150% of a core -> 18-22%, the crawl as fast).
os.environ.setdefault("OPENCV_FOR_THREADS_NUM", "1")

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
if sys.platform.startswith("linux"):
    # (Linux: only on the game's own display with its sandbox, before any key is sent or log opened; owner, 2026-11-17:
    #  "each time we launch a maplemarket scraper we are always doing it with the sandbox wayland")
    from game_io.linux import sandbox_problem
    _problem = sandbox_problem()
    if _problem:
        print(f"task_runner.py: {_problem}", file=sys.stderr)
        sys.exit(2)
os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
if sys.platform.startswith("linux"):
    import signal

    def _stopped(signum, _frame):
        """A stop (tools/stop_runner.py, the keeper's restart: SIGTERM) ends the runner at once, as before, but first lets
        go of every key and button it holds (game_io.linux.let_go): ended mid-walk, its arrow stayed held and the
        character walked on (Brahma, 2026-12-03)."""
        try:
            from game_io import linux as _gl
            _gl.let_go()
        except Exception:   # noqa: BLE001  (ending anyway)
            pass
        os._exit(128 + signum)
    signal.signal(signal.SIGTERM, _stopped)
if sys.platform != "win32":
    # (one runner per folder: a second one, started by hand 4 s after the keeper's, ended the launcher under the first's
    #  sign-in, and both wrote crawler.log; 2026-11-22 17:20. Held until this process ends; its children don't inherit it)
    import fcntl
    _runner_lock = open(os.path.join(ROOT, "logs", "runner.lock"), "w")
    try:
        fcntl.flock(_runner_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("task_runner.py: another runner of this folder is running (logs/runner.lock): not started", file=sys.stderr)
        sys.exit(2)
try:   # (the logs a crash left NUL bytes in, mended before anything reads or appends: log_repair.py; owner, 2026-12-15)
    import log_repair
    _mended = log_repair.repair_all(os.path.join(ROOT, "logs"))
except Exception as _e:   # noqa: BLE001  (never a reason not to start)
    _mended = f"failed: {_e}"
log = open(os.path.join(ROOT, "logs", "crawler.log"), "w", encoding="utf-8", buffering=1)   # latest run
run_log = open(os.path.join(ROOT, "logs", f"crawl_{datetime.now():%Y-%m-%d_%H%M%S}.log"), "w",
               encoding="utf-8", buffering=1)                                             # kept per run


def _server_down(e):
    """The central server not answering (money_swap.ServerDown, after its own 90 s of retries): said, alerted (at most
    every 30 min), a minute's wait; the runner goes on (owner, 2026-10-16: was 3 failures -> a client restart, 5 -> the
    runner stopped on both PCs)."""
    print(f"=== the server isn't answering ({e}): waiting a minute, then going on (not counted as a failure)", flush=True)
    try:
        import alerts
        alerts.record("server_down", f"the central server isn't answering ({e}); the runner waits and goes on")
    except Exception:   # noqa: BLE001
        pass
    time.sleep(60)


OFFLINE_FILE = os.path.join(ROOT, "logs", "offline_until")   # (epoch seconds: linux/keep_runner.sh reads it)


def close_client():
    """The game and the launcher closed (Linux: account_recover_mac's, as for the login limit)."""
    import account_recover_mac as ar
    for close in (ar.close_game, ar.close_launcher):
        try:
            close(print)
        except Exception as e:   # noqa: BLE001  (the keeper's sandbox stop ends what's left)
            print(f"  closing: {type(e).__name__}: {e}", flush=True)


def close_client_for_limit():
    """The buy-order runner logged out for the login limit (online.py): the whole client closed (owner, 2026-11-25:
    "when the buyer runner is logged out. you should actually exit the entire client. so close the entire wayland"):
    the game and the launcher closed here; OFFLINE_FILE tells linux/keep_runner.sh when to come back (an hour in the
    game free, online.BACK_S), and the keeper stops the sandbox and the display and starts this runner again then (it
    starts the client and logs in as at any start). True: the runner ends now. Linux only (the keeper's); elsewhere
    False: it stays on the login page, as before."""
    if not sys.platform.startswith("linux"):
        return False
    import online
    close_client()
    until = online.back_at(online.BACK_S)
    with open(OFFLINE_FILE, "w", encoding="utf-8") as f:
        f.write(str(int(until)))
    print(f"=== the client closed for the login limit: the keeper closes the display and starts this runner again at "
          f"{time.strftime('%H:%M', time.localtime(until))}", flush=True)
    return True


STUCK_WAIT_S = 15 * 60   # stuck and the client couldn't be restarted: this wait, then again (owner, 2026-11-23: "restart
                         # every 15 min instead of 30"; the 03:05-04:12 room 9 loop waited 30 min each time)
DIAGNOSE_AFTER = 3       # stuck rounds in a row (no pass of 2 min+ in between) before Claude is asked to diagnose
CLAUDE_TOOLS = ("Read", "Grep", "Glob", "Bash(tail:*)", "Bash(head:*)", "Bash(grep:*)", "Bash(ls:*)", "Bash(wc:*)",
                "Bash(git log:*)", "Bash(git diff:*)", "Bash(git status:*)", "Bash(git show:*)")   # (read only: it
                                                                                                # diagnoses, the owner decides)


def ask_claude(why, run_log_path, log=print):
    """Stuck DIAGNOSE_AFTER rounds in a row (owner, 2026-11-23: "after 3 restarts the maple runner should somehow prompt
    claude if possible to diagnose. instead of just wait for me"): a headless `claude -p` started in the background (its
    own systemd scope where there is one: an out-of-memory in the runner's scope must not take it along), read-only
    tools, its report to logs/claude_diagnosis_<time>.md, an alert saying so. The runner goes on waiting and retrying.
    The report's path, or None if claude isn't installed."""
    import shutil
    import subprocess
    exe = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    if not os.path.exists(exe):
        log("  claude isn't installed: no diagnosis asked for")
        return None
    out = os.path.join(ROOT, "logs", f"claude_diagnosis_{datetime.now():%Y-%m-%d_%H%M%S}.md")
    prompt = (
        f"The MapleMarket scraper runner on display {os.environ.get('MM_DISPLAY') or os.environ.get('DISPLAY', '?')} "
        f"(checkout {ROOT}) is stuck: {why}. It has restarted or tried to restart the game {DIAGNOSE_AFTER} times in a "
        f"row without a good pass; it keeps waiting {STUCK_WAIT_S // 60} min and retrying. Diagnose why. Read the run's "
        f"log {run_log_path} (the end first, then back to where it first went wrong), the failure screenshots under "
        f"captures/<today>/failed/, templates/*_dots_linux.json (learned spots: a wrong saved spot caused the 2026-11-23 "
        f"room 9 loop) and the code the log lines come from. Change nothing: you only diagnose. Answer in plain short "
        f"English: what is wrong, the evidence (log lines, file:line), when it started, and the fix you suggest.")
    cmd = [exe, "-p", prompt, "--allowedTools", *CLAUDE_TOOLS, "-n", f"MapleMarket stuck: {why}"[:80]]
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--user", "--scope", "--quiet", f"--unit=mm-diagnose-{int(time.time())}",
               "-p", "MemoryMax=3G", *cmd]
    try:
        subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(out, "w", encoding="utf-8"),
                         stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        log(f"  couldn't start claude ({e}): no diagnosis")
        return None
    log(f"=== stuck {DIAGNOSE_AFTER} rounds in a row: Claude asked to diagnose; its report: {out}")
    try:
        import alerts
        alerts.record("claude_diagnosing", f"stuck ({why}): Claude is diagnosing, report in {out}")
    except Exception:   # noqa: BLE001
        pass
    return out


HANG_S = 60   # nothing written for this long: every thread's stack goes to the log (once per quiet spell)
_last_write = [time.time(), False]


def _hang_watch():
    """The hang detector, as a thread (2026-10-13: it was faulthandler.dump_traceback_later, whose dump reads the other
    threads' frames while they run: AMWF's runner crashed with an access violation in the middle of one, in shop_loop,
    which prints nothing for minutes; no heartbeat followed, so no swap). sys._current_frames under the GIL is safe."""
    import threading
    import traceback
    names = lambda: {t.ident: t.name for t in threading.enumerate()}
    while True:
        time.sleep(5)
        if _last_write[1] or time.time() - _last_write[0] < HANG_S:
            continue
        _last_write[1] = True
        try:
            out = [f"Nothing written for {HANG_S} s: where each thread is (most recent call last):"]
            nm = names()
            for ident, frame in sys._current_frames().items():
                if ident == threading.get_ident():
                    continue
                out.append(f"Thread {nm.get(ident, ident)}:")
                out.append("".join(traceback.format_stack(frame)).rstrip())
            log.write("\n".join(out) + "\n")   # (crawler.log only, as before: the run's own log stays readable)
        except Exception:   # noqa: BLE001  (never take the run down)
            pass


class HangWatchLog:
    """Log writer that also acts as a hang detector: if nothing is written for HANG_S seconds, where every thread is
    stuck gets written to logs/crawler.log (_hang_watch)."""
    def write(self, s):
        _last_write[0], _last_write[1] = time.time(), False
        run_log.write(s)
        return log.write(s)

    def flush(self):
        log.flush()
        run_log.flush()


sys.stdout = sys.stderr = HangWatchLog()
import threading as _threading   # noqa: E402
_threading.Thread(target=_hang_watch, name="hang watch", daemon=True).start()
import mem_trim   # noqa: E402  (freed memory handed back to the system every minute: OCR's buffers, the feeds; owner, 2026-12-11)
mem_trim.start()
faulthandler.enable(file=log)   # (a real crash, e.g. an access violation, still says where it was)
print(f"Started {datetime.now():%Y-%m-%d %H:%M:%S}" + (f" (by the {os.environ['MM_STARTED_BY']})"
                                                        if os.environ.get("MM_STARTED_BY") else ""))
if _mended:
    print(f"logs mended after a crash (NUL runs overwritten, log_repair.py): {_mended}")
import account_block   # noqa: E402  (an account Nexon blocked: nothing run for it; owner, 2026-12-05)
_blocked_mark = account_block.current()
if _blocked_mark is not None:
    print(f"=== {account_block.why(_blocked_mark)}: not started; delete that file to start it anyway", flush=True)
    print(f"FINISHED {datetime.now():%Y-%m-%d %H:%M:%S}", flush=True)
    sys.exit(account_block.BLOCKED_EXIT)
try:
    # The process's settings for a long scrape. Windows: scheduled tasks start at below-normal priority, and
    # while the game is in front Windows also puts them in power-saving "efficiency mode", which made OCR about
    # 8x slower; both undone (game_io/win.py). macOS: no App Nap or idle sleep while it runs (game_io/mac.py).
    import game_io
    game_io.prepare_process()
    import room_crawler
    # A run ended by `schtasks /End` (or a crash) in the middle of holding a key never let it go: the game
    # kept it held (2026-10-10 00:42: the character walked to the Entrance's left wall and wouldn't walk
    # right; the next run sat there for minutes). Let go of every key the scraper holds, first.
    # (Only this task can: the game runs as administrator, so a normal process's keys don't reach it.)
    import shop_reader as _sr
    for _key in ("left", "right", "up", "down", "shift", "alt", "ctrl"):
        _sr.key_up(_key)
    # One-time arguments for this run (e.g. --learn-tooltips), since the task's command is fixed.
    # (Started by hand instead, e.g. on the Mac: `python task_runner.py --mover --channel 1-9 --repeat` takes
    # the arguments from its command line.)
    args_file = os.path.join(ROOT, "task_args.txt")
    args = sys.argv[1:]
    if args:
        print("Arguments:", " ".join(args))
    elif os.path.exists(args_file):
        with open(args_file, encoding="utf-8") as f:
            text = f.read()
        # (quoted words kept together, e.g. an item name for a --script: only when there are quotes, so a Windows
        # path's backslashes are left as they are otherwise; elsewhere a "tests\x.py" is "tests/x.py")
        if sys.platform != "win32":
            text = text.replace("\\", "/")
        args = shlex.split(text.replace("\\", "/")) if '"' in text else text.split()
        os.remove(args_file)
        print("Arguments:", " ".join(args))
    # Upload to the central server in the background while this runs (when this PC is set up for it).
    import sync_client
    SYNC_PROC = [None]
    if sync_client.configured():
        sync_client.LOG = os.path.join(ROOT, "logs", "sync.log")
        # (its own process, at low priority: a thread here competed with the shop reading for Python's lock, shops
        # took up to 28 s to read; owner, 2026-10-18: "room scraping has to be fast")
        SYNC_PROC[0] = sync_client.start_background(sync_client.LOG)
        # (this run's log and failure screenshots to the server as they're written: pc_share.py; every PC's Claude can
        # read them there, owner 2026-10-12)
        import pc_share
        pc_share.start(run_log.name)
    if args[:1] == ["--mover"]:
        import room_mover
        import room_crawler
        if os.path.exists(room_crawler.NEVER_OK_FLAG):   # (a box left open in an earlier run: see buyer._cancel)
            print(f"!!! {room_crawler.NEVER_OK_FLAG} is there: no buying and no box's OK clicked until it's deleted "
                  f"(close the box in the game by hand first)", flush=True)
        # --repeat: pass after pass (the scraping PC's normal mode), until stop_after_pass.txt appears
        # (removed when seen) or passes keep failing straight away.
        stop_file = os.path.join(ROOT, "stop_after_pass.txt")
        quick_failures, n, stop_file_seen, server_down = 0, 0, False, None
        stuck_rounds = 0   # quick_failures reaching 3, in a row with no pass of 2 min+ between (ask_claude)
        import login
        import orders
        import money_swap
        dual = orders.is_money() and money_swap.dual()   # two money accounts, one shop at a time (money_swap.py)
        if orders.scrape_only():
            print("=== scrape-only (config scrape_only): scraping and sending buy orders; no buying, store or swaps",
                  flush=True)
        # (its account by name at every start, for the website's PCs tab (central_server.pc_accounts reads "the
        #  account X" from each PC's log): a run that finds the game open never signs in, so never named it; owner,
        #  2026-11-29: "update the pc tab in the website so it replaces the lucasleemewtwo account")
        try:
            import sync_client
            _account = sync_client.load_config().get("google_account")
        except (Exception, SystemExit):   # noqa: BLE001  (no config: nothing to name)
            _account = None
        if _account:
            print(f"  this display plays the account {_account} (config google_account)", flush=True)
        hwnd = None
        turn_errors = 0
        if dual:
            # (our heartbeat kept fresh in the background, whatever the runner is doing; no trade window left over)
            import shop_reader as sr
            try:
                hwnd = sr.find_game_window()
            except RuntimeError:
                # (no game open, e.g. the runner started during a maintenance: the login loop starts it through the
                # launcher and keeps trying; was: the runner ended at once, 2026-10-15 12:03)
                print("=== no game window: starting the game (login.ensure_in_game)", flush=True)
                try:
                    login.ensure_in_game(None, print)
                except login.GameRestarted:
                    pass
                hwnd = sr.find_game_window()
            money_swap.start_heartbeat()
            try:
                money_swap.clean_start(hwnd, print)
            except Exception:   # noqa: BLE001
                traceback.print_exc()
        if orders.is_money() and not dual:
            # The store may be open already (the money account can't walk then): watch it until buying is worth more
            # (store_policy.py), close it and count the stock; no store window: straight to scraping and buying.
            import store_watch
            if store_watch.own_store_open():
                print("=== a store window is open: watching it before scraping (store_watch.py)", flush=True)
                if not store_watch.watch_until_buying():
                    print("store watch ended without closing the store: stopping", flush=True)
                    stop_file_seen = True
        while not stop_file_seen:
            n += 1
            started = time.time()
            if "--repeat" not in args:
                room_mover.main(args[1:])
                break
            import buyer
            if dual:
                # (the shop holds the stock: its store until a swap makes it the giver; then it scrapes and buys)
                import shop_reader as sr
                hwnd = login._game_window()   # (each turn: the game may have been started again, a new window)
                if hwnd is None:
                    # (no game open, e.g. a relaunch that broke half way, 2026-10-15 20:50: the login loop starts it
                    # through the launcher, once a round, for as long as it takes; was: find_game_window raised and
                    # the runner ended)
                    print("=== no game window: starting the game (login.ensure_in_game)", flush=True)
                    try:
                        login.ensure_in_game(None, print)
                    except login.GameRestarted:
                        pass
                    continue
                try:
                    money_swap.run_turn(hwnd, print)
                    turn_errors = 0
                except login.GameRestarted:
                    continue
                except money_swap.Stop as e:
                    print(f"=== {e}: stopping (alert shown)", flush=True)
                    break
                except money_swap.SwapFailed as e:
                    # (the swap failed for good: alerted; each side goes on in its role, the next swap in an hour)
                    print(f"=== {e}: going on in our role (alert shown)", flush=True)
                    continue
                except money_swap.ServerDown as e:
                    # (the server out of reach: nothing on this PC to fix, so no client restart and no stop; waited out,
                    # not counted as a failure; owner, 2026-10-16: "ride out server outages")
                    _server_down(e)
                    continue
                except Exception:   # (an unexpected error: wait, try the turn again)
                    traceback.print_exc()
                    turn_errors += 1
                    if turn_errors == 3:   # (stuck: the client restarted before giving up, owner 2026-10-14)
                        try:
                            login.restart_or_stop("the two-account runner failed 3 times in a row", print)
                        except login.GameRestarted:
                            continue
                    if turn_errors >= 5:
                        money_swap._alert(f"{money_swap.account()}: the two-account runner failed 5 times in a row "
                                          "(see crawler.log); stopping", kind="money_account_stopped")
                        print("=== the two-account runner failed 5 times in a row (above): stopping", flush=True)
                        break
                    money_swap._alert(f"{money_swap.account()}: the two-account runner hit an error (see crawler.log); "
                                      "trying again in a minute", kind="money_runner_error")
                    print("=== the two-account runner hit an error (above): trying again in a minute", flush=True)
                    time.sleep(60)
                    continue
            try:
                # Pass n starts n-1 channels into the list (wrapping): every pass starting from the first
                # channel let one stuck channel end each pass before the ones after it (run 2026-10-09 21:06
                # never reached channels 14-18).
                room_mover.main([a for a in args[1:] if a != "--repeat"] + ["--rotate", str(n - 1)])
            except money_swap.SwapTime as e:
                # (two money accounts: a swap with us in it: give or take the stock; after taking it, the store)
                import shop_reader as sr
                try:
                    hwnd = sr.find_game_window()
                    money_swap.handle(e.swap, hwnd, print)   # (give/receive fail their own swap on any error)
                except money_swap.Stop as e2:
                    print(f"=== {e2}: stopping (alert shown)", flush=True)
                    break
                except money_swap.SwapFailed as e2:
                    print(f"=== {e2}: going on in our role (alert shown)", flush=True)
                except login.GameRestarted:   # (the shop's 12-hour client restart: the next turn opens the store again)
                    pass
                except Exception:   # (after the swap: the shop's store or loop; the next turn sorts it out)
                    traceback.print_exc()
                    money_swap._alert(f"{money_swap.account()}: an error after swap {e.swap['id']} (see crawler.log); "
                                      "going on", kind="money_runner_error")
                    time.sleep(30)
                continue
            except money_swap.ShopTime:
                continue   # (we hold the stock: the next turn goes to the store)
            except login.GameRestarted:
                hwnd = None
                continue   # (the game was started again: the next turn with its new window)
            except login.Disconnected as e:
                # (the game lost its server connection mid-pass: the next pass logs back in, room_mover's
                # login.ensure_in_game: OK on the game's box, the login, or the client restarted)
                print(f"=== pass {n}: {e}: logging back in", flush=True)
                if login.drop_in_a_row():
                    # (more than 3 drops in a row: the game, the launcher, the sandbox and the display all restarted;
                    # owner, 2026-11-17)
                    why = f"more than {login.DROPS_BEFORE_RESTART} connection drops in a row"
                    print(f"=== {why}: restarting everything", flush=True)
                    try:
                        login.restart_or_stop(why, print, fresh=True)
                    except login.GameRestarted:
                        hwnd = None
                continue
            except money_swap.Stop as e:
                print(f"=== {e}: stopping (alert shown)", flush=True)
                break
            except money_swap.SwapFailed as e:
                print(f"=== {e}: going on in our role (alert shown)", flush=True)
                continue
            except buyer.StoreTime:
                # The money account at or under buyer.STORE_AT_MESOS (25,000; owner, 2026-10-12): open the store with what was bought, and
                # stop (with the store open the character can't move)
                import runpy
                print("=== opening the store (tests/store_open_live.py)", flush=True)
                opened = False
                try:
                    opened = bool(runpy.run_path(os.path.join(ROOT, "tests", "store_open_live.py"),
                                                 run_name="__main__").get("opened"))
                except SystemExit as e:
                    print(f"store: {e}", flush=True)
                if not opened:   # (an unopened store can't be watched or left: check it by hand)
                    print("=== the store didn't open: stopping here (see above)", flush=True)
                    break
                import store_watch
                if not store_watch.watch_until_buying():
                    break   # (no store window, or it didn't close: stop here, as before)
                print("=== store closed and stock counted: back to scraping and buying", flush=True)
                continue
            except money_swap.ServerDown as e:   # (between rooms: waited out below, not a quick failure)
                server_down = e
            except Exception:
                # e.g. the server disconnected us mid-pass: the next pass logs back in (login.py) and carries on
                traceback.print_exc()
                room_mover.ROOMS_TODO[0] = None   # (an error: never "nothing due")
                print(f"pass {n} ended with an error (above); starting the next pass", flush=True)
            if os.path.exists(stop_file):
                os.remove(stop_file)
                print(f"stop_after_pass.txt found: stopping after pass {n}")
                break
            if server_down is not None:
                _server_down(server_down)
                server_down = None
                continue
            if room_mover.ROOMS_TODO[0] == 0 and time.time() - started < 120:
                # (no room to do: nothing due, not stuck; 2026-11-27 05:15 on :7 three such passes, every room just
                #  crawled, restarted the game for nothing. A minute's wait, then the next pass. Since the room memory
                #  went, 2026-12-13, only a setup patrol stop with no room left can do this)
                print(f"=== pass {n}: no room to do; waiting a minute", flush=True)
                time.sleep(60)
                continue
            quick_failures = quick_failures + 1 if time.time() - started < 120 else 0
            if time.time() - started >= 120:
                stuck_rounds = 0
            if quick_failures >= 3:
                stuck_rounds += 1
                if stuck_rounds == DIAGNOSE_AFTER:
                    ask_claude("three passes in a row ended within 2 minutes, "
                               f"{DIAGNOSE_AFTER} rounds of that in a row", run_log.name)
                # (stuck: the client restarted first, owner 2026-10-14: "run this protocol anytime you just get stuck
                # and nothing is fixing it"; stopped only if that can't be done)
                try:
                    login.restart_or_stop("three passes in a row ended within 2 minutes", print)
                except login.GameRestarted:
                    quick_failures, hwnd = 0, None
                    continue
                # (never stopping for it: a maintenance can last hours; owner, 2026-10-15: "after 5 tries ... try again
                # in half hour another 5 tries")
                print(f"three passes in a row ended within 2 minutes and the client couldn't be restarted (see above): "
                      f"waiting {STUCK_WAIT_S // 60} min, then trying again", flush=True)
                time.sleep(STUCK_WAIT_S)
                quick_failures, hwnd = 0, None
                continue
            print(f"=== pass {n} done ({(time.time() - started) / 60:.0f} min); starting pass {n + 1}", flush=True)
            time.sleep(30 if quick_failures else 5)
    elif args[:1] == ["--orders-only"]:
        # Buy orders only, no scraping (owner, 2026-10-14: "until the server is built, AMWF can take buy orders. have
        # that running. but no scraping"): waiting in the Entrance, the heartbeat kept, every buy order served as it
        # comes (room_mover.serve_orders), no channel claimed and no swap asked for (one we can't afford is reported).
        import login
        import money_swap
        import orders
        import room_mover
        import shop_reader as sr
        money_swap.NO_SWAPS = True
        import buyer
        buyer.ORDERS_RUNNER = True   # (the one process that may buy: buy orders only)
        sr.HUMAN = True   # (a person's pace for every input but the way to a purchase: shop_reader.human)
        sr.BUYER_PACE[0] = buyer.ORDER_PACE   # (every input 7.5% slower than the scraper's and the person's paces; owner, 2026-11-28)
        import online   # (the lone buyer's login limit, 16 h in any 24 h: online.py)
        try:
            hwnd = sr.find_game_window()
        except RuntimeError:   # (no game open yet, e.g. a display just started: the login loop starts it, as --mover's)
            if not money_swap.dual():   # (no game window: out of the game from now, the time since the last note still
                online.note(False)      #  counted in, online.py; a record left "in" by a runner stopped or a display
                #                         closed made this wait count itself as in, forever: 3 lockouts on 2026-12-05/06)
            while not money_swap.dual() and online.available() < online.NEED_S:
                print(f"=== {online.why()}: the game not started before "
                      f"{time.strftime('%H:%M', time.localtime(online.back_at()))}", flush=True)
                time.sleep(max(60.0, online.back_at() - time.time()))
            print("=== no game window: starting the game (login.ensure_in_game)", flush=True)
            if not money_swap.dual():
                online.note(True)
            try:
                login.ensure_in_game(None, print)
            except login.GameRestarted:
                pass
            hwnd = sr.find_game_window()
        sr.GAME_HWND = hwnd
        if money_swap.dual():   # (the heartbeat is the two-account setup's: a lone buyer has no account name to send, a 400)
            money_swap.start_heartbeat()
        orders.start_polling()
        buyer.feed()   # (pulled now: a runner's first buy waited ~0.7 s for it inside buy_order_now, 2026-11-25)
        print("=== buy orders only (no scraping): waiting in the Entrance", flush=True)
        last_beat = 0.0
        # Our own store between buy orders (owner, 2026-11-25: "set up shop whenever you can between buy orders. then get
        # the buy orders and set up shop again"): set up when no order waits and we hold something with a fair price,
        # closed the moment an order comes (what it holds back in the inventory), set up again after the trip; its
        # sales logged from the game's own messages while it stands (store_policy.record_packet_sales). A lone buyer
        # only: two money accounts hand the store over by their swaps (money_swap).
        import store
        import store_policy
        import traders
        # (this account's store permit, owner 2026-12-01: "its 18 for brahma and 12 for counterfeits"; config store_slots)
        store.SLOTS = store_policy.SLOTS = traders.slots()
        own_store, next_store, last_sales, store_since = False, 0.0, 0.0, 0.0
        RELIST_LOOK_S, last_relist_look = 2.5, 0.0   # (the relist rules looked at this often: store_policy.sell_only_restart,
        last_asked = 0.0                             #  timed_relist; when it last asked for one)
        RELIST_FULL = "store_relist_full.txt"   # (a full relist asked for: tools/relist.py N --full)
        last_trader, next_close = 0.0, 0.0
        next_full_look = 0.0   # (a full tab while our store stands looked at every 30 s: storage_policy.full_tab)
        import buyer_patrol
        next_patrol = 0.0   # (the buyer's patrol: the server asked for a stop at most every buyer_patrol.ASK_S)

        sell_mode = [None]   # (shop sell only mode as last logged: traders.sell_only)

        def note_sell_mode():
            on = traders.sell_only()
            if on != sell_mode[0]:
                if on or sell_mode[0] is not None:
                    print(f"=== {traders.sell_only_note()} (config shop_sell_only, or its shift's last hour): no buy orders, our store only" if on
                          else "=== shop sell only mode off: buy orders taken again", flush=True)
                sell_mode[0] = on

        def trader_tick():
            # (two or more buyer/seller accounts, traders.py: what the server routes orders by, from this thread: our
            #  mesos and items by the game server's data, the store, and whether we can take an order now)
            traders.STATUS.update(store_open=own_store, in_game=not room_mover.LOGGED_OUT[0],
                                  available=money_swap.dual() or online.available() >= online.NEED_S)
            buyer.mesos_from_server()
            traders.note_held()
        if traders.account():
            print(f"=== buyer/seller account {traders.account()} ({traders.slots()} store slots): routed by the server",
                  flush=True)
            trader_tick()
            traders.start(print)
        last_online, capped = 0.0, None   # (capped: logged out at the login limit, True holding something to sell)
        offline = False   # (the client closed for the login limit: the runner ends, the keeper brings it back)
        if not money_swap.dual():
            # (started on the game's login screens, e.g. after a logout at the limit: out, not counted in the game; back
            #  in for an order, or for our store once BACK_S of the limit is free. The game's messages first, else its
            #  screen: a login screen named, no status bar and no shop window)
            import packet_shop
            out = packet_shop.at_login_server()
            if out is None:
                f = sr.grab(hwnd)
                out = not login.in_game(f) and sr.find_anchor(f) is None and login.screen(login.words(f)) is not None
            if out:
                room_mover.LOGGED_OUT[0], capped = True, True
                online.note(False)
                print("=== on the game's login screens: out of the game", flush=True)
        STORE_RETRY_S = 5 * 60   # (owner, 2026-12-07: "make it 5min instead of 10min") after a store that didn't come up (nothing to list, no spot in 5 rooms)
        if not money_swap.dual():
            store.STOP_SEARCH, store.SEARCH_ROOMS, store.ROOMY_ONLY = orders.pending, 5, True

        def log_back_in(wanted=None):   # (room_mover.LOG_IN: before the trip of an order that came while logged out)
            login.TARGET_CHANNEL[0] = wanted
            online.note(True)
            try:
                login.ensure_in_game(hwnd, print)
            finally:
                login.TARGET_CHANNEL[0] = None
            room_mover.LOGGED_OUT[0] = False
        if not money_swap.dual():
            room_mover.LOG_IN[0] = log_back_in
        note_sell_mode()
        kick_failed = False
        while not os.path.exists(os.path.join(ROOT, "stop_after_pass.txt")):
            try:
                try:   # (the Buyers tab's report at once after a sale or a buy is logged: buyer_report.kick; owner,
                    #    2026-12-15, Realized profit up to 2 min behind Trades)
                    import buyer_report
                    buyer_report.kick(ROOT)
                except Exception as _e:   # noqa: BLE001  (never a reason to stop selling; once, not every loop)
                    if not kick_failed:
                        print(f"report kick failed: {type(_e).__name__}: {_e}", flush=True)
                    kick_failed = True
                if not room_mover.LOGGED_OUT[0] and login.window_gone(hwnd):
                    # (the game closed under us: a maintenance, whose popup takes its window's place, or a crash. The
                    #  game server's last messages still say "in the Free Market", so nothing below ever signed in again:
                    #  at the 2026-12-17 07:01 maintenance Counterfeits hit "the game window is gone" every 40 s, and
                    #  Brahma's store was taken for standing. Out of it now, no orders routed here meanwhile, and the
                    #  login's rounds until it's back: GameRestarted below. Logged out on purpose: an order's own login)
                    print("=== the game window is gone (closed, or the game's maintenance popup): signing in again"
                          + (", our store gone with it" if own_store else ""), flush=True)
                    had_store, own_store, next_store = own_store, False, 0.0
                    if not money_swap.dual():
                        online.note(False)
                    if traders.account():
                        traders.STATUS.update(store_open=False, in_game=False, available=False)
                        traders.beat_now()
                    if had_store:
                        store_policy.record_packet_sales(print)   # (its last sales, from the recording)
                    try:
                        login.ensure_in_game(None, print)
                    finally:
                        if not money_swap.dual():
                            online.note(True)
                    hwnd = login._game_window() or hwnd   # (still there after all: back in on it)
                    sr.GAME_HWND = hwnd
                    last_trader = 0.0
                    continue
                # (Nexon's overlay of a game that was in before this runner started: the login, which closes it, is never
                #  asked then; at most once a minute, only in the game. Brahma 2026-12-10: 9.7 h with it, ~0.5 GB, until
                #  20:21; owner: "can you see if we are removing the unneccesary overlay when starting a new wayland
                #  maplestory")
                import overlay
                overlay.close(print, when=lambda: not room_mover.LOGGED_OUT[0] and room_mover.server_location() is not None)
                if traders.sell_only_over():
                    # (shop sell only mode's time is up, traders.sell_only_until: the account turned off. Owner,
                    #  2026-12-02: "leave it in shop for 30 minutes to sell some items and then after that turn off the
                    #  account")
                    print(f"=== {traders.sell_only_note()}: the time is up: the account turned off", flush=True)
                    sr.RUSH = False
                    if not room_mover.LOGGED_OUT[0]:
                        try:
                            if own_store:
                                store_policy.record_packet_sales(print)   # (its last sales, before it closes)
                            if own_store or sr.find_anchor(sr.grab(hwnd)) is not None:
                                print("  our store closed" + ("" if store.close_store(hwnd) else ": IT DIDN'T CLOSE"),
                                      flush=True)
                                store.close_inventory(hwnd)
                            own_store = False
                            room_mover.LOGGED_OUT[0] = login.logout(hwnd, print)
                            if not room_mover.LOGGED_OUT[0]:
                                print("  the logout didn't go through: the game closed anyway", flush=True)
                        except Exception as e:   # noqa: BLE001  (the game is closed anyway: that logs it out)
                            print(f"  {type(e).__name__}: {e}: the game closed anyway", flush=True)
                        online.note(False)
                    close_client()
                    if traders.account():   # (the server told at once: out of the game, no store, no orders)
                        traders.STATUS.update(store_open=False, in_game=False)
                        traders.beat(print)
                    with open(os.path.join(ROOT, "stop_after_pass.txt"), "w", encoding="utf-8") as f:
                        f.write("shop sell only mode: the account turned off\n")
                    print("=== the game closed: this runner ends, and its keeper (stop_after_pass.txt)", flush=True)
                    continue
                if traders.account() and time.time() - last_trader >= traders.BEAT_S:
                    last_trader = time.time()
                    note_sell_mode()
                    trader_tick()
                if not money_swap.dual() and time.time() - last_online >= 30:
                    # The login limit (owner, 2026-11-25: "a buy order runner can't be active in terms of log in time more
                    # than 16 hours in any 24 hour period"): in the game, noted every 30 s; out (the store closed first)
                    # with under online.NEED_S of it left; back in for a store that had something to sell once an hour
                    # is free again (an order logs in itself, online.NEED_S free: room_mover._serve_orders)
                    last_online = time.time()
                    inside = not room_mover.LOGGED_OUT[0]
                    online.note(inside)
                    if inside and online.available() < online.NEED_S:
                        sr.RUSH = False
                        print(f"=== {online.why()}: logging out, in again from "
                              f"{time.strftime('%H:%M', time.localtime(online.back_at()))}", flush=True)
                        held = own_store or not store.holds_nothing()
                        if own_store or sr.find_anchor(sr.grab(hwnd)) is not None:
                            print("  our store closed first" + ("" if store.close_store(hwnd) else ": IT DIDN'T CLOSE"),
                                  flush=True)
                            store.close_inventory(hwnd)
                            own_store = False
                        if login.logout(hwnd, print):
                            room_mover.LOGGED_OUT[0], capped = True, held
                            online.note(False)
                            if close_client_for_limit():
                                offline = True
                                break
                        else:
                            next_store = time.time() + 60   # (no store meanwhile: the logout tried again in 30 s)
                        continue
                    if not inside and capped and online.available() >= online.BACK_S:
                        print(f"=== {online.why()}: back in for our store", flush=True)
                        room_mover.LOGGED_OUT[0], capped, next_store = False, None, 0.0
                        online.note(True)
                        continue
                if money_swap.dual() and time.time() - last_beat >= money_swap.BEAT_EVERY_S:
                    import buyer
                    last_beat = time.time()
                    try:
                        money_swap.beat("buyer", buyer.LAST_MESOS[0], "buy orders only", force=True, retry=False)
                    except Exception as e:   # noqa: BLE001  (the next beat in BEAT_EVERY_S)
                        print(f"(heartbeat not sent: {type(e).__name__}: {e})", flush=True)
                if orders.pending():
                    # (in the Free Market by the game server's own messages: the trip starts at once; the look at the
                    #  screen for a login reads the whole frame, ~0.8 s on :8, 2026-11-25, and stays for when the
                    #  recording can't tell. Owner: "there should be minimum delays. as minimum as possible")
                    if (not room_mover.LOGGED_OUT[0] and room_mover.server_location() is None   # (logged out on
                            and not login.ensure_in_game(hwnd, print)):   # purpose: an order's trip logs in, log_back_in)
                        print("=== not in the game: waiting a minute", flush=True)
                        time.sleep(60)
                        continue
                    sr.RUSH = True   # (the store's close, the login and the way to the purchase at the scraper's speeds)
                    closed = []

                    def close_ours():   # (just before the trip: the order claimed, the rule and our mesos checked first)
                        import buyer   # (the equipment table, pulled every 5 min, fetched during the trip, not ~3 s
                        _threading.Thread(target=buyer.equip_table, daemon=True).start()   # in the store's start)
                        if own_store or sr.find_anchor(sr.grab(hwnd)) is not None:
                            gone = store.close_store(hwnd)
                            print("=== a buy order: our store closed first" + ("" if gone else ": IT DIDN'T CLOSE")
                                  + (" (" + ", ".join(f"{w} {t:.2f}s" for w, t in store.CLOSE_TIMES) + ")"
                                     if store.CLOSE_TIMES else ""), flush=True)
                            room_mover.SCREEN_CLEAR[0] = store.close_inventory(hwnd) and gone
                        closed.append(True)
                        if traders.account():   # (out of our store now: the orders that come meanwhile come here first,
                            traders.STATUS["store_open"] = False   #  the alternate priority; owner, 2026-12-03)
                            traders.beat_now()
                    try:
                        # (stay: no trip back to the channel it stood in)
                        room_mover.serve_orders(hwnd, print, stay=True, before_trip=close_ours)
                    finally:
                        sr.RUSH = False
                        buyer.top_speed(())
                        room_mover.SCREEN_CLEAR[0] = False   # (never carried past this trip)
                        if traders.account():   # (our mesos after the trip, and the buyer it made us: told at once)
                            own_store = own_store and not closed
                            trader_tick()
                            traders.beat_now()
                    # (the buyer of two accounts, no buy order waiting: to its wait spot in the Entrance, no store. The
                    #  role asked of the server now: this trip's claim may have made us the buyer, central_server's swap)
                    if traders.account():
                        traders.beat(print)
                        if traders.no_store() and not orders.pending():
                            room_mover.to_wait_spot(hwnd, print)
                    if closed:   # (no trip: the store still stands, nothing to do again)
                        own_store = False
                        print("=== back to waiting for buy orders", flush=True)
                        next_store = 0.0   # (what was bought goes into the store at once)
                elif own_store and not traders.may_list() and time.time() >= next_close:
                    # (two or more buyer/seller accounts and this one the buyer: no store of ours, owner 2026-12-01:
                    #  "the buyer doesn't list a shop"; what it holds stays with it until it's the seller again)
                    gone = store.close_store(hwnd)
                    print("=== we're the buyer now: our store closed" + ("" if gone else ": IT DIDN'T CLOSE"), flush=True)
                    store.close_inventory(hwnd)
                    own_store = not gone
                    next_close = 0.0 if gone else time.time() + 60   # (tried again in a minute, not at once)
                    next_store = 0.0   # (made the seller again, its store opens at once, not STORE_RETRY_S after the last
                    #                    opening: Brahma 2026-12-07 00:07 UTC, closed as the buyer a minute after its store
                    #                    stood, the seller again at once, and no store for 10 min)
                    if traders.account():
                        trader_tick()
                        traders.beat_now()
                elif not money_swap.dual() and os.path.exists(os.path.join(ROOT, RELIST_FULL)):
                    # (a full relist asked for, tools/relist.py N --full; owner, 2026-12-11: "lets do a reslist fully
                    #  which is like consider everything in inventory and storage. choose what it needs the relist", then
                    #  "check same spot first before looking for new fresh spot"): our store closed, then as after a buy
                    #  trip: the storage step and a new store's plan from what's held (the branch below), the spot just
                    #  left tried first (store.keep_last_spot, try_last_spot), else the usual search. The quick relist,
                    #  on the spot with the inventory only, is store_reprice.txt. No store up: set up at once all the
                    #  same. The file taken either way (here, before the set-up branch: never a store set up, then closed)
                    try:
                        os.remove(os.path.join(ROOT, RELIST_FULL))
                    except OSError:
                        pass
                    if own_store:
                        gone = store.close_store(hwnd)
                        kept = gone and store.keep_last_spot(print)
                        print("=== a full relist asked for (store_relist_full.txt): our store closed" +
                              ((": the storage step, then a new store, its spot tried first" if kept else
                                ": the storage step, then a new store (the usual search)") if gone else
                               ": IT DIDN'T CLOSE (it stands as it was)"), flush=True)
                        store.close_inventory(hwnd)
                        own_store = not gone
                    else:
                        print("=== a full relist asked for (store_relist_full.txt): no store up: the storage step, then a "
                              "store set up now", flush=True)
                    next_store = 0.0
                    import storage_policy
                    storage_policy._RETRY_AT[0] = 0.0   # (a failed try before: not waited out)
                    if traders.account():
                        trader_tick()
                        traders.beat_now()
                elif not money_swap.dual() and not own_store and time.time() >= next_store:
                    if room_mover.LOGGED_OUT[0]:
                        orders.wait(0.3)   # (out of the game, holding nothing: only a buy order brings it back in)
                        continue
                    # (a store of ours standing from before this runner started holds what the inventory doesn't: never a
                    #  logout then, the store is taken over below; 2026-11-25 11:04: Esc pressed on an open store)
                    # (in the game by the game server's own messages, as for an order above: the login check reads the
                    #  whole screen with OCR, ~2.5 s, and ran twice here after every trip, the hand still for ~5 s on
                    #  the way back to the store; owner, 2026-11-29: "there is a wait before doing anything else ...
                    #  shorten it". Not known from them: the screen's check as before)
                    in_game = room_mover.server_location() is not None or login.ensure_in_game(hwnd, print)
                    if in_game and traders.account() and not orders.pending():
                        # (storage, storage_policy: the buyer while it waits with no order, the seller before its store
                        #  is set up, cut short by any buy order; owner, 2026-12-10: "just make sure you can always be
                        #  interrupted by a buy order")
                        import storage_policy
                        try:
                            if storage_policy.tick(hwnd, print, listing=traders.may_list(), stop=orders.pending):
                                trader_tick()
                        except Exception as e:   # noqa: BLE001  (never stops the runner)
                            print(f"=== storage: {type(e).__name__}: {e}", flush=True)
                        if orders.pending():
                            continue
                    if (in_game and sr.find_anchor(sr.grab(hwnd)) is None
                            and store.holds_nothing() and traders.role() != "buyer"):
                        # (the buyer of two accounts holding nothing stays in the game for its orders, with a store of
                        #  its own (dual sellers) or not; traders.no_store)
                        # (owner, 2026-11-25: "lets just turn off the brahma accounts scraper logic when no items. lets
                        #  log out of that account but have it ready to be logged in when a buy order comes", "at the
                        #  login on the client step while idling"; it scraped while it held nothing for a morning
                        #  before that. An order's trip logs back in first, into the order's channel (log_back_in,
                        #  ~11 s); one it can't afford, or the rule declines, costs no login.)
                        print("=== nothing to sell: logging out " + ("(shop sell only mode: no buy order brings it back)"
                                                                     if traders.sell_only() else "until a buy order comes"),
                              flush=True)
                        room_mover.LOGGED_OUT[0] = login.logout(hwnd, print)
                        online.note(not room_mover.LOGGED_OUT[0])
                        if not room_mover.LOGGED_OUT[0]:
                            next_store = time.time() + STORE_RETRY_S   # (tried again then; in the game meanwhile)
                        continue
                    if not traders.may_list():
                        # (the buyer of two accounts, holding something: no store, owner 2026-12-01: "the buyer doesn't
                        #  list a shop"; it waits in the game for orders. Holding nothing it logs out above, as the
                        #  lone buyer does, saving its login hours: HOME-1's review. Looked at again in a minute: made the
                        #  seller, its store opens then)
                        if traders.no_store() and not in_game:   # (no store, no logout: in the game to wait)
                            in_game = login.ensure_in_game(hwnd, print)
                        if traders.no_store() and in_game and sr.find_anchor(sr.grab(hwnd)) is not None:
                            # (config no_store, traders.py: a store of ours standing from before is closed; owner,
                            #  2026-12-04: "brahma to just be at the fm room now not listed shop")
                            print("=== we're the buyer (the server's role): no store of ours, it's closed"
                                  + ("" if store.close_store(hwnd) else ": IT DIDN'T CLOSE"), flush=True)
                            store.close_inventory(hwnd)
                            trader_tick()
                            traders.beat_now()
                        if in_game and not orders.pending() and sr.find_anchor(sr.grab(hwnd)) is None:
                            # (the buyer has no store, so open_own's NPC trip never ran for it: what it bought for an
                            #  NPC sold now, whatever it brings; owner, 2026-12-16, OWNER_DECISIONS 254)
                            try:
                                import npc_trip
                                npc_trip.sell_held(hwnd, print)
                            except Exception as e:   # noqa: BLE001  (never stops the runner)
                                print(f"=== the NPC sale didn't run: {type(e).__name__}: {e}", flush=True)
                        if traders.no_store() and in_game and not orders.pending():
                            room_mover.to_wait_spot(hwnd, print)
                        next_store = time.time() + 60
                        continue
                    if in_game or login.ensure_in_game(hwnd, print):
                        print("=== no buy order waiting: our store", flush=True)
                        store_since = time.time()
                        if traders.account():   # (setting our store up: not counted out of it for the alternate priority)
                            traders.STATUS["store_setup"] = True
                            traders.beat_now()
                        try:
                            own_store = store.open_own(hwnd, print)
                        finally:
                            if traders.account():
                                traders.STATUS["store_setup"] = False
                                trader_tick()
                                traders.beat_now()
                        print("=== our store stands: waiting for buy orders in it" if own_store else
                              f"=== no store now: waiting for buy orders, the store tried again in {STORE_RETRY_S // 60} min",
                              flush=True)
                    next_store = time.time() + STORE_RETRY_S
                elif (not own_store and not money_swap.dual() and time.time() >= next_patrol and traders.account()
                      and traders.no_store() and not room_mover.LOGGED_OUT[0]):
                    # (the buyer's patrol, OWNER_DECISIONS 99 and 203: the buyer, waiting for orders with no store, goes
                    #  back to the shops the scrapers saw being set up half their revisit ago, while the server's switch
                    #  is on (it answers "off" otherwise); what the rule takes there it buys on the spot. Where we are is
                    #  looked at only once per ASK_S, as the ask)
                    next_patrol = time.time() + buyer_patrol.ASK_S
                    import channel as _channel
                    job = (buyer_patrol.ask(_channel.STATE.get("channel"), print)
                           if room_mover.server_location() is not None else None)
                    if job is not None and not orders.pending():
                        try:
                            buyer_patrol.run(hwnd, job, print)
                        finally:
                            trader_tick()
                            traders.beat_now()
                        if not orders.pending():
                            room_mover.to_wait_spot(hwnd, print)
                            print("=== back to waiting for buy orders", flush=True)
                elif own_store and not money_swap.dual() and os.path.exists(os.path.join(ROOT, "store_reprice.txt")):
                    # (a relist asked for by hand: closed and opened again on the same spot, no spot search; the opener
                    #  takes the file (store.reopen_here) and falls back to the usual search only if that fails. Owner,
                    #  2026-11-29: "just directly close shop and open it again. no need to do all that re-assessment")
                    print("=== a relist asked for (store_reprice.txt): our store closed and opened again here", flush=True)
                    store_since = time.time()
                    own_store, next_store = False, 0.0   # (until it stands again: a relist that fails part way, an
                    # error out of the opener, leaves no store, tried again at once (its window up: filled), not an
                    # empty one taken for open; 2026-12-05 07:31, the server's prices timed out during a deploy)
                    own_store = store.open_own(hwnd, print)
                    print("=== our store stands: waiting for buy orders in it" if own_store else
                          "=== no store now: tried again at once", flush=True)
                    if not own_store:
                        next_store = 0.0
                elif own_store and not money_swap.dual() and time.time() >= next_full_look:
                    # (owner, 2026-12-10: "counterfeits has 30 slots in use and storage spaces. so why didn't it free up
                    #  some use slots. as if there is a buy order for use it won't be able to get it": storage runs only
                    #  with no store up, and a full tab gets no buy order for it to close the store; closed here, the
                    #  storage step and our store's set-up below run as after a buy trip)
                    next_full_look = time.time() + 30
                    import storage_policy
                    full = storage_policy.full_tab()
                    if full:
                        next_full_look = time.time() + storage_policy.FULL_CLOSE_S
                        print(f"=== our {full} tab is full and storage has room: our store closed for storage, "
                              f"then set up again", flush=True)
                        gone = store.close_store(hwnd)
                        store.close_inventory(hwnd)
                        own_store = not gone
                        next_store = 0.0
                        storage_policy._RETRY_AT[0] = 0.0   # (a failed try before, e.g. one with the store standing at
                        #                                      a start: not waited out now that it's closed)
                elif own_store and time.time() - last_sales >= 10:
                    last_sales = time.time()
                    store_policy.record_packet_sales(print)
                    if store_policy.store_gone(store_since, hwnd):   # (sold out: the game closes the store by itself)
                        print("=== our store is gone (sold out: the game closes it by itself): no store now", flush=True)
                        own_store, next_store = False, 0.0   # (anything else held goes into a new store at once)
                elif own_store and time.time() - last_relist_look >= RELIST_LOOK_S:
                    # (every buyer/seller's store, not only shop sell only mode's; owner, 2026-12-05: "for brahma or any
                    #  buyer/seller ... if more than 4 slots are sold out and its been more than 2 min [1 since] since
                    #  anyone was last in the shop to just relist"; 2026-12-15: "do it the moment the shop is empty ...
                    #  not wait 1min until last person there". Its own look every RELIST_LOOK_S, packets only: in the
                    #  10-s sales look it came up to 10 s late)
                    last_relist_look = time.time()
                    crowd = store_policy.crowded(store_since)
                    if crowd and time.time() - last_asked >= store_policy.RELIST_AGAIN_S:
                        # (owner, 2026-12-18: "if 3 people are in the store and they stay ... and don't buy anything for
                        #  5min or longer ... you close the store and go somewhere else to open a store"): the full relist
                        #  branch closes it; its room kept out of the searches (store.crowd_out), the last spot with it
                        print(f"=== our store full for {crowd / 60:.0f} min with no sale: closed, set up in another room",
                              flush=True)
                        store.crowd_out(print)
                        last_asked = time.time()
                        with open(os.path.join(ROOT, RELIST_FULL), "w", encoding="utf-8") as fh:
                            fh.write("full of visitors with no sale\n")
                        orders.wait(0.3)
                        continue
                    due, sold = store_policy.sell_only_restart(store_since, asked=last_asked)
                    timed, stood, ready = (False, 0, 0) if due else store_policy.timed_relist(store_since, last_asked)
                    if due or timed:   # (the relist branch above takes it on the next pass; store_policy.SELL_ONLY_SOLD,
                        #                 RELIST_STOOD_S: 30 minutes up, what's due a cut listed at it; owner, 2026-12-15)
                        why = f"{sold} of our store's slots sold" if due else (
                            f"our store up for {stood / 60:.0f} min" + (f", {ready} of its items due a cut" if ready else ""))
                        # (short of 18 with more in storage: the full relist, by way of storage; owner, 2026-12-15:
                        #  "have relists go to storage anytime it's short of 18"; OWNER_DECISIONS 235)
                        import storage_policy
                        store_policy.record_packet_sales(print)   # (its last sale may be seconds old: short counts by it)
                        short = storage_policy.short(hwnd)
                        print(f"=== {why} and nobody in it: our store relisted" +
                              (f", {short} to take out of storage first" if short else ""), flush=True)
                        last_asked = time.time()
                        with open(os.path.join(ROOT, RELIST_FULL if short else "store_reprice.txt"), "w",
                                  encoding="utf-8") as fh:
                            fh.write(f"{why}, nobody in it\n")
                orders.wait(0.3)   # (or less: the moment the poll sees an order)
            except login.GameRestarted:
                hwnd = login._game_window()
                sr.GAME_HWND = hwnd
                own_store, next_store = False, 0.0   # (a game started again has no store)
                last_trader = 0.0   # (told at once: in the game again)
                room_mover.LOGGED_OUT[0] = False   # (... and is in the game)
            except (money_swap.SwapTime, money_swap.ShopTime) as e:   # (no swaps here: noted, waiting on)
                print(f"=== {type(e).__name__} ignored in orders-only mode", flush=True)
                time.sleep(5)
            except Exception:   # (the server out of reach, an error on a trip: logged, waiting on)
                traceback.print_exc()
                time.sleep(3)
                for _ in range(90):   # (27 s more, or until a buy order waits: it isn't held up by this wait)
                    if orders.pending():
                        break
                    time.sleep(0.3)
        if not offline:
            print("stop_after_pass.txt found: stopping", flush=True)
        try:
            os.remove(os.path.join(ROOT, "stop_after_pass.txt"))
        except OSError:
            pass
    elif args[:1] == ["--script"]:
        # A one-off script to run with the same rights (e.g. testing the room mover's controls).
        import runpy
        sys.argv = args[1:]   # (the script's own arguments, after its path: tests/trade_names_live.py accept ...)
        runpy.run_path(args[1], run_name="__main__")
    else:
        room_crawler.main(args)
except Exception:
    traceback.print_exc()
except BaseException as _e:   # (login.AccountBlocked: Nexon blocked the account; no pass, fix or restart can help)
    if type(_e).__name__ != "AccountBlocked":
        raise
    print(f"=== {_e}: this runner ends (account_block.py)", flush=True)
try:
    if sync_client.configured():
        p = (globals().get("SYNC_PROC") or [None])[0]
        if p is not None and p.poll() is None:   # (the background uploader stopped first: it holds the upload lock;
            p.terminate()                         #  a round it was in is redone, nothing is marked done unsent; it
            p.wait(timeout=120)                   #  makes one last round when stopped, a slow server's included)
        sync_client.run(once=True)   # what the last minutes added, before the task ends
except Exception:
    traceback.print_exc()
print(f"FINISHED {datetime.now():%Y-%m-%d %H:%M:%S}")
