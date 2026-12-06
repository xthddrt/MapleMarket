"""linux/sandbox.sh --stop notes the account out of the login limit's record (logs/online.json, online.py; owner,
2026-11-25: "a logout counts as out"): a display closed by hand left the record "in", so the next start counted the
whole time off as in the game (Illusionists, three lockouts on 2026-12-05/06). Run on a copy of the script in a temp
tree, on display :19 with its own temp HOME and runtime folder, so no live sandbox is ever named. Not when this
checkout's runner holds logs/runner.lock (it notes itself), nor for another account than the sandbox ran, nor when no
sandbox was running. Ends with "FAILURES: n"."""
import fcntl
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
checks = []


def case(account_ran="a@example.com", hold_lock=False, fifo=True):
    tmp = tempfile.mkdtemp(prefix="mm_sbstop_")
    mm = os.path.join(tmp, "mm")
    os.makedirs(os.path.join(mm, "linux"))
    os.makedirs(os.path.join(mm, "logs"))
    shutil.copy(os.path.join(ROOT, "linux", "sandbox.sh"), os.path.join(mm, "linux", "sandbox.sh"))
    os.chmod(os.path.join(mm, "linux", "sandbox.sh"), 0o755)
    shutil.copy(os.path.join(ROOT, "online.py"), os.path.join(mm, "online.py"))
    json.dump({"google_account": "a@example.com"}, open(os.path.join(mm, "config.local.json"), "w"))
    spec = importlib.util.spec_from_file_location("online_copy", os.path.join(mm, "online.py"))
    online = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(online)
    now = time.time()
    online.note(True, now - 3600)
    online.note(True, now - 60)   # (in, as a runner stopped or a display closed leaves it)
    run = os.path.join(tmp, "run", "maple-sandbox-19")
    os.makedirs(run)
    sleeper = subprocess.Popen(["sleep", "60"])
    if fifo:
        os.mkfifo(os.path.join(run, "requests"))
        open(os.path.join(run, "pid"), "w").write(str(sleeper.pid))
    state = os.path.join(tmp, "home", ".config", "maple-sandbox-19")
    os.makedirs(state)
    open(os.path.join(state, "google_account"), "w").write(account_ran + "\n")
    lock = None
    if hold_lock:
        lock = open(os.path.join(mm, "logs", "runner.lock"), "w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.path.join(tmp, "home"),
           "XDG_RUNTIME_DIR": os.path.join(tmp, "run"), "DISPLAY": ":19"}
    out = subprocess.run(["bash", os.path.join(mm, "linux", "sandbox.sh"), "--stop"], env=env, cwd=mm,
                         capture_output=True, text=True, timeout=30)
    try:
        killed = sleeper.wait(timeout=5) == -9
    except subprocess.TimeoutExpired:
        killed = False
        sleeper.kill()
    rec = next(iter(json.load(open(os.path.join(mm, "logs", "online.json"))).values()))
    if lock:
        lock.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return out.stdout, killed, rec, now, os.path.exists(os.path.join(run, "pid"))


out, killed, rec, now, pid_left = case()
checks.append(("stopped: the sandbox's first process killed, said so", (killed, "stopped" in out), (True, True)))
checks.append(("... the account noted out, its span closed at the stop", (rec["in"], abs(rec["spans"][-1][1] - time.time()) < 10),
               (False, True)))
checks.append(("... the pid file removed", pid_left, False))
out, killed, rec, _, _ = case(hold_lock=True)
checks.append(("this checkout's runner running (holds runner.lock): the sandbox stopped, the record left to it", (killed, rec["in"]),
               (True, True)))
out, killed, rec, _, _ = case(account_ran="b@example.com")
checks.append(("the sandbox ran another account than the config's: the record unchanged", rec["in"], True))
out, killed, rec, _, _ = case(fifo=False)
checks.append(("no sandbox running: said so, the record unchanged", ("no sandbox was running" in out, rec["in"]), (True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
