"""Where a buy order's seconds go, trip by trip (owner, 2026-12-04: "speed up our entire buy order process so that it is
again as fast as a human reliably can consistently do at the 99.9 percentile. so do assess where we can shave").

    <repo>/.venv/bin/python trips.py <buyer checkout> <orders.json> <out.csv> [first day, YYYY-MM-DD]

orders.json: the server's buy_orders rows (ops.db: id, machine, seen_at, created_at, claimed_by, claimed_at, result,
done_at, ...). The buyer's crawl logs give each trip (its start, its orders, the top-speed mark); its packet recording
gives every step's moment (CST):
  seen        a scraper saw the offer (the order's seen_at)
  claimed     the server gave it to us (claimed_at, whole seconds)
  close       our store's close asked (the client's mini-room message, action 1), if it stood
  out         the first portal taken after that (out of our room to the Entrance), if we were in one
  channel     the new channel's map loaded (a set_field carrying the character), if the channel changed
  portal      the order's room's portal taken
  room        the room's map loaded
  visit       the shop's visit asked
  list        the shop's item list in
  buy         the first buy asked (the client's shop_buy)
  bought      the server's answer (our mesos changed)
"""
import csv, glob, gzip, json, os, re, struct, sys
from datetime import datetime, timedelta, timezone

CK, ORD, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
FIRST = sys.argv[4] if len(sys.argv) > 4 else "2026-11-30"
sys.path.insert(0, CK)
import packet_shop as ps, packet_numbers   # noqa: E402

CST = timezone(timedelta(hours=-6))
iso = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
od = json.load(open(ORD))
cols = od["cols"]
orders = {r[cols.index("id")]: dict(zip(cols, r)) for r in od["rows"]}

# the trips, from the crawl logs
trips = []
for path in sorted(glob.glob(os.path.join(CK, "logs", "crawl_*.log"))):
    m = re.search(r"crawl_(\d{4}-\d{2}-\d{2})_(\d{6})\.log", path)
    if not m or m.group(1) < FIRST[:10] and m.group(1) < (datetime.fromisoformat(FIRST) - timedelta(days=1)).strftime("%Y-%m-%d"):
        continue
    start = datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M%S").replace(tzinfo=CST)
    cur, last, top_next = None, start, False
    for line in open(path, errors="replace"):
        if "  top speed:" in line:   # (logged before its trip's line, with the store's close)
            top_next = True
        t = re.match(r"=== buy order trip, (\d\d):(\d\d):(\d\d): channel (\d+) room (\d+): (.*)", line)
        if t:
            at = last.replace(hour=int(t.group(1)), minute=int(t.group(2)), second=int(t.group(3)), microsecond=0)
            if at < last - timedelta(hours=1):
                at += timedelta(days=1)
            last = at
            top_next_used = True
            cur = {"start": at.timestamp(), "ch": int(t.group(4)), "room": int(t.group(5)), "orders": [], "top": top_next,
                   "store_closed": False, "lines": []}
            trips.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("=== back to waiting"):
            top_next = False
        if line.startswith("=== ") and "buy order trip" not in line:
            if "our store closed first" in line and trips and trips[-1] is cur:
                pass
            cur = None
            continue
        cur["lines"].append(line.rstrip())
        if "top speed:" in line:
            cur["top"] = True
        for o in re.findall(r"order (\d+)", line):
            if int(o) not in cur["orders"]:
                cur["orders"].append(int(o))
trips = [t for t in trips if t["orders"] and datetime.fromtimestamp(t["start"], CST).strftime("%Y-%m-%d") >= FIRST]
print(len(trips), "trips with orders since", FIRST)

# the packet events of interest, from every recording that can overlap
lo = min(t["start"] for t in trips) - 120
WANT_C = {"mini_room_action", "enter_portal", "shop_buy", "change_channel"}
WANT_S = {"set_field", "shop_header", "shop_item_list", "own_stat_changed"}
ev = []
for path in sorted(glob.glob(os.path.join(CK, "captures", "packets", "proxy-*.jsonl*"))):
    if os.path.getmtime(path) < lo:
        continue
    op = gzip.open if path.endswith(".gz") else open
    for line in op(path, "rt"):
        if '"opcode"' not in line:
            continue
        r = json.loads(line)
        t = r.get("time_ns", 0) / 1e9
        if t < lo:
            continue
        sn, cn = ps._MSG_NAMES[packet_numbers.for_time(r["time_ns"])["name"]]
        cl = r.get("direction") == "client_to_server"
        name = (cn if cl else sn).get(int(r["opcode"], 16))
        if name not in (WANT_C if cl else WANT_S):
            continue
        b = bytes.fromhex(r["body_hex"])
        if name == "own_stat_changed" and ps.stat_mesos(b) is None:
            continue
        a = struct.unpack_from("<I", b, 2)[0] if name in ("mini_room_action", "shop_buy") and len(b) >= 6 else None
        ev.append((t, ("C " if cl else "S ") + name, len(b), a))
ev.sort()
print(len(ev), "packet events")


def first(kind, t0, t1, pred=lambda e: True):
    for e in ev:
        if e[0] < t0:
            continue
        if e[0] > t1:
            return None
        if e[1] == kind and pred(e):
            return e[0]
    return None


rows = []
for k, tr in enumerate(trips):
    os_ = [orders[i] for i in tr["orders"] if i in orders]
    if not os_:
        continue
    seen = min(iso(o["seen_at"]) for o in os_ if o["seen_at"])
    claimed = min(iso(o["claimed_at"]) for o in os_ if o["claimed_at"])
    end = (trips[k + 1]["start"] if k + 1 < len(trips) else tr["start"] + 90)
    end = min(end, max(iso(o["done_at"]) for o in os_ if o["done_at"]) + 5)
    t0 = seen - 1
    close = first("C mini_room_action", t0, tr["start"] + 1, lambda e: e[3] == 1)
    out = first("C enter_portal", close or tr["start"] - 3, end)
    visit = first("C mini_room_action", tr["start"] - 3, end, lambda e: e[3] == 2)
    if visit is None:
        continue
    portal = None   # (the last portal taken before the visit: into the order's room)
    for e in ev:
        if e[0] >= visit:
            break
        if e[0] > (close or tr["start"] - 3) and e[1] == "C enter_portal":
            portal = e[0]
    room = first("S set_field", portal, visit) if portal else None
    entrance = first("S set_field", out, out + 5) if close and out else None   # (the Entrance's map in, after our room)
    chan = None   # (the last map load carrying the character before the room's portal: a new channel)
    for e in ev:
        if e[0] >= (portal or visit):
            break
        if e[0] > (close or tr["start"] - 3) and e[1] == "S set_field" and e[2] >= 1000:
            chan = e[0]
    lst = first("S shop_item_list", visit, visit + 5)
    buy = first("C shop_buy", visit, end, lambda e: e[3] == 3)
    bought = first("S own_stat_changed", buy, buy + 5) if buy else None
    best = max((o.get("expected_profit") or 0) for o in os_)
    outcome = "bought" if any((o.get("result") or "").startswith("bought") for o in os_) else (os_[0].get("result") or "")[:40]
    rows.append({"trip": datetime.fromtimestamp(tr["start"], CST).strftime("%m-%d %H:%M:%S"), "orders": len(os_), "top": int(tr["top"]),
                 "best_profit": best, "outcome": outcome, "same_channel": int(chan is None), "store": int(close is not None),
                 "seen": seen, "claimed": claimed, "close": close, "out": out if close else None, "entrance": entrance, "channel": chan, "portal": portal,
                 "room": room, "visit": visit, "list": lst, "buy": buy, "bought": bought,
                 "lines": " | ".join(l.strip() for l in tr["lines"] if re.search(r"channel \d+ -> |rushed in|open in|at the row|walk to", l))})
with open(OUT, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(len(rows), "trips timed ->", OUT)
