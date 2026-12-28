"""linux/keep_runner.sh's restart limit (owner, 2026-12-01: "add a fix so you don't stall for 3h again"): on linux-B :6
the display hung on the GPU about once an hour, every restart worked, and the keeper gave up for good at the 7th hang,
its 6 restarts used up; the runner stood 3 h on a black display. Now only restarts in a row without a room read count,
and (mini-8 :5, 2026-12-07: 6 used up in 8 min on a VPN that took 20 min to come back, then a GPU hang and 3.5 h black)
6 of those no longer end the keeper: it restarts once every SLOW_GAP_MIN after them until rooms are read.
And a keeper started with no runner up (was tests/test_keeper_stale_stop.py): the newest crawl log is an earlier run's,
and the "stop_now.txt found" at its end was that run's stop, not a word to this keeper (2026-12-03 13:10: :5 and :6,
started again on the owner's word, ended at once on their 12-02 stop's line); a stop written by a runner this keeper
started still ends it.

The real script runs in a throwaway folder against a fake clock: sleep, date, pgrep, pkill, journalctl and systemd-run
are stand-ins on PATH, the display hangs (GPU hang, all black) at every look (or, NOX, no display and no runner), and
each start writes the runner's crawl log, with a room done in it or not, as the scenario says. No game, no display."""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATE = shutil.which("date")
STUBS = {
    # (the clock read and moved by bash itself, up to whole seconds: these run thousands of times)
    "sleep": 'read c < "$CLOCK"; s=${1%.*}; [ "$s" = "$1" ] || s=$(( ${s:-0} + 1 )); echo $(( c + s )) > "$CLOCK"',
    "date": 'for a in "$@"; do case "$a" in -d*) exec ' + DATE + ' "$@";; esac; done; read c < "$CLOCK"; '
            '[ "$*" = +%s ] && { echo "$c"; exit 0; }; exec ' + DATE + ' -d "@$c" "$@"',
    # the display up (gone once after the keeper's pkill -TERM, as a real one ends); no runner process: the hang first
    "pgrep": 'case "$*" in *Xwayland*) [ "$NOX" = 1 ] && exit 1; [ -f "$XGONE" ] && { rm -f "$XGONE"; exit 1; }; echo 4242;; '
             'esac; exit 1',
    "pkill": 'case "$*" in *-TERM*Xwayland*) touch "$XGONE";; esac; exit 0',
    "journalctl": 'echo "i915 0000:00:02.0: [drm] Xwayland[4242] context reset due to GPU hang"',
    # a start: the runner's crawl log, named for the clock a few seconds on; a room done in it when the scenario says so,
    # its stop line at its end when STOP=1
    "systemd-run": 'k=$(( $(cat "$STARTS") + 1 )); echo $k > "$STARTS"; echo $(( $(cat "$CLOCK") - 1764547200 )) >> "$STARTS.at"; w=$(echo "$WORKS" | awk -v k=$k \'{print (k<=NF) ? $k : $NF}\')\n'
                   'f=logs/crawl_$(' + DATE + ' -d "@$(( $(cat "$CLOCK") + 4 ))" +%F_%H%M%S).log; echo "Started" > "$f"\n'
                   '[ "$w" = 1 ] && echo "${WLINE:-Done: 3 of 21 shops logged, 17 read before (skipped), 0 not opened, 0 full}" >> "$f"\n'
                   '[ "$STOP" = 1 ] && echo "stop_now.txt found: stopping between rooms" >> "$f"; exit 0',
}


def run(works=(0,), hours=3, line=None, nox=False, old_log=None, stop=False):
    """The keeper for `hours` (fake) with every look a GPU hang (nox: no display, no runner); works: per restart 1 (rooms
    read after it) or 0, the last one for the rest; old_log: the text of a crawl log from before the keeper. Returns
    (restarts, gave up?, the keeper's log, start times in fake seconds from 0)."""
    d = tempfile.mkdtemp(prefix="keeper-")
    try:
        for sub in ("linux", "logs", os.path.join(".venv", "bin"), "stubs"):
            os.makedirs(os.path.join(d, sub))
        shutil.copy(os.path.join(ROOT, "linux", "keep_runner.sh"), os.path.join(d, "linux", "keep_runner.sh"))
        files = {os.path.join(d, ".venv", "bin", "python"): "exit 0",   # (all_black: black; stop_runner: stopped)
                 os.path.join(d, "linux", "sandbox.sh"): "exit 0"}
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
        open(clock, "w").write("1764547200\n")   # (2025-12-01 00:00 UTC)
        open(starts, "w").write("0")
        env = dict(os.environ, PATH=os.path.join(d, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
                   XGONE=os.path.join(d, "xgone"), WORKS=" ".join(map(str, works)), NOX=str(int(nox)),
                   STOP=str(int(stop)), MM_DISPLAY=":6", TZ="UTC", **({"WLINE": line} if line else {}))
        p = subprocess.run(["bash", os.path.join(d, "linux", "keep_runner.sh"), str(hours)], cwd=d, env=env,
                           capture_output=True, text=True, timeout=120)
        log = open(os.path.join(d, "logs", "keep_runner_6.log")).read()
        at = [int(x) for x in open(starts + ".at").read().split()] if os.path.exists(starts + ".at") else []
        return int(open(starts).read()), p.returncode != 0 or "giving up" in log, log, at
    finally:
        shutil.rmtree(d, ignore_errors=True)


checks = []
# every restart works (rooms read after each): an hour of a hang at every look, never given up
n, gave_up, log, _ = run([1], hours=1)
checks.append(("every restart reads rooms: restarted all through the hour (at every hang), never given up",
               (n >= 15, gave_up), (True, False)))
checks.append(("... and its log says the count went back to 0", "restarts counted from 0 again" in log, True))
# no restart works: 6 a minute apart, then one every 10 min for the rest of the 3 h, never given up
n, gave_up, log, at = run([0])
gaps = [b - a for a, b in zip(at, at[1:])]
checks.append(("no restart reads a room: never given up, restarts all through the 3 h", (gave_up, at[-1] > 2.5 * 3600),
               (False, True)))
checks.append(("... the first 6 about a minute apart", all(g < 180 for g in gaps[:5]), True))
checks.append(("... after them about 10 min apart (fewer sign-ins while nothing helps)",
               all(600 <= g < 720 for g in gaps[6:]) and len(gaps) > 6, True))
checks.append(("... its log says so once", log.count("from now on one every 10 min until rooms are read"), 1))
# 6 that don't work (slow from then on), then one works: back to a restart per hang at the 1-minute gap
n, gave_up, log, at = run([0, 0, 0, 0, 0, 0, 0, 1], hours=1)
checks.append(("6 without, slowed, then one with rooms read: the count back to 0, never given up",
               ("restarts counted from 0 again" in log, gave_up), (True, False)))
i = 7   # (the 8th start read rooms: the next restart after it is no longer held to 10 min)
checks.append(("... the restart after the working one comes at the next hang, not 10 min later",
               at[i + 1] - at[i] < 180, True))
# a buy/sell runner (--orders-only) reads no rooms: its own loop's lines count (Counterfeits :8, 2026-12-09: 6 restarts of
# the evening for updates, then 10 min with no runner; owner: "fix the keeper wait")
for line, slow in (("=== our store stands: waiting for buy orders in it", False),
                   ("[  23.8s] ADDED  Vaulter 2000 x1 at 405,999: listed as typed", False),
                   ("      BUY bought: Blue Sauna Robe slot 3 (server list): 1 x 29,999", False),
                   ("=== back to waiting for buy orders", False),
                   ("=== buy orders only (no scraping): waiting in the Entrance", True)):
    n, gave_up, log, at = run([1], hours=1, line=line)
    checks.append((f"a buy/sell runner's log with {line.strip()[:40]!r}: " + ("still slowed (not its work)" if slow else
                   "worked, restarts not slowed"), "from now on one every 10 min" in log, slow))

# no runner up at the keeper's start (no display either): an earlier run's stop isn't a word to this keeper
STOPPED = "Started\nDone: 3 of 21 shops logged\nstop_now.txt found: stopping between rooms\n"
n, _, log, _ = run(hours=1, nox=True, old_log=STOPPED)
checks.append(("an earlier run's stop at the end of the newest crawl log: the runner started all the same",
               (n >= 1, "stopped on purpose" in log), (True, False)))
n, _, log, _ = run(hours=1, nox=True, old_log=STOPPED.replace("stop_now", "stop_after_pass"))
checks.append(("... the same for stop_after_pass.txt", (n >= 1, "stopped on purpose" in log), (True, False)))
n, _, log, _ = run(hours=1, nox=True, old_log=STOPPED, stop=True)
checks.append(("a stop written by the runner this keeper started: the keeper ends after that one start",
               (n, "the runner stopped on purpose (stop_now.txt found)" in log), (1, True)))
n, _, log, at = run(hours=1, nox=True)
checks.append(("no crawl log at all: started", n >= 1, True))
checks.append(("... at once, not after a minute's wait (owner, 2026-12-27: \"make it fast\")", at[:1] == [0], True))
n, _, log, _ = run(hours=1, nox=True, old_log="Started\nDone: 3 of 21 shops logged\n")
checks.append(("an earlier run's log without a stop: started", (n >= 1, "stopped on purpose" in log), (True, False)))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
