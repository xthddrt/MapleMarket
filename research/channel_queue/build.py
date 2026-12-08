"""Owner, 2026-12-07 night: "allow channels to maybe jump the queue ... if you see a large number of shops in middle of
opening, you add it to be re-scraped in say 2min". The data for it, since 5 PM Regina 12-07 (15 scrapers, skip rule on):
every room visit (what stood there, what was being set up), every shop's first read, every deal (edge.db offers:
ordered, or already sold at the first read), each joined to the room's visit before. out: Q/data.json
    python build.py                          the window: Q/data.json (visits and deals)
    python build.py 2026-12-05T00:00:00-06:00    deals only, from then: Q/deals_all.json (the catch share by gap, by hour)"""
import sqlite3, json, sys, bisect, collections
from datetime import datetime, timezone
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/shift-sets-home1")
import buyers, buy_rule, trade_items
Q = "/tmp/claude-1000/s/478660907750/scratchpad/q"
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
T0 = ts(sys.argv[1] if len(sys.argv) > 1 else "2026-12-07T17:00:00-06:00")
LEAD = 6 * 3600
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
edge = sqlite3.connect(f"file:{Q}/edge_copy.db?mode=ro", uri=True)
ops = sqlite3.connect(f"file:{Q}/ops_copy.db?mode=ro", uri=True)


def first_id(table, col, t):               # ids come in arrival order: close to time order
    lo, hi = 1, db.execute(f"SELECT MAX(id) FROM {table}").fetchone()[0]
    while lo < hi:
        mid = (lo + hi) // 2
        r = db.execute(f"SELECT {col} FROM {table} WHERE id >= ? ORDER BY id LIMIT 1", (mid,)).fetchone()
        lo, hi = (mid + 1, hi) if r and ts(r[0]) < t else (lo, mid)
    return lo


c0 = first_id("crawls", "started_at", T0 - LEAD - 2 * 86400)   # (a PC's late upload breaks the order: start two days early, filter by time)
s0 = first_id("scans", "scanned_at", T0 - LEAD - 3 * 86400)    # a shop standing for days was read days ago
first_read = {}                             # (channel, shop id) -> its first read
scan_by_seller = collections.defaultdict(list)
for sid, at, ch, room, seller, shop, cid, mach in db.execute(
        "SELECT id, scanned_at, channel, room, seller, shop_id, crawl_id, machine FROM scans WHERE id >= ?", (s0,)):
    t = ts(at)
    if shop is not None and t < first_read.get((ch, shop), 1e18):
        first_read[(ch, shop)] = t
    if t >= T0 - 60 and seller:
        scan_by_seller[seller.lower()].append((t, ch, room, shop, cid, mach))
setup_n = dict(db.execute("SELECT crawl_id, COUNT(*) FROM crawl_shops WHERE crawl_id >= ? AND outcome = 'being_set_up' GROUP BY 1", (c0,)))
visits = []                                 # [t, end, channel, room, machine, crawl id, shop ids, ids not read yet, being_set_up count]
for cid, s, e, ch, room, ss, mach in db.execute(
        "SELECT id, started_at, finished_at, channel, room, server_shops, machine FROM crawls WHERE id >= ? AND channel IS NOT NULL "
        "AND room IS NOT NULL", (c0,)):
    t = ts(s)
    if t < T0 - LEAD:
        continue
    ids = sorted({x["shop_id"] for x in json.loads(ss)}) if ss else None
    unread = [x for x in ids if first_read.get((ch, x), 1e18) > t + 45] if ids else []
    visits.append([t, ts(e) if e else t, ch, room, mach, cid, ids, unread, setup_n.get(cid, 0)])
visits.sort(key=lambda v: v[0])
t_end = visits[-1][0]
rooms = collections.defaultdict(list)
for v in visits:
    rooms[(v[2], v[3])].append(v)
print(f"visits {len(visits):,} ({sum(v[0] >= T0 for v in visits):,} in the window, to {datetime.fromtimestamp(t_end)}); "
      f"shops listed not read {sum(len(v[7]) for v in visits if v[0] >= T0):,} vs marked being set up {sum(v[8] for v in visits if v[0] >= T0):,}")

ordered = {}
for seller, iid, price, bundle, serial, status, result in ops.execute(
        "SELECT seller, item_id, price, bundle_size, serial, status, result FROM buy_orders"):
    ordered.setdefault(buyers.offer_key(seller, iid, price / max(bundle or 1, 1), serial), []).append(str(result or status))
deals, no_scan = [], 0
for key, iid, name, kind, seller, each, units, fair, ch, room, first, sold_at in edge.execute(
        "SELECT key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, sold_at FROM offers WHERE first_seen >= ?",
        (datetime.fromtimestamp(T0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
    if trade_items.not_traded(iid):
        continue
    t = ts(first)
    if t > t_end:
        continue
    cls = "ordered" if key in ordered else ("missed" if sold_at and sold_at <= first else "unsold no order")
    if cls == "unsold no order":
        continue
    profit = round(buy_rule.list_profit(fair, each, units or 1)) if fair else 0
    sc = min((x for x in scan_by_seller.get((seller or "").lower(), []) if abs(x[0] - t) <= 3 and x[1] == ch), key=lambda x: abs(x[0] - t), default=None)
    if not sc:
        no_scan += 1
        continue
    _, ch, room, shop, cid, mach = sc
    v = rooms[(ch, room)]
    i = next((k for k in range(len(v) - 1, -1, -1) if v[k][5] == cid), None)
    if i is None:
        no_scan += 1
        continue
    has = lambda x: x[6] is not None and shop in x[6]
    k, n_unread, t_first = i - 1, 0, None
    while k >= 0 and has(v[k]):
        n_unread, t_first, k = n_unread + 1, v[k][0], k - 1
    deals.append(dict(name=name, kind=kind, ch=ch, room=room, shop=shop, t=t, visit_t=v[i][0], cls=cls, profit=profit,
                      bought=any("bought" in r for r in ordered.get(key, [])), machine=mach,
                      prev_t=v[i - 1][0] if i else None, prev_listed=v[i - 1][6] is not None if i else None,
                      seen_before=n_unread > 0, n_unread=n_unread, t_first=t_first,
                      sold_s=(ts(sold_at) - t) if sold_at else None))
print(f"deals {len(deals)} (ordered {sum(d['cls'] == 'ordered' for d in deals)}, missed {sum(d['cls'] == 'missed' for d in deals)}), no scan found {no_scan}")
if len(sys.argv) > 1:
    json.dump(dict(T0=T0, t_end=t_end, deals=deals), open(f"{Q}/deals_all.json", "w"))
else:
    json.dump(dict(T0=T0, t_end=t_end, visits=visits, deals=deals), open(f"{Q}/data.json", "w"))
