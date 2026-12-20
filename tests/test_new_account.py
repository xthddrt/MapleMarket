"""A new account with no character, met at character select: the runner makes its character and walks it to the FM
(new_account.py, new-to-fm/new_to_fm.py --from create), once, then goes on (owner, 2026-12-12: "automatically point it
to new to fm logic if it doesn't see a character created ... so i can just say run scraper and it gets it done end to
end"). Offline: a stand-in new_to_fm.py in a temporary checkout; the login's screens, OCR and clicks stubbed.

    python tests/test_new_account.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alerts  # noqa: E402
import login  # noqa: E402
import new_account as na  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
REPO_ROOT, saved_env = na.ROOT, dict(os.environ)
saved = (na.QUIET_S, na.HOLD_SAY_S, na.HOLD_LOOK_S, alerts.record)
STAND_IN = r'''
import os, sys, time
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ran.txt"), "a").write(
    " ".join(sys.argv[1:]) + "|" + os.environ.get("MM_NESTED", "") + "|" + os.environ.get("DISPLAY", "") + "\n")
print("== create", flush=True)
time.sleep(float(os.environ.get("STAND_IN_QUIET", "0")))
code = int(os.environ.get("STAND_IN_EXIT", "0"))
print("IN THE FREE MARKET: Test" if code == 0 else "== create: STOPPED (a look)", flush=True)
sys.exit(code)
'''


def checkout():
    """A temporary display checkout: logs/, and new-to-fm/new_to_fm.py the stand-in."""
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "logs"))
    os.makedirs(os.path.join(root, "new-to-fm"))
    with open(os.path.join(root, "new-to-fm", "new_to_fm.py"), "w") as f:
        f.write(STAND_IN)
    na.ROOT = root
    return root


def has(root, *p):
    return os.path.exists(os.path.join(root, *p))


try:
    os.environ["MM_DISPLAY"] = ":9"
    na.HOLD_SAY_S, na.HOLD_LOOK_S = 0.0, 0.05
    alerted = []
    alerts.record = lambda kind, message: alerted.append(kind) or True

    # -- had_character: a display that read a room, was in the game, or reached the FM has one
    r = checkout()
    a = na.had_character()
    open(os.path.join(r, "logs", "crawl_2026-12-12_010000.log"), "w").write("Started\n  login: on the character screen\n")
    b = na.had_character()
    open(os.path.join(r, "logs", "crawl_2026-12-12_020000.log"), "w").write("Room 1: x\nDone: 3 of 4 shops logged\n")
    c = na.had_character()
    checks.append(("had a character: none, a log with no room read, a log with a room read (then had_character written)",
                   (a, b, c, has(r, "logs", "had_character")), (False, False, True, True)))
    r = checkout()
    open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")
    checks.append(("had a character: a new-to-fm run reached the FM here", na.had_character(), True))
    # -- a display given to another account (owner, 2026-12-20, :7 litendo131 -> honolulurichard): the old marks aren't its
    r = checkout()
    cfg = lambda acc: open(os.path.join(r, "config.local.json"), "w").write('{"google_account": "%s"}' % acc)
    cfg("old@gmail.com")
    open(os.path.join(r, "logs", "crawl_2026-12-12_020000.log"), "w").write("Done: 3 of 4 shops logged\n")
    na.mark_in_game()
    old = na.had_character()
    cfg("New@gmail.com")
    new = na.had_character()
    open(os.path.join(r, "logs", "new_to_fm.started"), "w").write("2026-12-12 23:00:00 old@gmail.com\n")
    na.mark_in_game()
    checks.append(("another account's marks: the old one had a character, the new one hasn't, then has its own",
                   (old, new, na.had_character(), open(os.path.join(r, "logs", "had_character")).read().split()[2],
                    na._mine(os.path.join(r, "logs", "new_to_fm.started"))),
                   (True, False, True, "new@gmail.com", False)))
    r = checkout()
    os.environ.pop("MM_DISPLAY")
    na.mark_in_game()
    w = na.wanted()
    os.environ["MM_DISPLAY"] = ":9"
    checks.append(("no display (an offline test): nothing marked, never wanted", (has(r, "logs", "had_character"), w),
                   (False, False)))
    checks.append(("a display that never had one: wanted", na.wanted(), True))

    # -- make: the run's lines in the runner's log, the FM reached, marked
    r, lines = checkout(), []
    got = na.make(lines.append)
    ran = open(os.path.join(r, "new-to-fm", "ran.txt")).read().split("\n")[0]
    checks.append(("make: new_to_fm --slot 1 --from create on the display (MM_NESTED, DISPLAY = MM_DISPLAY)", ran,
                   "--slot 1 --from create|1|:9"))
    checks.append(("make: its lines under new-to-fm: (the keeper's waits_on_purpose), then in the FM",
                   (got, [ln for ln in lines if ln.startswith("new-to-fm: ")][:2], lines[-1]),
                   (True, ["new-to-fm: == create", "new-to-fm: IN THE FREE MARKET: Test"],
                    "new-to-fm: in the Free Market: the runner goes on")))
    checks.append(("make: started, done and had_character marked; no alert",
                   (has(r, "logs", "new_to_fm.started"), has(r, "logs", "new_to_fm.done"), has(r, "logs", "had_character"),
                    list(alerted)), (True, True, True, [])))

    # -- a quiet run: a line in the log anyway (the keeper's 40-minute quiet check)
    r, lines = checkout(), []
    na.QUIET_S = 0.2
    os.environ["STAND_IN_QUIET"] = "0.7"
    na.make(lines.append)
    os.environ.pop("STAND_IN_QUIET")
    na.QUIET_S = saved[0]
    checks.append(("a quiet run: 'still running' said meanwhile", any("still running" in ln for ln in lines), True))

    # -- a stop: waits for a look (alert, "stopped for the owner"), goes on once a run by hand reaches the FM
    r, lines = checkout(), []
    os.environ["STAND_IN_EXIT"] = "3"
    threading.Timer(0.6, lambda: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
    t0 = time.time()
    got = na.make(lines.append)
    checks.append(("a stop: waited (the alert, 'stopped for the owner') until the FM was reached by hand",
                   (got, list(alerted), any("new_to_fm stopped (exit 3); stopped for the owner" in ln for ln in lines),
                    time.time() - t0 >= 0.5), (True, ["new_to_fm_stopped"], True, True)))

    # -- once: a run that started and didn't reach the FM isn't started again by itself
    r, lines = checkout(), []
    open(os.path.join(r, "logs", "new_to_fm.started"), "w").write("2026-12-12 23:00:00\n")
    threading.Timer(0.3, lambda: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
    got = na.make(lines.append)
    checks.append(("once: an earlier run that didn't reach the FM: not run again, waited for a look",
                   (got, has(r, "new-to-fm", "ran.txt"), any("didn't reach the FM (stage ?; never made twice" in ln for ln in lines)),
                   (True, False, True)))
    # -- resume: a run cut short after its character was made (logs/new_to_fm.stage setup, route or fm) runs again with
    #    --resume, up to RESUMES times; cut short in create: held as before (owner, 2026-12-20)
    exit_was = os.environ.pop("STAND_IN_EXIT", None)   # (the stand-in reaches the FM)
    for stage, want_args in (("fm", "--slot 1 --resume"), ("route", "--slot 1 --resume"), ("create", None)):
        r, lines = checkout(), []
        open(os.path.join(r, "logs", "new_to_fm.started"), "w").write("2026-12-20 11:00:00\n")
        open(os.path.join(r, "logs", "new_to_fm.stage"), "w").write(stage + "\n")
        if want_args is None:
            threading.Timer(0.3, lambda r=r: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
        got = na.make(lines.append)
        try:
            ran = open(os.path.join(r, "new-to-fm", "ran.txt")).read().split("|")[0]
        except OSError:
            ran = None
        checks.append((f"resume: cut short at {stage}: " + ("new_to_fm --resume, then in the FM" if want_args else
                       "held for a look, not run again"), (got, ran), (True, want_args)))
    r, lines = checkout(), []
    open(os.path.join(r, "logs", "new_to_fm.started"), "w").write("2026-12-20 11:00:00\n")
    open(os.path.join(r, "logs", "new_to_fm.stage"), "w").write("fm\n")
    open(os.path.join(r, "logs", "new_to_fm.resumed"), "w").write("1\n2\n3\n")
    threading.Timer(0.3, lambda: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
    got = na.make(lines.append)
    checks.append(("resume: after RESUMES resumes, held for a look", (got, has(r, "new-to-fm", "ran.txt")), (True, False)))
    if exit_was is not None:
        os.environ["STAND_IN_EXIT"] = exit_was
    r, lines = checkout(), []
    open(os.path.join(r, "logs", "new_to_fm.started"), "w").write("x\n")
    threading.Timer(0.3, lambda: open(os.path.join(r, "stop_now.txt"), "w").write("x\n")).start()
    try:
        na.make(lines.append)
        stopped = False
    except SystemExit:
        stopped = True
    checks.append(("stop_now.txt while waiting: the runner stops ('stop_now.txt found', the keeper's word)",
                   (stopped, lines[-1].startswith("stop_now.txt found")), (True, True)))
    os.environ.pop("STAND_IN_EXIT")

    # -- the exit moved in create before a name was taken (MOVED_UNMADE): no hold, the client restarted on a new exit
    #    (GameRestarted: create again at the next character select), MOVED_RETRIES times, then held as any stop
    #    (mini-10 :9, 2026-12-17)
    os.environ["STAND_IN_EXIT"] = str(na.MOVED_UNMADE)
    rsaved, restarts = login.restart_or_stop, []

    def restart_or_stop(why, log=print, pause_s=0, fresh=False, new_exit=False, force=False):
        restarts.append((fresh, new_exit, force))
        raise login.GameRestarted("the game was started again")
    login.restart_or_stop = restart_or_stop
    try:
        r, lines, outs, alerts_before = checkout(), [], [], len(alerted)
        for _ in range(na.MOVED_RETRIES):
            try:
                na.make(lines.append)
                outs.append("returned")
            except login.GameRestarted:
                outs.append(("restarted", has(r, "logs", "new_to_fm.started")))
        checks.append(("moved exit, nothing made: restarted on a new exit (fresh, past the guard) each time, the "
                       "started mark taken away, no alert", (outs, restarts, alerted[alerts_before:]),
                       ([("restarted", False)] * na.MOVED_RETRIES, [(True, True, True)] * na.MOVED_RETRIES, [])))
        threading.Timer(0.3, lambda: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
        got = na.make(lines.append)
        checks.append(("... the next one past MOVED_RETRIES: held for the owner, no more restarts",
                       (got, len(restarts), any("moved in create" in ln and "stopped for the owner" in ln for ln in lines)),
                       (True, na.MOVED_RETRIES, True)))
        r, lines = checkout(), []
        login.restart_or_stop = lambda *a, **k: False   # (the restart couldn't be done)
        threading.Timer(0.3, lambda: open(os.path.join(r, "logs", "new_to_fm.done"), "w").write("x\n")).start()
        got = na.make(lines.append)
        checks.append(("... the restart couldn't be done: held, the started mark back (never run twice by itself)",
                       (got, has(r, "logs", "new_to_fm.started")), (True, True)))
    finally:
        login.restart_or_stop = rsaved
        os.environ.pop("STAND_IN_EXIT")

    # -- the login: character select with Select a character unanswered -> make, then GameRestarted; a display that had a
    #    character goes on as before (Select clicked again); an answer ("Connecting") starts the wait over
    W = {"character": [("Character", 300, 100), ("Select a", 900, 500)], "connecting": [("Connecting to server", 600, 400)],
         "game": [("Lv.", 300, 750)]}
    lsaved = (sr.grab, sr.click, login.words, login.in_game, login._forget_place, login.time.sleep,
              login._at_login_server, na.NEW_ACCOUNT_AFTER_S, na.make)
    import chat_box
    import quick_slots
    csaved = (chat_box.keep_minimized, quick_slots.keep_hidden)
    try:
        chat_box.keep_minimized = lambda hwnd, log=print, **k: None
        quick_slots.keep_hidden = lambda hwnd, log=print, **k: None
        sr.click = lambda *a, **k: None
        login.words = lambda frame: W[frame]
        login.in_game = lambda frame: frame == "game"
        login._forget_place = lambda: None
        login._at_login_server = lambda: None
        login.time.sleep = lambda s: None
        made = []
        na.make = lambda log=print: made.append(1) or True
        na.NEW_ACCOUNT_AFTER_S = 0.0

        def run(frames):
            it = iter(frames)
            sr.grab = lambda hwnd: next(it)
            try:
                return login._login_try(1, log=lambda m: None, may_restart=False)
            except login.GameRestarted:
                return "restarted"

        r = checkout()
        got = run(["character", "character", "game"])
        checks.append(("login: an account with no character -> its character made, then the runner's next turn",
                       (got, list(made)), ("restarted", [1])))
        made.clear()
        open(os.path.join(r, "logs", "had_character"), "w").write("x\n")
        got = run(["character", "character", "character", "game"])
        checks.append(("login: a display that had a character: Select a character again, never a new one",
                       (got, list(made)), (True, [])))
        os.remove(os.path.join(r, "logs", "had_character"))
        na.NEW_ACCOUNT_AFTER_S = 3600.0
        got = run(["character", "game"])
        checks.append(("login: a display that never had one: its character made at once, no Select a character first "
                       "(owner, 2026-12-16), however long NEW_ACCOUNT_AFTER_S", (got, list(made)), ("restarted", [1])))
        made.clear()
        got = run(["connecting", "game"])
        checks.append(("login: in the game without character select: nothing made, had_character written",
                       (got, list(made), has(r, "logs", "had_character")), (True, [], True)))
    finally:
        (sr.grab, sr.click, login.words, login.in_game, login._forget_place, login.time.sleep, login._at_login_server,
         na.NEW_ACCOUNT_AFTER_S, na.make) = lsaved
        chat_box.keep_minimized, quick_slots.keep_hidden = csaved
finally:
    na.ROOT = REPO_ROOT
    na.QUIET_S, na.HOLD_SAY_S, na.HOLD_LOOK_S, alerts.record = saved
    os.environ.clear()
    os.environ.update(saved_env)

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
