"""Read-only, on the server (2026-12-13 ~18:15 CST): deals per new shop, set-up shops vs the rest (6 h); one scraper more or less.
Run on the server with python3."""
import sqlite3, json, collections, math, time, sys, bisect
from datetime import datetime, timezone
sys.path.insert(0, "/srv/market/app")
import buy_rule, trade_items
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
c = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
o = sqlite3.connect("file:/srv/market/data/ops.db?mode=ro", uri=True)
e = sqlite3.connect("file:/srv/market/data/edge.db?mode=ro", uri=True)
traders = {r[0] for r in o.execute("SELECT DISTINCT machine FROM traders")}
PATROL = "linux-home-2-D"
P0 = ts("2026-12-13T23:30:29Z")
NOW = time.time() - 300
W0 = NOW - 6 * 3600
mxc = c.execute("SELECT MAX(id) FROM crawls").fetchone()[0]
mxs = c.execute("SELECT MAX(id) FROM scans").fetchone()[0]
first, by_seller = {}, collections.defaultdict(list)
for at, ch, room, shop, mach, sid, seller in c.execute(
        "SELECT scanned_at, channel, room, shop_id, machine, seller_id, seller FROM scans WHERE id > ? AND shop_id IS NOT NULL", (mxs - 150000,)):
    t = ts(at)
    if t < first.get((ch, shop), (1e18,))[0]:
        first[(ch, shop)] = (t, mach, room)
    if t >= W0 - 600:
        by_seller[(ch, (seller or "").lower())].append((t, shop))
        if sid:
            by_seller[(ch, sid)].append((t, shop))
V = []
for s, f, ch, room, ss, mach in c.execute(
        "SELECT started_at, finished_at, channel, room, server_shops, machine FROM crawls WHERE id > ? AND channel IS NOT NULL "
        "AND room IS NOT NULL", (mxc - 110000,)):
    t = ts(s)
    if t < W0 - 3600 or t > NOW:
        continue
    V.append((t, ts(f) if f else t, ch, room, mach, {x["shop_id"] for x in json.loads(ss)} if ss else None))
V.sort(key=lambda v: v[0])
print(f"visits {len(V):,} from {datetime.fromtimestamp(V[0][0], timezone.utc):%H:%M} UTC; window {(NOW - W0) / 3600:.1f} h")
rooms = collections.defaultdict(list)
for v in V:
    rooms[(v[2], v[3])].append(v)
read_at = lambda ch, x: first.get((ch, x), (1e18,))[0]
SLACK = 20
catch = lambda g, L: L * (1 - math.exp(-g / L)) / g if g > 0 else 1.0
new = {}                                   # (ch, shop) -> (set up at the visit before?, gap, by the patrol, gap to next scraper visit)
for key, vs in rooms.items():
    for i, v in enumerate(vs):
        if i == 0 or v[5] is None or v[0] < W0:
            continue
        t, f, ch = v[0], v[1], v[2]
        p = vs[i - 1]
        for x in v[5]:
            r = read_at(ch, x)
            if not (t - 5 <= r <= f + SLACK):
                continue
            if p[5] is not None and x in p[5] and r <= p[1] + SLACK:
                continue
            setup = p[5] is not None and x in p[5]
            n = next((w for w in vs[i + 1:] if w[4] not in traders), None)
            new[(ch, x)] = (setup, t - p[0], v[4] == PATROL and t >= P0, (n[0] - t) if n else None)
k = collections.Counter(s for s, *_ in new.values())
print(f"new shops {len(new):,}: set up at the room's visit before {k[True]:,} ({k[True] / len(new):.0%}), appeared between visits {k[False]:,}")

# deals: orders made from a read (not the low line / a shop's total), and offers sold before we read them
deals = []
for seen, ch, room, sid, seller, iid, price, bundle, units, fair, ep, mach in o.execute(
        "SELECT seen_at, channel, room, seller_id, seller, item_id, price, bundle_size, units, fair, expected_profit, machine FROM buy_orders "
        "WHERE created_at >= ? AND purpose IS NULL",
        (datetime.fromtimestamp(W0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
    deals.append(("seen", ts(seen) if seen else None, ch, sid, seller, ep or 0))
for first_seen, ch, seller, iid, each, units, fair in e.execute(
        "SELECT first_seen, channel, seller, item_id, each, units, fair FROM offers WHERE first_seen >= ?",
        (datetime.fromtimestamp(W0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
    if trade_items.not_traded(iid) or not fair:
        continue
    deals.append(("missed", ts(first_seen), ch, None, seller, max(0, buy_rule.list_profit(fair, each, units or 1))))
cat = collections.defaultdict(lambda: [0, 0.0])
for kind, t, ch, sid, seller, prof in deals:
    if t is None:
        continue
    cands = by_seller.get((ch, sid), []) + by_seller.get((ch, (seller or "").lower()), [])
    m = min(cands, key=lambda z: abs(z[0] - t), default=None)
    if not m or abs(m[0] - t) > 10:
        cat[(kind, "no scan")][0] += 1
        continue
    nw = new.get((ch, m[1]))
    g = "set up" if nw and nw[0] else ("between visits" if nw else "standing (read before)")
    cat[(kind, g)][0] += 1
    cat[(kind, g)][1] += prof
print("deals (6 h): kind, the shop -> count, profit")
for kk in sorted(cat):
    print(f"  {kk}: {cat[kk][0]}, {cat[kk][1] / 1e6:.2f}M")
for g, sel in (("set up", True), ("between visits", False)):
    n = sum(cat[(kd, g)][0] for kd in ("seen", "missed")); p = sum(cat[(kd, g)][1] for kd in ("seen", "missed"))
    print(f"  {g}: {n} deals per {k[sel]:,} new shops = {n / max(1, k[sel]) * 1000:.1f} per 1,000, {p / max(1, k[sel]) / 1e3:.1f}k profit a shop")

# one scraper more or less: every room's gap x 26/25 or x 26/27 (deals weighted by the shop's kind)
NS = 26
for L in (90, 120, 180):
    out = []
    for f in (NS / (NS - 1), 1.0, NS / (NS + 1)):
        tot = sum(catch(g * f, L) for s, g, pt, nx in new.values() if not pt)
        out.append(tot / sum(1 for s, g, pt, nx in new.values() if not pt))
    print(f"  L={L}: seen in time with 25 / 26 / 27 scrapers on the full pass: {out[0]:.1%} / {out[1]:.1%} / {out[2]:.1%}")
