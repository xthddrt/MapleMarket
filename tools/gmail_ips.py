"""The VPN exits the owner makes Gmail accounts on, and the Gmail each one made (owner, 2026-12-11: "for my gmail creation
efforts, i might want to make a few. can you please track which ip address i am using so i know if i run into a problem
with that ip address we won't try it again"; "in the record it can also show which email i made on which ip address for
my references").

    tools/gmail_ips.py now N [--note TEXT]          an attempt on display :N's tunnel mmN: its exit IP as the internet sees
                                                    it (sudo -n linux/vpn_netns.sh status N), noted with the time. Exit 3 when
                                                    Google had a problem on it before: another exit first
    tools/gmail_ips.py made EMAIL [--ip IP]         the Gmail made on the newest attempt's exit (or on IP)
    tools/gmail_ips.py bad [--ip IP] [--note TEXT]  Google had a problem on that exit (the newest attempt's, or IP): never
                                                    again. linux/vpn_netns.sh connect passes it over on every tunnel here
    tools/gmail_ips.py list                         the record: each exit, when, where, the Gmails made on it, problems
    tools/gmail_ips.py anywhere N on|off            mmN may take an exit in any country (on), or only linux/vpn_netns.sh's
                                                    VPN_COUNTRIES again (off: before the display's game signs in; owner,
                                                    2026-12-11: "choose a less popular residential vpn address ip. like it
                                                    can be anywhere in the world")

Private, never in the repo (it names the owner's accounts): the record ~/.local/state/maplemarket/gmail_ips.jsonl (one
line an event, oldest first), the list connect reads ~/.local/state/maplemarket/gmail_bad_ips.txt (one IP a line), and
the owner's readable copy logs/gmail_ips.txt of the main checkout (git-ignored), written again after each change.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.expanduser("~/.local/state/maplemarket")
RECORD = os.path.join(STATE, "gmail_ips.jsonl")
BAD = os.path.join(STATE, "gmail_bad_ips.txt")   # (as linux/vpn_netns.sh's GMAIL_BAD_FILE)
READABLE = os.path.expanduser("~/MapleMarket/logs/gmail_ips.txt")


def anywhere_file(n):
    return os.path.join(STATE, f"gmail_anywhere_mm{n}")   # (as linux/vpn_netns.sh's GMAIL_ANYWHERE)


def events():
    if not os.path.exists(RECORD):
        return []
    with open(RECORD) as f:
        return [json.loads(line) for line in f if line.strip()]


def add(event):
    os.makedirs(STATE, exist_ok=True)
    event = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), **event}
    with open(RECORD, "a") as f:
        f.write(json.dumps(event) + "\n")
    return event


def exits(evs):
    """{ip: {"first", "last", "displays", "place", "gmails", "problems"}} in order of first use."""
    out = {}
    for e in evs:
        x = out.setdefault(e["ip"], {"first": e["at"], "last": e["at"], "displays": [], "place": "", "gmails": [],
                                     "problems": []})
        x["last"] = e["at"]
        if e.get("display") and e["display"] not in x["displays"]:
            x["displays"].append(e["display"])
        if e.get("place"):
            x["place"] = e["place"]
        if e["event"] == "made" and e.get("email") and e["email"] not in x["gmails"]:
            x["gmails"].append(e["email"])
        if e["event"] == "bad":
            x["problems"].append((e["at"], e.get("note") or ""))
    return out


def write_bad(evs):
    ips = sorted({e["ip"] for e in evs if e["event"] == "bad"} | {e["myst_ip"] for e in evs if e["event"] == "bad" and e.get("myst_ip")})
    os.makedirs(STATE, exist_ok=True)
    tmp = BAD + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(ip + "\n" for ip in ips)
    os.replace(tmp, BAD)


def table(evs):
    lines = ["Gmail exits (tools/gmail_ips.py), oldest first", ""]
    for ip, x in exits(evs).items():
        state = "PROBLEM: never again" if x["problems"] else "ok"
        lines.append(f"{ip}  {x['place'] or '?'}  :{',:'.join(map(str, x['displays'])) or '?'}  "
                     f"first {x['first'][:16].replace('T', ' ')}  {state}")
        lines.append("    Gmail made: " + (", ".join(x["gmails"]) or "none"))
        for at, note in x["problems"]:
            lines.append(f"    problem {at[:16].replace('T', ' ')}: {note or '(no note)'}")
    return "\n".join(lines) + "\n"


def write_readable(evs):
    if os.path.isdir(os.path.dirname(READABLE)):
        with open(READABLE, "w") as f:
            f.write(table(evs))


def exit_of(n):
    """(ip as the internet sees it, the ip mystvpn says, "CC city") of tunnel mmN."""
    r = subprocess.run(["sudo", "-n", os.path.join(HERE, "linux", "vpn_netns.sh"), "status", str(n)],
                       capture_output=True, text=True, timeout=60)
    text = r.stdout + r.stderr
    seen = re.search(r"seen from inside[^:]*:\s*ip=(\S+)", text)
    if not seen:
        sys.exit(f"no exit IP for mm{n} (is its tunnel up? sudo -n allowed here? a Claude session runs this through "
                 f"systemd-run --user --pipe):\n{text.strip()[-400:]}")
    myst = re.search(r"^IP address:\s*(\S+)", text, re.M)
    cc = re.search(r"^Country:\s*(\S+)", text, re.M)
    city = re.search(r"^City:\s*(\S+)", text, re.M)
    return seen.group(1), myst.group(1) if myst else "", " ".join(m.group(1) for m in (cc, city) if m)


def newest_ip(evs):
    tries = [e for e in evs if e["event"] == "try"]
    if not tries:
        sys.exit("no attempt noted yet: tools/gmail_ips.py now N first, or --ip IP")
    return tries[-1]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("now"); a.add_argument("display", type=int); a.add_argument("--note", default="")
    a = sub.add_parser("made"); a.add_argument("email"); a.add_argument("--ip")
    a = sub.add_parser("bad"); a.add_argument("--ip"); a.add_argument("--note", default="")
    sub.add_parser("list")
    a = sub.add_parser("anywhere"); a.add_argument("display", type=int); a.add_argument("switch", choices=("on", "off"))
    args = p.parse_args(argv)
    evs = events()

    if args.cmd == "now":
        ip, myst_ip, place = exit_of(args.display)
        before = exits(evs).get(ip)
        add({"event": "try", "display": args.display, "ip": ip, "myst_ip": myst_ip, "place": place, "note": args.note})
        evs = events()
        write_readable(evs)
        print(f"mm{args.display}: exit {ip} ({place}), noted as a Gmail attempt")
        if before and before["gmails"]:
            print(f"  Gmails made on it before: {', '.join(before['gmails'])}")
        if before and before["problems"]:
            print(f"  Google had a problem on it ({before['problems'][-1][0][:16]}: {before['problems'][-1][1]}): "
                  f"another exit first")
            return 3
        return 0

    if args.cmd in ("made", "bad"):
        last = newest_ip(evs) if not args.ip else None
        ip = args.ip or last["ip"]
        known = next((e for e in reversed(evs) if e["ip"] == ip and e["event"] == "try"), None)
        base = {"display": (known or {}).get("display"), "ip": ip, "myst_ip": (known or {}).get("myst_ip", ""),
                "place": (known or {}).get("place", "")}
        if args.cmd == "made":
            add({"event": "made", **base, "email": args.email.strip()})
            print(f"{ip}: Gmail {args.email.strip()} made on it")
        else:
            add({"event": "bad", **base, "note": args.note})
            print(f"{ip}: Google had a problem on it: never again (linux/vpn_netns.sh connect passes it over)")
        evs = events()
        write_bad(evs)
        write_readable(evs)
        return 0

    if args.cmd == "anywhere":
        f = anywhere_file(args.display)
        if args.switch == "on":
            os.makedirs(STATE, exist_ok=True)
            open(f, "a").close()
            print(f"mm{args.display}: any country (a connect names it: sudo linux/vpn_netns.sh connect {args.display} CC city)")
        else:
            if os.path.exists(f):
                os.remove(f)
            print(f"mm{args.display}: only VPN_COUNTRIES again (a tunnel up elsewhere is connected again at the sandbox's start)")
        return 0

    sys.stdout.write(table(evs) if evs else "no Gmail attempt noted yet\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
