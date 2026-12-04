"""Where a display's VPN exit really is, asked of the exit itself (owner, 2026-11-22: "fix the region and time zone to follow the live exit").

The sandbox's zone, Wine's country and the cookie cleaner's region used to come from the newest line of `vpn_netns.sh history`: the
IP and city mystvpn SAYS it has. That is not the address the internet sees (2026-11-22: mm6 said Ottawa 174.115.x.x, Nexon's analytics and
Cloudflare saw 38.135.x.x, and the line didn't change for 19 hours), so the zone agreed with the real exit only by luck.

    python3 linux/sandbox_exit.py N STATE_DIR PREFIX     prints "ZONE CC;STATE" of the live exit; status 1 and a message when it can't

At every sandbox start (linux/sandbox.sh, after the VPN check, before any browser or the game): from inside the namespace mm<N>, as this
user, the path pasta's traffic takes (kill switch: only through the tunnel), two lookups:
  the exit IP     https://1.1.1.1/cdn-cgi/trace  (`ip=`, `loc=`: 1.1.1.1 is the namespace's DNS server already; vpn_netns.sh status uses it)
  the region      https://geolocation.onetrust.com/cookieconsentpub/v1/geo/location  ({country, state} by the request's IP: the answer
                  the launcher's own page asks for and stores, `jsonFeed({...});`); its country must equal trace's `loc`.
The zone and Wine's country come from that region (linux/sandbox_identity.py), STATE/exit-region.json gets {ip, country, state, region,
zone} for the cookie cleaner and the audit (`exit`, `cookies`). Region lookup down but the exit IP read and the same as the recorded one:
the recorded region is used. Anything else (no IP, or a new IP and no region): no start. Never UTC, never the history line.
No new sudo: the same `sudo -n ip netns exec mm<N> setpriv ...` that linux/sandbox.sh starts pasta with.
"""
import ipaddress
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox_identity as si  # noqa: E402

TRACE = "https://1.1.1.1/cdn-cgi/trace"
GEO = "https://geolocation.onetrust.com/cookieconsentpub/v1/geo/location"


class Unavailable(Exception):
    """A lookup that gave no usable answer."""


class Refused(Exception):
    """The exit can't be determined: the sandbox must not start."""


def fetch(n, url):
    """The body of url, asked from inside mm<n> as this user (what pasta can reach); Unavailable on any failure."""
    cmd = ["sudo", "-n", "ip", "netns", "exec", f"mm{n}", "setpriv", "--reuid", str(os.getuid()), "--regid", str(os.getgid()),
           "--clear-groups", "curl", "-sS", "--fail", "--max-time", "5", "--retry", "2", "--retry-delay", "1", "--retry-all-errors", url]
    # (5 s a try: a live exit answers 1.1.1.1 in well under 1 s, and two of TCP's resends (1 s, 3 s) still fit on a lossy
    #  gateway; at 10 s a dead tunnel held every sandbox start 32 s before it was connected again, mini-8 :5 2026-12-04
    #  16:45:05-16:45:35, owner: "speed it up to the max of what time it takes")
    if os.environ.get("MM_NO_VPN"):   # (a display with "vpn_netns": false: its pasta is in this PC's own network)
        cmd = cmd[cmd.index("curl"):]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unavailable(f"{url.split('/')[2]}: {e}")
    if r.returncode:
        raise Unavailable(f"{url.split('/')[2]}: {r.stderr.strip()[-200:] or 'status ' + str(r.returncode)}")
    return r.stdout


def parse_trace(text):
    """(ip, country) of Cloudflare's trace answer."""
    kv = dict(ln.split("=", 1) for ln in text.splitlines() if "=" in ln)
    try:
        return str(ipaddress.ip_address(kv["ip"].strip())), kv.get("loc", "").strip().upper()
    except (KeyError, ValueError):
        raise Unavailable("no exit IP in the trace answer")


def parse_geo(text):
    """(country, state) of OneTrust's answer: JSON, or wrapped as jsonFeed({...});"""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        j = json.loads(m.group())
        cc, st = str(j["country"]).upper(), str(j.get("state") or "").upper()
    except (AttributeError, KeyError, ValueError):
        raise Unavailable("no country in the geolocation answer")
    if not re.fullmatch(r"[A-Z]{2}", cc):
        raise Unavailable(f"country {cc!r} in the geolocation answer")
    return cc, st


def probe(n, get=fetch):
    """The live exit of display n: {ip, country, state}; country and state None, and `why` set, when only the region lookup failed.
    Unavailable when the exit IP can't be read."""
    ip, loc = parse_trace(get(n, TRACE))
    try:
        cc, st = parse_geo(get(n, GEO))
        if loc and loc != cc:
            raise Unavailable(f"the lookups disagree on the country ({loc} / {cc})")
        return {"ip": ip, "country": cc, "state": st}
    except Unavailable as e:
        return {"ip": ip, "country": None, "state": None, "why": str(e)}


def resolve(n, old, get=fetch):
    """The exit to start under: the live one, or the recorded one when only the region lookup failed and the IP is the recorded one's."""
    try:
        p = probe(n, get)
    except Unavailable as e:
        raise Refused(f"the live exit IP of mm{n} can't be read ({e}); the sandbox's time zone and country can't follow an exit that isn't known")
    if p["country"] is not None:
        return {**p, "source": "live"}
    if old and old.get("ip") == p["ip"] and old.get("country") and old.get("state") is not None:
        return {"ip": p["ip"], "country": old["country"], "state": old["state"], "source": f"recorded (region lookup failed: {p['why']}; same exit IP)"}
    raise Refused(f"the live exit's region of mm{n} can't be read ({p['why']}) and its IP is not the recorded one's "
                  f"({'none recorded' if not old or not old.get('ip') else 'recorded ' + mask(old['ip'])}, now {mask(p['ip'])})")


def mask(ip):
    """The first two parts of an address, for messages and logs."""
    return ".".join(ip.split(".")[:2] + ["x", "x"]) if "." in ip else ip.split(":")[0] + ":x"


def main(argv, get=fetch):
    n, state, prefix = argv
    path = os.path.join(state, "exit-region.json")
    try:
        old = json.load(open(path))
    except (OSError, ValueError):
        old = None
    try:
        e = resolve(n, old, get)
        zone = si.region(state, prefix, e["country"], e["state"])
    except (Refused, ValueError) as ex:
        print(f"sandbox_exit.py: {ex}", file=sys.stderr)
        return 1
    region = f"{e['country']};{e['state']}"
    with open(path + ".tmp", "w") as f:
        json.dump({**(old or {}), "ip": e["ip"], "country": e["country"], "state": e["state"], "region": region, "zone": zone,
                   "source": e["source"], "at": int(time.time()), "no_vpn": bool(os.environ.get("MM_NO_VPN"))}, f)
    os.replace(path + ".tmp", path)
    print(f"sandbox_exit.py: exit of mm{n} is {mask(e['ip'])} {region}, zone {zone} ({e['source']})", file=sys.stderr)
    print(zone, region)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: sandbox_exit.py N STATE_DIR PREFIX")
    sys.exit(main(sys.argv[1:]))
