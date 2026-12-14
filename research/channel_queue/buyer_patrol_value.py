"""Read-only, on the server (2026-12-13 ~18:05 CST): the buyer's patrol (OWNER_DECISIONS 203; :8 linux-home-2-D since 23:30:29 UTC) against the scrapers: shops read
first an hour, set-up shops open at the look, the value in deals seen in time, pace, deals of the last 24 h. Run there
with python3 (imports buy_rule, trade_items, buyers from /srv/market/app)."""
import sqlite3, json, collections, math, time, statistics as st, sys
from datetime import datetime, timezone
sys.path.insert(0, "/srv/market/app")
import buy_rule, trade_items, buyers
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
c = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
o = sqlite3.connect("file:/srv/market/data/ops.db?mode=ro", uri=True)
e = sqlite3.connect("file:/srv/market/data/edge.db?mode=ro", uri=True)
traders = {r[0] for r in o.execute("SELECT DISTINCT machine FROM traders")}
PATROL = "linux-home-2-D"
P0 = ts("2026-12-13T23:30:29Z")
OFF = (ts("2026-12-13T23:39:45Z"), ts("2026-12-13T23:41:31Z"))   # :8 restarting
NOW = time.time() - 240          # (late uploads: leave the last 4 min out)
W0 = P0 - 3 * 3600               # the baseline: 3 h before
mxc = c.execute("SELECT MAX(id) FROM crawls").fetchone()[0]
mxs = c.execute("SELECT MAX(id) FROM scans").fetchone()[0]
first = {}                       # (ch, shop) -> (t, machine, room)
for at, ch, room, shop, mach in c.execute(
        "SELECT scanned_at, channel, room, shop_id, machine FROM scans WHERE id > ? AND shop_id IS NOT NULL", (mxs - 150000,)):
    t = ts(at)
    if t < first.get((ch, shop), (1e18,))[0]:
        first[(ch, shop)] = (t, mach, room)
V = []
for cid, s, f, ch, room, ss, mach in c.execute(
        "SELECT id, started_at, finished_at, channel, room, server_shops, machine FROM crawls WHERE id > ? AND channel IS NOT NULL "
        "AND room IS NOT NULL", (mxc - 70000,)):
    t = ts(s)
    if t < W0 - 3600 or t > NOW:
        continue
    V.append((t, ts(f) if f else t, ch, room, mach, {x["shop_id"] for x in json.loads(ss)} if ss else None))
V.sort(key=lambda v: v[0])
print(f"visits {len(V):,} from {datetime.fromtimestamp(V[0][0], timezone.utc):%H:%M} to {datetime.fromtimestamp(V[-1][0], timezone.utc):%H:%M} UTC")
isP = lambda v: v[4] == PATROL and v[0] >= P0
rooms = collections.defaultdict(list)
for v in V:
    rooms[(v[2], v[3])].append(v)
SLACK = 20
read_at = lambda ch, x: first.get((ch, x), (1e18,))[0]

# ---- 1. the fleet and the patrol: room visits, scrapers, first reads an hour
span1 = NOW - P0 - (OFF[1] - OFF[0]); span0 = P0 - W0
def per_h(n, s): return n / s * 3600
scr1 = [v for v in V if P0 <= v[0] and v[4] not in traders]
scr0 = [v for v in V if W0 <= v[0] < P0 and v[4] not in traders]
pv = [v for v in V if isP(v)]
print(f"\nPATROL WINDOW {span1/60:.0f} min (:8 up); baseline {span0/3600:.0f} h before")
for name, vs, s in (("scrapers, baseline", scr0, span0), ("scrapers, patrol window", scr1, NOW - P0), ("buyer patrol", pv, span1)):
    print(f"  {name}: {per_h(len(vs), s):,.0f} room visits/h; machines {len({v[4] for v in vs})}")
fr = collections.Counter(); fr0 = collections.Counter()
for (ch, x), (t, m, r) in first.items():
    if P0 <= t <= NOW:
        fr["patrol" if m == PATROL else ("scraper" if m not in traders else "other trader")] += 1
    elif W0 <= t < P0:
        fr0["scraper" if m not in traders else "trader"] += 1
print(f"  shops read for the first time: baseline {per_h(sum(fr0.values()), span0):,.0f}/h {dict(fr0)}; patrol window "
      f"{per_h(sum(fr.values()), NOW - P0):,.0f}/h, by the patrol {per_h(fr['patrol'], span1):,.0f}/h ({fr['patrol'] / max(1, sum(fr.values())):.1%}) {dict(fr)}")

# ---- 2. the shops being set up: at a later visit open / still being set up / gone, by the time since the first sighting
state = collections.defaultdict(collections.Counter)   # (kind, age bin) -> states
nxt_gap = []                                          # patrol visit -> the room's next scraper visit (s)
prev_gap_p, prev_gap_s = [], []
for key, vs in rooms.items():
    since = {}                                        # shop -> first sighting being set up (contiguous)
    for i, v in enumerate(vs):
        t, f, ch, room, mach, ids = v
        if ids is None:
            continue
        unread = {x for x in ids if read_at(ch, x) > f + SLACK}
        if i and vs[i - 1][5] is not None and t >= W0:
            p = vs[i - 1]
            kind = "patrol" if isP(v) else ("scraper" if mach not in traders else None)
            if kind:
                (prev_gap_p if kind == "patrol" else prev_gap_s).append(t - p[0])
                for x in since:
                    age = t - since[x]
                    b = "<60" if age < 60 else "60-100" if age < 100 else "100-140" if age < 140 else "140-200" if age < 200 else "200-300" if age < 300 else "300+"
                    if x not in ids:
                        sx = "gone"
                    elif read_at(ch, x) <= f + SLACK:
                        sx = "open: read now" if read_at(ch, x) >= t - 5 else "open: read before"
                    else:
                        sx = "still being set up"
                    state[(kind, b)][sx] += 1
                    state[(kind, "all")][sx] += 1
            if isP(v):
                n = next((w for w in vs[i + 1:] if w[4] not in traders), None)
                if n:
                    nxt_gap.append(n[0] - t)
        since = {x: since.get(x, t) for x in unread}
print("\nSHOPS SEEN BEING SET UP, at a later visit (age = since the first sighting)")
for kind in ("patrol", "scraper"):
    for b in ("all", "<60", "60-100", "100-140", "140-200", "200-300", "300+"):
        s = state.get((kind, b))
        if not s:
            continue
        n = sum(s.values())
        print(f"  {kind:7s} {b:8s} n={n:6,}  open {(s['open: read now'] + s['open: read before']) / n:5.1%} "
              f"(read now {s['open: read now'] / n:5.1%})  still being set up {s['still being set up'] / n:5.1%}  gone {s['gone'] / n:5.1%}")
q = lambda xs: [round(x) for x in st.quantiles(xs, n=4)] if len(xs) > 3 else xs
print(f"  room's previous visit -> this one: patrol {q(prev_gap_p)} s, scraper {q(prev_gap_s)} s; patrol visit -> the room's next scraper visit {q(nxt_gap)} s")

# ---- 3. the value: each shop's first read, opened between the room's visit before and this one (uniform)
def catch(g, L):
    return L * (1 - math.exp(-g / L)) / g if g > 0 else 1.0
rows = []                                             # (window, by patrol, g, gap to the next scraper visit)
for key, vs in rooms.items():
    for i, v in enumerate(vs):
        if i == 0 or v[5] is None:
            continue
        t, f, ch = v[0], v[1], v[2]
        if t < W0:
            continue
        p = vs[i - 1]
        new = [x for x in v[5] if t - 5 <= read_at(ch, x) <= f + SLACK and (p[5] is None or x not in p[5] or read_at(ch, x) > p[1] + SLACK)]
        if not new:
            continue
        n = next((w for w in vs[i + 1:] if w[4] not in traders), None)
        for x in new:
            rows.append(("patrol" if t >= P0 else "base", isP(v), t - p[0], (n[0] - t) if n else None))
print("\nVALUE: deals seen in time (a deal's life L, exponential; opening uniform between two visits)")
for L in (90, 120, 180):
    for w in ("base", "patrol"):
        rs = [r for r in rows if r[0] == w]
        tot = sum(catch(r[2], L) for r in rs)
        line = f"  L={L:3d}s {w:6s}: new shops {len(rs):6,}, seen in time {tot / len(rs):5.1%}"
        if w == "patrol":
            pr = [r for r in rs if r[1] and r[3] is not None]
            gain = sum(catch(r[2], L) * (1 - math.exp(-r[3] / L)) for r in pr)
            line += (f"; by the patrol {len(pr)}: their gain {gain:.1f} shop-equivalents = +{gain / len(rs) * 100:.2f} pts "
                     f"(the share without it {(tot - gain) / len(rs):5.1%})")
        print(line)
gs = [r[2] for r in rows if r[0] == "patrol" and not r[1]]
print(f"  scrapers' gaps for the new shops: median {st.median(gs):.0f} s, mean {st.mean(gs):.0f} s")
import pickle
pickle.dump({"gaps": [r[2] for r in rows if r[0] == "base"], "rows": rows}, open("/tmp/pa_rows.pkl", "wb"))

# ---- 4. pace: seconds between a machine's room visits (same channel / channel change)
pace = collections.defaultdict(list)
bym = collections.defaultdict(list)
for v in V:
    if v[0] >= P0 - 3600:
        bym[v[4]].append(v)
for m, vs in bym.items():
    k = "patrol" if m == PATROL else ("scraper" if m not in traders else None)
    if not k:
        continue
    for a, b in zip(vs, vs[1:]):
        d = b[0] - a[0]
        if 0 < d < 60 and (k == "scraper" or a[0] >= P0):
            pace[(k, a[2] == b[2])].append(d)
for (k, same), xs in sorted(pace.items()):
    print(f"  pace {k:7s} {'same channel' if same else 'channel change'}: median {st.median(xs):.1f} s (n={len(xs):,})")

# ---- 5. the deals: last 24 h, seen in time (ordered) or missed (sold at the first read), profit at our list
ordered = {}
for seller, iid, price, bundle, serial, status, result, mach, created in o.execute(
        "SELECT seller, item_id, price, bundle_size, serial, status, result, machine, created_at FROM buy_orders WHERE created_at >= ?",
        (datetime.fromtimestamp(NOW - 3 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
    ordered.setdefault(buyers.offer_key(seller, iid, price / max(bundle or 1, 1), serial), []).append((str(result or status), mach))
D = collections.Counter(); P = collections.Counter()
for key, iid, each, units, fair, first_seen, sold_at in e.execute(
        "SELECT key, item_id, each, units, fair, first_seen, sold_at FROM offers WHERE first_seen >= ?",
        (datetime.fromtimestamp(NOW - 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),)):
    if trade_items.not_traded(iid) or not fair:
        continue
    cls = "ordered" if key in ordered else ("missed" if sold_at and sold_at <= first_seen else None)
    if not cls:
        continue
    D[cls] += 1
    P[cls] += max(0, buy_rule.list_profit(fair, each, units or 1))
print(f"\nDEALS last 24 h: ordered {D['ordered']} ({P['ordered']/1e6:.1f}M), missed {D['missed']} ({P['missed']/1e6:.1f}M); "
      f"share seen {D['ordered']/max(1,sum(D.values())):.1%} by count, {P['ordered']/max(1,sum(P.values())):.1%} by profit")
po = o.execute("SELECT COUNT(*), SUM(expected_profit), SUM(status='done' AND result LIKE 'bought%') FROM buy_orders WHERE machine = ? AND created_at >= ?",
               (PATROL, datetime.fromtimestamp(P0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))).fetchone()
print(f"  orders made by the patrol since 23:30: {po[0]} (expected {(po[1] or 0)/1e3:.0f}k), bought {po[2]}")
for r in o.execute("SELECT id, created_at, item_name, units, price, expected_profit, status, result, claimed_by FROM buy_orders WHERE machine = ? AND created_at >= ? ORDER BY id",
                   (PATROL, datetime.fromtimestamp(P0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))):
    print("   ", r)
