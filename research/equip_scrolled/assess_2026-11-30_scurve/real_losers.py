"""Our real buys that lost money: each bought lot (the buyer's logs/buys.jsonl) against what its units sold for in our store
(logs/store_sales.jsonl, after the fee) or to the NPC (logs/npc_sales.jsonl).

    python3 real_losers.py [<the buyer's logs folder>]

shortcut: the sale logs name no copy, so a sale is matched to the earliest bought unit of its item still unsold; for
pieces (equipment, NX) to the unsold copy whose planned price (sell_at) is nearest the sale's. Upgrade: log the serial
at each sale. Test orders are left out.
"""
import json, sys
from collections import defaultdict
from datetime import datetime

L = sys.argv[1] if len(sys.argv) > 1 else "/home/bob/MapleMarket-4/logs"
rd = lambda n: [json.loads(l) for l in open(f"{L}/{n}", encoding="utf-8") if l.strip()]
ts = lambda s: datetime.fromisoformat(s).timestamp()
MANUAL = {"2026-11-25T12:53"}     # (owner, 2026-12-01: the Dark Shadow sold to the NPC "was a manual decision so you can remove it")
buys = [dict(b, t=ts(b["at"]), left=b["units"], got=0.0, sold=[]) for b in rd("buys.jsonl")
        if b["at"][:16] not in MANUAL and b.get("outcome") == "bought" and not b.get("skipped") and b.get("kind") != "test order" and b.get("units")]
by_id, by_name = defaultdict(list), defaultdict(list)
for b in buys:
    by_id[b["item_id"]].append(b); by_name[b["name"]].append(b)
sales = [dict(t=ts(s["at"]), pool=by_id[s["item_id"]], units=s["units"], each=s["net"] / s["units"], how="store") for s in rd("store_sales.jsonl")]
for n in rd("npc_sales.jsonl"):
    sales += [dict(t=ts(n["at"]), pool=by_name[i["name"]], units=i["units"], each=float(i["npc_each"]), how="NPC") for i in n["items"]]
unmatched = 0
for s in sorted(sales, key=lambda s: s["t"]):
    u = s["units"]
    while u > 0:
        c = [b for b in s["pool"] if b["left"] > 0 and b["t"] <= s["t"]]
        if not c:
            unmatched += u; break
        b = min(c, key=lambda b: (abs((b.get("sell_at") or 0) * 0.97 - s["each"]) if b["kind"] != "stackable" else 0, b["t"]))
        k = min(u, b["left"]); b["left"] -= k; b["got"] += k * s["each"]; b["sold"].append((s["how"], k, s["each"], s["t"])); u -= k
now = max(b["t"] for b in buys)
tot = defaultdict(lambda: [0, 0, 0.0, 0.0, 0, 0.0, 0, 0.0])   # lots, sold lots, cost of sold units, got, losing lots, lost, unsold lots, their cost
losers = []
for b in buys:
    k = b["kind"] or "other"; n = b["units"] - b["left"]; x = tot[k]; x[0] += 1
    if n:
        pl = b["got"] - n * b["price_each"]; x[1] += 1; x[2] += n * b["price_each"]; x[3] += b["got"]
        if pl < 0:
            x[4] += 1; x[5] -= pl; losers.append((pl, b, n))
    if b["left"]:
        x[6] += 1; x[7] += b["left"] * b["price_each"]
print(f"{len(buys)} real buys, {buys[0]['at'][:10]} to {buys[-1]['at'][:10]}; store or NPC sales of {unmatched} units matched no buy (not ours to judge)")
for k, x in tot.items():
    print(f"  {k:12s} {x[0]:4d} lots; {x[1]:4d} sold (some or all): cost {x[2] / 1e6:6.2f}M, got {x[3] / 1e6:6.2f}M, profit {(x[3] - x[2]) / 1e6:+6.2f}M;"
          f" LOSING {x[4]:3d} lots, lost {x[5] / 1e3:,.0f}k; still unsold {x[6]:3d} lots, cost {x[7] / 1e6:.2f}M")
print(f"\nLOSING BUYS ({len(losers)}): bought | item | kind | units sold | paid each | fair then | got each after fee | days held | lost")
for pl, b, n in sorted(losers, key=lambda z: z[0]):
    how = "+".join(sorted({h for h, *_ in b["sold"]})); d = (max(s[3] for s in b["sold"]) - b["t"]) / 86400
    print(f"  {b['at'][5:16]} | {b['name'][:38]:38s} | {(b['kind'] or 'other')[:9]:9s} | {n:3d}/{b['units']:<3d} | {b['price_each']:>9,.0f} | {(b.get('fair') or 0):>9,.0f} | {b['got'] / n:>9,.0f} {how:5s} | {d:4.1f} | {pl:>9,.0f}")
old = sorted((b for b in buys if b["left"] and now - b["t"] > 4 * 86400), key=lambda b: -b["left"] * b["price_each"])
print(f"\nUNSOLD FOR 4+ DAYS ({len(old)} lots, cost {sum(b['left'] * b['price_each'] for b in old) / 1e6:.2f}M): bought | item | kind | units left | paid each | fair then")
for b in old:
    print(f"  {b['at'][5:16]} | {b['name'][:38]:38s} | {(b['kind'] or 'other')[:9]:9s} | {b['left']:3d}/{b['units']:<3d} | {b['price_each']:>9,.0f} | {(b.get('fair') or 0):>9,.0f}")
