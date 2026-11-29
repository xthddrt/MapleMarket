import json, sys, collections
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
sales = json.load(open(f"{S}/st_sales.json")); lst = json.load(open(f"{S}/st_listings.json"))
D = lambda s: datetime.fromisoformat(s).strftime("%m-%d %H:%M")
T = lambda s: datetime.fromisoformat(s).timestamp()
GROUPS = {1432006: EF.key_of({"WATK": 79}, 0), 1422006: EF.key_of({"WATK": 80}, 0)}
for iid, name, buy_at, paid in ((1432006, "Serpent's Tongue", "2026-11-25T20:18:00-06:00", 399_999), (1422006, "Titan", "2026-11-28T09:07:43-06:00", 49_999)):
    key = GROUPS[iid]
    print("=" * 100); print(name, key)
    ss = sorted((s for s in sales if s["item_id"] == iid and s["stats"] and EF.copy_key(s["stats"]) == key), key=lambda s: s["seen_at"])
    print(f"  identical sales ({len(ss)}):")
    for s in ss:
        mark = "  <- before the buy" if T(s["seen_at"]) < T(buy_at) else ""
        print(f"     {D(s['seen_at'])} {s['p']:>10,}  seller {s['seller']:14s} ch {s['channel']:>2} rm {s['room']:>2}  copy {EF.serial_key(s['serial'])}{mark}")
    cp = collections.defaultdict(list)
    for l in lst:
        if l["item_id"] == iid and l["stats"] and EF.copy_key(l["stats"]) == key:
            cp[(EF.serial_key(l["serial"]), l["seller"])].append((l["at"], l["p"], l["sold"]))
    print(f"  identical copies listed: {len(cp)} copy-seller pairs; each:")
    for (ser, sl), v in sorted(cp.items(), key=lambda kv: min(x[0] for x in kv[1])):
        v.sort(); first, last = v[0][0], v[-1][0]
        prices = []
        for _, p, _ in v:
            if not prices or prices[-1] != p: prices.append(p)
        sold = any(x[2] for x in v)
        print(f"     {ser} {sl:14s} {D(first)} -> {D(last)} ({len(v):3d} seen) {' > '.join(f'{p:,}' for p in prices[:6])}{'  (sold)' if sold else ''}")
