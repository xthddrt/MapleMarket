"""linux/vpn_netns.sh connect, none fast enough: an exit in a measured place is had again by up to FINAL_TRIES connects,
the fastest place first, instead of one connect and then a disconnected tunnel (Mini-5 mm5, 2026-11-29 21:16 and 23:16:
"the fastest place (US washington, 183 ms) again: exit IP none ... disconnected"; owner: "Yes, fix and merge").
Offline: final_connect taken from the script and run in bash with Mysterium, WireGuard and the reach check faked.

    python tests/test_vpn_final_connect.py      ends with FAILURES: n
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
FUNC = re.search(r"^final_connect\(\) \{.*?^\}\n", SCRIPT, re.S | re.M).group(0)
TRIES = re.search(r"^FINAL_TRIES=(\d+)", SCRIPT, re.M).group(1)

# Each fake connect hands out the next IP of $IPS ("none": no connection); $DEAD reaches nothing; $taken is another
# tunnel's. The connects made are written to $LOG.
HARNESS = r"""
NS=mm9; FINAL_TRIES=%s
n=0; CUR=""
myst() {
    case "$1" in
    connect) n=$((n + 1)); echo "connect ${*:2}" >> "$LOG"; CUR=$(echo $IPS | cut -d' ' -f$n)
             [ "$CUR" = none ] && CUR=""; [ -n "$CUR" ] ;;
    status) [ -n "$CUR" ] && printf 'Connected: yes\nIP address: %%s\n' "$CUR" || echo "Connected: no" ;;
    disconnect) CUR="" ;;
    esac
}
clear_wg() { :; }
mark_wg() { :; }
reaches() { ! grep -qxF "$CUR" <<< "$DEAD"; }
%s
ip=$(final_connect "$RANKED" | tail -n1)
echo "KEPT=${ip}"
""" % (TRIES, FUNC)

RANKED = "693 CA toronto\n183 US washington\n1390 US california"


def run(ips, dead="", taken="", ranked=RANKED):
    log = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"vpn_final_{os.getpid()}.log")
    open(log, "w").close()
    env = dict(os.environ, IPS=ips, DEAD=dead, taken=taken, RANKED=ranked, LOG=log)
    out = subprocess.run(["bash", "-c", HARNESS], capture_output=True, text=True, env=env, timeout=30)
    kept = re.search(r"^KEPT=(.*)$", out.stdout, re.M)
    connects = [line.split(" ", 1)[1] for line in open(log, encoding="utf-8").read().splitlines()]
    os.remove(log)
    return (kept.group(1) if kept else f"(no result: {out.stderr.strip()[-200:]})"), connects, out.stderr


checks = []
W = "--ip-type residential --country US --city washington"
T = "--ip-type residential --country CA --city toronto"
C = "--ip-type residential --country US --city california"
kept, conns, _ = run("5.5.5.5")
checks.append(("the fastest place's exit on the first connect: kept", (kept, conns), ("5.5.5.5", [W])))
kept, conns, err = run("none 5.5.5.5")
checks.append(("its first connect gave none (23:16): a second there, kept (was: disconnected)", (kept, conns),
               ("5.5.5.5", [W, W])))
checks.append(("... the log says which try", "US washington (183 ms when measured) again, try 2: exit IP 5.5.5.5" in err,
               True))
kept, conns, _ = run("none none 6.6.6.6")
checks.append(("two none in the fastest place: the next fastest place (Toronto, 693 ms)", (kept, conns),
               ("6.6.6.6", [W, W, T])))
kept, conns, _ = run("7.7.7.7 8.8.8.9", taken="7.7.7.7")
checks.append(("another tunnel's exit: not kept, connected again", (kept, conns), ("8.8.8.9", [W, W])))
kept, conns, _ = run("7.7.7.7 8.8.8.9", dead="7.7.7.7")
checks.append(("an exit that reaches nothing: not kept, connected again", (kept, conns), ("8.8.8.9", [W, W])))
kept, conns, _ = run("none none none none 9.9.9.9")
checks.append((f"none in FINAL_TRIES ({TRIES}) connects: nothing kept (the caller disconnects), no more connects",
               (kept, conns), ("", [W, W, T, T])))
kept, conns, _ = run("none 4.4.4.4", ranked="150 US -\n900 CA toronto")
checks.append(("a place with no city: no --city", (kept, conns),
               ("4.4.4.4", ["--ip-type residential --country US"] * 2)))
kept, conns, _ = run("3.3.3.3", ranked="\n183 US washington")
checks.append(("the list's empty first line (as connect builds it) passed over", (kept, conns), ("3.3.3.3", [W])))
kept, conns, _ = run("3.3.3.3", ranked="")
checks.append(("nothing measured: no connect, nothing kept", (kept, conns), ("", [])))
syntax = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "vpn_netns.sh")], capture_output=True, text=True)
checks.append(("vpn_netns.sh parses (bash -n)", (syntax.returncode, syntax.stderr), (0, "")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
