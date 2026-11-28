import sys, bisect
sys.path.insert(0, "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq")
from lib import *
cop = json.load(open(f"{S}/our_copies.json"))
sales = [s for s in map(json.loads, open("/home/bob/MapleMarket-4/logs/store_sales.jsonl"))]
buys = [r for r in map(json.loads, open("/home/bob/MapleMarket-4/logs/buys.jsonl")) if r.get("outcome") == "bought" and r.get("kind") == "equip piece"]
used = set()
NOW = datetime.now().timestamp()
rows = []
for c in sorted(cop, key=lambda c: c["first"]):
    iid, k = c["item_id"], c["key"]
    g = G[iid].get(k, {"sales": [], "copies": {}})
    t0 = min(c["first"], END)
    ts = [s[0] for s in g["sales"]]
    n7 = bisect.bisect_left(ts, t0) - bisect.bisect_left(ts, t0 - 7 * DAY)
    n3 = bisect.bisect_left(ts, t0) - bisect.bisect_left(ts, t0 - 3 * DAY)
    prior = [s[1] for s in g["sales"] if t0 - 14 * DAY <= s[0] < t0]
    disp = (sorted(prior)[3 * len(prior) // 4] / max(1, sorted(prior)[len(prior) // 4])) if len(prior) >= 4 else None
    last3 = [s[1] for s in g["sales"] if s[0] < t0][-3:]
    riv = [x[4] for ser, sight in g["copies"].items() if ser != c["serial"] for x in stints(sight) if x[0] != "Brahma" and x[1] <= t0 <= x[2] + 0.5 * DAY]
    riv = [p for p in riv if p > 0.3 * (st.median(prior) if prior else p)]   # (leaving out the bargains nobody is selling at for long)
    prices = [p for _, p in c["prices"]]
    sale = next((s for s in sales if s["item_id"] == iid and id(s) not in used and T(s["at"]) >= c["first"] and s["paid"] in prices), None)
    if sale: used.add(id(sale))
    b = max((r for r in buys if r["item_id"] == iid and T(r["at"]) <= c["first"] + 60), key=lambda r: r["at"], default=None)
    rows.append({"name": c["name"], "first": c["first"], "n7": n7, "n3": n3, "disp": disp, "last3": last3, "riv": len(riv), "rmin": min(riv) if riv else None,
                 "p0": prices[0], "pl": prices[-1], "np": len(prices), "sold": sale, "h": (T(sale["at"]) - c["first"]) / 3600 if sale else (NOW - c["first"]) / 3600,
                 "paid": b["price_each"] if b else None, "fair": b["fair"] if b else None})
print(f"{'piece':25s} {'listed':11s} {'paid':>8s} {'buy fair':>9s} {'first list':>10s} {'last list':>10s} {'n7':>3s} {'n3':>3s} {'rivals':>6s} {'cheapest rival':>14s} {'last 3 identical sales':30s} {'outcome':s}")
for r in sorted(rows, key=lambda r: (r["sold"] is None, r["h"])):
    out = f"SOLD {r['sold']['paid']:,} in {r['h']:.1f} h" if r["sold"] else f"unsold {r['h']:.0f} h"
    print(f"{r['name'][:25]:25s} {datetime.fromtimestamp(r['first']).strftime('%m-%d %H:%M')} {r['paid'] or 0:8,.0f} {r['fair'] or 0:9,.0f} {r['p0']:10,} {r['pl']:10,} {r['n7']:3d} {r['n3']:3d} {r['riv']:6d} {r['rmin'] or 0:14,} {'/'.join(f'{p//1000}k' for p in r['last3']):30s} {out}")
json.dump(rows, open(f"{S}/ours_rows.json", "w"), default=str)
sold = [r for r in rows if r["sold"]]; un = [r for r in rows if not r["sold"]]
print(f"\nsold {len(sold)}: median n7 {st.median(r['n7'] for r in sold)}, median hours {st.median(r['h'] for r in sold):.1f}; within 6 h {sum(r['h'] <= 6 for r in sold)}")
print(f"unsold {len(un)}: n7 {[r['n7'] for r in un]}")
for lo, hi in ((0, 2), (3, 6), (7, 20), (21, 999)):
    g = [r for r in rows if lo <= r["n7"] <= hi]
    if g: print(f"n7 {lo}-{hi}: {len(g)} pieces, sold {sum(1 for r in g if r['sold'])}, sold within 6 h {sum(1 for r in g if r['sold'] and r['h'] <= 6)}, median hours of the sold {st.median([r['h'] for r in g if r['sold']] or [0]):.1f}")
