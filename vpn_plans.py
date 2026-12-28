"""Which Mysterium plan each VPN tunnel of this PC is signed in to, for the PCs tab (owner, 2026-12-10). The plans' names, limits
and split over the PCs: central_server.VPN_PLAN_DEFAULTS, VPN_BUDGET.

A tunnel's sign-in (/root/mystvpn-mm<N>/mystvpn/credentials/access_token, root's) names its Mysterium account only by an id
(the token's `sub`; mystvpn has no call that gives the e-mail). Its plan is that id's fingerprint: the first 8 hex digits of
its SHA-256, the same on every PC for one account, never the token. The PCs tab names each fingerprint once (the owner,
POST /api/vpn/plan_name) and counts its lines: a signed-in tunnel holds one, connected or not.

    python3 vpn_plans.py report            this PC's tunnels to the server (POST /api/vpn/plans); linux/sandbox.sh at each start,
                                           linux/shift_follow.sh after a look that stopped or started a display.
                                           Its config: this checkout's, else the first display's (~/MapleMarket-<N>)
    python3 vpn_plans.py fingerprint FILE  a sign-in's plan fingerprint (linux/vpn_netns.sh plans, as root)
"""
import base64
import glob
import hashlib
import json
import os
import re
import socket
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def fingerprint(token):
    """The plan fingerprint of a mystvpn access token (a JWT): sha256 of its `sub`, 8 hex digits; None when it isn't one."""
    parts = (token or "").strip().split(".")
    if len(parts) != 3:
        return None
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError:
        return None
    sub = claims.get("sub") if isinstance(claims, dict) else None
    return hashlib.sha256(str(sub).encode()).hexdigest()[:8] if sub else None


def parse(lines):
    """`vpn_netns.sh plans` lines ("mm7 0326ac65 1"; "-" signed out, "?" a sign-in whose token isn't readable) as
    [{ns, plan, connected}]."""
    out = []
    for line in lines.splitlines():
        f = line.split()
        if len(f) == 3 and re.fullmatch(r"mm\d{1,2}", f[0]) and re.fullmatch(r"[0-9a-f]{8}|-|\?", f[1]) and f[2] in "01":
            out.append({"ns": f[0], "plan": f[1], "connected": f[2] == "1"})
    return out


def _configs(home):
    """(N, its config) of each display's checkout on this PC (~/MapleMarket-<N>/config.local.json) that can be read."""
    for path in sorted(glob.glob(os.path.join(home or os.path.expanduser("~"), "MapleMarket-*", "config.local.json"))):
        m = re.fullmatch(r"MapleMarket-(\d{1,2})", os.path.basename(os.path.dirname(path)))
        if not m:   # (MapleMarket-sales-backup-20261205: no display's)
            continue
        try:
            c = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        yield m.group(1), c


def machines(home=None):
    """{"mm<N>": machine name} of this PC's displays: tunnel mm<N> is display :N's."""
    return {f"mm{n}": c["machine"] for n, c in _configs(home) if c.get("machine")}


def own_line(home=None):
    """Machine names of this PC's displays on its own line, no VPN (home_line.py: a buyer/seller, or a scraper the owner
    allowed)."""
    import home_line
    return [c["machine"] for _, c in _configs(home) if c.get("machine") and home_line.uses_home_line(c)]


def read_tunnels():
    """This PC's tunnels from `sudo -n linux/vpn_netns.sh plans`: this checkout's copy, else the PC's own (~/MapleMarket),
    whichever this PC's sudo allows (as linux/sandbox.sh)."""
    for script in (os.path.join(ROOT, "linux", "vpn_netns.sh"),
                   os.path.join(os.environ.get("MM_MAIN") or os.path.expanduser("~/MapleMarket"), "linux", "vpn_netns.sh")):
        if not os.access(script, os.X_OK):
            continue
        r = subprocess.run(["sudo", "-n", script, "plans"], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return parse(r.stdout)
    raise SystemExit("vpn_plans.py: `sudo -n linux/vpn_netns.sh plans` refused or failed")


def report():
    import sync_client   # (here: `fingerprint` runs as root, from vpn_netns.sh, and needs nothing else)
    cfg = None
    for path in [sync_client.CONFIG] + sorted(glob.glob(os.path.expanduser("~/MapleMarket-*/config.local.json"))):
        try:   # (the PC's own checkout's config has no machine on some PCs: a display's, then)
            c = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if all(c.get(k) for k in ("machine", "server", "token")):
            cfg = c
            break
    if cfg is None:
        raise SystemExit("vpn_plans.py: no config.local.json here or in ~/MapleMarket-<N> with machine, server and token")
    names = machines()
    tunnels = [dict(t, machine=names.get(t["ns"])) for t in read_tunnels()]
    body = {"host": socket.gethostname(), "machine": cfg["machine"], "tunnels": tunnels, "own_line": own_line()}
    print(sync_client.post(cfg, "/api/vpn/plans", body, timeout=15))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "fingerprint":
        try:
            print(fingerprint(open(sys.argv[2]).read()) or "?")
        except OSError:
            print("-")
    elif len(sys.argv) == 2 and sys.argv[1] == "report":
        report()
    else:
        sys.exit(__doc__)
