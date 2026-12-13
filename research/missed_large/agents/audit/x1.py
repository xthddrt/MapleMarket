"""Audit, step 1: what is in the raw order / verdict / tries / edge extracts (no derived tables read)."""
import json, collections, sys
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large")
import ml
D = ml.D
C = collections.Counter

O = json.load(open(D + "buy_orders.json"))
V = json.load(open(D + "order_verdicts.json"))
T = json.load(open(D + "order_tries.json"))
E = json.load(open(D + "edge_offers.json"))
print("orders", len(O), "ids", O[0]["id"], O[-1]["id"], "unique ids", len({o["id"] for o in O}))
print(" created", O[0]["created_at"], "..", max(o["created_at"] for o in O))
print(" keys", sorted(O[0]))
print(" status", C(o["status"] for o in O))
print(" purpose", C(o["purpose"] for o in O))
print(" result head", C((o.get("result") or "")[:22] for o in O).most_common(40))
print(" seller_id null", sum(o["seller_id"] is None for o in O), "first with id", next(o["created_at"] for o in O if o["seller_id"]))
print(" seen_at null", sum(not o.get("seen_at") for o in O))
print(" seen_at tz forms", C((o.get("seen_at") or "")[-6:] if not (o.get("seen_at") or "").endswith("Z") else "Z" for o in O).most_common(5))
print(" created tz forms", C("Z" if o["created_at"].endswith("Z") else o["created_at"][-6:] for o in O))
d = [ml.ts(o["created_at"]) - ml.ts(o["seen_at"]) for o in O if o.get("seen_at")]
d.sort(); print(" created - seen s: min %.1f p1 %.1f med %.1f p99 %.1f max %.1f" % (d[0], d[len(d) // 100], d[len(d) // 2], d[-len(d) // 100], d[-1]))
print(" expected_profit null/0", sum(not o.get("expected_profit") for o in O))
print(" raced_by / passed_by non-null", sum(bool(o.get("raced_by")) for o in O), sum(bool(o.get("passed_by")) for o in O))
print(" retries", C(o.get("retries") for o in O))
print()
print("verdicts", len(V), "unique order ids", len({v["order_id"] for v in V}), "keys", sorted(V[0]))
print(" verdict", C(v["verdict"] for v in V))
oid = {o["id"] for o in O}
print(" verdicts without an order", sum(v["order_id"] not in oid for v in V))
vid = {v["order_id"] for v in V}
print(" orders without a verdict", sum(o["id"] not in vid for o in O), "of which result head",
      C((o.get("result") or "")[:22] for o in O if o["id"] not in vid).most_common(15))
print()
print("tries", len(T), "unique order ids", len({t["order_id"] for t in T}), "keys", sorted(T[0]))
print(" verdict", C(t["verdict"] for t in T))
print(" tries per order", C(C(t["order_id"] for t in T).values()))
print(" tries order ids in verdicts", sum(t["order_id"] in vid for t in T), "in orders", sum(t["order_id"] in oid for t in T))
vv = {v["order_id"]: v for v in V}
print(" try verdict vs final verdict", C((t["verdict"], vv[t["order_id"]]["verdict"] if t["order_id"] in vv else None) for t in T).most_common(30))
print()
print("edge", len(E), "unique rid", len({e["rid"] for e in E}), "unique key", len({e["key"] for e in E}), "keys", sorted(E[0]))
print(" first_seen", min(e["first_seen"] for e in E), "..", max(e["first_seen"] for e in E))
print(" kind", C(e["kind"] for e in E))
print(" why", C(e["why"] for e in E).most_common(30))
print(" fair null", sum(not e.get("fair") for e in E), "sold_at null", sum(not e["sold_at"] for e in E))
cut = "2026-12-09T16:17"
print(" before the why cut: n", sum(e["first_seen"] < cut for e in E), "why set", sum(bool(e["why"]) for e in E if e["first_seen"] < cut),
      "sold_at == first_seen", sum(e["sold_at"] == e["first_seen"] for e in E if e["first_seen"] < cut))
print(" after the cut: n", sum(e["first_seen"] >= cut for e in E), "why set", sum(bool(e["why"]) for e in E if e["first_seen"] >= cut),
      "sold_at == first_seen", sum(e["sold_at"] == e["first_seen"] for e in E if e["first_seen"] >= cut),
      "both", sum(bool(e["why"]) and e["sold_at"] == e["first_seen"] for e in E if e["first_seen"] >= cut),
      "why 'sold before' but sold_at != first_seen", sum("sold before" in (e["why"] or "") and e["sold_at"] != e["first_seen"] for e in E if e["first_seen"] >= cut),
      "no why but sold_at == first_seen", sum(not e["why"] and e["sold_at"] == e["first_seen"] for e in E if e["first_seen"] >= cut))
print(" sold_units vs units (rows sold at first sight)", C((e["sold_units"] == e["units"]) for e in E if e["sold_at"] == e["first_seen"]))
print(" lows non-null", sum(bool(e.get("lows")) for e in E))
print(" last_seen == first_seen", sum(e["last_seen"] == e["first_seen"] for e in E))
for e in E[:3] + E[-3:]: print("  ", {k: e[k] for k in e if k not in ("seller", "key")})
for o in O[-3:]: print("  ", {k: o[k] for k in o if k not in ("seller", "seller_id", "title", "claimed_by", "for_account")})
