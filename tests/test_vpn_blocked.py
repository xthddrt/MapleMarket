"""linux/vpn_netns.sh BLOCKED_EXITS: exit IPs never used (owner, 2026-12-17: "VPN exit 174.95.3.110 the quebec one, please
put this in blocked ip addresses as in ones we will nto use"). A connect that comes out on one goes on to the next place; a
saved connection and a tunnel already up on one are connected again; the final tries pass it over; `check` fails on one and
`allowed` refuses one, so linux/sandbox.sh starts no sandbox there.
Offline: the script's own connect, check and allowed, run in bash with Mysterium, WireGuard and the reach check faked.

    python tests/test_vpn_blocked.py      ends with FAILURES: n
"""
import os
import re
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
BLOCKED = "174.95.3.110"


def part(pattern):
    return re.search(pattern, SCRIPT, re.S | re.M).group(0)


REAL = "\n".join(part(p) for p in (
    r"^BLOCKED_EXITS=.*?$", r"^blocked\(\) \{.*?\}$", r"^exit_ip\(\) \{.*?; \}", r"^PLACES_OWN=\d+", r"^FAST_PLACES=\(.*?\)",
    r"^VPN_COUNTRIES=.*?$", r"^allowed_cc\(\) \{.*?\}$", r"^allowed_places\(\) \{.*?^\}\n", r"^connect_places\(\) \{.*?^\}\n",
    r"^exit_cc\(\) \{.*?; \}", r"^final_connect\(\) \{.*?^\}\n", r"^hist_ips\(\) \{.*?^\}\n", r"^TRIES=\d+", r"^ATTEMPTS_MAX=\d+",
    r"^FINAL_TRIES=\d+", r"^BAD_SKIPS_MAX=\d+"))
CASES = "\n".join(part(p) for p in (r"^connect\).*?mark_wg ;;", r"^check\).*?note_ip ;;", r"^allowed\).*?fi ;;"))

# Each fake connect hands out the next IP of $IPS; $SAVED is the saved connection's; $UP the tunnel already up; the game's
# answer is $MS for every exit.
HARNESS = r"""
set -eu
%s
NS=mm9; CONF=$T; HIST=$T/hist; CC=CA; echo "${UP:-}" > $T/cur; echo 0 > $T/n; : > $T/log
myst() {
    case "$1" in
    status) local c; c=$(cat $T/cur); [ -n "$c" ] && printf 'Connected: yes\nIP address: %%s\nCountry: CA\nCity: quebec\n' "$c" || echo "Connected: no" ;;
    disconnect) : > $T/cur ;;
    esac
}
myst_connect() { local n; n=$(( $(cat $T/n) + 1 )); echo $n > $T/n; echo "$*" >> $T/log; echo $IPS | cut -d' ' -f$n > $T/cur; }
resume() { [ -n "${SAVED:-}" ] || return 1; echo "$SAVED" > $T/cur; echo "$SAVED"; }
tunnel_up() { [ -n "$(cat $T/cur)" ]; }
reaches() { return 0; }
clear_wg() { :; }; mark_wg() { :; }; note_ip() { echo noted; }
saved_in_use() { return 1; }; ip_in_use() { return 1; }; is_bad() { return 1; }
fast_enough() { LAST_MS=$MS; LAST_HOW=""; [ "$MS" -le 200 ]; }
game_ms() { echo "$MS x"; }
cmd=$1
case "$cmd" in
%s
esac
echo "UP=$(cat $T/cur)"
""" % (REAL, CASES)


def run(*args, **env):
    with tempfile.TemporaryDirectory() as t:
        open(os.path.join(t, "hist"), "w").write("1 9.9.9.9 CA quebec\n")
        out = subprocess.run(["bash", "-c", HARNESS, "vpn", *args], capture_output=True, text=True, timeout=60,
                             env=dict(os.environ, T=t, **{"MS": "90", "IPS": "", **env}))
        up = re.search(r"^UP=(.*)$", out.stdout, re.M)
        log = open(os.path.join(t, "log")).read().splitlines()
        return out.returncode, (up.group(1) if up else open(os.path.join(t, "cur")).read().strip()), len(log), out.stderr


checks = []


def check(name, got, want):
    checks.append(got == want)
    print(("ok   " if got == want else "FAIL ") + name + ("" if got == want else f": {got!r}, not {want!r}"))


check("the owner's IP is on the list", BLOCKED in re.search(r'^BLOCKED_EXITS="(.*?)"', SCRIPT, re.M).group(1).split(), True)
check("the owner's four of 2026-12-18 (OWNER_DECISIONS 289) are on it",
      set(re.search(r'^BLOCKED_EXITS="(.*?)"', SCRIPT, re.M).group(1).split()),
      {"174.95.3.110", "184.144.208.228", "24.202.142.123", "76.65.184.97"})
check("a connect that comes out on it: the next one", run("connect", "9", IPS=f"{BLOCKED} 5.5.5.5")[:3], (0, "5.5.5.5", 2))
check("twice in a row: the one after", run("connect", "9", IPS=f"{BLOCKED} {BLOCKED} 6.6.6.6")[:3], (0, "6.6.6.6", 3))
check("the saved connection is on it: a new one", run("connect", "9", SAVED=BLOCKED, IPS="5.5.5.5")[:3], (0, "5.5.5.5", 1))
check("a saved connection on another IP: kept", run("connect", "9", SAVED="7.7.7.7", IPS="5.5.5.5")[:3], (0, "7.7.7.7", 0))
check("the tunnel already up is on it: connected again", run("connect", "9", UP=BLOCKED, IPS="5.5.5.5")[:3], (0, "5.5.5.5", 1))
check("already up on another IP: left as it is", run("connect", "9", UP="7.7.7.7", IPS="5.5.5.5")[1:3], ("7.7.7.7", 0))
many = " ".join([BLOCKED] * 60)
rc, up, n, err = run("connect", "9", IPS=many)
check("Mysterium gives nothing else: no exit, not that one", (rc != 0, up), (True, ""))
check("... and it stops asking", n <= int(re.search(r"^ATTEMPTS_MAX=(\d+)", SCRIPT, re.M).group(1)), True)
slow = "1.1.1.1 2.2.2.2 3.3.3.3 " + f"{BLOCKED} 4.4.4.4"
check("the final tries pass it over too", run("connect", "9", MS="900", IPS=slow)[1] in (BLOCKED, ""), False)
check("check: fails on it", run("check", "9", UP=BLOCKED)[0], 1)
check("check: another IP passes", run("check", "9", UP="7.7.7.7")[0], 0)
check("allowed: refuses it as the live exit", run("allowed", "9", "CA", BLOCKED)[0], 1)
check("allowed: another IP, and no IP given (an older sandbox.sh)", (run("allowed", "9", "CA", "7.7.7.7")[0], run("allowed", "9", "CA")[0]), (0, 0))
check("allowed: only the whole address", run("allowed", "9", "CA", "174.95.3.11")[0], 0)

print(f"FAILURES: {checks.count(False)}")
raise SystemExit(1 if False in checks else 0)
