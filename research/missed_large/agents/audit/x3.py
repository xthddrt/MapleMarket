"""Audit, step 3: the odd order results by day, the edge rows read unsold with no order, units on the no-orders."""
import json, collections, re, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml, buy_rule
D = ml.D
C = collections.Counter
O = json.load(open(D + "buy_orders.json"))
V = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
E = json.load(open(D + "edge_offers.json"))
norm = lambda s: re.sub(r"\d[\d,.]*", "#", s or "")
CUT = "2026-12-09T16:17"
day = lambda o: ml.cst(ml.ts(o["seen_at"]), "%m-%d")

seen = set()
print("one full example of each result pattern that is not bought / sold before / not seen")
for o in O:
    p = norm(o.get("result"))[:40]
    if p in seen or p.startswith(("bought", "not bought: sold before the click", "not seen")): continue
    seen.add(p); print("  id %d %s | item %s | ep %s | verdict %s\n      %s" % (o["id"], o["seen_at"][:19], o["item_name"], o["expected_profit"],
                       (V.get(o["id"]) or {}).get("verdict"), (o.get("result") or "")[:330]))

print("\nby CST day: star declines, not-worth-a-trip, too old, over the line, declined, can't afford, login limit (count / large)")
pat = {"star": "a throwing-star set", "trip": "bringing", "old": "skipped: seen", "line": "skipped: over the line", "declined": "declined by the buy rule",
       "mesos": "can't afford", "login": "login limit"}
tab = collections.defaultdict(C)
for o in O:
    r = o.get("result") or ""
    for k, s in pat.items():
        if s in r:
            tab[day(o)][k] += 1
            if (o["expected_profit"] or 0) >= 250000: tab[day(o)][k + " L"] += 1
for d in sorted(tab): print("  ", d, dict(tab[d]))

print("\nstar orders (item name has Star/Stars or kind by id 207xxxx) by CST day and result head")
st = collections.defaultdict(C)
for o in O:
    if 2070000 <= o["item_id"] < 2080000: st[day(o)][norm(o.get("result"))[:22]] += 1
for d in sorted(st): print("  ", d, dict(st[d]))

def okey(seller, iid, each, serial): return f"{(seller or '').lower()}|{iid}|{serial or round(each, 2)}"
keys = {okey(o["seller"], o["item_id"], o["price"] / max(o["bundle_size"] or 1, 1), o["serial"]) for o in O}
print("\nedge rows before the cut read unsold (sold_at != first_seen) with no order of the same key")
for e in E:
    if e["first_seen"] < CUT and e["sold_at"] != e["first_seen"] and e["key"] not in keys:
        print("   %s (CST %s) %-40s %s x%d each %.0f fair %.0f ep %.0f sold_at %s" % (e["first_seen"], ml.cst(ml.ts(e["first_seen"])), e["name"][:40], e["kind"],
              e["units"], e["each"], e["fair"], buy_rule.list_profit(e["fair"], e["each"], e["units"]), e["sold_at"]))

print("\nunits on the no-orders: before the cut the sale rows carry the sold units, after it always 1")
for kind in ("stat scroll", "etc", "NX", "equipment", "stars"):
    b = [e for e in E if e["first_seen"] < CUT and e["sold_at"] == e["first_seen"] and e["kind"] == kind]
    a = [e for e in E if e["first_seen"] >= CUT and "sold before" in (e["why"] or "") and e["kind"] == kind]
    ep_units = sum(buy_rule.list_profit(e["fair"], e["each"], e["units"]) for e in b)
    ep_one = sum(buy_rule.list_profit(e["fair"], e["each"], 1) for e in b)
    print("   %-12s before: n %d, units>1 %d, mesos with units %.1fM, with 1 unit %.1fM | after: n %d, units>1 %d" % (
        kind, len(b), sum(e["units"] > 1 for e in b), ep_units / 1e6, ep_one / 1e6, len(a), sum(e["units"] > 1 for e in a)))
print("   orders since 12-05: units > 1:", C((("stat/etc" if 2000000 <= o["item_id"] < 5000000 else "other"), o["units"] > 1) for o in O if o["created_at"] >= "2026-12-05T19:33"))
bigb = [e for e in E if e["first_seen"] < CUT and e["sold_at"] == e["first_seen"]]
print("   large before the cut with units: %d, with 1 unit: %d" % (sum(buy_rule.list_profit(e["fair"], e["each"], e["units"]) >= 250000 for e in bigb),
      sum(buy_rule.list_profit(e["fair"], e["each"], 1) >= 250000 for e in bigb)))

print("\nno-order rows whose fair looks odd: ep by kind, top 12 ep overall (no names of sellers)")
rows = sorted(((buy_rule.list_profit(e["fair"], e["each"], e["units"]), e) for e in E if (e["sold_at"] == e["first_seen"] if e["first_seen"] < CUT else bool(e["why"]))),
              key=lambda x: -x[0])
for ep, e in rows[:25]:
    print("   %s %-38s %-11s x%d each %.0f fair %.0f ep %.0f why %s" % (ml.cst(ml.ts(e["first_seen"])), e["name"][:38], e["kind"], e["units"], e["each"], e["fair"], ep, (e["why"] or "")[:25]))
