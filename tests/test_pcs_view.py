"""The PCs tab's rules (central_server.pc_status, channel_staleness; owner, 2026-11-28). No server, no database."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARKET_ROOT", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "central"))
import central_server as cs  # noqa: E402

N = "2026-11-28T10:00:00Z"
now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
all_rooms = [(ch, r, "2026-11-28T11:50:00Z") for ch in range(1, 41) for r in range(1, 21)]
checks = [
    ("a line 90 s ago: live", cs.pc_status("2026-11-28T09:58:30Z", "Room 4", N), "live"),
    ("10 min ago: quiet", cs.pc_status("2026-11-28T09:50:00Z", "Room 4", N), "quiet"),
    ("30 min ago: down", cs.pc_status("2026-11-28T09:30:00Z", "Room 4", N), "down"),
    ("the buyer waiting in its store 30 min: live",
     cs.pc_status("2026-11-28T09:30:00Z", "=== our store stands: waiting for buy orders in it", N), "live"),
    ("... a sale from its store 30 min ago: live", cs.pc_status("2026-11-28T09:30:00Z", "our store sold 1 x Claw", N), "live"),
    ("... but 90 min: down", cs.pc_status("2026-11-28T08:30:00Z", "our store sold 1 x Claw", N), "down"),
    ("every room 10 min ago: the stalest and the median 10 min",
     cs.channel_staleness(all_rooms, now, now - timedelta(days=1)),
     {"worst_channel": 1, "worst_at": "2026-11-28T11:50:00Z", "median_at": "2026-11-28T11:50:00Z"}),
    ("one room of ch 13 3 h ago, left behind (an older visit of another room doesn't count): ch 13, 09:00",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (13, 2)] + [(13, 2, "2026-11-28T09:00:00-00:00"),
                                                                         (7, 3, "2026-11-28T10:00:00Z")],
                          now, now - timedelta(days=1))["worst_at"], "2026-11-28T09:00:00Z"),
    ("a room not visited in the window: as old as the window",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (5, 20)], now, now - timedelta(days=1))[
         "worst_channel"], 5),
    # (the buyer's Active: the share of the time at work, owner 2026-11-30)
    ("the buyer: store set up 11:00-11:02, waiting, an order 11:30 (store closed, trip, back 11:31:30), its store set up "
     "again until 11:33: 2 + 1.5 + 1.5 = 5 min at work",
     cs.pc_busy_s([(now - timedelta(minutes=60), "=== no buy order waiting: our store"),
                   (now - timedelta(minutes=59), "  space in room 6: 18 stores"),
                   (now - timedelta(minutes=58), "=== our store stands: waiting for buy orders in it"),
                   (now - timedelta(minutes=45), "our store sold 1 x Claw"),
                   (now - timedelta(minutes=30), "=== a buy order: our store closed first"),
                   (now - timedelta(minutes=29, seconds=45), "=== buy order trip, 11:30:15: channel 3 room 5"),
                   (now - timedelta(minutes=28, seconds=30), "=== back to waiting for buy orders"),
                   (now - timedelta(minutes=28, seconds=30), "=== no buy order waiting: our store"),
                   (now - timedelta(minutes=27), "=== our store stands: waiting for buy orders in it")],
                  now - timedelta(hours=12), now) / 60, 5.0),
    ("... a trip whose log stops (the runner gone): 3 min of it",
     cs.pc_busy_s([(now - timedelta(minutes=60), "=== buy order trip, 11:00:00: channel 3 room 5")],
                  now - timedelta(hours=12), now) / 60, 3.0),
    ("... only what is inside the window",
     cs.pc_busy_s([(now - timedelta(minutes=62), "=== no buy order waiting: our store"),
                   (now - timedelta(minutes=58), "=== our store stands: waiting for buy orders in it")],
                  now - timedelta(minutes=60), now) / 60, 1.0),
    # (the scrapers' rule, channel_age.age; owner, 2026-11-29: "most stale channel displayed on pc should reconcile with
    #  how our channel staleness is chosen for most stale for next scraper")
    ("one room of ch 9 10 min behind the rest (under 20 min): not the channel's age, which stays 11:50",
     cs.channel_staleness([v for v in all_rooms if v[:2] != (9, 4)] + [(9, 4, "2026-11-28T11:40:00Z")],
                          now, now - timedelta(days=1))["worst_at"], "2026-11-28T11:50:00Z"),
    ("three rooms of ch 22 at 10:00, 10:10 and 10:20: its 3rd-stalest, 10:20",
     cs.channel_staleness([v for v in all_rooms if v[0] != 22 or v[1] > 3] +
                          [(22, 1, "2026-11-28T10:00:00Z"), (22, 2, "2026-11-28T10:10:00Z"), (22, 3, "2026-11-28T10:20:00Z")],
                          now, now - timedelta(days=1)), {"worst_channel": 22, "worst_at": "2026-11-28T10:20:00Z",
                                                          "median_at": "2026-11-28T11:50:00Z"}),
    # (the uptime grid's spans, owner 2026-12-02: lines 10 min apart join, a 40-min gap splits, FINISHED ends a run)
    ("uptime: 10:00 and 10:10 join, 10:50 after a 40-min gap starts again; 3 min after the last",
     cs.uptime_spans({600: False, 610: False, 650: False}, 10**6), [[36000, 36780], [39000, 39180]]),
    ("... a FINISHED line at 10:10 ends the run there (a minute), 10:20 starts again",
     cs.uptime_spans({600: False, 610: True, 620: False}, 10**6), [[36000, 36660], [37200, 37380]]),
    ("... not past now", cs.uptime_spans({600: False}, 36060), [[36000, 36060]]),
    ("restarts by cause (owner, 2026-12-05): the keeper's VPN, GPU, stuck and gone; a person's start none",
     [cs.restart_cause(f"Started 2026-12-05 05:33:13 (by the keeper: {w})") for w in (
         "the VPN exit has reached nothing for 3 looks and the runner hasn't restarted for it",
         "the VPN exit moved (1.2.x.x -> 3.4.x.x) and the runner hasn't restarted for it",
         "Xwayland :5 (pid 12) had a GPU hang and draws only black",
         "no room read for 21 min, the runner busy at something else (its log moving)", "crawl log x quiet for 41 min",
         "runner not running", "something new")]
     + [cs.restart_cause("Started 2026-12-05 06:11:38 (by the owner: restart on b43193e)"), cs.restart_cause("Started 2026-12-05 06:11:38")],
     ["VPN drop", "VPN drop", "GPU hang", "stuck", "stuck", "runner gone", "other", None, None]),
    ("the buyers' names (owner, 2026-12-05), listed first by their -buyer; work-1.2.1 and mini-6.1-buyer off the tab",
     ([cs.PC_NAMES[m] for m in ("linux4", "linux-home-2-D", "linux-home-2-E")],
      {"richard-linux-5", "mini-6-1-buyer"} <= cs.PCS_RETIRED),
     (["home-1.1-buyer", "home-2.1-buyer", "home-2.2-buyer"], True)),
]
# an account a PC's log names is kept in pc_accounts.json: still there once that line is gone and the server restarts
import json  # noqa: E402
import sqlite3  # noqa: E402
import tempfile  # noqa: E402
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

# the Buyers tab's data: made once, then served at once and made again in the background when BUYERS_FRESH_S old
built = []


def make_buyers(hours):
    built.append(hours)
    cs._BUYERS[hours] = [time.time(), {"n": len(built)}]
    return cs._BUYERS[hours][1]


cs._buyers_make, cs._BUYERS = make_buyers, {}
first = cs.buyers_view(1.0)
again = cs.buyers_view(1.0)
cs._BUYERS[1.0][0] -= cs.BUYERS_FRESH_S + 1
stale = cs.buyers_view(1.0)
time.sleep(0.2)
checks.append(("the Buyers data: made once, the same copy at once, an old one served while it's made again",
               (first, again, stale, built, cs._BUYERS[1.0][1]), ({"n": 1}, {"n": 1}, {"n": 1}, [1.0, 1.0], {"n": 2})))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
