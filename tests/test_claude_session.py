"""linux/claude_session.sh keeps NAME-NA reachable (owner, 2026-12-17: after the PC's restart "the home-2-NA session
disappearing ... fix it"): not started before the network answers; started again when its Remote Control is gone while it's
idle; left alone while it's connected or in the middle of a reply. A stand-in for Claude Code, a home folder of its own.

    python tests/test_claude_session.py      ends with FAILURES: n   (about a minute)
"""
import os
import shutil
import signal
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


if not sys.platform.startswith("linux") or not shutil.which("script"):
    print("linux with script(1) only\nFAILURES: 0")
    raise SystemExit
tmp = tempfile.mkdtemp()
P = lambda *a: os.path.join(tmp, *a)   # noqa: E731
for d in ("bin", "run", "dir", ".claude/sessions"):
    os.makedirs(P(d))


def put(path, text, mode=None):
    with open(path, "w") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)


put(P("bin", "curl"), f"#!/bin/bash\n[ -e {P('net')} ]\n", 0o755)
# (the stand-in: a line a start, then its session file as Claude Code keeps it, by the words in the file "state")
put(P("bin", "claude"), f"""#!/bin/bash
echo "$$ $*" >> {P('starts')}
while :; do
    read -r st br < {P('state')}
    [ "$br" = connected ] && b=', "bridgeSessionId": "session_x"' || b=
    echo "{{\\"pid\\": $$, \\"status\\": \\"$st\\"$b}}" > {P('.claude/sessions')}/$$.tmp
    mv {P('.claude/sessions')}/$$.tmp {P('.claude/sessions')}/$$.json
    sleep 0.3
done
""", 0o755)
put(P("starts"), "")
put(P("state"), "idle connected\n")
starts = lambda: open(P("starts")).read().splitlines()   # noqa: E731
env = dict(os.environ, HOME=tmp, XDG_RUNTIME_DIR=P("run"), PATH=P("bin") + ":" + os.environ["PATH"], MM_CLAUDE_NAME="PC",
           MM_CLAUDE_DIR=P("dir"), MM_CLAUDE_BIN=P("bin", "claude"), MM_CLAUDE_CUT_S="6")
log = open(P("log"), "w")
p = subprocess.Popen([os.path.join(ROOT, "linux", "claude_session.sh")], env=env, stdout=log, stderr=log, start_new_session=True)


def within(s, f):
    t = time.time()
    while time.time() - t < s:
        if f():
            return True
        time.sleep(0.3)
    return False


try:
    time.sleep(7)
    check("no network: not started", not starts(), starts())
    check("and says so once", open(P("log")).read().count("no network yet") == 1, open(P("log")).read())
    put(P("net"), "")
    check("the network there: started", within(10, lambda: len(starts()) == 1), starts())
    check("by its name, under Remote Control", starts() and "--name PC-NA --remote-control PC-NA" in starts()[0], starts())
    time.sleep(14)
    check("connected: left running", len(starts()) == 1, starts())
    put(P("state"), "busy gone\n")
    time.sleep(14)
    check("cut off in the middle of a reply: left to finish it", len(starts()) == 1, starts())
    os.remove(P("net"))
    put(P("state"), "idle gone\n")
    time.sleep(14)
    check("cut off and no network: not started again yet", len(starts()) == 1, starts())
    put(P("net"), "")
    check("the network back: started again", within(20, lambda: len(starts()) == 2), starts())
    put(P("state"), "idle connected\n")
    time.sleep(12)
    check("connected again: once was enough", len(starts()) == 2, starts())
    pids = [int(x.split()[0]) for x in starts()]
    check("the one before it ended", not os.path.exists(f"/proc/{pids[0]}"))
finally:
    p.terminate()   # (the script alone, as the service's KillMode=process does)
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
    left = [x for x in (int(x.split()[0]) for x in starts()) if os.path.exists(f"/proc/{x}")]
    check("stopped with the service", not left, left)
    for x in left:
        os.kill(x, signal.SIGKILL)
    if bad:
        print(open(P("log")).read())
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILURES:", bad)
raise SystemExit(bad > 0)
