"""Overnight check of the setup patrol on :10 (linux-F), patrolling since 2026-12-08 06:19:08 UTC.

python patrol_check.py [hours, default 2]: the last N hours plus totals since the start. Light, read-only server queries.
"""
import glob, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone

HOURS = float(sys.argv[1]) if len(sys.argv) > 1 else 2
START = datetime(2026, 12, 8, 6, 19, 8, tzinfo=timezone.utc)
now = datetime.now(timezone.utc)
since = max(now - timedelta(hours=HOURS), START)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
print(f"now {now:%H:%M} UTC; window {since:%H:%M}-{now:%H:%M} UTC ({(now - since).total_seconds() / 3600:.1f} h)")

# :10's own log: stops, patrol share, trouble, last stop (stuck?)
stops, cur = [], None
for f in sorted(glob.glob(os.path.expanduser("~/MapleMarket-10/logs/crawl_*.log")), key=os.path.getmtime):
    if os.path.getmtime(f) < START.timestamp():
        continue
    for l in open(f, errors="replace"):
        m = re.match(r"=== \d+/\d+: .*(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)$", l.rstrip())
        if m:
            t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").astimezone(timezone.utc)  # log times are local
            cur = dict(t=t, patrol=False, rooms=0, shops=0, bad=0)
            stops.append(cur)
        elif cur is not None:
            cur["patrol"] |= "the setup patrol: rooms" in l
            m = re.match(r"Done: (\d+) of", l)
            if m:
                cur["rooms"] += 1
                cur["shops"] += int(m.group(1))
            cur["bad"] += any(w in l for w in ("couldn't", "Traceback", "NOT claimed", "every channel is taken"))
w = [s for s in stops if s["t"] >= since][:-1]  # the last stop may still be running
if w:
    mins = (stops[-1]["t"] - w[0]["t"]).total_seconds() / 60
    print(f":10 stops {len(w)} ({sum(s['patrol'] for s in w)} patrol), {mins * 60 / len(w):.0f} s a stop, "
          f"{sum(s['rooms'] for s in w) / len(w):.1f} rooms a stop, {sum(s['shops'] for s in w) / max(mins, 1):.1f} newly open shops "
          f"read a min, trouble lines {sum(s['bad'] for s in w)}")
last = (now - stops[-1]["t"]).total_seconds() / 60 if stops else 999
print(f":10 last stop began {last:.0f} min ago" + ("   <-- STUCK?" if last > 10 else ""))

REMOTE = r'''
import sqlite3, collections
ro = lambda n: sqlite3.connect(f"file:/srv/market/data/{n}?mode=ro", uri=True)
ops, edge, db = ro("ops.db"), ro("edge.db"), ro("central.db")
S, A, EVE = "%(since)s", "%(start)s", "2026-12-07T23:00:00Z"
lag = ops.execute("SELECT strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ', 'now', '-1 hour')").fetchone()[0]
PAT = "machine = 'linux-F'"
def orders(a, label):
    for who, cond in (("patrol", PAT), ("14 others", "NOT " + PAT)):
        n, e, b = ops.execute(f"SELECT COUNT(*), COALESCE(SUM(expected_profit), 0), COALESCE(SUM(result LIKE 'bought%%'), 0) "
                              f"FROM buy_orders WHERE created_at >= ? AND {cond}", (a,)).fetchone()
        per = n if who == "patrol" else n / 14
        print(f"  {label:<12} {who:<9} orders {n:>3} ({per:.2f} a scraper), {e / 1e3:,.0f}k expected, {b} bought")
orders(A, "since start")
orders(S, "window")
for r in ops.execute(f"SELECT substr(created_at, 12, 5), channel, room, item_name, CAST(expected_profit AS INT), result "
                     f"FROM buy_orders WHERE created_at >= ? AND {PAT}", (S,)):
    print("    patrol order:", r)
def caught(a, b):
    o = ops.execute("SELECT COUNT(*) FROM buy_orders WHERE created_at >= ? AND created_at < ?", (a, b)).fetchone()[0]
    m = edge.execute("SELECT COUNT(*) FROM offers WHERE first_seen >= ? AND first_seen < ? AND sold_at IS NOT NULL "
                     "AND sold_at <= first_seen", (a, b)).fetchone()[0]
    return f"{o} orders, {m} already sold at first read, caught {o / max(o + m, 1):.0%%}"
print("  fleet 5 PM to the patrol:", caught(EVE, "2026-12-08T06:11:44Z"))
print("  fleet patrol start to an hour ago (later rows still arrive):", caught(A, lag))
# first reads in the window: how much had already sold
mx = db.execute("SELECT MAX(id) FROM scans").fetchone()[0]
lo, hi = mx - 200000, mx
while lo < hi:  # first scan id at or after S (ids rise with time)
    mid = (lo + hi) // 2
    r = db.execute("SELECT julianday(scanned_at) < julianday(?) FROM scans WHERE id >= ? ORDER BY id LIMIT 1", (S, mid)).fetchone()
    lo, hi = (mid + 1, hi) if r and r[0] else (lo, mid)  # scanned_at is local time with its offset
g = collections.defaultdict(lambda: [0, 0, 0])
seen = {}
for sid, m, at in db.execute("SELECT id, machine, julianday(scanned_at) FROM scans WHERE id >= ?", (lo,)):
    k = "patrol" if m == "linux-F" else "14 others"
    n, mes = db.execute("SELECT COUNT(*), COALESCE(SUM(mesos), 0) FROM sales WHERE scan_id = ? AND kind LIKE '%%first_sight'", (sid,)).fetchone()
    g[k][0] += 1; g[k][1] += n > 0; g[k][2] += mes
    seen[m] = max(seen.get(m, 0), at)
for k, (n, w, mes) in sorted(g.items()):
    print(f"  window {k:<9} shops first read {n:>5}, with something already sold {w:>4} ({w / max(n, 1):.1%%}), "
          f"{mes / max(n, 1) / 1e3:.1f}k mesos already sold a shop")
fresh = ops.execute("SELECT julianday('now', '-10 minutes')").fetchone()[0]
print(f"  scrapers with a scan in the last 10 min: {sum(v >= fresh for v in seen.values())}, linux-F among them: {seen.get('linux-F', 0) >= fresh}")
''' % dict(since=iso(since), start=iso(START))
r = subprocess.run(["timeout", "120", "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-i",
                    os.path.expanduser("~/.ssh/maple-lightsail.pem"), "ubuntu@maplestory-market.com",
                    "timeout 100 sudo nice python3 -"], input=REMOTE, text=True, capture_output=True)
print(r.stdout.rstrip() or f"server query failed: {r.stderr.strip()[-300:]}")
