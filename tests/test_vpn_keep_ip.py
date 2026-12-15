"""The account keeps its exit IP across a shift's rest (owner, 2026-12-14: "retain the same ip address as before or try to
use one of the ones we had before"): a shift's end takes the tunnel down with `keep` (Mysterium's connection held, so the
next start's resume gets the same IP back), `take` leaves each display its own saved connection, and connect tries up to
KNOWN_TRIES more times for an IP the display had before. Offline: `take` run on a fake /root.

    python tests/test_vpn_keep_ip.py      ends with FAILURES: n
"""
import os
import re
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VPN = open(os.path.join(ROOT, "linux", "vpn_netns.sh"), encoding="utf-8").read()
SHIFT = open(os.path.join(ROOT, "linux", "shift_follow.sh"), encoding="utf-8").read()
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))


# down keep: no Mysterium disconnect; plain down still disconnects
down = re.search(r"^down\).*?;;\n(?=\S)", VPN, re.S | re.M).group(0)
check("down keep skips the disconnect", '[ "${3:-}" = keep ] || myst disconnect' in down, True)
check("shift's end: down keep", 'vpn down "$n" keep' in SHIFT, True)

# take: the sign-in moves, each display's session.json stays its own
take = re.search(r"^take\).*?;;\n(?=\S)", VPN, re.S | re.M).group(0)
with tempfile.TemporaryDirectory() as d:
    for n in ("9", "10"):
        os.makedirs(f"{d}/mystvpn-mm{n}")
    os.makedirs(f"{d}/mystvpn-mm10/mystvpn/credentials")
    open(f"{d}/mystvpn-mm10/mystvpn/credentials/access_token", "w").write("t")
    open(f"{d}/mystvpn-mm10/mystvpn/session.json", "w").write("hmmi")
    open(f"{d}/mystvpn-mm9/session.json", "w").write("lucas")   # (left there by the last take)
    body = take.replace("/root/", d + "/").replace('"$0" down "$OLD" keep', ":")
    script = f'N=9; NS=mm9; CONF={d}/mystvpn-mm9; TOKEN=credentials/access_token; set -- take 9 10\ncase take in\n{body}\nesac\n'
    subprocess.run(["bash", "-c", script], check=True, capture_output=True)
    check("the sign-in moved to mm9", os.path.exists(f"{d}/mystvpn-mm9/mystvpn/credentials/access_token"), True)
    check("mm9 resumes its own connection", open(f"{d}/mystvpn-mm9/mystvpn/session.json").read(), "lucas")
    check("mm10's connection stays with mm10", open(f"{d}/mystvpn-mm10/session.json").read(), "hmmi")

# connect: a fast new IP is passed over up to KNOWN_TRIES times when the display has IPs of its own
check("KNOWN_TRIES set", re.search(r"^KNOWN_TRIES=3\b", VPN, re.M) is not None, True)
loop = re.search(r"^connect\).*?;;\n(?=\S)", VPN, re.S | re.M).group(0)
check("a new IP: once more for a known one", '[ "$known_tries" -lt "$KNOWN_TRIES" ] && fast_enough "$ip"' in loop, True)
check("not on a display with no IPs yet", '[ -n "$mine" ] && ! grep -qxF "$ip" <<< "$mine"' in loop, True)

print(f"FAILURES: {failures}")
