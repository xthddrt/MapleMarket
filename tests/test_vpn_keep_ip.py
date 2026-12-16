"""The account keeps its exit IP across a shift's rest (owner, 2026-12-14: "retain the same ip address as before or try to
use one of the ones we had before"): a shift's end takes the tunnel down with `keep` (Mysterium's connection held, so the
next start's resume gets the same IP back), `take` leaves each display its own saved connection, and connect keeps a
good new exit instead of dropping it for one the display had (owner, 2026-12-16). Offline: `take` run on a fake /root.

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

# connect: a fast new IP is kept, never dropped for one the display had (owner, 2026-12-16: "you shouldn't be dropping good
# connected vpn if you are already on one"); dead or unreliable ones are still passed over
check("no connect more for a known IP", "known_tries" in VPN.lower() and "KNOWN_TRIES=" in VPN, False)
loop = re.search(r"^connect\).*?;;\n(?=\S)", VPN, re.S | re.M).group(0)
after = loop[loop.index('is_bad "$ip" && [ "$bad_skips"'):]
after = after[after.index("             fi\n") + len("             fi\n"):]
check("a fast exit that reaches out: kept at once", after.lstrip().startswith(
    'measured=$((measured + 1)); cur=$ip\n             fast_enough "$ip" && break'), True)

# a saved connection another live tunnel is on is never resumed (linux-B, 2026-12-15 12:00: mm7 and mm8 on one connection)
helpers = re.search(r"^other_live\(\) \{.*?^ip_in_use\(\) \{[^\n]*\n", VPN, re.S | re.M).group(0)
check("connect: saved_in_use before resume", "! { saved_in_use &&" in loop and loop.index("saved_in_use") < loop.index("ip=$(resume"), True)
check("connect: ip_in_use after resume", '! { ip_in_use "$ip" &&' in loop, True)


def in_use(live, mine, ip=""):
    """saved_in_use (no ip) or ip_in_use (ip) on a fake /root: live = {namespace: (key, exit_ip, history_ip)} up now."""
    with tempfile.TemporaryDirectory() as d:
        def write(ns, key, eip, hist):
            os.makedirs(f"{d}/mystvpn-{ns}/mystvpn", exist_ok=True)
            open(f"{d}/mystvpn-{ns}/mystvpn/session.json", "w").write(f'{{"public_key": "{key}", "exit_ip": "{eip}"}}')
            if hist:
                open(f"{d}/mystvpn-{ns}/exit-history", "w").write(f"1 {hist} CA quebec\n")
        for ns, v in live.items():
            write(ns, *v)
        write("mm8", *mine)
        write("mm6", "K6", "9.9.9.9", "")   # (resting: its namespace is down, so never counted)
        up = " ".join(list(live) + ["mm8"])
        body = helpers.replace("/root/", d + "/")
        call = f'ip_in_use "{ip}"' if ip else "saved_in_use"
        script = (f'ip() {{ [ "$1 $2" = "netns list" ] && printf "%s\\n" {up}; }}\nNS=mm8; CONF={d}/mystvpn-mm8\n'
                  f'{body}\n{call} && echo yes || echo no\n')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True).stdout.strip()


check("saved key is mm7's: in use", in_use({"mm7": ("K", "1.1.1.1", "")}, ("K", "2.2.2.2", "")), "yes")
check("saved IP is mm7's newest exit: in use", in_use({"mm7": ("K7", "3.3.3.3", "174.95.3.110")}, ("K8", "174.95.3.110", "")), "yes")
check("own key and IP: free", in_use({"mm7": ("K7", "3.3.3.3", "4.4.4.4")}, ("K8", "5.5.5.5", "")), "no")
check("a resting display's IP doesn't count", in_use({"mm7": ("K7", "3.3.3.3", "")}, ("K8", "9.9.9.9", "")), "no")
check("resumed onto mm7's exit IP: in use", in_use({"mm7": ("K7", "3.3.3.3", "174.95.3.110")}, ("K8", "5.5.5.5", ""), "174.95.3.110"), "yes")
check("resumed onto a free IP", in_use({"mm7": ("K7", "3.3.3.3", "174.95.3.110")}, ("K8", "5.5.5.5", ""), "6.6.6.6"), "no")

# a saved connection whose WireGuard config left with an earlier sign-in is moved aside before connecting (linux-B :6,
# 2026-12-15 20:00: "invalid local WireGuard config ... no such file" on every connect for 50 min)
block = re.search(r"^         sj=\$CONF/mystvpn/session\.json\n.*?^         fi\n", loop, re.S | re.M).group(0)


def stale_moved(conf_exists):
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/mystvpn/wireguard/configs")
        conf = f"{d}/mystvpn/wireguard/configs/mvpn-1.conf"
        if conf_exists:
            open(conf, "w").write("x")
        open(f"{d}/mystvpn/session.json", "w").write(f'{{"config_path": "{conf}"}}')
        subprocess.run(["bash", "-c", f"NS=mm6; CONF={d}\n{block}"], capture_output=True)
        return not os.path.exists(f"{d}/mystvpn/session.json")


check("config gone: session.json moved aside", stale_moved(False), True)
check("config there: session.json kept", stale_moved(True), False)
check("the check runs before any resume", loop.index("sj=$CONF/mystvpn/session.json") < loop.index("ip=$(resume"), True)

print(f"FAILURES: {failures}")
