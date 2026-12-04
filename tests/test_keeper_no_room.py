"""linux/keep_runner.sh on a runner whose log moves but reads no room (linux-B :6, 2026-12-04 17:05: its VPN exit went
dead, the sandbox's start resumed it at 17:07 and it died again; the account fix's launcher tries ran out one 240 s wait
after another, its log moving all the while, so the 40-min quiet check never came. Owner: "see why you are stalled. add
logic to code to restart faster in these kinds of stalled situation for keeper and restart runner"):
- no room read for NO_ROOM_MIN with the log moving: the runner, the sandbox and the display restarted;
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
    # the clock on; the runner's log written meanwhile: LINE (or a sign-in step), and a room done when ROOMS=1
    "sleep": 'c=$(cat "$CLOCK"); awk -v a="$c" -v b="$1" \'BEGIN{s=a+b; printf "%d", (s==int(s)) ? s : int(s)+1}\' > "$CLOCK"\n'
             'f=$(ls -t logs/crawl_*.log 2>/dev/null | head -1); [ -n "$f" ] && echo "${LINE:-  account fix: opening the Nexon launcher}" >> "$f"\n'
             '[ -n "$f" ] && [ "$ROOMS" = 1 ] && echo "Done: 1 of 2 shops logged, 1 read before (skipped), 0 didn\'t open, 0 full" >> "$f"; exit 0',
    "date": 'for a in "$@"; do case "$a" in -d*) exec ' + DATE + ' "$@";; esac; done; exec ' + DATE + ' -d "@$(cat "$CLOCK")" "$@"',
    "pgrep": 'case "$*" in *Xwayland*) echo 4242;; *task_runner*) [ -f "$STOPPED" ] || echo 777;; esac',
    "ps": 'case "$*" in *comm=*) echo python;; *) exit 0;; esac',
    "readlink": 'case "$1" in /proc/*/cwd) pwd;; *) exec ' + READLINK + ' "$@";; esac',
    "pkill": 'exit 0',
    "journalctl": 'exit 0',
    "sudo": 'echo "sudo $*" >> "$CALLS"; exit 0',
    # a start: the runner's crawl log, named for the clock a few seconds on; the minute of the start kept
    "systemd-run": 'echo $(( ($(cat "$CLOCK") - 1764547200) / 60 )) >> "$STARTS"; rm -f "$STOPPED"\n'
                   'f=logs/crawl_$(' + DATE + ' -d "@$(( $(cat "$CLOCK") + 4 ))" +%F_%H%M%S).log; echo "Started" > "$f"; exit 0',
}
# .venv/bin/python: exit_moved ("-", its script on stdin) says "nothing" when DEAD=1; all_black: not black;
# vpn_quality's note_drop and stop_runner recorded
PYTHON = ('case "$1" in -) cat >/dev/null; [ "$DEAD" = 1 ] && echo nothing; exit 0;; '
          '-c) case "$2" in *ImageGrab*) exit 1;; *vpn_quality*) echo "note_drop $3" >> "$CALLS"; exit 0;; esac;; '
          'tools/stop_runner.py) touch "$STOPPED"; echo "stop_runner" >> "$CALLS";; esac; exit 0')


def run(hours=1, rooms=0, line=None, dead=0, log_text="Started\nDone: 3 of 9 shops logged\n"):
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
        open(clock, "w").write("1764547200")   # (2025-12-01 00:00 UTC)
        open(starts, "w").close()
        open(calls, "w").close()
        env = dict(os.environ, PATH=os.path.join(d, "stubs") + ":" + os.environ["PATH"], CLOCK=clock, STARTS=starts,
                   CALLS=calls, STOPPED=os.path.join(d, "stopped"), ROOMS=str(rooms), DEAD=str(dead),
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
# the launcher's tries going round, no room: restarted after NO_ROOM_MIN (20), the display and sandbox too, then 20 more
starts, calls, log = run()
checks.append(("sign-in tries going round with no room: first restart at 22 min (21 min after its first look), the next 22 min after it",
               starts[:2], [22, 44]))
checks.append(("... the runner stopped and the sandbox with it", ("stop_runner" in calls, "sandbox --stop" in calls),
               (True, True)))
checks.append(("... its log says why", "no room read for 21 min, the runner busy at something else" in log, True))
checks.append(("... no new exit for it (the exit wasn't seen dead)", "down 6 new" in calls, False))
# rooms read every minute: never restarted
starts, _, _ = run(hours=2, rooms=1)
checks.append(("rooms read all along: no restart in 2 h", starts, []))
# waits on purpose: none restarted in 1 h
for name, line in (("the game's maintenance", "=== login: not in the game after 5 login tries in a row (the game is down "
                                               "for maintenance): waiting 30 min, then trying again"),
                   ("the owner's turn", "  account fix: Google asks for its own check: no full restart left for it; "
                                        "waiting for the owner"),
                   ("a buy-order trip", "=== buy order trip, channel 12: Room 3")):
    starts, _, _ = run(line=line)
    checks.append((f"{name}: no restart in 1 h", starts, []))
# the automatic sign-in's own "waiting for the owner to sign in" heading is not a wait on purpose
starts, _, _ = run(line="=== new VPN exit for someone: waiting for the owner to sign in")
checks.append(("a new exit's sign-in heading going round: restarted at 22 min", starts[:1], [22]))
# a dead exit: 3 looks, then restarted at once onto a new exit, the drop noted
starts, calls, log = run(dead=1)
checks.append(("a dead exit: restarted at its 3rd look", starts[:1], [3]))
checks.append(("... its drop noted and its tunnel taken down for a new exit",
               ("note_drop 6" in calls, "down 6 new" in calls, calls.index("sandbox --stop") < calls.index("down 6 new")),
               (True, True, True)))
checks.append(("... and said", "the VPN tunnel mm6 taken down: the sandbox's start connects a new exit" in log, True))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
