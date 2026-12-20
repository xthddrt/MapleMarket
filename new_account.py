"""A new account with no character yet, met at character select: the runner makes its character and walks it to the Free
Market itself (new-to-fm/new_to_fm.py --from create), then goes on scraping (owner, 2026-12-12: "for the scraper runner
code, can you automatically point it to new to fm logic if it doesn't see a character created? so i can just say run
scraper and it gets it done end to end").

When (login._login_try, at character select): at once, no Select a character clicked first (owner, 2026-12-16: "there is
no character so why does it keep clicking select character. it should directly click new character create"; until then
Select a character was clicked for NEW_ACCOUNT_AFTER_S with nothing happening first), when this display has never had a
character: none of its crawl logs read a room ("Done: "), it was never in the game since this file came
(logs/had_character, written at every login that gets in), and no new_to_fm reached the FM here (logs/new_to_fm.done).

Once only: a run that started and didn't reach the FM (logs/new_to_fm.started, no .done) is never started again by
itself. A stage that stops leaves the game as it is for a look (new-to-fm/README.md, "When a stage stops"; owner,
2026-12-10: "stop pass it to the claude, let them figure it out"), and a second run from the start could make a second
character. The runner then waits, saying so in its log every HOLD_SAY_S and in an alert, until whoever looks runs
new_to_fm.py --from STAGE by hand to the FM (which writes .done) or stop_now.txt. Every line of the run and of the wait
holds PREFIX, so the keeper (linux/keep_runner.sh, waits_on_purpose) doesn't restart a runner busy at it.

But a run whose VPN exit moved in create before any name was taken (new_to_fm.py's MOVED_UNMADE: nothing made, so no
second character can come of it) isn't held: the client is restarted on a new exit (login.restart_or_stop, as the
runner's own drift restart) and, at character select again, create runs again, at most MOVED_RETRIES times a display
(logs/new_to_fm.moved counts them). (mini-10 :9, 2026-12-17 18:33: the exit moved 2 s into create, the run stopped for a
look and the runner held for the owner, who saw nothing happen: "what went wrong. what is the fix. upgrade the code and
fix this issue".)
"""
import os
import queue
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
NEW_ACCOUNT_AFTER_S = 45   # Select a character clicked this long (every login.CLICK_AGAIN_S) with no answer
QUIET_S = 300              # a line in the runner's log at least this often while the run is quiet (the keeper's STALL_MIN)
HOLD_SAY_S = 300           # while waiting for a look: the line again this often
RESUMES = 3               # a run cut short with the display (stage setup, route or fm) resumed this often by itself
HOLD_LOOK_S = 30           # ... and its .done / stop_now.txt looked for this often
PREFIX = "new-to-fm: "
MOVED_UNMADE = 75          # new_to_fm.py's exit: the VPN exit moved in create before any name was taken (nothing made)
MOVED_RETRIES = 3          # ... restarted on a new exit and create run again by itself at most this many times a display


def _path(*parts):
    return os.path.join(ROOT, *parts)


def _account():
    """This checkout's Google account (config.local.json google_account), "" when none."""
    try:
        import json
        with open(_path("config.local.json")) as f:
            return str(json.load(f).get("google_account") or "").strip().lower()
    except (OSError, ValueError, AttributeError):
        return ""


def _stamp(path):   # (the time and the account: a display given to another account keeps none of the old one's marks)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + _account() + "\n")
    except OSError:
        pass


def _whose(path):
    """None: no such mark. "": a mark of no named account (before 2026-12-20: taken as this account's). Else its account."""
    try:
        with open(path) as f:
            words = f.read().split()
    except OSError:
        return None
    return words[2].lower() if len(words) > 2 else ""


def _mine(path):
    w = _whose(path)
    return w is not None and w in ("", _account())


def mark_in_game():
    """This display has a character (the login got into the game): never a new-to-fm run here. Only a display's runner
    (MM_DISPLAY, as own_display.sh and the keeper set it): an offline test of the login marks nothing."""
    if os.environ.get("MM_DISPLAY") and not _mine(_path("logs", "had_character")):
        _stamp(_path("logs", "had_character"))


def _read_a_room():
    """A crawl log of this checkout with a room read in it ("Done: ", the newest log first)."""
    try:
        names = sorted((n for n in os.listdir(_path("logs")) if n.startswith("crawl_") and n.endswith(".log")),
                       reverse=True)
    except OSError:
        return False
    for n in names:
        try:
            with open(_path("logs", n), "rb") as f:
                if any(line.startswith(b"Done: ") for line in f):
                    return True
        except OSError:
            continue
    return False


def had_character():
    """This display has had a character (see the module doc): its character select is never a new account's."""
    if _mine(_path("logs", "had_character")) or _mine(_path("logs", "new_to_fm.done")):
        return True
    if _whose(_path("logs", "had_character")) is not None:
        return False   # (another account's mark: the display was given to this one, owner 2026-12-20; its crawl logs are the old one's)
    if _read_a_room():
        mark_in_game()
        return True
    return False


def wanted():
    """At an unanswered character select: this display's account gets its character made (a display's runner only)."""
    return bool(os.environ.get("MM_DISPLAY")) and not had_character()


def _die_with_parent():   # (the run ends with the runner: a keeper's restart never leaves it pressing keys alone)
    try:
        import ctypes
        import signal
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)   # PR_SET_PDEATHSIG
    except Exception:   # noqa: BLE001
        pass


def _run(log, args=("--from", "create")):
    """new_to_fm.py (--from create, or args) on this display, its lines into the runner's log; its exit code."""
    env = dict(os.environ, MM_NESTED="1")
    if env.get("MM_DISPLAY"):
        env["DISPLAY"] = env["MM_DISPLAY"]
    cmd = [sys.executable, "-u", "-W", "ignore", _path("new-to-fm", "new_to_fm.py"), "--slot", "1", *args]
    p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         preexec_fn=_die_with_parent if sys.platform.startswith("linux") else None)
    lines = queue.Queue()

    def read():
        for line in p.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    t0 = last = time.time()
    while True:
        try:
            line = lines.get(timeout=min(QUIET_S, 30))
        except queue.Empty:
            if time.time() - last >= QUIET_S:
                log(f"{PREFIX}still running ({(time.time() - t0) / 60:.0f} min)")
                last = time.time()
            continue
        if line is None:
            break
        log(PREFIX + line.rstrip())
        last = time.time()
    return p.wait()


def hold(log, why):
    """Wait for a look (see the module doc): True once a run reached the FM (logs/new_to_fm.done); SystemExit on
    stop_now.txt."""
    import alerts
    look = ("the game is left as it is for a look (new-to-fm/README.md, \"When a stage stops\"), then new_to_fm.py "
            "--from STAGE by hand; the runner goes on by itself once it reaches the FM")
    alerts.record("new_to_fm_stopped", f"{why}: {look}")
    said = 0.0
    while True:
        if os.path.exists(_path("logs", "new_to_fm.done")):
            log(f"{PREFIX}the Free Market reached (logs/new_to_fm.done): the runner goes on")
            mark_in_game()
            return True
        if os.path.exists(_path("stop_now.txt")):
            log("stop_now.txt found: the runner stops (it was waiting for a look at new-to-fm)")
            raise SystemExit(0)
        if time.time() - said >= HOLD_SAY_S:
            log(f"{PREFIX}{why}; stopped for the owner: {look}")
            said = time.time()
        time.sleep(HOLD_LOOK_S)


def make(log=print):
    """This display's new account: its character made and walked to the FM (new_to_fm.py), once. True when it's there
    (the caller's game window may be new: login raises GameRestarted)."""
    started = _path("logs", "new_to_fm.started")
    if _mine(started) and not _mine(_path("logs", "new_to_fm.done")):
        try:
            at = open(started).read().strip()
        except OSError:
            at = "?"
        # (its character made, the run cut short with the whole display: the keeper's restart after a GPU hang or a dead
        #  exit. Again from character select through setup to the stage it was at, up to RESUMES times; owner,
        #  2026-12-20: "fix that in the code. and get new to fm improved so it can deal with this")
        try:
            stage = open(_path("logs", "new_to_fm.stage")).read().split()[0]
        except (OSError, IndexError):
            stage = ""
        resumed = _path("logs", "new_to_fm.resumed")
        try:
            n = len(open(resumed).read().split())
        except OSError:
            n = 0
        if stage not in ("setup", "route", "fm") or n >= RESUMES:
            return hold(log, f"a new-to-fm run started here at {at} and didn't reach the FM (stage {stage or '?'}"
                             + (f", resumed {n} times" if n else "") + "; never made twice by itself)")
        with open(resumed, "a") as f:
            f.write(time.strftime("%H:%M:%S") + "\n")
        log(f"=== {PREFIX}its run of {at} was cut short at {stage} (the display restarted): again from character select, "
            f"setup then {stage} ({n + 1}/{RESUMES}; new_to_fm.py --resume)")
        code = _run(log, ("--resume",))
        return _after(log, code, started)
    for mark in ("new_to_fm.stage", "new_to_fm.resumed"):
        try:
            os.remove(_path("logs", mark))
        except OSError:
            pass
    _stamp(started)
    log(f"=== {PREFIX}no character here (this display never had one): making it and walking it to the Free Market (new-to-fm/new_to_fm.py --from create)")
    return _after(log, _run(log), started)


def _after(log, code, started):
    """A run's end: True in the FM; a create cut short before a name: again on a new exit; else held for a look."""
    if code == 0 or os.path.exists(_path("logs", "new_to_fm.done")):
        if not os.path.exists(_path("logs", "new_to_fm.done")):
            _stamp(_path("logs", "new_to_fm.done"))
        mark_in_game()
        log(f"{PREFIX}in the Free Market: the runner goes on")
        return True
    if code == MOVED_UNMADE:
        moved = _path("logs", "new_to_fm.moved")
        try:
            n = len(open(moved).read().split())
        except OSError:
            n = 0
        if n < MOVED_RETRIES:
            with open(moved, "a") as f:
                f.write(time.strftime("%H:%M:%S") + "\n")
            os.remove(started)   # (nothing made: create may run again, at the next character select)
            why = (f"the VPN exit moved in create before any name was taken (nothing made), {n + 1}/{MOVED_RETRIES}: "
                   "restarting the client on a new exit, then create again")
            log(f"=== {PREFIX}{why}")
            import login
            login.restart_or_stop(why, log, fresh=True, new_exit=True, force=True)   # (GameRestarted once back)
            _stamp(started)   # (the restart couldn't be done: held as any stop)
        return hold(log, f"new_to_fm stopped: the VPN exit moved in create ({n + 1 if n < MOVED_RETRIES else n} times, "
                         "nothing made)")
    return hold(log, f"new_to_fm stopped (exit {code})")
