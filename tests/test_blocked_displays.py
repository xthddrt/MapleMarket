"""A display whose account Nexon blocked leaves the turns for the PCs tab's Blocked list by itself (owner, 2026-12-22: "see if you can
automate if a display is blocked that it automatically updates the server and removes it"): central_server.blocked_displays,
heard from the runner's log line or its PC's turn timer; it rests for good, so the display working beside it keeps its VPN
sign-in or gets the blocked one's. Temp folder, no game, no network but this PC's own.
Run: python tests/test_blocked_displays.py      ends with FAILURES: n"""
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_blocked_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["INGEST_TOKEN"] = "t0ken"
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402

checks = []
cs.DB = cs.open_db()
cs.READY.set()
run = lambda ms, now=None: {m: d["run"] for m, d in cs.shift_plan(ms, now)["displays"].items()}   # noqa: E731
EVE = datetime(2026, 12, 23, 2, 5, tzinfo=timezone.utc)      # 20:05 CST: slots 0 and 2 on
NIGHT = datetime(2026, 12, 23, 10, 5, tzinfo=timezone.utc)   # 04:05 CST: slots 0 and 1 on

checks.append(("the turns switched off: nobody is told to rest", run(["mini-3-6", "mini-3-7"]), {"mini-3-6": None, "mini-3-7": None}))
open(cs.SCRAPER_SHIFTS_ON, "w").close()
with open(cs.MINI_ROTATION_ON, "w") as f:
    f.write("\n".join(cs.MINI_ROTATIONS))
checks.append(("20:00: the blocked mini-3.1, 9 and 10.3 don't take their turn", run(["mini-3-6", "mini-9-5", "mini-10-10"], EVE),
               {"mini-3-6": False, "mini-9-5": False, "mini-10-10": False}))
checks.append(("04:00: the ones working beside them do", run(["mini-3-7", "mini-9-6", "mini-10-6"], NIGHT),
               {"mini-3-7": True, "mini-9-6": True, "mini-10-6": True}))
checks.append(("20:00: mini-1's turn (slot 0) with :13 (slot 2) beside it, :12 (slot 1) rests; mini-2 has its turn, its finished one rests",
               run(["Linux-A", "mini-1-12", "mini-1-13", "linux-B-6", "mini-2-14"], EVE),
               {"Linux-A": True, "mini-1-12": False, "mini-1-13": True, "linux-B-6": True, "mini-2-14": False}))
checks.append(("mini-1's :9 and :11, deleted 2026-12-25 (no longer in its rotation): left alone, no turn",
               run(["mini-1-9", "mini-1-11"], EVE), {"mini-1-9": None, "mini-1-11": None}))
checks.append(("one off the list the owner is signing in on: left alone, not stopped", run(["mini-2-15"], EVE), {"mini-2-15": None}))
cs.blocked_displays()["linux-D"] = "2026-12-23T00:00:00Z"   # (marked in memory only: the list below stays as it was)
checks.append(("a 12 h set's too (home-1-D)", run(["linux-D", "linux-F"], EVE), {"linux-D": False, "linux-F": True}))
cs.blocked_displays().pop("linux-D")

# ---- heard from the runner's last log lines
name = lambda: {p["machine"] for p in cs._pcs_make()["pcs"]}   # noqa: E731
cs.DB.execute("INSERT INTO scans (scanned_at, seller, channel, room, machine) VALUES ('2026-12-18T10:00:00-06:00', 's', 1, 1, 'mini-4-9'), "
              "('2026-12-17T19:13:24-06:00', 's', 1, 1, 'mini-4-9'), ('2026-12-01T00:00:00Z', 's', 1, 1, 'mini-4-10')")
cs.DB.commit()
cs.post_pclog({"machine": "mini-4-9", "lines": ["Room 5: 20 shops", "Done: 20 of 20"]})
cs.post_pclog({"machine": "mini-4-10", "lines": ["Room 6: 20 shops"]})
checks.append(("both on the tab", {"mini-4-9", "mini-4-10"} <= name(), True))
cs.post_pclog({"machine": "mini-4-9", "lines": ["  note: Nexon blocked this display's account for a time"]})
checks.append(("another line about a block changes nothing", "mini-4-9" in cs.blocked_displays(), False))
cs.post_pclog({"machine": "mini-4-9", "lines": ["ALERT account_blocked", "=== Nexon blocked this display's account permanently at "
                                               "2026-12-22 21:00:00 (logs/account_blocked.json): no more logins"]})
view = cs._pcs_make()
checks.append(("its block: off the tab at once, the other stays", ({p["machine"] for p in view["pcs"]} & {"mini-4-9", "mini-4-10"}), {"mini-4-10"}))
checks.append(("...at the head of the Blocked list: its PC, its name, when", (view["blocked"][0]["pc"], view["blocked"][0]["name"], view["blocked"][0]["at"][:4]),
               ("mini-4", "mini-4.2", str(datetime.now(timezone.utc).year))))
cs.blocked_fill()
row = next(b for b in cs._pcs_make()["blocked"] if b["name"] == "mini-4.2")
checks.append(("...and when it first ran: its first shop read", row["first_at"], "2026-12-18T01:13:24Z"))
checks.append(("one with no shop read of its own: not known, and not looked for again",
               ([b["first_at"] for b in cs._pcs_make()["blocked"] if b["name"] == "mini-9"],
                cs.ops().execute("SELECT COUNT(*) FROM blocked_displays WHERE first_at IS NULL").fetchone()[0]), ([None], 0)))
checks.append(("...and no more turns", run(["mini-4-9"], EVE), {"mini-4-9": False}))
checks.append(("a buyer/seller isn't taken off", (cs.note_blocked("linux-home-2-D"), "linux-home-2-D" in cs.blocked_displays()), (False, False)))

# ---- heard from a PC's turn timer, and kept over a restart
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(q):
    r = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/api/shift?{q}", headers={"Authorization": "Bearer t0ken"})
    return json.loads(urllib.request.urlopen(r, timeout=20).read())["displays"]


ask("machines=mini-6-2,mini-6")
checks.append(("an older timer, saying nothing of blocks: nothing changes", ("mini-6-2" in cs.blocked_displays(), "mini-3-6" in cs.blocked_displays()), (False, True)))
d = ask("machines=mini-6-2,mini-6&blocked=mini-6-2,mini-8-6&clean=mini-6")
checks.append(("the timer's word: blocked, resting in the same answer; not for a display it doesn't have",
               (d["mini-6-2"]["run"], "mini-6-2" in cs.blocked_displays(), "mini-8-6" in cs.blocked_displays()), (False, True, False)))
cs._BLOCKED["m"] = None
checks.append(("read again from the database (a deploy)", {"mini-6-2", "mini-4-9", "mini-3-6"} <= set(cs.blocked_displays()), True))
ask("machines=mini-6-2&blocked=&clean=mini-6-2")
cs._BLOCKED["m"] = None
checks.append(("its mark gone (another account on it): back in its turns, also after a restart", "mini-6-2" in cs.blocked_displays(), False))
srv.shutdown()

checks.append(("...its line on the list kept", [(b["name"], bool(b["back_at"])) for b in cs._pcs_make()["blocked"] if b["name"] == "mini-6.1"], [("mini-6.1", True)]))
sh = open(os.path.join(ROOT, "linux", "shift_follow.sh"), encoding="utf-8").read()
checks.append(("the timer sends both lists", bool(re.search(r'"blocked": ",".join\(blocked\), "clean": ",".join\(clean\)', sh)), True))
html = open(os.path.join(ROOT, "review", "pcs.html"), encoding="utf-8").read()
checks.append(("the page has the list, at its foot", (html.count('id="blocked"'), html.index('id="blocked"') > html.index('id="rows"')), (1, True)))

checks.append(("...closed until it is clicked", bool(re.search(r'<details class="card" id="blocked" hidden><summary>', html)), True))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in bad:
    print(f"FAIL {n}: got {got!r}, want {want!r}")
print(f"{len(checks)} checks, FAILURES: {len(bad)}")
sys.stdout.flush()
os._exit(1 if bad else 0)
