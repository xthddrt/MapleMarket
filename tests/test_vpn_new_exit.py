"""A new display's VPN exit: one no display ever had, on this PC (another tunnel's history, a deleted display's left
behind) or any PC (the server's list) (owner, 2026-12-05: "make sure you choose a new vpn ip address when you make a new
wayland sandbox vs the other ones or deleted ones"). vpn_quality's USED_FILE; linux/vpn_netns.sh's used_ips, is_used and
strict_new, run as they are from the script against temp folders; the connect's checks and `forget`; new_display.sh
forgetting its build exits. No network, no root.

    python tests/test_vpn_new_exit.py      ends with FAILURES: n
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_newexit_")
import vpn_quality as vq  # noqa: E402

checks = []
vq.STATE_DIR = os.path.join(TMP, "state")
vq.LOCAL = os.path.join(vq.STATE_DIR, "vpn_exits.jsonl")
vq.BAD_FILE, vq.USED_FILE = os.path.join(vq.STATE_DIR, "bad.txt"), os.path.join(vq.STATE_DIR, "used.txt")
vq.SERVER_BAD = os.path.join(vq.STATE_DIR, "server.json")
os.makedirs(vq.STATE_DIR)

# -- USED_FILE: this PC's record and the server's whole list (not only its bad ones)
with open(vq.LOCAL, "w") as f:
    f.write(json.dumps({"event": "up", "ip": "1.1.1.1", "at": time.time()}) + "\n")
import sync_client  # noqa: E402
saved = (sync_client.get, sync_client.load_config)
sync_client.load_config = lambda: {}
sync_client.get = lambda cfg, path, timeout=5: {"exits": [{"ip": "2.2.2.2"}, {"ip": "3.3.3.3"}], "bad": [{"ip": "3.3.3.3"}]}
try:
    vq.refresh()
finally:
    sync_client.get, sync_client.load_config = saved
checks.append(("refresh: USED_FILE every exit (this PC's and the server's), BAD_FILE the bad ones",
               (open(vq.USED_FILE).read().split(), open(vq.BAD_FILE).read().split()),
               (["1.1.1.1", "2.2.2.2", "3.3.3.3"], ["3.3.3.3"])))

# -- vpn_netns.sh's used_ips / is_used / strict_new, from the script, /root/mystvpn-mm* moved to a temp folder
src = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()


def fn(name):
    m = re.search(r"^" + name + r"\(\) \{.*?^\}", src, re.S | re.M)
    if m:
        return m.group(0)
    return next(line for line in src.splitlines() if line.startswith(name + "()"))


roots = os.path.join(TMP, "root")
for ns, ips in (("mm9", ["9.9.9.9"]), ("mm8", ["8.8.8.8", "8.8.8.9"]), ("mm10", ["10.10.10.10"])):
    os.makedirs(os.path.join(roots, "mystvpn-" + ns))
    with open(os.path.join(roots, "mystvpn-" + ns, "exit-history"), "w") as f:
        f.write("".join(f"1764547200 {ip} CA quebec\n" for ip in ips))
os.remove(os.path.join(roots, "mystvpn-mm10", "exit-history"))   # (a new display: none yet)
with open(vq.USED_FILE, "a") as f:
    f.write("10.10.10.11\n")


def bash(hist, body):
    script = "\n".join([f"HIST={hist}", f"USED_FILE={vq.USED_FILE}",
                        fn("used_ips").replace("/root/mystvpn-mm", os.path.join(roots, "mystvpn-mm")),
                        fn("is_used"), fn("strict_new"), "USED=$(used_ips)", body])
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True).stdout.split()


new_hist = os.path.join(roots, "mystvpn-mm10", "exit-history")
probe = 'for ip in 9.9.9.9 8.8.8.8 8.8.8.9 2.2.2.2 10.10.10.11 7.7.7.7 ""; do is_used "$ip" && echo y || echo n; done'
checks.append(("new display: another tunnel's, a deleted one's (mm8 left behind), another PC's, this PC's record: "
               "used; a never-seen one and nothing: not", bash(new_hist, probe), ["y", "y", "y", "y", "y", "n", "n"]))
checks.append(("new display: strict (no history of its own)", bash(new_hist, "strict_new && echo strict || echo not"),
               ["strict"]))
own_hist = os.path.join(roots, "mystvpn-mm9", "exit-history")
checks.append(("an existing display: its own exit isn't another account's; others' still are, and not strict",
               bash(own_hist, 'is_used 9.9.9.9 && echo y || echo n; is_used 8.8.8.8 && echo y || echo n; '
                              'strict_new && echo strict || echo not'), ["n", "y", "not"]))

# -- the connect: a used exit passed over (always when new, up to USED_SKIPS_MAX when not); the saved one and the last
#    resort too; forget; new_display.sh forgetting its build's exits
checks.append(("connect: used exits passed over (strict for a new display), on the saved connection and the last resort",
               ('is_used "$ip" && { strict_new || [ "$used_skips" -lt "$USED_SKIPS_MAX" ]; }' in src,
                'is_used "$ip" && echo "$NS: its saved connection' in src,
                '! { strict_new && is_used "$ip"; }' in src, "USED=$(used_ips)" in src), (True, True, True, True)))
checks.append(("forget: down, its history emptied", bool(re.search(r'^forget\) "\$0" down "\$N"\n\s+rm -f "\$HIST"', src,
                                                                 re.M)), True))
nd = open(os.path.join(ROOT, "linux", "new_display.sh")).read()
checks.append(("new_display.sh: a new display's build exits forgotten after the build, the server's list fetched first",
               (nd.index("vpn forget") > nd.index("end_build_display\n"), "vpn_quality.py refresh" in nd), (True, True)))
for script in ("vpn_netns.sh", "new_display.sh"):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, "linux", script)], capture_output=True, text=True)
    checks.append((f"{script} parses (bash -n)", (r.returncode, r.stderr), (0, "")))

bad = 0
for name, got_, want in checks:
    good = got_ == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got_!r}, want {want!r}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
