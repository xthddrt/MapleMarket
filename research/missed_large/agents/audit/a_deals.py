"""Audit build A: my own deal table from the RAW extracts (orders + verdicts + edge rows), each deal tied to the shop
read (a scans row) that found it. Writes deals_audit.json in the data folder. Reads no derived table of the lead's.

Deal sources
  order    every buy order (4,824 since 11-12). t = the scraper's seen_at (created_at when seen_at was moved later by a
           re-sighting). ep = expected_profit.
  noorder  edge rows with no order: before 12-09 16:17 UTC those first known from a sale (sold_at == first_seen), after it
           every row (they all carry a why). ep = buy_rule.list_profit(fair, each, units).
  unsold   edge rows before the cut read unsold (sold_at != first_seen) with no order of the same offer key.
Outcome classes are mine (from the result text, then the packet verdict), not ml.orders()'s.
"""
import csv, gzip, json, collections, re, bisect, os, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml, buy_rule
D = ml.D
OUT = D + "agents/audit/"
os.makedirs(OUT, exist_ok=True)
C = collections.Counter
CUT = ml.ts("2026-12-09T16:17:00Z")
CRASH = (ml.ts("2026-12-08T18:00:00Z"), ml.ts("2026-12-09T18:00:00Z"))

def okey(seller, iid, each, serial): return f"{(seller or '').lower()}|{iid}|{serial or round(each, 2)}"   # buyers.offer_key

def order_class(res, verdict):
    """(class, reason): class in bought / skipped / lost."""
    r = res or ""
    if r.startswith("bought"): return "bought", ""
    if r.startswith("skipped: over the line"): return "skipped", "over the low line"
    if r.startswith("a throwing-star set"): return "skipped", "star ceiling (buyer's rule)"
    if "not worth a trip" in r or "bringing" in r: return "skipped", "not worth a trip (buyer's rule)"
    if r.startswith("declined by the buy rule"): return "skipped", "declined by the buyer's rule"
    if "test cancelled" in r or "buying is off" in r: return "skipped", "test / buying off"
    if r.startswith("skipped: seen"): return "lost", "too old: no buyer within 60 min"
    if "can't afford" in r: return "lost", "buyer short of mesos"
    if "login limit" in r: return "lost", "buyer at its login limit"
    if "sold before the click" in r: return "lost", "sold: " + ("while the buyer was inside" if verdict == "sold_inside" else "before the buyer got in")
    if "sold before we got there" in r: return "lost", "sold: before the buyer got in"
    if r.startswith("not seen"):
        return "lost", {"no_shop": "shop gone", "full": "shop full (others inside)", "sold_before": "sold: before the buyer got in",
                        "sold_inside": "sold: while the buyer was inside"}.get(verdict, "shop or offer not there")
    return "lost", "error / other"

orders = json.load(open(D + "buy_orders.json"))
verd = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
edge = json.load(open(D + "edge_offers.json"))
star_ids = {e["item_id"] for e in edge if e["kind"] == "stars"}
kind_of = {}
for e in edge: kind_of.setdefault(e["item_id"], e["kind"])
print("star item ids in the edge rows:", sorted(star_ids), "names", sorted({e["name"] for e in edge if e["kind"] == "stars"}))
print("order items in 2070000-2079999 / 2330000-2339999 not among them:",
      sorted({(o["item_id"], o["item_name"]) for o in orders if (2070000 <= o["item_id"] < 2080000 or 2330000 <= o["item_id"] < 2340000) and o["item_id"] not in star_ids}))
is_star = lambda iid: iid in star_ids or 2070000 <= iid < 2080000

deals = []
okeys = collections.defaultdict(list)
for o in orders:
    v = verd.get(o["id"]) or {}
    seen, created = ml.ts(o["seen_at"]), ml.ts(o["created_at"])
    t = created if seen > created + 60 else seen
    cls, why = order_class(o.get("result"), v.get("verdict"))
    d = {"src": "order", "id": o["id"], "t": t, "created": created, "ep": o.get("expected_profit") or 0.0, "item_id": o["item_id"], "item": o["item_name"],
         "star": is_star(o["item_id"]), "kind": kind_of.get(o["item_id"]), "seller": o["seller"], "seller_id": o["seller_id"], "channel": o["channel"],
         "room": o["room"], "machine": o["machine"], "cls": cls, "why": why, "verdict": v.get("verdict"), "result": (o.get("result") or "")[:60],
         "purpose": o.get("purpose"), "units": o["units"], "each": o["price"] / max(o["bundle_size"] or 1, 1), "fair": o["fair"],
         "entered": ml.ts(v.get("entered_at")), "claimed": ml.ts(o.get("claimed_at")), "done": ml.ts(o.get("done_at")),
         "key": okey(o["seller"], o["item_id"], o["price"] / max(o["bundle_size"] or 1, 1), o["serial"])}
    deals.append(d); okeys[d["key"]].append(d)

n_dup = C()
for e in edge:
    t = ml.ts(e["first_seen"])
    ep = buy_rule.list_profit(e["fair"], e["each"], e["units"]) if e.get("fair") else 0.0
    if t < CUT:
        sold_first = e["sold_at"] == e["first_seen"]
        cls, why = ("noorder", "sold before we read it") if sold_first else ("unsold", "read unsold")
    else:
        w = e["why"] or ""
        cls, why = ("noorder", "sold before we read it") if "sold before" in w else ("noorder_skip", re.sub(r" \(\d+\)", "", w)[:45])
    prior = [o for o in okeys.get(e["key"], []) if -86400 <= o["t"] - t <= 60]   # an order of the same offer up to a day before
    if cls == "unsold":
        if e["key"] in okeys: continue          # it is its order: counted there
    lows = json.loads(e["lows"]) if e.get("lows") else None
    d = {"src": cls, "id": e["rid"], "t": t, "ep": ep, "item_id": e["item_id"], "item": e["name"], "star": e["kind"] == "stars", "kind": e["kind"],
         "seller": e["seller"], "seller_id": None, "channel": e["channel"], "room": e["room"], "machine": None, "cls": cls, "why": why,
         "units": e["units"], "each": e["each"], "fair": e["fair"], "key": e["key"],
         "dup_order": [o["id"] for o in prior] or None, "dup_cls": [o["cls"] for o in prior] or None,
         "line": None if lows is None else "refused" if lows.get("over") and lows.get("on") else "ok"}
    if prior: n_dup[(cls, tuple(d["dup_cls"]), ep >= ml.BIG)] += 1
    deals.append(d)
print("deals", C(d["src"] for d in deals), "edge rows with an order of the same key up to a day before:", dict(n_dup))

# ---- the shop read that found each deal: same channel, room and seller name, nearest in time; else same channel / room within 30 s
by_name = collections.defaultdict(list); by_room = collections.defaultdict(list)
for i, d in enumerate(deals):
    by_name[(d["channel"], d["room"], (d["seller"] or "").lower())].append(i)
    by_room[(d["channel"], d["room"])].append(d["t"])
for v in by_room.values(): v.sort()
cand = collections.defaultdict(list); near = collections.defaultdict(list)
n = 0
for r in csv.reader(gzip.open(D + "scans_all.csv.gz", "rt", newline="")):
    n += 1
    if not r[3] or not r[4]: continue
    ch, room = int(r[3]), int(r[4])
    k = (ch, room, r[5].lower())
    hit = k in by_name
    ts_ = by_room.get((ch, room))
    if not hit and not ts_: continue
    t = ml.ts(r[1])
    row = (t, ml.ts(r[2]) if r[2] else None, int(r[6]) if r[6] else None, int(r[7]) if r[7] else None, int(r[8]) if r[8] else None, r[9], int(r[0]), r[5])
    if hit: cand[k].append(row)
    else:
        j = bisect.bisect_left(ts_, t - 30)
        if j < len(ts_) and ts_[j] <= t + 30: near[(ch, room)].append(row)
print("scan rows", n, "kept by name", sum(len(v) for v in cand.values()), "kept by room", sum(len(v) for v in near.values()))

for d in deals:
    c = cand.get((d["channel"], d["room"], (d["seller"] or "").lower()), [])
    best = min(c, key=lambda s: abs(d["t"] - s[0]), default=None)
    how = "name"
    if best is None or abs(d["t"] - best[0]) > 180:
        c2 = [s for s in near.get((d["channel"], d["room"]), []) if abs(d["t"] - s[0]) <= 30 and (d["machine"] is None or s[5] == d["machine"])]
        b2 = min(c2, key=lambda s: abs(d["t"] - s[0]), default=None)
        if b2 is not None and (best is None or abs(d["t"] - b2[0]) < abs(d["t"] - best[0])): best, how = b2, "room"
    if best is None:
        d.update(scan=None, how=None); continue
    d.update(scan=best[6], t_read=best[0], t_started=best[1], sid=best[2], shop_id=best[3], crawl_id=best[4], scan_machine=best[5], how=how,
             dt=d["t"] - best[0], n_name=len(c), read_name=best[7] if how == "room" else None)
    # every read of this seller's shop in this room (to see re-reads): times of the other reads with the same shop id
    d["same_shop_reads"] = sorted(s[0] for s in c if s[3] is not None and s[3] == best[3] and s[2] == best[2])

def band(x):
    a = abs(x)
    return "0-2" if a <= 2 else "2-5" if a <= 5 else "5-15" if a <= 15 else "15-60" if a <= 60 else "60-180" if a <= 180 else "180-600" if a <= 600 else "600-3600" if a <= 3600 else "1h+"
for src in ("order", "noorder", "noorder_skip", "unsold"):
    for per, f in (("before the cut", lambda d: d["t"] < CUT), ("after the cut", lambda d: d["t"] >= CUT)):
        S = [d for d in deals if d["src"] == src and f(d)]
        if not S: continue
        print("%-12s %-14s n %5d  no read found %4d  by room %3d | |deal - read| s:" % (src, per, len(S), sum(d["scan"] is None for d in S),
              sum(d.get("how") == "room" for d in S)), dict(sorted(C(band(d["dt"]) for d in S if d["scan"] is not None).items())),
              "| sign:", dict(C("deal before read" if d["dt"] < -0.5 else "after" if d["dt"] > 0.5 else "same" for d in S if d["scan"] is not None)),
              "| machine differs:", sum(d["machine"] is not None and d["scan"] is not None and d["machine"] != d["scan_machine"] for d in S))
print("orders by month part with no read within 180 s:", dict(C(ml.cst(d["t"], "%m-%d") for d in deals if d["src"] == "order" and (d["scan"] is None or abs(d["dt"]) > 180))))
print("no-orders with no read within 180 s:", dict(C(ml.cst(d["t"], "%m-%d") for d in deals if d["src"] != "order" and (d["scan"] is None or abs(d["dt"]) > 180))))
print("seller id: order's own vs the read's:", C((d["seller_id"] is not None, d.get("sid") is not None, d["seller_id"] == d.get("sid")) for d in deals if d["src"] == "order" and d["scan"] is not None and abs(d["dt"]) <= 180))
json.dump(deals, open(OUT + "deals_audit.json", "w"))
print("written", OUT + "deals_audit.json", len(deals))
