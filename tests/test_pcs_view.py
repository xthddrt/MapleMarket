"""The PCs tab (owner, 2026-12-06: "we need much less than we use for pc tab"): who each PC is, a scraper's last room
read, a buyer/seller's state, the sign-in flag and the saved uptime dots. Temp folder, no server."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile  # noqa: E402
TMP = tempfile.mkdtemp()
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
import central_server as cs  # noqa: E402

checks = [
    ("the buyers' names (owner, 2026-12-05), listed first by their -buyer; work-1.2.1 and mini-6.1-buyer off the tab",
     ([cs.PC_NAMES[m] for m in ("linux4", "linux-home-2-D", "linux-home-2-E")],
      {"mini-6-1-buyer"} <= cs.PCS_RETIRED and "richard-linux-5" not in cs.PCS_RETIRED
      and cs.PC_NAMES["richard-linux-5"] == "work-1.1"),
     (["home-1.1-buyer", "home-2.1-buyer", "home-2.2-buyer"], True)),
]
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
checks.append(("a PC waiting for the owner's sign-in: signin, listed first", (v["sign"]["status"], cs._PCS[1]["pcs"][0]["machine"]),
               ("signin", "sign")))
checks.append(("... no restarts, log lines or shops read any more", {"line", "starts_6h", "visits_1h", "active_24h"} & set(v["scr-on"]), set()))
cs.trader_beat({"account": "B", "machine": "buy-b", "mesos": 1, "store_open": 0, "in_game": True})
checks.append(("its store closed: no store-up time", o.execute("SELECT store_since FROM traders WHERE account = 'B'").fetchone()[0], None))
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

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
