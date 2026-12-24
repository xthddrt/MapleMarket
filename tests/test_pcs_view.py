"""The PCs tab (owner, 2026-12-06: "we need much less than we use for pc tab"): who each PC is, a scraper's last room
read, a buyer/seller's state, the sign-in flag (pc_signin_wait from the log lines) and the saved uptime dots. Temp folder, no server."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile  # noqa: E402
TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
import central_server as cs  # noqa: E402
cs.BLOCKED_FIRST = ()   # (the clock's own checks, on displays some of which are blocked by now: tests/test_blocked_displays.py)

checks = []
# an account a PC's log names is kept in pc_accounts.json: still there once that line is gone and the server restarts
import json  # noqa: E402
import sqlite3  # noqa: E402
d = tempfile.mkdtemp()
cs.PC_ACCOUNTS = os.path.join(d, "pc_accounts.json")
json.dump({"old-pc": "a@x.com"}, open(cs.PC_ACCOUNTS, "w"))
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE pc_log (id INTEGER PRIMARY KEY, machine TEXT, at TEXT, line TEXT)")
db.execute("INSERT INTO pc_log VALUES (1, 'new-pc', 'x', '  this display plays the account b@y.com (config google_account)')")
cs._ACCOUNTS[:] = [0, {}]
first = cs.pc_accounts(db)
db.execute("DELETE FROM pc_log")
cs._ACCOUNTS[:] = [0, {}]   # (a restart: the log line gone)
checks.append(("accounts named in a log kept across a restart", (first, cs.pc_accounts(db)),
               ({"old-pc": "a@x.com", "new-pc": "b@y.com"}, {"old-pc": "a@x.com", "new-pc": "b@y.com"})))

# the view and the dots, on a temp server database (central.db's pc_log, ops.db's traders and buy orders)
cs.DB = cs.open_db()
now = datetime.now(timezone.utc)
ts_ = lambda m: (now - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
for machine, mins, line in (("scr-on", 1, "Room 4: 20:00:00"), ("scr-off", 20, "Room 7: 19:40:00"), ("scr-off", 1, "  channel 3: up to 10 tries"),
                            ("buy-a", 1, "=== back to waiting for buy orders"), ("buy-b", 1, "x"), ("buy-c", 1, "x"),
                            ("sign", 1, "ALERT google_verify: Google asks s@gmail.com for its own check: verify on the game's display :7")):
    cs.DB.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, ?, ?)", (machine, ts_(mins), line))
for machine, mins in (("scr-on", 1), ("scr-off", 20)):   # (a scraper's dots: its shop reads, at the time read)
    cs.DB.execute("INSERT INTO scans (scanned_at, machine) VALUES (?, ?)", ((now - timedelta(minutes=mins)).astimezone(
        timezone(timedelta(hours=-6))).isoformat(timespec="seconds"), machine))
for room, mins in ((4, 10), (5, 40)):   # (two rooms scr-on read in the last hour, one 2 h ago: out of its hour)
    cs.DB.execute("INSERT INTO crawls (machine, channel, room, started_at, finished_at, shops_found, finished_all) "
                  "VALUES ('scr-on', 3, ?, ?, ?, 0, 1)", (room, ts_(mins + 1), ts_(mins)))
cs.DB.execute("INSERT INTO crawls (machine, channel, room, started_at, finished_at, shops_found, finished_all) "
              "VALUES ('scr-on', 2, 9, ?, ?, 0, 1)", (ts_(121), ts_(120)))
cs.DB.commit()
o = cs.ops()
o.execute("INSERT INTO channel_claims (machine, channel, claimed_at) VALUES ('scr-on', 3, ?)", (ts_(1),))
for ch, mins in ((3, 50), (5, 30), (6, 10)):   # (the channel line: 3 held by scr-on now, its pass from 1 min ago)
    o.execute("INSERT INTO channel_line (channel, taken_at) VALUES (?, ?)", (ch, ts_(mins)))
for account, machine, store_open in (("A", "buy-a", 0), ("B", "buy-b", 1), ("C", "buy-c", 1)):
    cs.trader_beat({"account": account, "machine": machine, "mesos": 1, "store_open": store_open, "in_game": True})
o.execute("INSERT INTO buy_orders (created_at, channel, room, status, claimed_by) VALUES (?, 1, 1, 'claimed', 'buy-c')", (ts_(1),))
o.execute("INSERT INTO buy_orders (created_at, channel, room, status, claimed_by, result, done_at) VALUES "
          "(?, 1, 1, 'done', 'buy-a', 'bought 1 at 5', ?)", (ts_(30), ts_(25)))
o.commit()
cs._PCS[:] = [0.0, None]
v = {p["machine"]: p for p in cs._pcs_make()["pcs"]}
checks.append(("a scraper with a room read 1 min ago: scraping; one whose last is 20 min old: not scraping",
               (v["scr-on"]["status"], v["scr-off"]["status"]), ("scraping", "off")))
R = cs._PCS[1]["rooms"]
checks.append(("a scraper's channel and its rooms read in the last hour; the most stale channel (the free one the channel "
               "line hands out next) and the median channel, a held one at its pass now (owner, 2026-12-06)",
               (v["scr-on"]["channel"], v["scr-on"]["rooms_1h"], v["scr-off"]["rooms_1h"], R["n"], R["most"], R["most_at"],
                R["median_at"], R["channels"]),
               (3, 2, 0, 3, "channel 5", ts_(30), ts_(10), 3)))
checks.append(("buyer/sellers: waiting in the FM, in its store (and since when), on the way to an order",
               (v["buy-a"]["status"], v["buy-b"]["status"], v["buy-b"]["store_since"] is not None, v["buy-c"]["status"]),
               ("fm", "store", True, "order")))
checks.append(("... the time of its last order bought", v["buy-a"]["order_at"] is not None, True))

# the shifts on the tab (owner, 2026-12-07: "clump and group the scrapers into 2 buckets ... visually i need you to split
# them into 2 on the pc tab as well"; "i want to remove home-1 buyer, and mini-3"; home-2-A and B: "Yes, remove both")
for machine in ("linux", "linux-D", "linux4", "mini-3-5", "linux-home-2", "linux-home-2-B", "linux-home-2-H", "Linux-A",
                "mini-8-8", "mini-4-9"):
    cs.DB.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, ?, 'x')", (machine, ts_(1)))
cs.DB.commit()
cs.trader_beat({"account": "Brahma", "machine": "linux-home-2-H", "mesos": 1, "in_game": True})
cs._PCS[:] = [0.0, None]
off_view = cs._pcs_make()
open(cs.SHIFTS_ON, "w").close()   # (the shifts switched on)
with open(cs.MINI_ROTATION_ON, "w") as f:   # (mini-1 on its 16 h shifts)
    f.write("mini-1\nmini-8\n")
cs._PCS[:] = [0.0, None]
cs.set_trade_schedule({"schedule": "overlap"})
over_view = cs._pcs_make()
cs.set_trade_schedule({"schedule": "solo"})
view = cs._pcs_make()
os.remove(cs.SHIFTS_ON)
os.remove(cs.MINI_ROTATION_ON)
v = {p["machine"]: p for p in view["pcs"]}
checks.append(("each scraper's shift set on its row (none: no set given), the set on now in the view; the four old rows gone",
               (v["linux"]["set"], v["linux-D"]["set"], v["scr-on"]["set"], view["shift"]["set"] == cs.scraper_shift()[0],
                sorted(m for m in ("linux4", "mini-3-5", "linux-home-2", "linux-home-2-B") if m in v)),
               (2, 1, None, True, [])))   # (home-1-B set 2, home-1-D set 1 since the swap of 2026-12-10 22:09 CST)
checks.append(("the Minis' rows (owner, 2026-12-12: \"split scraper logic tracking on pc tab\"): each one's Mini, a Mini on its "
               "16 h shifts its shift on the row and in the view, one not moved yet none; WORK/HOME rows no Mini",
               (v["Linux-A"]["mini"], v["mini-8-8"]["name"], v["mini-8-8"]["mini"], sorted(v["Linux-A"]["rotation"]),
                v["Linux-A"]["rotation"]["slot"], v["mini-8-8"]["rotation"]["slot"], v["mini-4-9"]["mini"],
                v["mini-4-9"]["rotation"], v["mini-4-9"]["set"], v["linux"]["mini"],
                {k: view["rotation"][k] for k in ("hours", "step_h", "on")}),
               ("mini-1", "mini-8.3", "mini-8", ["on", "slot", "until"], 0, 2, "mini-4", None, 1, None,
                {"hours": 16, "step_h": 8, "on": ["mini-1", "mini-8"]})))
checks.append(("the Minis' bands (owner, 2026-12-12: \"so its all one shift banded together\"): a display's 16 h set by "
               "MINI_ROTATIONS, else by its 12 h set (set 1 the first, set 2 the second); WORK/HOME none; the three sets' "
               "clock, two of them on",
               (v["Linux-A"]["slot"], v["mini-8-8"]["slot"], v["mini-4-9"]["slot"], v["linux"]["slot"],
                [sorted(x) for x in view["rotation"]["slots"]], sum(x["on"] for x in view["rotation"]["slots"])),
               (0, 2, 0, None, [["on", "until"]] * 3, 2)))
checks.append(("a buyer/seller's row says when its shift ends, whether it is alone, and its hours of every day (two shifts of 7 h, "
               "12 h apart: owner, 2026-12-20, OWNER_DECISIONS 304); an account in no shift: nothing",
               (sorted(v["linux-home-2-H"]["shift"]), v["buy-a"]["shift"],
                [cs._secs(a, b) / 3600 for a, b in v["linux-home-2-H"]["shift"]["hours"]],
                cs._secs(*(h[0] for h in v["linux-home-2-H"]["shift"]["hours"])) / 3600),
               (["alone", "hours", "on", "stage", "until"], None, [7, 7], 12)))
T = view["trade"]
checks.append(("the buyers' and sellers' heading: 7 h on, 5 h off, one in every 4 h, alone 1 h; the next login within 4 h and "
               "the next logout an hour before it (or the one after); one in and another out; the shifts off: none",
               (T["hours"], T["rest_h"], T["every_h"], T["alone_h"], 0 < cs._secs(view["now"], T["at"]) <= 4 * 3600,
                cs._secs(T["out_at"], T["at"]) in (3600, 3600 - 4 * 3600), {T["in"], T["out"]} < set(cs.TRADE_SHIFTS),
                T["in"] != T["out"], off_view["trade"]), (7, 5, 4, 1, True, True, True, True, None)))
checks.append(("... on the solo schedule, and on the overlap one (OWNER_DECISIONS 327): 8 h on, 4 h off, nobody alone",
               (T["schedule"], [over_view["trade"][k] for k in ("schedule", "hours", "rest_h", "every_h", "alone_h")],
                over_view["trade"]["at"] == over_view["trade"]["out_at"]), ("solo", ["overlap", 8, 4, 4, 0], True)))
o.execute("DELETE FROM traders WHERE account = 'Brahma'")
o.commit()
cs.DB.execute("DELETE FROM pc_log WHERE machine IN ('linux', 'linux-D', 'linux4', 'mini-3-5', 'linux-home-2', 'linux-home-2-B', "
              "'linux-home-2-H', 'Linux-A', 'mini-8-8', 'mini-4-9')")
cs.DB.commit()

# (owner, 2026-12-07: "even when i shut it down it shows green. it really should show grey like everything else if down and
#  some sort of color if no movement for say 5min like in shop"): closed once its beats stop, idle after 5 min with no move
for machine in ("buy-d", "buy-e", "buy-f"):
    cs.DB.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, ?, 'x')", (machine, ts_(1)))
cs.DB.commit()
for account, machine, store_open, setup in (("D", "buy-d", 0, 0), ("E", "buy-e", 1, 0), ("F", "buy-f", 0, 1)):
    cs.trader_beat({"account": account, "machine": machine, "mesos": 1, "store_open": store_open, "store_setup": setup,
                    "in_game": True})
o.execute("UPDATE traders SET moved_at = ? WHERE account IN ('A', 'B', 'D')", (ts_(10),))   # (their last move 10 min ago)
o.execute("UPDATE traders SET at = ? WHERE account = 'E'", (ts_(3),))   # (E: closed 3 min ago, in its store then)
o.execute("INSERT INTO buy_orders (created_at, channel, room, status, claimed_by, result, done_at) VALUES "
          "(?, 1, 1, 'done', 'buy-d', 'not bought: sold before the click', ?)", (ts_(3), ts_(2)))   # (D: a trip 2 min ago)
o.commit()
cs._PCS[:] = [0.0, None]
v = {p["machine"]: p for p in cs._pcs_make()["pcs"]}
checks.append(("no move for 5 min: idle in its store (B), idle in the FM (A, its last trip 25 min ago); a trip 2 min ago is a "
               "move (D); a store being set up (F); one claimed stays on the way (C)",
               [v[m]["status"] for m in ("buy-b", "buy-a", "buy-d", "buy-f", "buy-c")],
               ["store_idle", "fm_idle", "fm", "setup", "order"]))
checks.append(("... closed (no beat for 3 min, over TRADER_LIVE_S): down, no store-up time, when it was last heard",
               (v["buy-e"]["status"], v["buy-e"]["store_since"], v["buy-e"]["beat_at"]), ("down", None, ts_(3))))
checks.append(("... the buyers/sellers stay together, a closed one too (after the sign-in, before the scrapers)",
               [p["machine"] for p in cs._PCS[1]["pcs"]][:7], ["sign", "buy-a", "buy-b", "buy-c", "buy-d", "buy-e", "buy-f"]))
moved = lambda a: o.execute("SELECT moved_at FROM traders WHERE account = ?", (a,)).fetchone()[0]  # noqa: E731
cs.trader_beat({"account": "B", "machine": "buy-b", "mesos": 2, "store_open": 1, "in_game": True})
checks.append(("a beat with the same state (its mesos changed): no move", moved("B"), ts_(10)))
cs.trader_beat({"account": "E", "machine": "buy-e", "mesos": 1, "store_open": 1, "in_game": True})
checks.append(("back after 3 min with no beat (a start): a move", moved("E") > ts_(1), True))
cs.trader_beat({"account": "D", "machine": "buy-d", "mesos": 1, "store_open": 0, "in_game": True, "channel": 7})
checks.append(("another channel: a move", moved("D") > ts_(1), True))
checks.append(("a PC waiting for the owner's sign-in: signin, listed first", (v["sign"]["status"], cs._PCS[1]["pcs"][0]["machine"]),
               ("signin", "sign")))
checks.append(("... no restarts, log lines or shops read any more", {"line", "starts_6h", "visits_1h", "active_24h"} & set(v["scr-on"]), set()))
cs.trader_beat({"account": "B", "machine": "buy-b", "mesos": 1, "store_open": 0, "in_game": True})
checks.append(("its store closed: no store-up time", o.execute("SELECT store_since FROM traders WHERE account = 'B'").fetchone()[0], None))
checks.append(("... and a move", moved("B") > ts_(1), True))
n = cs.pc_dots_update(force=True)
spans = cs.pc_dot_spans(cs._ops_ro())
checks.append(("dots: a scraper's shop reads and a buyer/seller's lines; a scraper's log lines not",
               ("scr-on" in spans, "buy-a" in spans, sorted(s[1] - s[0] for s in spans.get("scr-off", []))), (True, True, [300])))
before = o.execute("SELECT count(*) FROM pc_dots").fetchone()[0]
cs.pc_dots_update(force=True)
checks.append(("... updated again with nothing new: the same dots (only the lines since the last update are read)",
               o.execute("SELECT count(*) FROM pc_dots").fetchone()[0], before))
checks.append(("... not again within 3 hours unless asked", cs.pc_dots_update(), 0))
cs._DOTS_AT[0] = 0.0
o.execute("INSERT INTO pc_dots VALUES ('old', 1)")   # (a slot from 1970: past the 3 days)
o.commit()
cs.pc_dots_update(force=True)
checks.append(("... dots older than 3 days dropped", o.execute("SELECT count(*) FROM pc_dots WHERE machine = 'old'").fetchone()[0], 0))
checks.append(("dot spans: touching slots joined", cs.pc_dot_spans(type("D", (), {"execute": lambda self, q: type("R", (), {
    "fetchall": lambda self: [("m", 10), ("m", 11), ("m", 13)]})()})()), {"m": [[3000, 3600], [3900, 4200]]}))

# under the game's maintenance (pc_maintenance, below): in the view
GREYED = "  account fix: the game is under maintenance (the launcher says so): trying again at :10 or :40"
POPUP = ("=== the game is down for maintenance (its popup: 'The game world is down for maintenance'): closed; trying again "
         "every 30 min while it lasts")
on, rest = ("linux-home-2-G", "linux-home-2-F") if cs.scraper_shift()[0] == 1 else ("linux-home-2-F", "linux-home-2-G")
for machine, mins in (("mnt", 20), ("mnt-old", 90), (on, 20), (rest, 20)):
    cs.DB.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, ?, ?)", (machine, ts_(mins), GREYED))
cs.DB.execute("INSERT INTO pc_log (machine, at, line) VALUES ('buy-a', ?, ?)", (ts_(0), GREYED))
cs.DB.commit()
cs._PCS[:] = [0.0, None]
v = {p["machine"]: p for p in cs._pcs_make()["pcs"]}
checks.append(("the view: under maintenance, a buyer/seller too, with when it was seen; not one whose shift is over, nor a "
               "line older than the rounds",
               ([v[m]["status"] for m in ("mnt", on, "buy-a", "mnt-old", rest)], v["mnt"]["maint_at"], v[rest]["maint_at"]),
               (["maint", "maint", "maint", "off", "off"], ts_(20), None)))

# the first build after a start: one, whoever asks meanwhile waits for it (2026-12-05: 28 at once after a deploy)
import threading  # noqa: E402
import time  # noqa: E402
made = []


def slow_make():
    made.append(1)
    time.sleep(0.3)
    cs._PCS[:] = [time.time(), {"pcs": []}]


cs._pcs_make, cs._PCS[:] = slow_make, [0.0, None]
ts = [threading.Thread(target=cs.pcs_view) for _ in range(5)]
[t.start() for t in ts]
[t.join() for t in ts]
checks.append(("five pages at a cold start: one build, all answered from it", (len(made), cs.pcs_view()), (1, {"pcs": []})))

# a PC waiting for the owner's sign-in (central_server.pc_signin_wait; owner, 2026-11-29: "have it in the pc tab log that
# need manual sign in. instead of just green live"): from its log lines, the address masked
sdb = sqlite3.connect(":memory:")
sdb.execute("CREATE TABLE pc_log (id INTEGER PRIMARY KEY, machine TEXT, at TEXT, line TEXT)")


def slog(machine, *lines):
    for line in lines:
        sdb.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, '2026-11-30T03:00:00Z', ?)", (machine, line))


slog("a", "Room 3: 20:19:02", "=== new VPN exit for x@gmail.com: waiting for the owner to sign in",
     "ALERT new_vpn_exit: x@gmail.com is on a new VPN exit (99.240.1.2): sign in on the game's display :5",
     "  account fix: opening the Nexon launcher", "  account fix: Continue with Google",
     "  account fix: the account x@gmail.com: the page asks for something only the owner can give ('verify it'): stopped, "
     "nothing typed; waiting for the owner (99.240.1.2)")
slog("f", "=== new VPN exit for f@gmail.com: waiting for the owner to sign in",
     "ALERT new_vpn_exit: f@gmail.com is on a new VPN exit (70.55.1.2): sign in on the game's display :6",
     "  account fix: opening the Nexon launcher", "  account fix: Continue with Google")
slog("b", "=== new VPN exit for y@gmail.com: waiting for the owner to sign in", "  account fix: the account y@gmail.com",
     "  account fix: signed in on the new exit (the launcher shows PLAY)", "  account fix: PLAY")
slog("c", "  account fix: the account z@gmail.com",
     "  account fix: Google asks for the account's address again (Email or phone): the owner enters it; waiting")
slog("d", "Room 5: 20:00:00", "Room 6: 20:00:10")
slog("e", "ALERT google_verify: Google asks e@gmail.com for its own check: verify on the game's display :7",
     "Started 2026-11-29 21:00:00 (by the keeper: runner not running)")
w = cs.pc_signin_wait(sdb, "a", 0)
checks.append(("sign-in: a new VPN exit, Google's check handed to the owner: waits, the line masked",
               (w is not None, w and "99.240.x.x" in w[1], w and "@gmail" not in w[1]), (True, True, True)))
checks.append(("... signed in by itself and PLAY: no wait", cs.pc_signin_wait(sdb, "b", 0), None))
checks.append(("a new VPN exit, the runner still trying by itself (not handed over yet): no wait",
               cs.pc_signin_wait(sdb, "f", 0), None))
checks.append(("Google's address page left to the owner: waits", cs.pc_signin_wait(sdb, "c", 0) is not None, True))
checks.append(("only rooms: no wait", cs.pc_signin_wait(sdb, "d", 0), None))
checks.append(("a wait, then a new run of the runner: no wait", cs.pc_signin_wait(sdb, "e", 0), None))
checks.append(("a wait older than the window (since_id past it): no wait", cs.pc_signin_wait(sdb, "a", 10 ** 6), None))
# Nexon's emailed code, 3 in a row: the runner stops and waits, "code" (blue) on the tab (owner, 2026-12-24)
CODE3 = ("ALERT nexon_code: Nexon emailed a sign-in code to k@gmail.com, 3 times in a row: stopped, nothing pressed; enter the "
         "code on the game's display :7 (Verify Your Account); waiting for the owner")
slog("k", "  account fix: Nexon emailed a sign-in code to k@gmail.com (2 of 3 in a row before it stops)", CODE3)
slog("k2", CODE3, "  account fix: Nexon's code entered: going on", "  account fix: PLAY")
slog("k3", "  account fix: Nexon emailed a sign-in code to k@gmail.com (1 of 3 in a row before it stops)")
w = cs.pc_signin_wait(sdb, "k", 0, cs.CODE_WAIT)
checks.append(("Nexon's code the 3rd time in a row: a code wait, the account masked; the 1st alone: none; entered and PLAY: none",
               (w is not None, w and "@gmail" not in w[1], cs.pc_signin_wait(sdb, "k3", 0, cs.CODE_WAIT),
                cs.pc_signin_wait(sdb, "k2", 0, cs.CODE_WAIT)), (True, True, None, None)))

# the game's maintenance (central_server.pc_maintenance; owner, 2026-12-17: "on the pc website it will tell you that it is
# undermaintenance for the information line"): from the runner's own lines, gone once it's back in the game
slog("m1", "Room 3: 07:01:02", POPUP, GREYED)
slog("m8", "Room 3: 07:01:02", POPUP, "  login: not in the game (try 1 of 5); trying again in 30 s")
slog("m2", "Started 2026-12-17 08:00:20 (by the shift)",
     "  account fix: the game is under maintenance (the launcher says so): trying again at :10 or :40")
slog("m3", POPUP, "=== login: not in the game after 5 login tries in a row (the game is down for maintenance): waiting 30 min, "
     "then trying again", "  login: back in the game (12:10:14)")
slog("m4", POPUP, GREYED, "Started 2026-12-17 08:00:20 (by the keeper: runner not running)")
slog("m6", POPUP, "=== login: not in the game (the game is down for maintenance): trying again at 21:10, then at every :10 and "
     ":40 while it lasts", "ALERT login_waiting: X: not in the game (the game is down for maintenance): trying again at 21:10, "
     "then at every :10 and :40 while it lasts")
slog("m7", "=== login: not in the game after 5 login tries in a row (the game is down for maintenance): waiting 30 min, then "
     "trying again")
slog("m5", "  [14/23] skipped, read before: 'last chance before maintenance' (channel 18, seller 1, shop 2; read 03:41:35)",
     "=== login: not in the game after 5 login tries in a row (no maintenance seen): waiting 5 min, then trying again")
checks.append(("maintenance: the launcher's words seen; back in the game: gone; a new run of the runner: still; "
               "a shop's title, a login that just failed, or the game's popup alone (a banned IP or a bad connection too): none",
               [cs.pc_maintenance(sdb, m, 0) is not None for m in ("m1", "m2", "m3", "m4", "m5", "m8")],
               [True, True, False, True, False, False]))
checks.append(("... its next try: the :10 its line names (the PC's own hour), trying now, or 30 min on by an older runner's",
               [cs.pc_maintenance(sdb, m, 0)[1] for m in ("m6", "m1", "m7")],
               ["2026-11-30T03:10:00Z", None, "2026-11-30T03:30:00Z"]))
checks.append(("... a line sent just after its minute passed, and over the hour", [cs._maint_next(a, f"trying again at {b}")
               for a, b in (("2026-12-17T13:39:58Z", "07:40"), ("2026-12-17T13:40:05Z", "08:10"), ("2026-12-17T13:41:00Z", "8:10"),
                            ("2026-12-17T13:10:03Z", "07:40"))],
               ["2026-12-17T13:40:00Z", "2026-12-17T14:10:00Z", "2026-12-17T14:10:00Z", "2026-12-17T13:40:00Z"]))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
