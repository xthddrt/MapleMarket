"""linux/net_wait.sh and the unit that uses it (linux/claude-remote-control.service: HOME-1, the Minis): Claude without
the app starts only once the network answers (owner, 2026-12-17: "push the proper framework to github so other home and mini
and work pc can reused it"). A stand-in for curl and Claude Code, a home folder of its own.

    python tests/test_net_wait.py      ends with FAILURES: n   (some 15 s)
"""
import os
import re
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
P = lambda *a: os.path.join(tmp, *a)   # noqa: E731
for d in (".local/bin", "bin", "MapleMarket/linux"):
    os.makedirs(P(d))


def put(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


put(P("bin", "curl"), f"#!/bin/bash\n[ -e {P('net')} ]\n")
put(P(".local/bin/claude"), f"#!/bin/bash\necho \"$*\" >> {P('starts')}\n")
shutil.copy(os.path.join(ROOT, "linux", "net_wait.sh"), P("MapleMarket/linux"))
unit = open(os.path.join(ROOT, "linux", "claude-remote-control.service")).read()
cmd = re.search(r"^ExecStart=/bin/sh -c '(.*)'$", unit, re.M).group(1)
env = dict(os.environ, HOME=tmp, PATH=P("bin") + ":" + os.environ["PATH"], MM_CLAUDE_NAME="PC-NA")
started = lambda: open(P("starts")).read() if os.path.exists(P("starts")) else ""   # noqa: E731
run = lambda: subprocess.Popen(["/bin/sh", "-c", cmd], env=env, stdout=subprocess.PIPE, text=True)   # noqa: E731
once = lambda: subprocess.run([P("MapleMarket/linux/net_wait.sh"), "--once"], env=env).returncode   # noqa: E731
try:
    check("one look, no network", once() != 0)
    p = run()
    time.sleep(5)
    check("no network: Claude not started", p.poll() is None and not started(), started())
    open(P("net"), "w").close()
    out = p.communicate(timeout=10)[0]
    check("the network there: started, by its name", started() == "remote-control --spawn same-dir --name PC-NA\n", started())
    check("says that it waited", "no network yet" in out and "the network is there" in out, out)
    check("one look, the network there", once() == 0)
    os.remove(P("starts"))
    t = time.time()
    run().communicate(timeout=10)
    check("the network there from the start: no wait", started() and time.time() - t < 2, time.time() - t)
    os.remove(P("starts"))
    os.remove(P("MapleMarket/linux/net_wait.sh"))
    run().communicate(timeout=10)
    check("a checkout without net_wait.sh: started all the same", bool(started()))
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILURES:", bad)
raise SystemExit(bad > 0)
