"""linux/shift_follow.sh after a reboot (owner, 2026-12-17: "lets set it up auto restart everything after a reboot"): a
display started this shift but before this login is started again; one started since the login and down again is left as it
is (stopped by hand, or crashed past its keeper); held ones stay down. Dry runs with made-up shifts: nothing starts.

    python tests/test_shift_follow_reboot.py      ends with FAILURES: n
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what, "" if ok else more)


if not sys.platform.startswith("linux"):
    print("linux only\nFAILURES: 0")
    raise SystemExit
tmp = tempfile.mkdtemp()
try:
    here, main, binn = (os.path.join(tmp, d) for d in ("linux", "main", "bin"))
    for d in (here, os.path.join(main, "logs"), binn):
        os.makedirs(d)
    shutil.copy(os.path.join(ROOT, "linux", "shift_follow.sh"), here)
    with open(os.path.join(here, "display_walls.py"), "w") as f:   # (checkout N: a made-up one)
        f.write(f"import sys\nprint({tmp!r} + '/co' + sys.argv[2])\n")
    for n in (8, 9, 11):
        os.makedirs(os.path.join(tmp, f"co{n}", "logs"))
        with open(os.path.join(tmp, f"co{n}", "home_line.py"), "w") as f:
            f.write("print('home')\n")   # (no tunnel to ask about)
    login = int(time.time()) - 3600
    with open(os.path.join(binn, "systemctl"), "w") as f:   # (this login's user manager began an hour ago)
        f.write(f'#!/bin/bash\n[[ "$*" = *ActiveEnterTimestamp* ]] && echo "@{login}"\nexit 0\n')
    os.chmod(os.path.join(binn, "systemctl"), 0o755)
    since, plan = 1797480000, os.path.join(tmp, "plan")
    with open(plan, "w") as f:
        f.write("".join(f"{n} pc-{n} buyer 1 {since} {since + 28800}\n" for n in (8, 9, 11)))

    def started(n, at, what=since):
        p = os.path.join(main, "logs", f"shift_follow.started{n}")
        with open(p, "w") as f:
            f.write(f"{what}\n")
        os.utime(p, (at, at))

    def look():
        env = dict(os.environ, PATH=binn + ":" + os.environ["PATH"], MM_MAIN=main, MM_SHIFT_PLAN=plan,
                   XDG_RUNTIME_DIR=tmp)   # (its own: this PC's real displays, maybe up, are in the real one)
        r = subprocess.run([os.path.join(here, "shift_follow.sh"), "8", "9", "11", "--dry-run"], env=env, capture_output=True,
                           text=True, timeout=120)
        return r.stdout + r.stderr

    started(8, login - 600)      # before the reboot
    started(9, login + 600)      # since, and down again
    out = look()
    check("started before this login: started again", "== :8 starts" in out, out)
    check("started since the login, down again: left as it is", "== :9 starts" not in out and ":9 was started for this shift" in out, out)
    check("not started this shift: started", "== :11 starts" in out, out)
    started(8, login - 600, since - 28800)
    check("started in an earlier shift: started", "== :8 starts" in look())
    started(8, login - 600)
    open(os.path.join(tmp, "co8", "shift_hold.txt"), "w").close()
    out = look()
    check("held by shift_hold.txt: stays down after a reboot too", "== :8 starts" not in out and "== :11 starts" in out, out)
    src = open(os.path.join(ROOT, "linux", "shift_follow.sh"), encoding="utf-8").read()
    check("the timer looks soon after a login", "OnStartupSec=90" in src and "OnStartupSec=5min" in src)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILURES:", bad)
raise SystemExit(bad > 0)
