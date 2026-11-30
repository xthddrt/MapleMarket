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
RETRY = re.search(r"^myst_connect\(\) \{.*?^\}\n", SCRIPT, re.S | re.M).group(0)   # (Mysterium's 429 retried: 3df7c46)

# Each fake connect hands out the next IP of $IPS ("none": no connection); $DEAD reaches nothing; $taken is another
# tunnel's. The connects made are written to $LOG.
HARNESS = r"""
NS=mm9; FINAL_TRIES=%s; RATE_WAIT_S=0; RATE_TRIES=4
# (the fake's state in files, as mystvpn's is outside the shell: myst_connect runs it in a subshell)
echo 0 > "$LOG.n"; : > "$LOG.cur"
myst() {
    local n CUR
    case "$1" in
    connect) n=$(( $(cat "$LOG.n") + 1 )); echo $n > "$LOG.n"; echo "connect ${*:2}" >> "$LOG"
             CUR=$(echo $IPS | cut -d' ' -f$n); [ "$CUR" = none ] && CUR=""; echo "$CUR" > "$LOG.cur"; [ -n "$CUR" ] ;;
    status) CUR=$(cat "$LOG.cur"); [ -n "$CUR" ] && printf 'Connected: yes\nIP address: %%s\n' "$CUR" || echo "Connected: no" ;;
    disconnect) : > "$LOG.cur" ;;
    esac
}
clear_wg() { :; }
mark_wg() { :; }
reaches() { ! grep -qxF "$(cat "$LOG.cur")" <<< "$DEAD"; }
%s
%s
ip=$(final_connect "$RANKED" | tail -n1)
echo "KEPT=${ip}"
""" % (TRIES, RETRY, FUNC)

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
checks.append(("an exit in $taken (since 2026-11-30 only one that reached nothing earlier in this connect): not kept, "
               "connected again", (kept, conns), ("8.8.8.9", [W, W])))
# (owner, 2026-11-30: "i don't care if the scraper runners share ip address. you don't have to do avoid vpn": no other
#  tunnel's exit and no dropped one is left out; connect starts with nothing taken)
checks.append(("connect leaves out no exit: another tunnel's and a dropped one are fine",
               (bool(re.search(r'^\s*taken=""\s*$', SCRIPT, re.M)), "others_ips" in SCRIPT, "AVOID" in SCRIPT),
               (True, False, False)))
kept, conns, _ = run("7.7.7.7 8.8.8.9", dead="7.7.7.7")
checks.append(("an exit that reaches nothing: not kept, connected again", (kept, conns), ("8.8.8.9", [W, W])))
kept, conns, _ = run("none none none none 9.9.9.9")
checks.append((f"none in FINAL_TRIES ({TRIES}) connects: nothing kept (the caller disconnects), no more connects",
               (kept, conns), ("", [W, W, T, T][:int(TRIES)])))
kept, conns, _ = run("none 4.4.4.4", ranked="150 US -\n900 CA toronto")
checks.append(("a place with no city: no --city", (kept, conns),
               ("4.4.4.4", ["--ip-type residential --country US"] * 2)))
kept, conns, _ = run("3.3.3.3", ranked="\n183 US washington")
checks.append(("the list's empty first line (as connect builds it) passed over", (kept, conns), ("3.3.3.3", [W])))
kept, conns, _ = run("3.3.3.3", ranked="")
checks.append(("nothing measured: no connect, nothing kept", (kept, conns), ("", [])))
syntax = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", "vpn_netns.sh")], capture_output=True, text=True)
checks.append(("vpn_netns.sh parses (bash -n)", (syntax.returncode, syntax.stderr), (0, "")))

# The saved (known) exit kept at any speed the game answers (owner, 2026-11-30: "Any speed"): a known IP at 200 and at 800
# ms kept, a new one up to 200 ms kept, a known one the game doesn't answer through (9999) passed over; fewer connects
FAST = re.search(r"^fast_enough\(\) \{.*?^\}\n", SCRIPT, re.S | re.M).group(0)
consts = "\n".join(re.search(rf"^{k}=\d+", SCRIPT, re.M).group(0) for k in ("GAME_MS_MAX", "GAME_MS_KNOWN"))
def kept_at(ip, ms):
    sh = f"{consts}\nmine='1.1.1.1'\ngame_ms() {{ echo {ms} x; }}\n{FAST}fast_enough {ip} && echo yes || echo no"
    return subprocess.run(["bash", "-c", sh], capture_output=True, text=True).stdout.strip()
# (a new exit's bar 200 ms since 2026-11-30, owner: "200ms is good enough"; was 100)
checks.append(("known exit at 200 ms and 800 ms kept, a new one at 200 ms kept and at 201 not, a known one with no "
               "game answer not",
               (kept_at("1.1.1.1", 200), kept_at("1.1.1.1", 800), kept_at("2.2.2.2", 200), kept_at("2.2.2.2", 201),
                kept_at("1.1.1.1", 9999)), ("yes", "yes", "yes", "no", "no")))
checks.append(("connects per attempt: at most 4 measured + 3 re-picks (was 6 + 4)",
               (re.search(r"^ATTEMPTS_MAX=(\d+)", SCRIPT, re.M).group(1), TRIES), ("4", "3")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
