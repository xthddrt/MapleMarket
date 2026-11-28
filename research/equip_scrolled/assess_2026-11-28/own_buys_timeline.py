"""Our buys by kind: sold or held, time to sell, times listed (each store set-up's PLAN line), price path."""
import glob, json, re, statistics, collections
from datetime import datetime, timedelta
L = "/home/bob/MapleMarket-4/logs"
P = lambda s: datetime.fromisoformat(s).replace(tzinfo=None) if "T" in s else None
buys = [r for r in map(json.loads, open(f"{L}/buys.jsonl")) if r.get("outcome") == "bought"]
sales = [json.loads(l) for l in open(f"{L}/store_sales.jsonl")]
# every listing: (time, kind, name, units, price, fair) from the run logs' PLAN blocks; a block's time = the log's clock
lists = []
for path in sorted(glob.glob(f"{L}/crawl_2026-11-2[5-8]_*.log")):
    day = datetime.strptime(re.search(r"crawl_(\d{4}-\d\d-\d\d)_(\d{6})", path).group(1) + re.search(r"_(\d{6})\.log", path).group(1), "%Y-%m-%d%H%M%S")
    t = day
    for line in open(path, errors="replace"):
        m = re.match(r"=== buy order trip, (\d\d):(\d\d):(\d\d)", line)
        if m:
            c = t.replace(hour=int(m[1]), minute=int(m[2]), second=int(m[3]))
            t = c + timedelta(days=1) if c < t - timedelta(hours=2) else c
        m = re.match(r"\s+(equip|NX|scroll)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair ([\d,]+), cost ([\d,]+)", line)
        if m:
            lists.append((t, m[1], m[2].strip(), int(m[3]), int(m[4].replace(",", "")), int(m[5].replace(",", ""))))
print("listings planned:", len(lists), "| buys:", len(buys), "| store sales:", len(sales))
kind_of = lambda b: "equip" if b["kind"] == "equip piece" else "NX" if b["kind"] == "NX piece" else "scroll"
# FIFO: each sale takes the oldest unsold bought unit of its item
lots = collections.defaultdict(list)
for b in sorted(buys, key=lambda r: r["at"]):
    for _ in range(int(b["units"])):
        lots[b["item_id"]].append({"b": b, "sold": None})
for s in sorted(sales, key=lambda r: r["at"]):
    for _ in range(int(s["units"])):
        lot = next((l for l in lots.get(s["item_id"], []) if l["sold"] is None and l["b"]["at"] <= s["at"]), None)
        if lot: lot["sold"] = s
now = datetime.now()
rows = [l for v in lots.values() for l in v]
print("\nkind    units  sold  held | median h to sell  mean | sold <6h  <24h | sold at / fair-at-buy (median)")
for k in ("equip", "NX", "scroll"):
    R = [l for l in rows if kind_of(l["b"]) == k]
    S = [l for l in R if l["sold"]]
    h = [(P(l["sold"]["at"]) - P(l["b"]["at"])).total_seconds() / 3600 for l in S]
    ratio = [l["sold"]["each"] / l["b"]["fair"] for l in S if l["b"].get("fair")]
    print(f"{k:6s} {len(R):6d} {len(S):5d} {len(R) - len(S):5d} | {statistics.median(h):8.1f} {statistics.mean(h):12.1f} | "
          f"{100 * sum(x < 6 for x in h) / len(R):5.0f}% {100 * sum(x < 24 for x in h) / len(R):5.0f}% | {statistics.median(ratio):.2f}")
# times listed per unit (PLAN lines of that name between its buy and its sale / now)
print("\nkind   listings per unit sold | per unit held | all listings of this kind")
for k in ("equip", "NX", "scroll"):
    per_s, per_h = [], []
    for l in rows:
        if kind_of(l["b"]) != k: continue
        t0 = P(l["b"]["at"]); t1 = P(l["sold"]["at"]) if l["sold"] else now
        n = sum(1 for t, kk, name, u, p, f in lists if name == l["b"]["name"][:len(name)] and t0 <= t <= t1 + timedelta(minutes=5))
        (per_s if l["sold"] else per_h).append(n)
    tot = sum(1 for x in lists if x[1] == k)
    print(f"{k:6s} median {statistics.median(per_s) if per_s else 0:4.0f} mean {statistics.mean(per_s) if per_s else 0:5.1f} | "
          f"median {statistics.median(per_h) if per_h else 0:4.0f} mean {statistics.mean(per_h) if per_h else 0:5.1f} | {tot} ({100 * tot / len(lists):.0f}%)")
print("\nEQUIPMENT, each buy (oldest first):")
print("bought       item                       cost     fair@buy | outcome                          | listed x, first -> last price")
for l in sorted((l for l in rows if kind_of(l["b"]) == "equip"), key=lambda l: l["b"]["at"]):
    b = l["b"]; t0 = P(b["at"]); t1 = P(l["sold"]["at"]) if l["sold"] else now
    mine = [(t, p, f) for t, kk, name, u, p, f in lists if kk == "equip" and name == b["name"][:len(name)] and t0 <= t <= t1 + timedelta(minutes=5)]
    out = (f"SOLD {l['sold']['each']:>9,} after {(t1 - t0).total_seconds() / 3600:5.1f} h ({l['sold']['each'] / b['fair']:.2f} of fair@buy)" if l["sold"]
           else f"HELD {(now - t0).total_seconds() / 3600:5.1f} h")
    path = f"{len(mine):3d}x  {mine[0][1]:>9,} -> {mine[-1][1]:>9,}" if mine else "  0x"
    print(f"{b['at'][5:16]} {b['name'][:24]:24s} {b['cost']:>9,.0f} {b['fair']:>11,.0f} | {out:44s} | {path}")
