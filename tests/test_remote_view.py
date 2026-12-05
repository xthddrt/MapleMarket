"""linux/remote_view.sh: a display's view started on this PC's Tailscale address only, its link printed, and stopped by
the pids it kept (owner, 2026-12-05: the owner at another PC typed chin's Nexon code on work-1 :5 through it). Stand-in
tailscale, x11vnc, websockify, ss and systemd-run on PATH; a temp copy of the script. No display, no network.

    python tests/test_remote_view.py      ends with FAILURES: n
"""
import os
import shutil
import subprocess
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="mm_rview_")
os.makedirs(os.path.join(TMP, "linux"))
SCRIPT = os.path.join(TMP, "linux", "remote_view.sh")
shutil.copy(os.path.join(ROOT, "linux", "remote_view.sh"), SCRIPT)
STUB = os.path.join(TMP, "stub")
NOVNC = os.path.join(TMP, "novnc")
os.makedirs(STUB)
os.makedirs(NOVNC)
open(os.path.join(NOVNC, "vnc.html"), "w").write("<html></html>")


def stub(name, body):
    p = os.path.join(STUB, name)
    open(p, "w").write("#!/bin/bash\n" + body + "\n")
    os.chmod(p, 0o755)


stub("tailscale", '[ "$1 $2" = "ip -4" ] && [ -z "${NO_TS:-}" ] && echo 100.1.2.3; exit 0')
for name in ("x11vnc", "websockify"):   # a child as the real ones have (websockify's per connection)
    stub(name, f'echo "$*" > {STUB}/{name}.args; sleep 60 & echo $! > {STUB}/{name}.child; wait')
stub("ss", f'[ -f {STUB}/x11vnc.child ] && echo "LISTEN 0 32 127.0.0.1:5905 0.0.0.0:*"\n'
           f'[ -f {STUB}/websockify.child ] && echo "LISTEN 0 100 100.1.2.3:6080 0.0.0.0:*"; exit 0')
stub("systemd-run", 'while [ "${1#-}" != "$1" ]; do shift; done; exec "$@"')
ENV = dict(os.environ, PATH=STUB + ":" + os.environ["PATH"], NOVNC=NOVNC)
PIDS = os.path.join(TMP, "logs", "remote_view.pids")


def run(*args, **env):
    r = subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, env=dict(ENV, **env), timeout=30)
    return r.returncode, r.stdout + r.stderr


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


checks = []
checks.append(("start with no display number: usage", run("start")[0], 2))
code, out = run("start", "5", NO_TS="1")
checks.append(("Tailscale not up: refused, nothing started", (code, "Tailscale isn't up" in out, os.path.exists(PIDS)),
               (1, True, False)))

code, out = run("start", "5")
pids = open(PIDS).read().split() if os.path.exists(PIDS) else []
checks.append(("start 5: the link on the Tailscale address", (code, "http://100.1.2.3:6080/vnc.html?autoconnect=1" in out),
               (0, True)))
checks.append(("... x11vnc on :5, local only, port 5905; websockify from the Tailscale address to it",
               (open(os.path.join(STUB, "x11vnc.args")).read().split()[:5],
                open(os.path.join(STUB, "websockify.args")).read().split()[2:]),
               (["-display", ":5", "-localhost", "-rfbport", "5905"], ["100.1.2.3:6080", "127.0.0.1:5905"])))
checks.append(("... both pids kept and running", (len(pids), all(alive(p) for p in pids)), (2, True)))
checks.append(("status: on", run("status")[1].startswith("on (pids"), True))

children = [open(os.path.join(STUB, f"{n}.child")).read().strip() for n in ("x11vnc", "websockify")]
run("stop")
time.sleep(0.5)
checks.append(("stop: both gone, their children too, the pid file removed",
               ([alive(p) for p in pids + children], os.path.exists(PIDS)), ([False] * 4, False)))
checks.append(("status: off", run("status")[1].strip(), "off"))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
shutil.rmtree(TMP, ignore_errors=True)
print(f"FAILURES: {bad}")
raise SystemExit(1 if bad else 0)
