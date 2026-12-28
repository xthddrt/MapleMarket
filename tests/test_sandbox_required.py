"""On Linux the scraper runs only on the game's own display with its sandbox (owner, 2026-11-17):
game_io.linux.sandbox_problem; task_runner.py exits at once without it; the client restart never opens the launcher
without it. Offline: no game, display or sandbox.

    python tests/test_sandbox_required.py      ends with FAILURES: n
"""
import glob
import os
import subprocess
import sys
from unittest import mock
from conclude import conclude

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
runs = lambda: set(glob.glob(os.path.join(ROOT, "logs", "crawl_*.log")))   # noqa: E731  (a run opens one at its start)
before = runs()
r = subprocess.run([sys.executable, os.path.join(ROOT, "task_runner.py"), "--mover", "--channel", "1"], env=env,
                   capture_output=True, text=True, timeout=60)
checks.append(("task_runner.py outside the sandbox: exit 2, said so, no run log opened",
               (r.returncode, "own_display.sh" in r.stderr, runs() - before), (2, True, set())))

# the client restart: no launcher outside the sandbox
opened = []
with mock.patch.multiple(arm, LINUX=True, _open_linux_launcher=lambda log: opened.append(1)), \
        mock.patch.dict(os.environ, {"DISPLAY": ":0"}):
    os.environ.pop("MM_SANDBOX", None)
    try:
        arm.open_launcher(lambda m: None)
        raised = None
    except arm.OwnersTurn as e:
        raised = str(e)
    checks.append(("open_launcher outside the sandbox: not opened, the owner's turn",
                   (opened, raised is not None and "sandbox" in raised), ([], True)))

# on the sandboxed display the launcher is the sandbox's own, whatever config.local.json's launcher_command says
started = []
with mock.patch.object(arm.subprocess, "Popen", lambda cmd, **kw: started.append(cmd)), \
        mock.patch.dict(os.environ, {"MM_SANDBOX": SANDBOX}):
    for cfg in ({"launcher_command": "/somewhere/relax/kf-launcher"}, {}):
        with mock.patch.object(arm, "_cfg", lambda: cfg):
            arm._open_linux_launcher(lambda m: None)
    checks.append(("launcher_command left on another launcher, or not set: still the sandbox's own launcher, through the sandbox",
                   started, [[SANDBOX, os.path.join(ROOT, "linux", "nexon-launcher")]] * 2))

conclude(checks)
