"""linux/keep_runner.sh's restart limit (owner, 2026-12-01: "add a fix so you don't stall for 3h again"): on linux-B :6
the display hung on the GPU about once an hour, every restart worked, and the keeper gave up for good at the 7th hang,
its 6 restarts used up; the runner stood 3 h on a black display. Now only restarts in a row without a room read count.

The real script runs in a throwaway folder against a fake clock: sleep, date, pgrep, pkill, journalctl and systemd-run
are stand-ins on PATH, the display hangs (GPU hang, all black) at every look, and each start writes the runner's crawl
log, with a room done in it or not, as the scenario says. No game, no display."""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATE = shutil.which("date")
STUBS = {
    "sleep": 'c=$(cat "$CLOCK"); awk -v a="$c" -v b="$1" \'BEGIN{s=a+b; printf "%d", (s==int(s)) ? s : int(s)+1}\' > "$CLOCK"',
    "date": 'for a in "$@"; do case "$a" in -d*) exec ' + DATE + ' "$@";; esac; done; exec ' + DATE + ' -d "@$(cat "$CLOCK")" "$@"',
    "pgrep": 'case "$*" in *Xwayland*) echo 4242;; esac',   # (the display up; no runner process: the hang comes first)
    "pkill": 'exit 0',
    "journalctl": 'echo "i915 0000:00:02.0: [drm] Xwayland[4242] context reset due to GPU hang"',
    # a start: the runner's crawl log, named for the clock a few seconds on; a room done in it when the scenario says so
    "systemd-run": 'k=$(( $(cat "$STARTS") + 1 )); echo $k > "$STARTS"; w=$(echo "$WORKS" | awk -v k=$k \'{print (k<=NF) ? $k : $NF}\')\n'
                   'f=logs/crawl_$(' + DATE + ' -d "@$(( $(cat "$CLOCK") + 4 ))" +%F_%H%M%S).log; echo "Started" > "$f"\n'
                   '[ "$w" = 1 ] && echo "Done: 3 of 21 shops logged, 17 read before (skipped), 0 didn\'t open, 0 full" >> "$f"; exit 0',
}


def run(works, hours=3):
    """The keeper for `hours` (fake) with every look a GPU hang; works: per restart 1 (rooms read after it) or 0, the
    last one for the rest. Returns (restarts, gave up?, the keeper's log)."""
    d = tempfile.mkdtemp(prefix="keeper-")
    try:
        os.makedirs(os.path.join(d, "linux"))
        os.makedirs(os.path.join(d, "logs"))
        os.makedirs(os.path.join(d, ".venv", "bin"))
        os.makedirs(os.path.join(d, "stubs"))
        shutil.copy(os.path.join(ROOT, "linux", "keep_runner.sh"), os.path.join(d, "linux", "keep_runner.sh"))
        files = {os.path.join(d, ".venv", "bin", "python"): "exit 0",   # (all_black: black; stop_runner: stopped)
                 os.path.join(d, "linux", "sandbox.sh"): "exit 0"}
        files.update({os.path.join(d, "stubs", k): v for k, v in STUBS.items()})
        for path, body in files.items():
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        clock, starts = os.path.join(d, "clock"), os.path.join(d, "starts")
        open(clock, "w").write("1764547200")   # (2025-12-01 00:00 UTC)
        open(starts, "w").write("0")
        env = dict(os.environ, PATH=os.path.join(d, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
                   WORKS=" ".join(map(str, works)), MM_DISPLAY=":6", TZ="UTC")
        p = subprocess.run(["bash", os.path.join(d, "linux", "keep_runner.sh"), str(hours)], cwd=d, env=env,
                           capture_output=True, text=True, timeout=120)
        log = open(os.path.join(d, "logs", "keep_runner_6.log")).read()
        return int(open(starts).read()), p.returncode == 1 and "giving up" in log, log
    finally:
        shutil.rmtree(d, ignore_errors=True)


checks = []
# every restart works (rooms read after each): 3 h of a hang at every look, a restart every 10 min, never given up
n, gave_up, log = run([1])
checks.append(("every restart reads rooms: restarted all through the 3 h (one per 10 min), never given up",
               (n >= 15, gave_up), (True, False)))
checks.append(("... and its log says the count went back to 0", "restarts counted from 0 again" in log, True))
# no restart works: 6, then given up, as before
n, gave_up, log = run([0])
checks.append(("no restart reads a room: 6 restarts, then given up", (n, gave_up), (6, True)))
checks.append(("... saying so", "6 restarts in a row without a room read: giving up" in log, True))
# 5 that don't work, 1 that does, then none: the count starts again after the 6th, so 12 in all
n, gave_up, _ = run([0, 0, 0, 0, 0, 1, 0])
checks.append(("5 restarts without, the 6th with rooms read, then none: 6 more before giving up (12 in all)",
               (n, gave_up), (12, True)))
# a room read before the last restart doesn't count for it (the crawl log of the run before)
n, gave_up, _ = run([1, 0])
checks.append(("rooms read only before a restart: that restart isn't counted as working (1 + 6, then given up)",
               (n, gave_up), (7, True)))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
