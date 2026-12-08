"""The live patrol's visits (central/central.db, read only): each shop it came for (first seen being set up at an
earlier visit of the room, never read since) as it stood when the patrol entered: open and read (anything sold in it
already?), still being set up, or gone; by the time since the first sighting. Then what the room's next visit found of
the ones still being set up.   python patrol_live.py"""
import sqlite3, json, collections
from datetime import datetime
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
ON = [("linux2", ts("2026-12-08T06:11:44Z"), ts("2026-12-08T06:16:06Z")), ("linux-F", ts("2026-12-08T06:19:08Z"), 9e18)]   # the patrol's scraper
T0 = ts("2026-12-08T05:00:00Z")
mx = db.execute("SELECT MAX(id) FROM crawls").fetchone()[0]
V = [(ts(s), m, ch, room, cid, {x["shop_id"] for x in json.loads(ss)}) for cid, s, ch, room, ss, m in db.execute(
     "SELECT id, started_at, channel, room, server_shops, machine FROM crawls WHERE id > ? AND server_shops IS NOT NULL AND channel IS NOT NULL", (mx - 30000,))
     if ts(s) >= T0]
V.sort()
smx = db.execute("SELECT MAX(id) FROM scans").fetchone()[0]
read, sold = {}, {}                             # (channel, shop) -> first read; its sold-on-first-sight lines then
for sid, at, ch, shop in db.execute("SELECT id, scanned_at, channel, shop_id FROM scans WHERE id > ? AND shop_id IS NOT NULL", (smx - 400000,)):
    t = ts(at)
    if t < read.get((ch, shop), (9e18,))[0]:
        read[(ch, shop)] = (t, sid)
rooms = collections.defaultdict(list)
for v in V:
    rooms[(v[2], v[3])].append(v)
first = {}                                      # (channel, room, shop) -> first sighting (None: stood there at the start)
rows = []                                       # (age s, state, sold lines, what the next visit found)
for (ch, room), vs in rooms.items():
    for i, (t, m, _, _, cid, ids) in enumerate(vs):
        patrol = any(m == pm and a <= t < b for pm, a, b in ON)
        if patrol and i:
            for k, f in first.items():
                if k[0] != ch or k[1] != room or f is None or t - f > 600:
                    continue
                r = read.get((ch, k[2]))
                if r and r[0] < t - 5:          # read before the patrol came (open at the sighting, or another scraper's)
                    continue
                if k[2] not in ids:
                    rows.append((t - f, "gone", 0, None)); continue
                if r and r[0] <= t + 45:
                    n = db.execute("SELECT COUNT(*) FROM sales WHERE scan_id = ? AND kind LIKE '%first_sight'", (r[1],)).fetchone()[0]
                    rows.append((t - f, "open", n, None)); continue
                nxt = vs[i + 1] if i + 1 < len(vs) else None
                after = None
                if nxt:
                    if k[2] not in nxt[5]: after = "gone"
                    elif r and r[0] <= nxt[0] + 45:
                        after = "open, sold" if db.execute("SELECT COUNT(*) FROM sales WHERE scan_id = ? AND kind LIKE '%first_sight'", (r[1],)).fetchone()[0] else "open"
                    else: after = "still set up"
                rows.append((t - f, "set up", 0, (after, (nxt[0] - t) if nxt else None)))
        for x in ids:
            first.setdefault((ch, room, x), t if i else None)
print(f"patrol visits' shops (first seen being set up under 10 min before, not read since): {len(rows)}")
print(f"{'since the first sighting':<26}{'shops':>6}{'open, read':>12}{'... something sold':>20}{'still being set up':>20}{'gone':>7}")
for a, b in ((0, 90), (90, 120), (120, 150), (150, 180), (180, 300), (300, 600)):
    g = [r for r in rows if a <= r[0] < b]
    if not g: continue
    o = [r for r in g if r[1] == "open"]
    print(f"{a / 60:>4.1f} to {b / 60:<4.1f} min{'':<10}{len(g):>6}{len(o):>7} ({len(o) / len(g):>4.0%}){sum(r[2] > 0 for r in o):>20}"
          f"{sum(r[1] == 'set up' for r in g):>14} ({sum(r[1] == 'set up' for r in g) / len(g):>4.0%}){sum(r[1] == 'gone' for r in g):>7}")
early = [r for r in rows if r[1] == "set up" and r[0] < 300 and r[3] and r[3][0]]
c = collections.Counter(r[3][0] for r in early)
gap = sorted(r[3][1] for r in early)
print(f"\nthe ones still being set up (seen under 5 min before), at the room's next visit ({gap[len(gap) // 2] / 60:.1f} min later, median): "
      + ", ".join(f"{k} {v} ({v / len(early):.0%})" for k, v in c.most_common()))
