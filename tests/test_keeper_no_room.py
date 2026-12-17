"""linux/keep_runner.sh on a runner whose log moves but reads no room (linux-B :6, 2026-12-04 17:05: its VPN exit went
dead, the sandbox's start resumed it at 17:07 and it died again; the account fix's launcher tries ran out one 240 s wait
after another, its log moving all the while, so the 40-min quiet check never came. Owner: "see why you are stalled. add
logic to code to restart faster in these kinds of stalled situation for keeper and restart runner"):
- no room read for NO_ROOM_MIN (10) with the log moving: the runner, the sandbox and the display restarted;
- (:6, 2026-12-04 20:30, a shop that wouldn't close and then a game that wouldn't; owner: "mini 2 is stuck you should
  improve keeper logic so it restart sooner in these situations") no room since the runner's own fix failed (ALERT
  account_fix_stuck, not a stop for the owner) or since SKIPS_IN_A_ROW (2) rooms skipped: restarted at the next look,
  the 10-minute wait between restarts kept; database-locked skips not counted; the last run's log not read as the new
  runner's;
- not while it waits on purpose (the game's maintenance, the owner's turn, a buy-order trip), nor while rooms are read;
- a dead exit the keeper restarts for: its drop noted (vpn_quality) and its tunnel taken down "new", never resumed.

The real script in a throwaway folder against a fake clock: sleep, date, pgrep, pkill, ps, readlink, journalctl, sudo and
systemd-run are stand-ins on PATH (sudo only records: nothing real is taken down), the display up and a runner up; each
sleep writes a line into the newest crawl log (with a room done in it when ROOMS=1, or the scenario's LINE). Offline.

    python tests/test_keeper_no_room.py      ends with FAILURES: n
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATE, READLINK = shutil.which("date"), shutil.which("readlink")
STUBS = {
    # the clock on (read and moved by bash itself, up to whole seconds: these run thousands of times); the runner's log
    # written meanwhile: LINE (or a sign-in step), and a room done when ROOMS=1. Its newest log is the last by name (each
    # named for the fake clock at its start)
    "sleep": 'read c < "$CLOCK"; s=${1%.*}; [ "$s" = "$1" ] || s=$(( ${s:-0} + 1 )); echo $(( c + s )) > "$CLOCK"\n'
             'f=; for g in logs/crawl_*.log; do [ -e "$g" ] && f=$g; done; [ -n "$f" ] && echo "${LINE:-  account fix: opening the Nexon launcher}" >> "$f"\n'
             '[ -n "$f" ] && [ "$ROOMS" = 1 ] && echo "Done: 1 of 2 shops logged, 1 read before (skipped), 0 didn\'t open, 0 full" >> "$f"; exit 0',
    "date": 'for a in "$@"; do case "$a" in -d*) exec ' + DATE + ' "$@";; esac; done; read c < "$CLOCK"; '
            '[ "$*" = +%s ] && { echo "$c"; exit 0; }; exec ' + DATE + ' -d "@$c" "$@"',
    # the display up (gone once after the keeper's pkill -TERM, as a real one ends); the runner up till stop_runner
    "pgrep": 'case "$*" in *Xwayland*) [ -f "$XGONE" ] && { rm -f "$XGONE"; exit 1; }; echo 4242;; '
             '*task_runner*) [ -f "$STOPPED" ] || echo 777;; esac',
    "ps": 'case "$*" in *comm=*) echo python;; *) exit 0;; esac',
    "readlink": 'case "$1" in /proc/*/cwd) pwd;; *) exec ' + READLINK + ' "$@";; esac',
    "pkill": 'case "$*" in *-TERM*Xwayland*) touch "$XGONE";; esac; exit 0',
    "journalctl": 'exit 0',
    "sudo": 'echo "sudo $*" >> "$CALLS"; exit 0',
    # a start: the runner's crawl log, named for the clock a few seconds on; the minute of the start kept
    "systemd-run": 'echo $(( ($(cat "$CLOCK") - 1764547200) / 60 )) >> "$STARTS"; rm -f "$STOPPED"; [ "$NOLOG" = 1 ] && exit 0\n'
                   'f=logs/crawl_$(' + DATE + ' -d "@$(( $(cat "$CLOCK") + 4 ))" +%F_%H%M%S).log; echo "Started" > "$f"; exit 0',
}
# .venv/bin/python: exit_moved ("-", its script on stdin) says "nothing" when DEAD=1; all_black: not black;
# vpn_quality's note_drop and stop_runner recorded
PYTHON = ('case "$1" in -) cat >/dev/null; [ "$DEAD" = 1 ] && echo nothing; exit 0;; '
          '-c) case "$2" in *ImageGrab*) exit 1;; *vpn_quality*) echo "note_drop $3" >> "$CALLS"; exit 0;; esac;; '
          'tools/stop_runner.py) touch "$STOPPED"; echo "stop_runner" >> "$CALLS";; esac; exit 0')


def run(hours=1, rooms=0, line=None, dead=0, log_text="Started\nDone: 3 of 9 shops logged\n", nolog=0):
    """The keeper for `hours` (fake). Returns (the minutes of its starts, the calls made, the keeper's log)."""
    d = tempfile.mkdtemp(prefix="keeper-")
    try:
        for sub in ("linux", "logs", os.path.join(".venv", "bin"), "stubs", "tools"):
            os.makedirs(os.path.join(d, sub))
        shutil.copy(os.path.join(ROOT, "linux", "keep_runner.sh"), os.path.join(d, "linux", "keep_runner.sh"))
        files = {os.path.join(d, ".venv", "bin", "python"): PYTHON,
                 os.path.join(d, "linux", "sandbox.sh"): 'echo "sandbox $*" >> "$CALLS"; exit 0',
                 os.path.join(d, "linux", "vpn_netns.sh"): "exit 0"}   # (only for vpn_script's -x: sudo is a stand-in)
        files.update({os.path.join(d, "stubs", k): v for k, v in STUBS.items()})
        for path, body in files.items():
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        with open(os.path.join(d, "logs", "crawl_2025-11-30_235900.log"), "w") as f:   # (the runner's, up already)
            f.write(log_text)
        clock, starts, calls = (os.path.join(d, n) for n in ("clock", "starts", "calls"))
        open(clock, "w").write("1764547200\n")   # (2025-12-01 00:00 UTC)
        open(starts, "w").close()
        open(calls, "w").close()
        env = dict(os.environ, PATH=os.path.join(d, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
                   CALLS=calls, STOPPED=os.path.join(d, "stopped"), XGONE=os.path.join(d, "xgone"), ROOMS=str(rooms),
                   DEAD=str(dead), NOLOG=str(nolog),
                   MM_DISPLAY=":6", TZ="UTC", HOME=d)
        if line is not None:
            env["LINE"] = line
        subprocess.run(["bash", os.path.join(d, "linux", "keep_runner.sh"), str(hours)], cwd=d, env=env,
                       capture_output=True, text=True, timeout=120)
        return ([int(x) for x in open(starts).read().split()], open(calls).read(),
                open(os.path.join(d, "logs", "keep_runner_6.log")).read())
    finally:
        shutil.rmtree(d, ignore_errors=True)


checks = []
# the launcher's tries going round, no room: restarted after NO_ROOM_MIN (10), the display and sandbox too, then 10 more
starts, calls, log = run()
checks.append(("sign-in tries going round with no room: first restart at 12 min (11 min after its first look), the next 12 min after it",
               starts[:2], [12, 24]))
checks.append(("... the runner stopped and the sandbox with it", ("stop_runner" in calls, "sandbox --stop" in calls),
               (True, True)))
checks.append(("... its log says why", "no room read for 11 min, the runner busy at something else" in log, True))
checks.append(("... no new exit for it (the exit wasn't seen dead)", "down 6 new" in calls, False))
# rooms read every minute: never restarted
starts, _, _ = run(rooms=1)
checks.append(("rooms read all along: no restart in 1 h", starts, []))
# waits on purpose: none restarted in 1 h
for name, line in (("the game's maintenance", "=== login: not in the game (the game is down for maintenance): trying again at "
                                               "07:40, then at every :10 and :40 while it lasts"),
                   ("the owner's turn", "  account fix: Google asks for its own check: no full restart left for it; "
                                        "waiting for the owner"),
                   ("a buy-order trip", "=== buy order trip, channel 12: Room 3"),
                   ("the launcher's patch", "  account fix: the launcher is downloading the game (37%)")):
    starts, _, _ = run(line=line)
    checks.append((f"{name}: no restart in 1 h", starts, []))
# the automatic sign-in's own "waiting for the owner to sign in" heading is not a wait on purpose
starts, _, _ = run(line="=== new VPN exit for someone: waiting for the owner to sign in")
checks.append(("a new exit's sign-in heading going round: restarted at 12 min", starts[:1], [12]))
# a dead exit: 3 looks, then restarted at once onto a new exit, the drop noted
starts, calls, log = run(dead=1)
checks.append(("a dead exit: restarted at its 3rd look", starts[:1], [3]))
checks.append(("... its drop noted and its tunnel taken down for a new exit",
               ("note_drop 6" in calls, "down 6 new" in calls, calls.index("sandbox --stop") < calls.index("down 6 new")),
               (True, True, True)))
checks.append(("... and said", "the VPN tunnel mm6 taken down: the sandbox's start connects a new exit" in log, True))

# the runner's own fix failed (20:30 on :6: "the game didn't close"), no room since: restarted at the next look, the
# display and sandbox too; again only after the 10-minute wait
ALERT = "ALERT account_fix_stuck: the game didn't close (3 tries, 30 s each)"
starts, calls, log = run(line=ALERT)
checks.append(("the runner's own fix failed: restarted at the next look, then again after the 1-min wait (RESTART_GAP_S)", starts[:2], [1, 2]))
checks.append(("... the runner stopped and the sandbox with it", ("stop_runner" in calls, "sandbox --stop" in calls), (True, True)))
checks.append(("... its log says why", "the runner's own fix failed (ALERT account_fix_stuck), no room read since: restarting" in log,
               True))
checks.append(("... not the alert's own words", "didn't close" in log, False))
# a room read after the alert: it got going again, no restart
starts, _, _ = run(line=ALERT, rooms=1)
checks.append(("the fix's alert, then a room read: no restart in 1 h", starts, []))
# the alert that stops for the owner: their turn, as before
starts, _, _ = run(line="ALERT account_fix_stuck: couldn't get to the Entrance, but the game was restarted less than 5 min "
                        "ago: stopped for the owner")
checks.append(("the fix's alert that stops for the owner: no restart in 1 h", starts, []))
# ... further back than the 40 lines waits_on_purpose reads: still not a failed fix, only the no-room restart
starts, _, _ = run(log_text="Started\nDone: 3 of 9 shops logged\nALERT account_fix_stuck: couldn't get to the Entrance, but "
                            "the game was restarted less than 5 min ago: stopped for the owner\n" + "  waiting\n" * 45)
checks.append(("the fix's alert that stopped for the owner, 45 lines back: only the no-room restart at 12 min", starts[:1], [12]))
# rooms skipped in a row, none read: restarted at the 2nd skip
starts, calls, log = run(line="  couldn't get into room 8; skipping room 8")
checks.append(("rooms skipped in a row: restarted at the look that sees the 2nd", starts[:1], [2]))
checks.append(("... the sandbox too, and its log says why", ("sandbox --stop" in calls, "2 rooms skipped in a row, no room read since"
               in log), (True, True)))
# one room skipped between rooms read: nothing
starts, _, _ = run(line="  couldn't get into room 8; skipping room 8", rooms=1)
checks.append(("a room skipped, the next read: no restart in 1 h", starts, []))
# skips for a locked database: the runner's own (DB_LOCKED_STOP); only the no-room restart
starts, _, _ = run(line="  couldn't save room 3: database is locked; skipping room 3")
checks.append(("rooms skipped for a locked database: not counted, the no-room restart at 12 min", starts[:1], [12]))
# the new runner's log not there yet: the last run's alert isn't its, no wait said for it
starts, _, log = run(line=ALERT, nolog=1)
checks.append(("the last run's log with its alert, the new runner's not there yet: not read as the new one's",
               (starts[:1], "last restart under 10 min ago, waiting" in log), ([1], False)))

# the launcher's download moving (mini-10 :6, 2026-12-10 00:16: the patch at 28% when the keeper's look said the exit
# reached nothing; owner: "you shouldnt interrupt it and restart it when its downloading"): no restart at all while it
# moves, not for a dead-looking exit, nor for no room read
DL = "  account fix: the launcher is updating the game (28%)"
starts, calls, log = run(line=DL, dead=1)
checks.append(("a download moving, the exit looking dead: no restart in 1 h", starts, []))
checks.append(("... no tunnel taken down", ("down 6 new" in calls, "sandbox --stop" in calls), (False, False)))
checks.append(("... said once", log.count("the launcher is downloading the game (28%): no restart while it moves"), 1))
starts, _, _ = run(line="  account fix: the launcher is downloading the game (5%)")
checks.append(("the first install's download moving, no room for an hour: no restart", starts, []))
# download lines from before the keeper's start, none new: not a download moving now, the dead exit restarted as before
starts, _, _ = run(dead=1, log_text="Started\nDone: 3 of 9 shops logged\n" + (DL + "\n") * 3)
checks.append(("old download lines only, the exit dead: restarted at its 3rd look, as before", starts[:1], [3]))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
