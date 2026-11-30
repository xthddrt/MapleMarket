"""Channel claims (room_mover --next oldest; owner, 2026-10-11: two PCs must never scrape one channel at once): the
central server hands each PC the stalest channel no other PC holds (claim_channel, one request at a time), and the
mover uses the server's answer, falling back to its own pick when the server can't answer. Temp folder, no game, no
network beyond 127.0.0.1. Prints each case and ends with "FAILURES: n"."""
import json, os, sys, tempfile, threading, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_claims_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402

checks = []
cs.DB = cs.open_db()
claim = lambda m, cands: cs.claim_channel({"machine": m, "candidates": cands})["channel"]

order = [7, 3, 12, 1]   # stalest first, the same for every PC (they see the same coverage)
a = claim("desk1", order)
b = claim("desk2", order)
c = claim("mac", order)
checks.append(("three PCs asking with the same stalest-first list: three different channels, the stalest first",
               (a, b, c), (7, 3, 12)))
checks.append(("desk1 done with 7 asks for its next (7 not listed: swept this pass): 1 (3 and 12 are held)",
               claim("desk1", [3, 12, 1, 5]), 1))
checks.append(("...so its old channel is free again for another PC", claim("mac", [7, 5]), 7))
# many PCs at the same moment, in threads: never the same channel twice
results = []
lock = threading.Lock()
def ask(m):
    ch = claim(m, list(range(1, 19)))
    with lock:
        results.append(ch)
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().commit()
ts = [threading.Thread(target=ask, args=(f"pc{i}",)) for i in range(12)]
for t in ts: t.start()
for t in ts: t.join()
checks.append(("12 PCs asking at the same moment: 12 different channels", (len(results), len(set(results))), (12, 12)))
# a claim older than CLAIM_S no longer holds
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().commit()
claim("desk1", [4])
cs.ops().execute("UPDATE channel_claims SET claimed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-31 minutes')"); cs.ops().commit()
checks.append(("a claim older than 30 min (a PC that stopped) no longer holds its channel", claim("desk2", [4, 5]), 4))
# a PC asking for the same channel again and again without crawling it (linux-B, 2026-11-27: its game wouldn't change
# channel; it asked for channel 33 every 40 s for 5 h and each renewal kept the claim young): held CLAIM_IDLE_S from its
# first claim, then free for the others; one that crawled there since keeps it; another channel starts the clock again
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().commit()
claim("stuck", [33])
cs.ops().execute("UPDATE channel_claims SET first_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-9 minutes')"); cs.ops().commit()
renewed = claim("stuck", [33])
first = cs.ops().execute("SELECT first_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-8 minutes') FROM channel_claims").fetchone()[0]
checks.append(("the same channel asked for again: still its claim, its first time kept", (renewed, first), (33, 1)))
checks.append(("...9 min after its first claim with no crawl there: another PC gets it", claim("desk1", [33, 5]), 33))
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().commit()
claim("busy", [34])
cs.ops().execute("UPDATE channel_claims SET first_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-9 minutes')"); cs.ops().commit()
cur = cs.DB.execute("INSERT INTO crawls (started_at, channel, room, shops_found) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-5 minutes'), 34, 1, 3)")
cs.DB.execute("INSERT INTO origin (machine, tbl, local_id, central_id) VALUES ('busy', 'crawls', 99, ?)", (cur.lastrowid,)); cs.DB.commit()
cs.ACTIVE_S, active_s = 60, cs.ACTIVE_S   # (the crawl alone no longer makes it taken: the claim decides)
checks.append(("...one that crawled there since its first claim keeps it", claim("desk1", [34, 5]), 5))
# (owner, 2026-11-29: "channel 17 at 65min how come nobody is scraping that next": linux2 crawled channel 17 once after
#  claiming it, then its game was lost, and the claim held 30 min): the crawl must be recent, not merely since the claim
cs.DB.execute("UPDATE crawls SET started_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-9 minutes')")
cs.ops().execute("UPDATE channel_claims SET first_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 minutes') WHERE machine = 'busy'")
cs.DB.commit(); cs.ops().commit()
checks.append(("...but one whose last crawl there is 9 min old (stuck since): another PC gets it", claim("desk2", [34, 5]), 34))
cs.ACTIVE_S = active_s
claim("busy", [35])
moved = cs.ops().execute("SELECT channel, first_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 minutes') FROM channel_claims "
                         "WHERE machine = 'busy'").fetchone()
checks.append(("...and a claim of another channel starts its clock again", tuple(moved), (35, 1)))
cs.DB.execute("DELETE FROM crawls"); cs.DB.execute("DELETE FROM origin"); cs.DB.commit()
# a room crawl started in a channel by another PC (a PC on older code, or desk2's buy trip) makes it taken
cs.ops().execute("DELETE FROM channel_claims"); cs.ops().commit()
cur = cs.DB.execute("INSERT INTO crawls (started_at, channel, room, shops_found) VALUES (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), 9, 3, 10)")
cs.DB.execute("INSERT INTO origin (machine, tbl, local_id, central_id) VALUES ('mac', 'crawls', 1, ?)", (cur.lastrowid,)); cs.DB.commit()
checks.append(("a channel another PC started a room crawl in 1 min ago: taken", claim("desk1", [9, 10]), 10))
checks.append(("...but not for that PC itself", claim("mac", [9, 10]), 9))
checks.append(("every candidate taken: None", claim("desk2", [9, 10]), None))
try:
    claim("", [1]); refused = False
except ValueError:
    refused = True
checks.append(("a claim without its machine is refused", refused, True))

# /api/coverage shows each PC's claim as active (PCs on older code skip it too); /api/channels/claim over HTTP
from http.server import ThreadingHTTPServer
cs.TOKEN = "t0ken"
srv = ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
hdr = {"Authorization": "Bearer t0ken", "Content-Type": "application/json"}
r = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/channels/claim", data=json.dumps(
    {"machine": "desk1", "candidates": [9, 10, 11]}).encode(), headers=hdr, method="POST")).read())
checks.append(("over HTTP with the token: desk1 gets 11 (9 crawled by mac, 10 claimed by desk1 before... now its own)",
               r["channel"] in (10, 11), True))
cov = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/coverage", headers=hdr)).read())
checks.append(("coverage lists the claims as active", {(a_[0], a_[1]) for a_ in cov["active"]} >= {(r["channel"], "desk1"), (9, "mac")}, True))
try:
    urllib.request.urlopen(urllib.request.Request(base + "/api/channels/claim", data=b"{}", method="POST")); code = 200
except urllib.error.HTTPError as e:
    code = e.code
checks.append(("a claim without the token: refused", code, 401))
srv.shutdown()

# the mover: uses the server's channel; falls back to its own pick (logged) when the server can't answer
import room_mover as rm   # noqa: E402
# A channel is as stale as its 3rd-stalest room (owner, 2026-10-14: "a channel is stale if it has 3 or more rooms that
# are stale"); a room is fresh after a crawl that read 75% of its shops
import sqlite3  # noqa: E402
import sync_client  # noqa: E402
own = sqlite3.connect(":memory:")
own.execute("CREATE TABLE crawls (channel, room, started_at, finished_at, shops_found, shops_logged, channel_confirmed, "
            "finished_all)")
T = lambda h, m=0: f"2026-10-14T{h:02d}:{m:02d}:00Z"
rows = [(1, r, T(10), T(10), 20, 20, 1) for r in (1, 2, 3, 4)] + [(1, 5, T(2), T(2), 20, 20, 1)]   # ch1: one stale room
rows += [(2, r, T(10), T(10), 20, 20, 1) for r in (1, 2)] + [(2, r, T(6, m), T(6, m), 20, 20, 1) for r, m in ((3, 0), (4, 5), (5, 10))]
rows += [(4, r, T(10), T(10), 20, 20, 1) for r in (1, 2, 3, 4)] + [(4, 5, T(9, 30), T(9, 30), 20, 20, 1)]   # ch4: one room 30 min behind
rows += [(3, r, T(10), T(10), 20, 15, 1) for r in (1, 2, 3, 4, 5)]   # ch3: 15 of 20 shops read (75%): fresh
# ch5: rooms 1-4 at 10:00, room 5's last read 03:00, then an empty visit cut short at 10:00 (0 shops seen, not complete):
# not a read, the room stays 03:00 (channel 20 room 15, 2026-11-29)
rows += [(5, r, T(10), T(10), 20, 20, 1) for r in (1, 2, 3, 4)] + [(5, 5, T(3), T(3), 20, 20, 1)]
own.executemany("INSERT INTO crawls (channel, room, started_at, finished_at, shops_found, shops_logged, channel_confirmed) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
own.execute("INSERT INTO crawls VALUES (5, 5, ?, ?, 0, 0, 1, 0)", (T(10), T(10)))
saved_conf = sync_client.configured
sync_client.configured = lambda: False
ages = rm.channel_ages([1, 2, 3, 4, 5], [1, 2, 3, 4, 5], db=own, log=lambda *a: None)
sync_client.configured = saved_conf
jd = lambda h, m=0: rm._jd(T(h, m))
checks.append(("channel ages: ch1 one room 8 h behind the rest -> that room's (02:00; owner 2026-10-16 'A': a room left "
               "behind ages the channel); ch2 three stale within 20 min of each other -> its 3rd-stalest, 06:10; ch3 75% "
               "read: fresh; ch4 one room 30 min behind -> that room's, 09:30 (LAGGING_ROOM_S 20 min, owner 2026-11-28); ch5 an "
               "empty visit cut short isn't a read -> 03:00",
               {c: round(a[0], 4) for c, a in ages.items()},
               {1: round(jd(2), 4), 2: round(jd(6, 10), 4), 3: round(jd(10), 4), 4: round(jd(9, 30), 4),
                5: round(jd(3), 4)}))
checks.append(("...ch1's and ch4's passes skip the rooms as fresh as their 3rd-stalest (only the room behind); ch2/ch3 no window",
               (1 in rm.LAGGING, 2 in rm.LAGGING, 3 in rm.LAGGING, 4 in rm.LAGGING), (True, False, False, True)))
saved = (sync_client.configured, sync_client.load_config, sync_client.post)
calls = []
def slow_once(cfg, path, body, timeout=None):   # (the server made the claim but answered too late, then answers)
    calls.append(body["candidates"])
    if len(calls) == 1:
        raise TimeoutError("The read operation timed out")
    return {"channel": 32}
sync_client.configured, sync_client.load_config, sync_client.post = (lambda: True), (lambda: {"machine": "linux2"}), slow_once
checks.append(("a claim timed out is asked again (the server had made it: 32), the same candidates",
               (rm.claim_channel([3, 32, 5]), calls), ((32, None), [[3, 32, 5], [3, 32, 5]])))
sync_client.post = lambda *a, **k: (_ for _ in ()).throw(TimeoutError("timed out"))
checks.append(("...twice timed out: unclaimed, with why", rm.claim_channel([3]), (None, "TimeoutError: timed out")))
sync_client.configured, sync_client.load_config, sync_client.post = saved
rm.channel_ages =lambda channels, rooms, db=None, log=print: {1: (100.0, False), 2: (50.0, False), 3: (10.0, False)}
logs = []
rm.claim_channel = lambda order: (2, None) if order[:1] == [3] else (None, "?")
checks.append(("the mover takes the server's channel (2, though 3 is stalest: 3 is another PC's)",
               rm.pick_oldest([1, 2, 3], [1], log=logs.append), 2))
rm.claim_channel = lambda order: (None, "URLError: down")
checks.append(("the server can't answer: the mover's own pick, one of the stalest at random, with a warning",
               (rm.pick_oldest([1, 2, 3], [1], log=logs.append) in (1, 2, 3), "NOT claimed" in logs[-1]), (True, True)))
import channel  # noqa: E402
saved = (channel.change_channel, rm.to_entrance)
went = []
channel.change_channel, rm.to_entrance = (lambda hwnd, ch: went.append(ch) or True), (lambda hwnd: True)
for first in ((None, "TimeoutError: timed out"), None):   # (the background pick's failed claim, or the loop's own)
    for _ in range(100):
        got = rm.enter_stalest(0, list(range(1, 41)), log=lambda *a: None, first_claim=first)
channel.change_channel, rm.to_entrance = saved
checks.append(("enter_stalest unclaimed: goes to one of the 5 stalest at random, each of them over 200 tries",
               (sorted(set(went)), got[0] == went[-1]), ([1, 2, 3, 4, 5], True)))
picks = {rm.unclaimed_order(list(range(1, 41)))[0] for _ in range(300)}
checks.append(("...over 300 such picks of 40 channels: each of the 5 stalest, never a later one (2026-11-24: two PCs "
               "whose claims failed or one that failed both took the stalest)", sorted(picks), [1, 2, 3, 4, 5]))
checks.append(("...the rest of the order kept", rm.unclaimed_order(list(range(1, 41)))[5:], list(range(6, 41))))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
