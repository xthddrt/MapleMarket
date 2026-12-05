"""An account Nexon blocked gets no more tries (owner, 2026-12-05, mini-5 :8: the box "This ID has been permanently
blocked" over the login screen from 03:32, Login clicked under it every 10-15 s and 7 keeper restarts in 2.5 h; "Stop on
block box"): account_block's words and mark, login._login_try raising AccountBlocked once it reads the box (nothing
clicked, one alert, the mark written), ensure_in_game not retrying it, and linux/keep_runner.sh and linux/own_display.sh
starting nothing for a blocked account. The game, OCR, clicks, the clock and the scripts' programs faked; temp folders.

    python tests/test_account_block.py      ends with FAILURES: n
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import account_block as ab  # noqa: E402

checks = []
TMP = tempfile.mkdtemp(prefix="mm_block_")

# -- the words: as login.words read mini-5 :8's two screenshots (033235_login.png, 055614_login.png)
REAL = [("Ver 2.1.0 LOG-IN This account has been block ed for hacking or unauthorized use of third-party programs. This ID "
         "has been permanently block ed. You will no longer be able to use this Button to proceed account. The game will "
         "now close. Find login ID Findp/w OK Homepage Kegisrer Quit Quit game http://www.NEXON.cOM MapleStory NEXON"),
        ("Ver 2.1.0 LOG-IN This account has been block ed for hacking or unauthorized use of third-party programs. This ID "
         "has been permanently block ed. Login Button to pro You will no longer be able to use this account. The game will "
         "now close. Find login ID Findp/w OK Homepage Kegisrer Quit Quit game")]
OTHER = ["Ver 2.1.0 LOG-IN Login Find login ID Findp/w Homepage Register Quit Quit game",   # (the plain login screen)
         "You cannot access the game for one of the following reasons: 1)The game world is down for maintenance "
         "2)You are accessing the game from a banned IP 3)Your internet connection is not stable",
         "This account has not been verified. Please follow the instructions in your email",
         "Unable to connect to the game server. Please try again later. OK"]
checks.append(("the box as OCR read it twice: blocked, permanently", [(ab.says_blocked(t), ab.kind(t)) for t in REAL],
               [(True, "permanently")] * 2))
checks.append(("the login screen, the maintenance popup (a banned IP), unverified, lost connection: not blocked",
               [ab.says_blocked(t) for t in OTHER], [False] * 4))

# -- the mark: this checkout's account held; another account since not held; none; unreadable held
d = os.path.join(TMP, "checkout")
os.makedirs(d)
cfg = os.path.join(d, "config.local.json")
json.dump({"google_account": "Blocked.One@example.com"}, open(cfg, "w"))
none_before = ab.current(d)
m = ab.note(REAL[0], "/x/blocked_login.png", root=d)
held = ab.current(d)
json.dump({"google_account": "fresh.two@example.com"}, open(cfg, "w"))
other = ab.current(d)
json.dump({"google_account": "blocked.one@example.com"}, open(cfg, "w"))
checks.append(("mark: none before; held for its account (any case); not for another account since",
               (none_before, held is not None and held["account"], held and held["kind"], other),
               (None, "blocked.one@example.com", "permanently", None)))
checks.append(("why(): says so without the account's name", ("blocked.one" in ab.why(m), "permanently" in ab.why(m)),
               (False, True)))
open(os.path.join(d, ab.MARK), "w").write("{half")
checks.append(("an unreadable mark holds the display (the owner deletes it)", ab.current(d) is not None, True))

# -- `python account_block.py check` on its own (plain Python, as the keeper and own_display.sh run it)
cd = os.path.join(TMP, "cli")
os.makedirs(os.path.join(cd, "logs"))
shutil.copy(os.path.join(ROOT, "account_block.py"), cd)
json.dump({"google_account": "a@example.com"}, open(os.path.join(cd, "config.local.json"), "w"))
cli = lambda: subprocess.run([sys.executable, "-I", "account_block.py", "check"], cwd=cd,  # noqa: E731
                             capture_output=True, text=True).returncode
free = cli()
json.dump({"account": "a@example.com", "at": "2026-12-05 03:32:35", "kind": "permanently"},
          open(os.path.join(cd, ab.MARK), "w"))
checks.append(("check: exit 0 with no mark, 3 with one for its account", (free, cli()), (0, 3)))

# -- login._login_try: the box read: AccountBlocked, nothing clicked from then, one alert, the mark written
import login  # noqa: E402
import money_swap  # noqa: E402
import shop_reader as sr  # noqa: E402
saved = (sr.grab, sr.click, sr.capture_path, login.words, login.in_game, login._forget_place, login.time.sleep,
         login._at_login_server, login.cv2.imwrite, money_swap._alert, ab.ROOT, login._login_try, login._game_window)
lr = os.path.join(TMP, "login_root")
os.makedirs(lr)
json.dump({"google_account": "blocked.one@example.com"}, open(os.path.join(lr, "config.local.json"), "w"))
W = {"login": [("Log-In", 600, 300), ("Login", 985, 345)],
     "box": [(w, 680, 300 + 10 * i) for i, w in enumerate(REAL[0].split(". "))] + [("Login", 985, 345), ("OK", 783, 470)]}
frames, clicks, alerts = iter(["login", "box", "box", "box"]), [], []
try:
    sr.grab = lambda hwnd: next(frames)
    sr.click = lambda hwnd, x, y, **k: clicks.append((x, y))
    sr.capture_path = lambda kind, what=None, **k: os.path.join(TMP, f"{what}.png")
    login.words = lambda frame: W[frame]
    login.in_game = lambda frame: False
    login._forget_place = lambda: None
    login.time.sleep = lambda s: None
    login._at_login_server = lambda: True
    login.cv2.imwrite = lambda path, frame: True
    money_swap._alert = lambda msg, kind="": alerts.append(kind)
    ab.ROOT = lr
    lines = []
    try:
        login._login_try(1, log=lines.append, may_restart=True)
        got = "returned"
    except login.AccountBlocked:
        got = "AccountBlocked"
    mark = ab.current(lr)
    checks.append(("_login_try: the box read: AccountBlocked, one alert, the mark (with the screenshot)",
                   (got, alerts, mark is not None and mark["screenshot"]), ("AccountBlocked", ["account_blocked"],
                                                                            os.path.join(TMP, "blocked_login.png"))))
    checks.append(("... Login clicked on the plain screen before it, nothing after the box (no OK: it closes the game)",
                   clicks, [(985, 345)]))
    checks.append(("... not an Exception: no retry's `except Exception` catches it",
                   issubclass(login.AccountBlocked, Exception), False))

    # -- ensure_in_game: it ends there, one try, not five, no 5-minute wait
    tries = []

    def blocked_try(hwnd, log=print, may_restart=True, stop_at=None):
        tries.append(1)
        raise login.AccountBlocked("blocked")
    login._login_try = blocked_try
    login._game_window = lambda: 1
    import maintenance
    saved_m = maintenance.close
    maintenance.close = lambda log=print: False
    try:
        try:
            login.ensure_in_game(1, log=lambda *a: None)
            got = "returned"
        except login.AccountBlocked:
            got = "AccountBlocked"
    finally:
        maintenance.close = saved_m
    checks.append(("ensure_in_game: AccountBlocked goes through after one try", (got, len(tries)), ("AccountBlocked", 1)))
finally:
    (sr.grab, sr.click, sr.capture_path, login.words, login.in_game, login._forget_place, login.time.sleep,
     login._at_login_server, login.cv2.imwrite, money_swap._alert, ab.ROOT, login._login_try, login._game_window) = saved

# -- task_runner.py: the start check before anything, and the end of a run on AccountBlocked
src = open(os.path.join(ROOT, "task_runner.py")).read()
checks.append(("task_runner: checks the mark before its first step, ends on AccountBlocked",
               (src.index("account_block.current()") < src.index("game_io.prepare_process()"),
                'type(_e).__name__ != "AccountBlocked"' in src), (True, True)))

# -- linux/keep_runner.sh: a blocked account: no start, the keeper ends at its first look
DATE = shutil.which("date")


def keeper(blocked, hours=1):
    k = tempfile.mkdtemp(prefix="keeper-", dir=TMP)
    for sub in ("linux", "logs", os.path.join(".venv", "bin"), "stubs"):
        os.makedirs(os.path.join(k, sub))
    shutil.copy(os.path.join(ROOT, "linux", "keep_runner.sh"), os.path.join(k, "linux"))
    stubs = {"sleep": 'c=$(cat "$CLOCK"); echo $(( c + ${1%.*} )) > "$CLOCK"',
             "date": 'for a in "$@"; do case "$a" in -d*) exec ' + DATE + ' "$@";; esac; done; exec ' + DATE
                     + ' -d "@$(cat "$CLOCK")" "$@"',
             "pgrep": "exit 1", "pkill": "exit 0", "journalctl": "exit 0",
             "systemd-run": 'echo start >> "$STARTS"; exit 0'}
    files = {os.path.join(k, "stubs", n): b for n, b in stubs.items()}
    files[os.path.join(k, ".venv", "bin", "python")] = (
        '[ "$1" = account_block.py ] && [ "$BLOCKED" = 1 ] && { echo "Nexon blocked this display\'s account"; exit 3; }; exit 0')
    files[os.path.join(k, "linux", "sandbox.sh")] = "exit 0"
    for p, b in files.items():
        open(p, "w").write("#!/bin/bash\n" + b + "\n")
        os.chmod(p, 0o755)
    clock, starts = os.path.join(k, "clock"), os.path.join(k, "starts")
    open(clock, "w").write("1764547200")
    open(starts, "w").write("")
    env = dict(os.environ, PATH=os.path.join(k, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
               BLOCKED=str(blocked), MM_DISPLAY=":6", TZ="UTC")
    subprocess.run(["bash", os.path.join(k, "linux", "keep_runner.sh"), str(hours)], cwd=k, env=env, capture_output=True,
                   text=True, timeout=120)
    return open(starts).read().count("start"), open(os.path.join(k, "logs", "keep_runner_6.log")).read()


n, log = keeper(blocked=1)
checks.append(("keeper, the account blocked: no start, it ends at its first look",
               (n, "not started again; the keeper ends" in log), (0, True)))
n, log = keeper(blocked=0)
checks.append(("keeper, not blocked: the runner started as before", (n >= 1, "keeper ends" in log), (True, False)))

# -- linux/own_display.sh: a blocked account: exit 3 before its display, sandbox or command
o = os.path.join(TMP, "own")
for sub in ("linux", "logs", os.path.join(".venv", "bin"), "stubs"):
    os.makedirs(os.path.join(o, sub))
shutil.copy(os.path.join(ROOT, "linux", "own_display.sh"), os.path.join(o, "linux"))
for p, b in {os.path.join(o, "linux", "pull_main.sh"): "exit 0",
             os.path.join(o, ".venv", "bin", "python"): '[ "$1" = account_block.py ] && exit 3; exit 0',
             os.path.join(o, "stubs", "Xwayland"): 'echo up >> "$OWN/xwayland_started"',
             os.path.join(o, "stubs", "xdpyinfo"): "exit 1",
             os.path.join(o, "ran.sh"): 'echo ran >> "$OWN/command_ran"'}.items():
    open(p, "w").write("#!/bin/bash\n" + b + "\n")
    os.chmod(p, 0o755)
r = subprocess.run(["bash", os.path.join(o, "linux", "own_display.sh"), os.path.join(o, "ran.sh")], cwd=o,
                   env=dict(os.environ, PATH=os.path.join(o, "stubs") + ":" + os.environ["PATH"], OWN=o, MM_DISPLAY=":6"),
                   capture_output=True, text=True, timeout=60)
checks.append(("own_display.sh, the account blocked: exit 3, no display, no command",
               (r.returncode, os.path.exists(os.path.join(o, "xwayland_started")), os.path.exists(os.path.join(o, "command_ran"))),
               (3, False, False)))
for script in ("keep_runner.sh", "own_display.sh"):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", script)], capture_output=True, text=True)
    checks.append((f"{script} parses (bash -n)", (r.returncode, r.stderr), (0, "")))
shutil.rmtree(TMP, ignore_errors=True)

bad = 0
for name, got_, want in checks:
    good = got_ == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got_!r}, want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
