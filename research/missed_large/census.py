# Large deals of the last 7 days: every offer the buy rule takes with 250k+ expected profit, and what became of it.
import json, sys, collections, re
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import buy_rule
D = "/home/bob/missed-large-2026-12-13/"
BIG = 250_000
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
edge = json.load(open(D + "edge_offers.json")); orders = json.load(open(D + "buy_orders.json"))
verd = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
now = max(ts(o["created_at"]) for o in orders); t0 = now - timedelta(days=7)
print("window", t0.isoformat()[:16], "to", now.isoformat()[:16], "UTC")
# --- orders
def klass(o):
    r = (o.get("result") or ""); v = (verd.get(o["id"]) or {}).get("verdict")
    if r.startswith("bought") or v == "bought": return "bought"
    if v: return "missed: " + v
    if r.startswith("skipped"): return "skipped: " + r[9:40].split(":")[0]
    if r.startswith("not bought"): return "missed: " + r[12:50]
    if r.startswith("not seen"): return "missed: not seen"
    return (o["status"] + ": " + r[:40]) if r else o["status"]
O = [o for o in orders if ts(o["created_at"]) >= t0]
for o in O: o["k"] = klass(o); o["ep"] = o.get("expected_profit") or 0
print(f"\nbuy orders in the window: {len(O)}; 250k+: {sum(o['ep'] >= BIG for o in O)}")
def table(rows, key, val):
    c = collections.defaultdict(lambda: [0, 0.0])
    for r in rows: c[key(r)][0] += 1; c[key(r)][1] += val(r)
    for k, (n, m) in sorted(c.items(), key=lambda x: -x[1][1]): print(f"  {str(k)[:58]:58s} {n:5d}  {m/1e6:8.1f}M")
print("ALL orders by outcome:"); table(O, lambda o: o["k"], lambda o: o["ep"])
print("250k+ orders by outcome:"); table([o for o in O if o["ep"] >= BIG], lambda o: o["k"], lambda o: o["ep"])
print("purposes:", collections.Counter(o.get("purpose") for o in O).most_common(6))
# --- the market edge (every offer the rule takes: read unsold, or already sold when read)
E = [e for e in edge if ts(e["first_seen"]) >= t0]
for e in E:
    e["ep"] = buy_rule.list_profit(e["fair"], e["each"], e["units"]) if e.get("fair") else 0
    e["noorder"] = (e.get("why") or "") != ""
print(f"\nedge rows in the window: {len(E)}; 250k+: {sum(e['ep'] >= BIG for e in E)}")
print("ALL edge rows by why:"); table(E, lambda e: e["why"] or "(read unsold: ordered)", lambda e: e["ep"])
print("250k+ edge rows by why:"); table([e for e in E if e["ep"] >= BIG], lambda e: e["why"] or "(read unsold: ordered)", lambda e: e["ep"])
print("250k+ edge rows by kind:"); table([e for e in E if e["ep"] >= BIG], lambda e: (e["kind"], "no order" if e["noorder"] else "read unsold"), lambda e: e["ep"])
# by day (Regina time = UTC-6)
day = lambda t: (t - timedelta(hours=6)).strftime("%m-%d")
print("\nper day (CST): large no-orders n / M | large orders n / M, of them bought n / M")
days = sorted({day(ts(e["first_seen"])) for e in E})
for d in days:
    ne = [e for e in E if day(ts(e["first_seen"])) == d and e["ep"] >= BIG and e["noorder"]]
    no = [o for o in O if day(ts(o["created_at"])) == d and o["ep"] >= BIG]
    nb = [o for o in no if o["k"] == "bought"]
    print(f"  {d}: no-order {len(ne):3d} {sum(e['ep'] for e in ne)/1e6:6.1f}M | ordered {len(no):3d} {sum(o['ep'] for o in no)/1e6:6.1f}M, bought {len(nb):3d} {sum(o['ep'] for o in nb)/1e6:6.1f}M")
big_no = [e for e in E if e["ep"] >= BIG and e["noorder"]]
print("\nlarge no-orders: profit bands", collections.Counter("250-500k" if e["ep"] < 5e5 else "0.5-1M" if e["ep"] < 1e6 else "1-2M" if e["ep"] < 2e6 else "2M+" for e in big_no))
print("large no-orders: distinct sellers", len({e["seller"] for e in big_no}), "of", len(big_no), "; top seller counts", sorted(collections.Counter(e["seller"] for e in big_no).values(), reverse=True)[:12])
print("large no-orders by channel band:", collections.Counter((e["channel"] - 1) // 10 for e in big_no))
