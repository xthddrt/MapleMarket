"""Audit, step 2: order results x verdicts, the low line on the no-orders, and edge rows against orders by the server's
own offer key (seller lower | item | serial or price each)."""
import json, collections, re, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml
D = ml.D
C = collections.Counter
O = json.load(open(D + "buy_orders.json"))
V = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
E = json.load(open(D + "edge_offers.json"))
norm = lambda s: re.sub(r"\d[\d,.]*", "#", s or "")[:70]

print("result pattern x verdict")
for (r, v), n in sorted(C((norm(o.get("result")), (V.get(o["id"]) or {}).get("verdict")) for o in O).items(), key=lambda x: -x[1]):
    print("  %5d  %-72s %s" % (n, r, v))

print("\ncreated - seen outliers (over 60 s either way)")
for o in O:
    d = ml.ts(o["created_at"]) - ml.ts(o["seen_at"])
    if abs(d) > 60:
        print("  id %d created %s seen %s d %.0f s machine %s result %s ep %s" % (o["id"], o["created_at"], o["seen_at"], d, o["machine"],
              norm(o.get("result"))[:40], o["expected_profit"]))

def okey(seller, iid, each, serial): return f"{(seller or '').lower()}|{iid}|{serial or round(each, 2)}"
CUT = "2026-12-09T16:17"
by_key = collections.defaultdict(list)
for o in O: by_key[okey(o["seller"], o["item_id"], o["price"] / max(o["bundle_size"] or 1, 1), o["serial"])].append(o)
print("\norders", len(O), "distinct offer keys", len(by_key), "keys with 2+ orders", sum(len(v) > 1 for v in by_key.values()),
      "orders beyond the first of their key", sum(len(v) - 1 for v in by_key.values()))
since5 = [o for o in O if o["created_at"] >= "2026-12-05T19:33"]
k5 = collections.defaultdict(list)
for o in since5: k5[okey(o["seller"], o["item_id"], o["price"] / max(o["bundle_size"] or 1, 1), o["serial"])].append(o)
print("orders since 12-05 19:33Z", len(since5), "distinct keys", len(k5), "beyond the first", sum(len(v) - 1 for v in k5.values()))
print(" serial set on orders", sum(bool(o["serial"]) for o in O), "first", next((o["created_at"] for o in O if o["serial"]), None))
print(" edge keys ending in a serial-like (non-price) part", sum(not re.fullmatch(r"[\d.]+", e["key"].rsplit("|", 1)[1]) for e in E),
      [e["key"].split("|", 1)[1] for e in E if e["kind"] == "equipment"][:3])

def kind_no(e):
    if e["first_seen"] < CUT: return "sold before" if e["sold_at"] == e["first_seen"] else "read unsold"
    return "sold before" if "sold before" in (e["why"] or "") else "why: " + re.sub(r"\(\d+\)", "(n)", e["why"] or "")[:40]

print("\nedge rows by period and kind, and whether an order has the same key")
tab = C()
for e in E:
    os_ = by_key.get(e["key"], [])
    t = ml.ts(e["first_seen"])
    near = [o for o in os_ if abs(ml.ts(o["seen_at"]) - t) <= 600]
    tab[("before cut" if e["first_seen"] < CUT else "after cut", kind_no(e), "order same key" if os_ else "no order", "within 10 min" if near else "-")] += 1
for k, n in sorted(tab.items()): print("  %5d  %s" % (n, k))

print("\nno-order 'sold before' rows that have an order with the same key: time from the edge first_seen to the order's seen_at (s)")
rows = []
for e in E:
    if kind_no(e) != "sold before": continue
    for o in by_key.get(e["key"], []):
        rows.append((ml.ts(o["seen_at"]) - ml.ts(e["first_seen"]), e, o))
rows.sort(key=lambda r: r[0])
for d, e, o in rows:
    ep = ml.edge.__globals__  # noqa
print("  n pairs", len(rows), "hist of dt:", C("%+d h" % round(d / 3600) if abs(d) > 1800 else "%+d min" % round(d / 60) for d, e, o in rows).most_common(40))
import buy_rule
for d, e, o in rows[:60]:
    print("   dt %8.0f s  edge %s %s x%s each %s kind %s ep %.0f sold_units %s | order id %d seen %s units %s ep %s result %s verdict %s" % (
        d, e["first_seen"], e["name"][:28], e["units"], e["each"], e["kind"], buy_rule.list_profit(e["fair"], e["each"], e["units"]), e["sold_units"],
        o["id"], o["seen_at"][5:19], o["units"], o["expected_profit"], norm(o.get("result"))[:30], (V.get(o["id"]) or {}).get("verdict")))

print("\nlows on the edge rows (after the cut)")
lc = C()
for e in E:
    if e["first_seen"] < CUT: continue
    l = json.loads(e["lows"]) if e["lows"] else None
    ep = buy_rule.list_profit(e["fair"], e["each"], e["units"])
    lc[(kind_no(e)[:12], "no lows" if l is None else "over+on" if l.get("over") and l.get("on") else "over, line off" if l.get("over") else "under the line",
        "large" if ep >= 250000 else "small")] += 1
for k, n in sorted(lc.items()): print("  %5d  %s" % (n, k))
print(" orders with lows", sum(bool(o["lows"]) for o in O), "first", next((o["created_at"] for o in O if o["lows"]), None))
oc = C()
for o in O:
    if not o["lows"]: continue
    l = json.loads(o["lows"])
    oc[("over+on" if l.get("over") and l.get("on") else "over, line off" if l.get("over") else "under", norm(o.get("result"))[:24])] += 1
for k, n in sorted(oc.items(), key=lambda x: -x[1])[:25]: print("  %5d  %s" % (n, k))

print("\nedge units vs sold_units, sold-before rows")
print("  before cut:", C((e["units"], e["sold_units"]) for e in E if e["first_seen"] < CUT and kind_no(e) == "sold before").most_common(12))
print("  after cut:", C((e["units"], e["sold_units"]) for e in E if e["first_seen"] >= CUT and kind_no(e) == "sold before").most_common(12))
print("  stars units before / after:", C(e["units"] for e in E if e["kind"] == "stars" and e["first_seen"] < CUT).most_common(5),
      C(e["units"] for e in E if e["kind"] == "stars" and e["first_seen"] >= CUT).most_common(5))
