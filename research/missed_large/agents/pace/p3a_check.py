# Is the no-order record the same before and after 12-09 16:17 UTC (the 'why' field's start)? Raw edge rows per day.
import sys, json, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large/agents/pace"); from pc import *
E = json.load(open(D + "edge_offers.json")); print("edge rows", len(E), "keys", sorted(E[0].keys()))
cut = ts("2026-12-09T16:17:00Z")
c = collections.defaultdict(collections.Counter)
for e in E:
    f, s = ts(e["first_seen"]), ts(e["sold_at"]); day = cst(f, "%m-%d") + (" pre" if f < cut else " post") if cst(f, "%m-%d") == "12-09" else cst(f, "%m-%d")
    why = (e.get("why") or "")
    c[day]["rows"] += 1; c[day]["why set"] += bool(why); c[day]["why sold-before"] += "sold before" in why
    c[day]["sold_at == first_seen"] += s is not None and abs(s - f) < 1
    c[day]["why empty, sold_at == first_seen"] += (not why) and s is not None and abs(s - f) < 1
    c[day]["why empty, sold later"] += (not why) and s is not None and abs(s - f) >= 1
    c[day]["why empty, never sold"] += (not why) and s is None
    c[day]["why set, sold_at != first_seen"] += bool(why) and (s is None or abs(s - f) >= 1)
    c[day]["has order_id"] += bool(e.get("order_id"))
    if why and "sold before" not in why: c[day]["why other"] += 1
cols = ["rows", "why set", "why sold-before", "why other", "sold_at == first_seen", "why empty, sold_at == first_seen", "why empty, sold later", "why empty, never sold", "why set, sold_at != first_seen", "has order_id"]
print("day | " + " | ".join(cols))
for d in sorted(c): print(f"{d:10s} | " + " | ".join(f"{c[d][k]:5d}" for k in cols))
print("why values:", collections.Counter((e.get("why") or "")[:40] for e in E).most_common(8))
raw = json.load(open(D + "deals.json"))
o = collections.defaultdict(collections.Counter)
for d in raw:
    if d["t"] and d["t"] >= ts("2026-12-05T06:00:00Z"):
        day = cst(d["t"], "%m-%d"); o[day][d["src"]] += 1; o[day]["skipped"] += d["outcome"] == "skipped"; o[day]["crash stars"] += crash(d)
print("deals.json per day:", {d: dict(v) for d, v in sorted(o.items())})
ex = [e for e in E if ts(e["first_seen"]) > cut][:1]
print("a post-cut row:", {k: (v if k not in ("seller",) else "<hidden>") for k, v in ex[0].items()})
