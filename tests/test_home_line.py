"""This PC's own line only for a buyer/seller display (owner, 2026-12-03: "now i do want to make sure only buyer seller accounts
use local ip address. and im ok with them sharing that as well"): home_line.py's rule, and every place that picks a display's
network going by it (linux/sandbox.sh, linux/new_display.sh, linux/setup_own_display.sh, account_recover_mac, exit_watch). Offline.

    python tests/test_home_line.py      ends with FAILURES: n
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import home_line as HL  # noqa: E402

checks = []
BUYER = {"scrape_only": False, "money_account": True, "buy_live": True, "vpn_netns": False}
cases = [
    ("a buyer/seller with vpn_netns false: this PC's own line", BUYER, True),
    ("a buyer/seller without the key: its VPN", {k: v for k, v in BUYER.items() if k != "vpn_netns"}, False),
    ("a buyer/seller with vpn_netns true: its VPN", dict(BUYER, vpn_netns=True), False),
    ("a scraper (scrape_only) with vpn_netns false: its VPN all the same", {"scrape_only": True, "vpn_netns": False}, False),
    ("scrape_only and money_account both, vpn_netns false: its VPN", dict(BUYER, scrape_only=True), False),
    ("no money_account (not a trader), vpn_netns false: its VPN", {"scrape_only": False, "vpn_netns": False}, False),
    ('vpn_netns "false" as a string (not the JSON false): its VPN', dict(BUYER, vpn_netns="false"), False),
    ("an empty config: its VPN", {}, False),
]
for name, cfg, want in cases:
    checks.append((name, HL.uses_home_line(cfg), want))
checks.append(("refused: said for a scraper's vpn_netns false, nothing for a buyer's or a VPN display's",
               (bool(HL.refused({"scrape_only": True, "vpn_netns": False})), HL.refused(BUYER), HL.refused({})),
               (True, "", "")))

# the command line, as the shell scripts call it
d = tempfile.mkdtemp()


def cli(cfg):
    p = os.path.join(d, "c.json")
    with open(p, "w") as f:
        json.dump(cfg, f)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "home_line.py"), p], capture_output=True, text=True)
    return r.stdout.strip(), bool(r.stderr.strip()), r.returncode


checks.append(("cli: a buyer/seller with vpn_netns false prints home, nothing on stderr", cli(BUYER), ("home", False, 0)))
checks.append(("cli: a scraper with vpn_netns false prints vpn and says why on stderr",
               cli({"scrape_only": True, "vpn_netns": False}), ("vpn", True, 0)))
checks.append(("cli: a scraper with no key prints vpn, quietly", cli({"scrape_only": True}), ("vpn", False, 0)))


# every place that picks the network goes by it, and anything but "home" (an error too) is the VPN
def src(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


sb, nd, so = src("linux/sandbox.sh"), src("linux/new_display.sh"), src("linux/setup_own_display.sh")
checks.append(("sandbox.sh: the VPN choice is home_line.uses_home_line, no direct vpn_netns test left",
               ("home_line.uses_home_line(c)" in sb, "c.get('vpn_netns', True) is False" in sb), (True, False)))
checks.append(("sandbox.sh: a vpn_netns false that isn't followed goes into the display's log",
               'python3 "$MM/home_line.py" "$MM/config.local.json" 2>&1 >/dev/null' in sb, True))
checks.append(("new_display.sh: VPN unless home_line.py says home (its installer download and launcher steps)",
               ('VPN=1; [ -f "$CHECKOUT/config.local.json" ] && [ "$(python3 "$HERE/../home_line.py" '
                '"$CHECKOUT/config.local.json")" = home ] && VPN=0') in nd, True))
checks.append(("setup_own_display.sh: the same", 'VPN=1; [ "$(python3 home_line.py config.local.json)" = home ] && VPN=0' in so, True))
arm, ew = src("account_recover_mac.py"), src("exit_watch.py")
checks.append(("account_recover_mac and exit_watch: home_line.uses_home_line, no direct vpn_netns test left",
               (arm.count("home_line.uses_home_line(_cfg())"), '.get("vpn_netns"' in arm,
                "home_line.uses_home_line(sync_client.load_config())" in ew, '.get("vpn_netns"' in ew), (2, False, True, False)))

# the VPN line of new_display.sh as it runs: home only for a buyer/seller's config, VPN for a scraper's and for no config
line = next(l for l in nd.splitlines() if l.startswith("VPN=1;"))
for name, cfg, want in (("a buyer/seller's config", BUYER, "0"), ("a scraper's with vpn_netns false", {"scrape_only": True,
                         "vpn_netns": False}, "1"), ("no config", None, "1")):
    co = tempfile.mkdtemp()
    if cfg is not None:
        with open(os.path.join(co, "config.local.json"), "w") as f:
            json.dump(cfg, f)
    r = subprocess.run(["bash", "-c", f'HERE={os.path.join(ROOT, "linux")}; CHECKOUT={co}; {line}; echo "$VPN"'],
                       capture_output=True, text=True)
    checks.append((f"new_display.sh's line, run: {name} -> VPN={want}", r.stdout.strip(), want))

for f in ("linux/sandbox.sh", "linux/new_display.sh", "linux/setup_own_display.sh"):
    r = subprocess.run(["bash", "-n", os.path.join(ROOT, f)], capture_output=True, text=True)
    checks.append((f"{f} parses (bash -n)", (r.returncode, r.stderr), (0, "")))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
