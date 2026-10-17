"""Who was doing what, when (owner, 2026-10-17: "a central database where it accurately tracks what period of time
there was 1 scraper, 2 or 3 ... same with shop"): central_server's activity table, from heartbeats (accounts) and scan
uploads (machines); a break longer than the gap ends a stretch (no guessing); activity_view's timeline gives each
stretch of time its scrapers and shops; a late scan inside a stretch adds nothing; the backfill from the scans, the shop
list's history and the swaps. Offline, on temporary databases.

    python tests/test_activity.py      ends with FAILURES: n
"""
import os
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


tmp = tempfile.mkdtemp()
cs.MONEY_DB_PATH = os.path.join(tmp, "money.db")
db = cs.open_money_db()
T = lambda hm: f"2026-10-17T{hm}:00Z"

# heartbeats: AMWF scraping 10:00-10:30, a 10-min break (stopped), scraping again 10:40-11:00
for m in range(0, 31, 1):
    cs.record_activity(db, "AMWF", "account", "desk2", "scraping", None, T(f"10:{m:02d}"), "beat", 180)
for m in range(40, 60, 1):
    cs.record_activity(db, "AMWF", "account", "desk2", "scraping", None, T(f"10:{m:02d}"), "beat", 180)
cs.record_activity(db, "AMWF", "account", "desk2", "scraping", None, T("11:00"), "beat", 180)
# Thrifty: shop being set up 10:00-10:10, then its store open at ch10 r8 10:11-11:00
for m in range(0, 11):
    cs.record_activity(db, "Thrifty", "account", "desk1", "shop_setup", "searching", T(f"10:{m:02d}"), "beat", 180)
for m in range(11, 60):
    cs.record_activity(db, "Thrifty", "account", "desk1", "shop_open", "ch10 r8 bottom", T(f"10:{m:02d}"), "beat", 180)
cs.record_activity(db, "Thrifty", "account", "desk1", "shop_open", "ch10 r8 bottom", T("11:00"), "beat", 180)
# machines from scans: desk2 10:00-11:00 every 2 min; mac 10:20-10:50
for m in range(0, 60, 2):
    cs.record_activity(db, "desk2", "machine", "desk2", "scraping", None, T(f"10:{m:02d}"), "scans", 900)
for m in range(20, 51, 2):
    cs.record_activity(db, "mac", "machine", "mac", "scraping", None, T(f"10:{m:02d}"), "scans", 900)
# a late scan inside mac's stretch: nothing new; a late one before it, in a gap: a stretch of its own
cs.record_activity(db, "mac", "machine", "mac", "scraping", None, T("10:30"), "scans", 900)
cs.record_activity(db, "mac", "machine", "mac", "scraping", None, T("09:00"), "scans", 900)
db.commit()

rows = db.execute("SELECT who, activity, detail, started_at, last_at FROM activity WHERE who = 'AMWF' ORDER BY id").fetchall()
check("a break over the gap: two stretches", [(r[3], r[4]) for r in rows],
      [(T("10:00"), T("10:30")), (T("10:40"), T("11:00"))])
rows = db.execute("SELECT activity, detail, started_at, last_at FROM activity WHERE who = 'Thrifty' ORDER BY id").fetchall()
check("a change of activity: a new stretch", [(r[0], r[2], r[3]) for r in rows],
      [("shop_setup", T("10:00"), T("10:10")), ("shop_open", T("10:11"), T("11:00"))])
check("its store's place kept", rows[1][1], "ch10 r8 bottom")
mac = db.execute("SELECT started_at, last_at FROM activity WHERE who = 'mac' ORDER BY started_at").fetchall()
check("a late scan inside a stretch adds nothing; one in a gap is its own", [tuple(r) for r in mac],
      [(T("09:00"), T("09:00")), (T("10:20"), T("10:50"))])

v = cs.activity_view(db, "2026-10-17T10:00:00Z", "2026-10-17T11:00:00Z")
at = lambda hm: next(s for s in v["timeline"] if s["from"] <= T(hm) < s["to"])
check("10:05: 1 scraper (desk2), Thrifty setting up, no shop open",
      (at("10:05")["n_scrapers"], at("10:05")["shops_setup"], at("10:05")["n_shops_open"]), (1, ["Thrifty"], 0))
check("10:25: 2 scrapers (desk2, mac), 1 shop open at ch10 r8",
      (at("10:25")["scraping_machines"], at("10:25")["shops_open"]), (["desk2", "mac"], ["Thrifty ch10 r8 bottom"]))
check("10:35: AMWF stopped (no beats), desk2 scans and mac still", (at("10:35")["scraping_accounts"],
                                                                    at("10:35")["scraping_machines"]), ([], ["desk2", "mac"]))
check("the timeline covers the window without holes", (v["timeline"][0]["from"], v["timeline"][-1]["to"],
                                                       sum(s["seconds"] for s in v["timeline"])),
      (T("10:00"), T("11:00"), 3600))
check("beat_activity: a store open with its place", cs.beat_activity("shop", "store open: channel 15 room 9 floor rock"),
      ("shop_open", "ch15 r9 rock"))
check("beat_activity: a shop searching", cs.beat_activity("shop", "no store spot yet (0 searches): searching again")[0],
      "shop_setup")
check("beat_activity: a buyer scrapes", cs.beat_activity("buyer", ""), ("scraping", None))

# the backfill: scans (main db), the shop list's history and the swaps (money db), only before the live rows
main = os.path.join(tmp, "central.db")
m = sqlite3.connect(main)
m.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, machine TEXT, scanned_at TEXT)")
m.executemany("INSERT INTO scans (machine, scanned_at) VALUES (?, ?)",
              [("desk1", f"2026-10-16T20:{x:02d}:00-06:00") for x in range(0, 30, 3)] +
              [("desk1", "2026-10-16T21:30:00-06:00")])
m.commit()
m.close()
cs.DB_PATH = main
db.execute("INSERT INTO money_shop (account, at, why, shops) VALUES ('AMWF', '2026-10-17T02:00:00Z', 'x', "
           "'{\"AMWF\": \"2026-10-17T02:00:00Z\"}')")
db.execute("INSERT INTO money_shop (account, at, why, shops) VALUES (NULL, '2026-10-17T05:00:00Z', 'y', '{}')")
db.execute("INSERT INTO swaps (created_at, receiver, giver, status, done_at) VALUES ('2026-10-17T01:00:00Z', 'AMWF', "
           "'Thrifty', 'done', '2026-10-17T01:05:00Z')")
db.commit()
cs.MONEY = db
cs.backfill_activity()
bf = db.execute("SELECT who, activity, started_at, last_at, source FROM activity WHERE source LIKE 'backfill:%' "
                "ORDER BY source, who, started_at").fetchall()
check("backfill: desk1's scans in two stretches (a 1 h break)",
      [(r[2], r[3]) for r in bf if r[4] == "backfill:scans"],
      [("2026-10-17T02:00:00Z", "2026-10-17T02:27:00Z"), ("2026-10-17T03:30:00Z", "2026-10-17T03:30:00Z")])
check("backfill: AMWF on the shop list 02:00-05:00",
      [(r[0], r[2], r[3]) for r in bf if r[4] == "backfill:money_shop"],
      [("AMWF", "2026-10-17T02:00:00Z", "2026-10-17T05:00:00Z")])
check("backfill: the swap for both accounts", sorted(r[0] for r in bf if r[4] == "backfill:swaps"), ["AMWF", "Thrifty"])
n = len(bf)
cs.backfill_activity()
check("backfill: once only", db.execute("SELECT COUNT(*) FROM activity WHERE source LIKE 'backfill:%'").fetchone()[0], n)

db.close()
shutil.rmtree(tmp, ignore_errors=True)
bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
