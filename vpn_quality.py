"""Each VPN exit's record, by its IP: when a display started under it and when it dropped (moved by itself, or reached
nothing) and how long it had lived; an exit that dropped young is unreliable and linux/vpn_netns.sh's connect passes it
over (owner, 2026-12-04: "can we log quality of vpn by ip address and record the ones that are unreliable so we skip
them. add that as a feature in our database").

Mini-5 :8 that day: Quebec 184.144.x.x lived 2 h 20 min and Montreal 144.172.x.x 3 h 51 min, then from 15:35 four
exits in a row dropped within 5-12 min (70.26, 96.20, 174.115, ...), each a game restart and a new sign-in.

Kept twice:
- on this PC, LOCAL (one JSON line an event, every display's), and from it BAD_FILE: the unreliable IPs, one a line, the
  file linux/vpn_netns.sh (root, through sudo) reads in its connect;
- in the server's database (POST /api/vpn/exits, table vpn_exit_log), so every PC learns of an exit any PC found bad
  (GET /api/vpn/exits: each IP's sessions, drops, and the bad list; merged into BAD_FILE by refresh()).

Unreliable (bad_from): within BAD_DAYS, a drop at most SHORT_MIN after it started. An exit's later good life doesn't
clear it: Mysterium has thousands of exits, and a node that moved once moved again (login.py, 2026-11-29: 4 times a day).

    python vpn_quality.py            this PC's record: each exit, its sessions and drops, and which are skipped
    python vpn_quality.py refresh    the server's bad list merged into BAD_FILE
"""
import json
import os
import sys
import threading
import time

SHORT_MIN = 30       # a drop this soon after the exit's start: unreliable
BAD_DAYS = 7         # ... skipped for this long after that drop
STATE_DIR = os.path.expanduser("~/.local/state/maplemarket")
LOCAL = os.path.join(STATE_DIR, "vpn_exits.jsonl")
BAD_FILE = os.path.join(STATE_DIR, "vpn_bad_exits.txt")   # (linux/vpn_netns.sh: the same path, under SUDO_USER's home)
SERVER_BAD = os.path.join(STATE_DIR, "vpn_bad_exits_server.json")   # the server's list, as last fetched
# Every exit any display had, on this PC (LOCAL) or any PC (the server's list, its last 30 days), one a line: a new
# display's connect takes none of them (linux/vpn_netns.sh, with every other tunnel's own history on this PC; owner,
# 2026-12-05: "make sure you choose a new vpn ip address when you make a new wayland sandbox vs the other ones or deleted
# ones")
USED_FILE = os.path.join(STATE_DIR, "vpn_used_exits.txt")
_lock = threading.Lock()


def _machine():
    try:
        import sync_client
        return sync_client.load_config().get("machine")
    except (Exception, SystemExit):   # noqa: BLE001
        return None


def _events():
    try:
        with open(LOCAL, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def bad_from(events, now=None, short_min=SHORT_MIN, bad_days=BAD_DAYS):
    """{ip: why} of the unreliable exits among events [{event, ip, at, lived_s, why}]: a drop within short_min of the
    start, in the last bad_days."""
    now = time.time() if now is None else now
    bad = {}
    for e in events:
        if e.get("event") != "drop" or not e.get("ip") or e.get("lived_s") is None:
            continue
        if e["lived_s"] <= short_min * 60 and now - float(e.get("at") or 0) <= bad_days * 86400:
            bad[e["ip"]] = f"{e.get('why') or 'dropped'} after {e['lived_s'] / 60:.0f} min"
    return bad


def summary(events):
    """{ip: {sessions, drops, short, longest_min, last_at, cc, city}} of events."""
    out = {}
    for e in events:
        ip = e.get("ip")
        if not ip:
            continue
        s = out.setdefault(ip, {"sessions": 0, "drops": 0, "short": 0, "longest_min": None, "last_at": 0,
                                "cc": None, "city": None})
        s["last_at"] = max(s["last_at"], float(e.get("at") or 0))
        s["cc"], s["city"] = e.get("cc") or s["cc"], e.get("city") or s["city"]
        if e.get("event") == "up":
            s["sessions"] += 1
        elif e.get("event") == "drop":
            s["drops"] += 1
            if e.get("lived_s") is not None:
                m = e["lived_s"] / 60
                s["short"] += m <= SHORT_MIN
                s["longest_min"] = m if s["longest_min"] is None else max(s["longest_min"], m)
    return out


def _server_list(key):
    try:
        with open(SERVER_BAD, encoding="utf-8") as f:
            return list(json.load(f).get(key) or [])
    except (OSError, ValueError, AttributeError):
        return []


def _server_bad():
    return _server_list("bad")


def _write_lines(path, ips):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("".join(ip + "\n" for ip in ips))
    os.replace(tmp, path)
    return ips


def write_bad_file(events=None):
    """BAD_FILE from this PC's record and the server's last list (and USED_FILE with it). The IPs written."""
    events = _events() if events is None else events
    write_used_file(events)
    return _write_lines(BAD_FILE, sorted(set(bad_from(events)) | set(_server_bad())))


def write_used_file(events=None):
    """USED_FILE: every exit in this PC's record and the server's last list of exits. The IPs written."""
    events = _events() if events is None else events
    return _write_lines(USED_FILE, sorted({e["ip"] for e in events if e.get("ip")} | set(_server_list("used"))))


def _post(ev):
    try:
        import sync_client
        if not sync_client.configured():
            return
        cfg = sync_client.load_config()
        sync_client.post(cfg, "/api/vpn/exits", {"machine": cfg.get("machine"), "events": [ev]}, timeout=10)
    except Exception:   # noqa: BLE001  (an older server, or none: this PC's record still has it)
        pass


def note(event, ip, display=None, lived_s=None, why=None, cc=None, city=None, at=None, started=None, send=True,
         wait=False):
    """One event of the exit ip ("up": a display started under it; "drop": it moved by itself or reached nothing,
    lived_s after its start): this PC's record, BAD_FILE again, and the server (in the background; wait: for a test)."""
    if not ip:
        return None
    ev = {"event": event, "ip": ip, "at": time.time() if at is None else at, "display": display,
          "lived_s": None if lived_s is None else round(float(lived_s)), "why": why, "cc": cc, "city": city,
          "machine": _machine(), "started": started}
    with _lock:
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(LOCAL, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev) + "\n")
            write_bad_file()
        except OSError:
            pass
    if send:
        t = threading.Thread(target=_post, args=(ev,), daemon=True)
        t.start()
        if wait:
            t.join()
    return ev


def _record(n):
    try:
        with open(os.path.expanduser(f"~/.config/maple-sandbox-{n}/exit-region.json"), encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return None if rec.get("no_vpn") or not rec.get("ip") else rec


def note_up(n):
    """The exit display :n's sandbox started under (linux/sandbox_exit.py's record), noted once a start."""
    rec = _record(n)
    if not rec:
        return None
    if any(e.get("event") == "up" and e.get("ip") == rec["ip"] and e.get("started") == rec.get("at")
           for e in _events()[-200:]):
        return None
    return note("up", rec["ip"], f":{n}", cc=rec.get("country"), city=rec.get("state"), started=rec.get("at"))


def note_drop(n, why, ip=None):
    """Display :n's exit dropped (why: "moved" or "reached nothing"): its life from the sandbox's start under it."""
    rec = _record(n)
    if not rec or (ip and ip != rec["ip"]):
        # (only the exit the display's sandbox started under: a test's made-up move, 70.31.x.x on :5 from
        #  tests/test_exit_drift_restart.py, was written into this PC's record, 2026-12-04 16:38)
        return None
    ip, started = rec["ip"], rec.get("at")
    lived = time.time() - float(started) if started else None
    return note("drop", ip, f":{n}", lived_s=lived, why=why, cc=rec.get("country"), city=rec.get("state"))


def refresh(timeout=5):
    """The server's bad list (GET /api/vpn/exits) kept in SERVER_BAD and merged into BAD_FILE. The IPs in BAD_FILE, or
    None when the server didn't answer (BAD_FILE as it was)."""
    try:
        import sync_client
        got = sync_client.get(sync_client.load_config(), "/api/vpn/exits", timeout=timeout)
    except (Exception, SystemExit):   # noqa: BLE001
        return None
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(SERVER_BAD, "w", encoding="utf-8") as f:
        json.dump({"bad": [b["ip"] if isinstance(b, dict) else b for b in got.get("bad") or []],
                   "used": [e["ip"] for e in got.get("exits") or [] if isinstance(e, dict) and e.get("ip")],
                   "at": time.time()}, f)
    return write_bad_file()


def main(argv):
    if argv[:1] == ["refresh"]:
        got = refresh()
        print("the server didn't answer" if got is None else f"{len(got)} exits skipped: {BAD_FILE}; "
              f"{len(write_used_file())} exits had by a display: {USED_FILE}")
        return 0
    evs = _events()
    bad = bad_from(evs)
    for ip, s in sorted(summary(evs).items(), key=lambda kv: -kv[1]["last_at"]):
        longest = "-" if s["longest_min"] is None else f"{s['longest_min']:.0f} min"
        print(f"{ip:15}  {s['cc'] or '':2} {s['city'] or '':3}  started {s['sessions']}, dropped {s['drops']} "
              f"({s['short']} within {SHORT_MIN} min), longest known life {longest}"
              + (f"   SKIPPED: {bad[ip]}" if ip in bad else ""))
    print(f"{len(write_bad_file(evs))} exits skipped ({BAD_FILE})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
