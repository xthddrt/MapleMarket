"""On Linux the scraper runs only on the game's own display with its sandbox (owner, 2026-11-17: "each time we launch a
maplemarket scraper we are always doing it with the sandbox wayland"): game_io.linux.sandbox_problem; task_runner.py
exits at once without it; the client restart never opens the launcher without it. Offline: no game, display or sandbox.

    python tests/test_sandbox_required.py      ends with FAILURES: n
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import account_recover_mac as arm  # noqa: E402
import game_io.linux as gl  # noqa: E402

SANDBOX = os.path.join(ROOT, "linux", "sandbox.sh")
good = {"DISPLAY": ":5", "MM_NESTED": "1", "MM_SANDBOX": SANDBOX}
checks = [
    ("own_display.sh's environment (:5, :6.0): fine", (gl.sandbox_problem(good), gl.sandbox_problem({**good, "DISPLAY": ":6.0"})),
     (None, None)),
    ("the desktop's display: refused", gl.sandbox_problem({**good, "DISPLAY": ":0"}) is not None, True),
    ("no MM_NESTED: refused", gl.sandbox_problem({k: v for k, v in good.items() if k != "MM_NESTED"}) is not None, True),
    ("MM_NO_SANDBOX (no MM_SANDBOX): refused, and said", "MM_NO_SANDBOX" in (gl.sandbox_problem(
        {"DISPLAY": ":5", "MM_NESTED": "1", "MM_NO_SANDBOX": "1"}) or ""), True),
    ("MM_SANDBOX some other script: refused", gl.sandbox_problem({**good, "MM_SANDBOX": "/bin/true"}) is not None, True),
]

# task_runner.py from a plain shell: exits 2 before opening its logs
env = {k: v for k, v in os.environ.items() if k not in ("MM_NESTED", "MM_SANDBOX")}
env["DISPLAY"] = ":0"
log = os.path.join(ROOT, "logs", "crawler.log")
before = os.path.getmtime(log) if os.path.exists(log) else None
r = subprocess.run([sys.executable, os.path.join(ROOT, "task_runner.py"), "--mover", "--channel", "1"], env=env,
                   capture_output=True, text=True, timeout=60)
after = os.path.getmtime(log) if os.path.exists(log) else None
checks.append(("task_runner.py outside the sandbox: exit 2, said so, crawler.log untouched",
               (r.returncode, "own_display.sh" in r.stderr, before == after), (2, True, True)))

# the client restart: no launcher outside the sandbox
saved = (arm.LINUX, arm._open_linux_launcher, dict(os.environ))
opened = []
try:
    arm.LINUX = True
    arm._open_linux_launcher = lambda log: opened.append(1)
    os.environ.pop("MM_SANDBOX", None)
    os.environ["DISPLAY"] = ":0"
    try:
        arm.open_launcher(lambda m: None)
        raised = None
    except arm.OwnersTurn as e:
        raised = str(e)
    checks.append(("open_launcher outside the sandbox: not opened, the owner's turn",
                   (opened, raised is not None and "sandbox" in raised), ([], True)))
finally:
    arm.LINUX, arm._open_linux_launcher = saved[0], saved[1]
    os.environ.clear()
    os.environ.update(saved[2])

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
