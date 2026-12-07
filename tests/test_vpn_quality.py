"""Each VPN exit's quality by IP, and the unreliable ones skipped (owner, 2026-12-04: "can we log quality of vpn by ip
address and record the ones that are unreliable so we skip them. add that as a feature in our database"): vpn_quality's
rule and record, exit_watch noting starts and moves once, the server's table (central_server.put_vpn_exits, vpn_exits),
and linux/vpn_netns.sh's is_bad on the list. Temp folders, no game, no network.

    python tests/test_vpn_quality.py      ends with FAILURES: n
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_vpnq_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import vpn_quality as vq  # noqa: E402

checks = []
vq.STATE_DIR = os.path.join(TMP, "state")
vq.LOCAL, vq.BAD_FILE = os.path.join(vq.STATE_DIR, "vpn_exits.jsonl"), os.path.join(vq.STATE_DIR, "vpn_bad_exits.txt")
vq.SERVER_BAD = os.path.join(vq.STATE_DIR, "server.json")
vq._machine = lambda: "mini-5-8"
sent = []
vq._post = lambda ev: sent.append(ev)

# -- the rule: a drop within SHORT_MIN of the start, in the last BAD_DAYS
now = time.time()
evs = [{"event": "drop", "ip": "1.1.1.1", "at": now - 60, "lived_s": 8 * 60, "why": "moved"},          # young: bad
       {"event": "drop", "ip": "2.2.2.2", "at": now - 60, "lived_s": 231 * 60, "why": "moved"},        # 3 h 51: fine
       {"event": "drop", "ip": "3.3.3.3", "at": now - 8 * 86400, "lived_s": 5 * 60, "why": "moved"},   # a week ago: fine
       {"event": "drop", "ip": "4.4.4.4", "at": now - 60, "lived_s": None, "why": "moved"},            # life unknown
       {"event": "up", "ip": "5.5.5.5", "at": now - 60}]
checks.append(("bad: a drop 8 min after its start; not one after 3 h 51, a week ago, or of unknown life",
               sorted(vq.bad_from(evs)), ["1.1.1.1"]))
s = vq.summary(evs + [{"event": "up", "ip": "1.1.1.1", "at": now - 600, "cc": "CA", "city": "ON"}])
checks.append(("summary: sessions, drops, short ones, longest life", (s["1.1.1.1"]["sessions"], s["1.1.1.1"]["drops"],
               s["1.1.1.1"]["short"], round(s["2.2.2.2"]["longest_min"]), s["1.1.1.1"]["cc"]), (1, 1, 1, 231, "CA")))

# -- the record: a display's start (its sandbox's exit-region.json) noted once, a drop measured from it
home = os.path.join(TMP, "home")
os.makedirs(os.path.join(home, ".config", "maple-sandbox-8"))
real_home = os.environ.get("HOME")
os.environ["HOME"] = home
try:
    rec = {"ip": "174.115.1.2", "country": "CA", "state": "ON", "at": now - 8 * 60, "no_vpn": False}
    json.dump(rec, open(os.path.join(home, ".config", "maple-sandbox-8", "exit-region.json"), "w"))
    a, b = vq.note_up("8"), vq.note_up("8")
    checks.append(("note_up: a start noted once", (a is not None, b), (True, None)))
    d = vq.note_drop("8", "moved", ip="174.115.1.2")
    checks.append(("note_drop: its life from the start (8 min), on the bad list file", (round(d["lived_s"] / 60),
                   open(vq.BAD_FILE).read()), (8, "174.115.1.2\n")))
    checks.append(("... both sent to the server", [e["event"] for e in sent], ["up", "drop"]))
    checks.append(("note_drop: an exit that isn't the display's own (a test's made-up move): not noted",
                   (vq.note_drop("8", "moved", ip="70.31.31.146"), vq.note_drop("5", "moved", ip="70.31.31.146"),
                    len(sent)), (None, None, 2)))

    # -- exit_watch: a move noted once however many looks see it, the start before it
    import exit_watch
    notes = []
    real_up, real_drop, real_refresh = vq.note_up, vq.note_drop, vq.refresh
    vq.note_up = lambda n: notes.append(("up", n))
    vq.note_drop = lambda n, why, ip=None: notes.append(("drop", n, why, ip))
    vq.refresh = lambda timeout=5: notes.append(("refresh",))
    try:
        exit_watch._state.pop("noted", None)
        for drift in (None, ("9.9.9.9", "8.8.8.8"), ("9.9.9.9", "8.8.8.8"), None):
            exit_watch._quality("8", drift)
    finally:
        vq.note_up, vq.note_drop, vq.refresh = real_up, real_drop, real_refresh
    checks.append(("exit_watch: the move noted once (the exit it left), the server's list fetched once",
                   ([n for n in notes if n[0] == "drop"], sum(n[0] == "refresh" for n in notes)),
                   ([("drop", "8", "moved", "9.9.9.9")], 1)))
finally:
    if real_home is not None:
        os.environ["HOME"] = real_home

# -- the server's list merged in
json.dump({"bad": ["7.7.7.7"]}, open(vq.SERVER_BAD, "w"))
checks.append(("BAD_FILE: this PC's and the server's", vq.write_bad_file(), ["174.115.1.2", "7.7.7.7"]))

# -- the server's table
import central_server as cs  # noqa: E402
cs.DB = cs.open_db()
cs.put_vpn_exits({"machine": "mini-5-8", "events": [
    {"event": "up", "ip": "174.115.1.2", "display": ":8", "cc": "CA", "city": "ON"},
    {"event": "drop", "ip": "174.115.1.2", "display": ":8", "lived_s": 480, "why": "moved"},
    {"event": "up", "ip": "144.172.1.2", "display": ":8"},
    {"event": "drop", "ip": "144.172.1.2", "display": ":8", "lived_s": 13860, "why": "moved"},
    {"event": "bogus", "ip": "1.2.3.4"}]})
got = cs.vpn_exits()
by = {e["ip"]: e for e in got["exits"]}
checks.append(("server: each exit's sessions, drops, short drops, longest life; the bogus event left out",
               sorted((ip, e["sessions"], e["drops"], e["short"], e["longest_min"], e["bad"]) for ip, e in by.items()),
               [("144.172.1.2", 1, 1, 0, 231.0, False), ("174.115.1.2", 1, 1, 1, 8.0, True)]))
checks.append(("server: the bad list", [b["ip"] for b in got["bad"]], ["174.115.1.2"]))
try:
    cs.put_vpn_exits({"machine": "x", "events": []})
    checks.append(("server: nothing to keep refused", "kept", "ValueError"))
except ValueError:
    checks.append(("server: nothing to keep refused", "ValueError", "ValueError"))

# -- linux/vpn_netns.sh's is_bad on that file
src = open(os.path.join(ROOT, "linux", "vpn_netns.sh")).read()
fn = next(line for line in src.splitlines() if line.startswith("is_bad()"))
def is_bad(switch):
    return subprocess.run(["bash", "-c", f'BAD_FILE={vq.BAD_FILE}\n{switch}\n{fn}\nfor ip in 174.115.1.2 7.7.7.7 '
                           '174.115.1.20 ""; do is_bad "$ip" && echo y || echo n; done'],
                          capture_output=True, text=True).stdout.split()


checks.append(("vpn_netns.sh is_bad, switched on: listed ones only, whole lines", is_bad("BAD_SKIP=1"), ["y", "y", "n", "n"]))
# (owner, 2026-12-07: "lets remove the unreliable exit list. i think thats stale. just toggle it off")
checks.append(("vpn_netns.sh is_bad as the script has it (BAD_SKIP=0): none passed over",
               is_bad(next(line for line in src.splitlines() if line.startswith("BAD_SKIP="))), ["n", "n", "n", "n"]))

bad = 0
for name, got_, want in checks:
    good = got_ == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got_}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
