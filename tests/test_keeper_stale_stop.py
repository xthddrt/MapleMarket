"""linux/keep_runner.sh started with no runner up: the newest crawl log is an earlier run's, and the "stop_now.txt found" at its
end was that run's stop, not a word to this keeper (2026-12-03 13:10: :5 and :6, started again on the owner's word, ended at
once on their 12-02 stop's line; owner: "check if anything is stuck and get all 3 runners in"). A stop written by a runner
this keeper started still ends it.

The real script in a throwaway folder against a fake clock (sleep, date, pgrep, pkill, journalctl and systemd-run stand-ins on
PATH): no display up, no runner process; each start writes a new crawl log, with the stop line at its end when STOP says so.
No game, no display. Offline.

    python tests/test_keeper_stale_stop.py      ends with FAILURES: n
"""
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
    "pgrep": 'exit 1',   # (no Xwayland of the display, no runner)
    "pkill": 'exit 0',
    "journalctl": 'exit 0',
    # a start: the runner's crawl log, named for the clock a few seconds on; its stop line at the end when STOP=1
    "systemd-run": 'k=$(( $(cat "$STARTS") + 1 )); echo $k > "$STARTS"\n'
                   'f=logs/crawl_$(' + DATE + ' -d "@$(( $(cat "$CLOCK") + 4 ))" +%F_%H%M%S).log; echo "Started" > "$f"\n'
                   '[ "$STOP" = 1 ] && echo "stop_now.txt found: stopping between rooms" >> "$f"; exit 0',
}


def run(old_log, stop=0, hours=1):
    """The keeper for `hours` (fake). old_log: the text of a crawl log from before the keeper (None: no log at all).
    Returns (starts, the keeper's log)."""
    d = tempfile.mkdtemp(prefix="keeper-")
    try:
        for sub in ("linux", "logs", os.path.join(".venv", "bin"), "stubs"):
            os.makedirs(os.path.join(d, sub))
        shutil.copy(os.path.join(ROOT, "linux", "keep_runner.sh"), os.path.join(d, "linux", "keep_runner.sh"))
        files = {os.path.join(d, ".venv", "bin", "python"): "exit 0", os.path.join(d, "linux", "sandbox.sh"): "exit 0"}
        files.update({os.path.join(d, "stubs", k): v for k, v in STUBS.items()})
        for path, body in files.items():
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        if old_log is not None:
            p = os.path.join(d, "logs", "crawl_2025-11-30_114100.log")
            with open(p, "w") as f:
                f.write(old_log)
            os.utime(p, (1_700_000_000, 1_700_000_000))   # (older than anything a start writes)
        clock, starts = os.path.join(d, "clock"), os.path.join(d, "starts")
        open(clock, "w").write("1764547200")   # (2025-12-01 00:00 UTC)
        open(starts, "w").write("0")
        env = dict(os.environ, PATH=os.path.join(d, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
                   STOP=str(stop), MM_DISPLAY=":6", TZ="UTC")
        subprocess.run(["bash", os.path.join(d, "linux", "keep_runner.sh"), str(hours)], cwd=d, env=env,
                       capture_output=True, text=True, timeout=120)
        return int(open(starts).read()), open(os.path.join(d, "logs", "keep_runner_6.log")).read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


checks = []
STOPPED = "Started\nDone: 3 of 21 shops logged\nstop_now.txt found: stopping between rooms\n"
n, log = run(STOPPED)
checks.append(("an earlier run's stop at the end of the newest crawl log: the runner started all the same",
               (n >= 1, "stopped on purpose" in log), (True, False)))
n, log = run(STOPPED.replace("stop_now", "stop_after_pass"))
checks.append(("... the same for stop_after_pass.txt", (n >= 1, "stopped on purpose" in log), (True, False)))
n, log = run(STOPPED, stop=1)
checks.append(("a stop written by the runner this keeper started: the keeper ends after that one start",
               (n, "the runner stopped on purpose (stop_now.txt found)" in log), (1, True)))
n, log = run(None)
checks.append(("no crawl log at all: started", n >= 1, True))
n, log = run("Started\nDone: 3 of 21 shops logged\n")
checks.append(("an earlier run's log without a stop: started", (n >= 1, "stopped on purpose" in log), (True, False)))
r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "keep_runner.sh")], capture_output=True, text=True)
checks.append(("keep_runner.sh parses (bash -n)", (r.returncode, r.stderr), (0, "")))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
