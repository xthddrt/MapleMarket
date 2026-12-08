"""The setup patrol's night (:10 linux-F, patrolling since 2026-12-08 06:19:08 UTC), from a central.db delta that keeps
the server's ids: the rooms it chose, each shop it came for by its age at the visit (first seen at an earlier visit of
the room, never read since), what the room's next visit found of the ones still being set up, and its orders' ages.
python patrol_night.py <central.db or delta>"""
import sqlite3, json, collections, sys
from datetime import datetime
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
P0 = ts("2026-12-08T06:19:08Z")
patrol = lambda m, t: m == "linux-F" and t >= P0
V = sorted((ts(s), m, ch, room, logged or 0, {x["shop_id"] for x in json.loads(ss)}) for s, ch, room, ss, m, logged in db.execute(
    "SELECT started_at, channel, room, server_shops, machine, shops_logged FROM crawls WHERE server_shops IS NOT NULL AND channel IS NOT NULL"))
read = {}                                       # (channel, shop) -> (first read, scan id)
for sid, at, ch, shop in db.execute("SELECT id, scanned_at, channel, shop_id FROM scans WHERE shop_id IS NOT NULL"):
    if ts(at) < read.get((ch, shop), (9e18,))[0]:
        read[(ch, shop)] = (ts(at), sid)
sold = collections.Counter(r[0] for r in db.execute("SELECT scan_id FROM sales WHERE kind LIKE '%first_sight'"))
rooms = collections.defaultdict(list)
for v in V:
    rooms[(v[2], v[3])].append(v)
rows, pv, nv, age_of = [], [], [], {}           # shop rows; patrol / normal room visits; (ch, shop, read t) -> age
for (ch, room), vs in rooms.items():
    first = {}                                  # shop -> first sighting (None: there at the room's first visit)
    for i, (t, m, _, _, logged, ids) in enumerate(vs):
        if t >= P0 and i:
            tg = []
            for shop, f in first.items():
                if f is None or t - f > 600:
                    continue
                r = read.get((ch, shop))
                if r and r[0] < t - 5:          # read before this visit: not a shop still to come for
                    continue
                if shop not in ids:
                    st = "gone"
                elif r and r[0] <= t + 45:
                    st = "open, sold" if sold[r[1]] else "open"
                    age_of[(ch, shop)] = t - f
                else:
                    st = "set up"
                nx = vs[i + 1] if i + 1 < len(vs) else None
                after = None
                if st == "set up" and nx:
                    after = "gone" if shop not in nx[5] else ("open, sold" if sold[r[1]] else "open") if r and r[0] <= nx[0] + 45 else "set up"
                tg.append((t - f, st, after))
            if patrol(m, t):
                rows += tg
                pv.append((logged, sum(90 <= a < 150 for a, _, _ in tg), len(tg)))
            else:
                nv.append(logged)
        for shop in ids:
            first.setdefault(shop, t if i else None)
n = len(pv)
print(f"patrol room visits {n}: a shop due there (90-150 s) {sum(d > 0 for _, d, _ in pv) / n:.0%}, any shop it could come for "
      f"{sum(k > 0 for _, _, k in pv) / n:.0%}; newly open shops read a room {sum(l for l, _, _ in pv) / n:.2f}, rooms with none "
      f"{sum(l == 0 for l, _, _ in pv) / n:.0%}")
print(f"normal room visits since then {len(nv)}: newly open shops read a room {sum(nv) / len(nv):.2f}, rooms with none "
      f"{sum(l == 0 for l in nv) / len(nv):.0%}")
print(f"\nshops the patrol came for, by age at its visit ({len(rows)}):")
print(f"{'age':<12}{'shops':>6}{'open':>8}{'sold already':>14}{'still set up':>14}{'gone':>7}   next visit, of the still set up: open / sold / set up / gone")
for a in range(0, 300, 15):
    g = [r for r in rows if a <= r[0] < a + 15]
    if len(g) < 10:
        continue
    o = [r for r in g if r[1].startswith("open")]
    s = [r for r in g if r[1] == "set up" and r[2]]
    nxt = collections.Counter(r[2] for r in s)
    pct = lambda k: f"{k / len(g):>5.0%}"
    print(f"{a:>3}-{a + 15:<3} s   {len(g):>6}{pct(len(o)):>8}{pct(sum(r[1] == 'open, sold' for r in g)):>14}"
          f"{pct(sum(r[1] == 'set up' for r in g)):>14}{pct(sum(r[1] == 'gone' for r in g)):>7}   "
          + " / ".join(f"{nxt[k] / max(len(s), 1):.0%}" for k in ("open", "open, sold", "set up", "gone")))
print("\npatrol orders: age of the shop at the patrol's visit")
for when, ch, room, title, item in (("06:28:55", 5, 10, "three snails", "Pet Equip Speed Scroll: Intermediate"),
        ("07:51:31", 15, 6, "costco", "Hat Accuracy Scroll: Intermediate"), ("08:16:47", 28, 14, "fund the clerics", "Overall Armor LUK Scroll: Greater"),
        ("08:21:21", 5, 13, "hi", "Dragonfly Wings"), ("08:33:31", 19, 8, "Scrolls 'n' Stuff", "Armor Crafting Catalyst"),
        ("08:55:10", 25, 4, "ima crash out fr~", "Green Camping Shorts"), ("12:37:56", 10, 6, "35~45lv", "Pet Equip Speed Scroll: Lesser")):
    t = ts(f"2026-12-08T{when}Z")
    shops = {s for s, at in db.execute("SELECT shop_id, scanned_at FROM scans WHERE machine = 'linux-F' AND channel = ? AND room = ? "
                                         "AND shop_title = ?", (ch, room, title)) if abs(ts(at) - t) < 60}
    print(f"  {when} ch {ch:>2} room {room:>2} {item:<38} " + (", ".join(f"{age_of[(ch, s)]:.0f} s" if (ch, s) in age_of else "open at an earlier visit" for s in shops) or "not matched"))
