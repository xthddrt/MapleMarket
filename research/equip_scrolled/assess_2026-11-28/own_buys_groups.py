"""Each equipment buy of ours with what its group looked like when we bought it: identical sales in the 3 / 7 days
before, the newest one's age, the lowest of the last 3, and the identical copies others have up now."""
import json, sqlite3, sys, statistics, time
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket")
import buyer, equip_feed as EF
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
L4 = "/home/bob/MapleMarket-4/logs/"
B = [json.loads(l) for l in open(L4 + "buys.jsonl") if l.strip()]
S = sorted((json.loads(l) for l in open(L4 + "store_sales.jsonl") if l.strip()), key=lambda s: s["at"])
try:
    NPC = {i["name"] for l in open(L4 + "npc_sales.jsonl") if l.strip() for i in json.loads(l)["items"] if i.get("tab") == "equip"}
except OSError:
    NPC = set()
O = {}
try:
    O = {o["id"]: o for l in open(L4 + "orders.jsonl") if l.strip() for o in json.loads(l).get("claimed", [])}
except OSError:
    pass
tab = buyer.equip_table()
ts = lambda s: datetime.fromisoformat(s).timestamp()
now = time.time()
rows = []
for b in B:
    if b.get("outcome") != "bought" or b.get("kind") != "equip piece":
        continue
    o = O.get(b.get("order_id"))
    r = o and db.execute("SELECT l.stats, l.serial FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.seller = ? AND s.machine = ? AND s.scanned_at = ? "
                         "AND l.position = ? AND l.item_id = ? AND l.stats IS NOT NULL", (o["seller"], o["machine"], o["seen_at"][:19] + o["seen_at"][23:], o["slot"] - 1, b["item_id"])).fetchone()
    r = r or db.execute("SELECT l.stats, l.serial FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.seller = ? AND l.item_id = ? AND l.price = ? "
                        "AND s.scanned_at <= ? AND l.stats IS NOT NULL ORDER BY s.scanned_at DESC LIMIT 1",
                        (b["seller"], b["item_id"], int(b["price_each"] * b["bundle_size"]), b["at"])).fetchone()
    sold = next((s for s in S if s["name"] == b["name"] and s["at"] > b["at"]), None)
    if sold: S.remove(sold)
    T = ts(b["at"])
    row = dict(at=b["at"][5:16], name=b["name"], paid=b["cost"], fair=b["fair"],
               fate=("sold" if sold else "npc" if b["name"] in NPC else "held"),
               hours=((ts(sold["at"]) if sold else now) - T) / 3600, got=sold["each"] if sold else None)
    g = None
    if r:
        k = EF.copy_key(json.loads(r[0]))
        g = ((tab.get("items") or {}).get(str(b["item_id"])) or {}).get(k) if k else None
    if g:
        mine = EF.serial_key(r[1]) if r[1] else None
        sales = sorted((e[3] / 1e3, e[0]) for e in g.get("s", []) if len(e) > 3 and e[3] and EF.serial_key(e[2]) != mine)
        before = [(t, p) for t, p in sales if t < T]
        row.update(n=len(before), n3=sum(t >= T - 3 * 86400 for t, _ in before), n7=sum(t >= T - 7 * 86400 for t, _ in before),
                   age=(T - before[-1][0]) / 86400 if before else None,
                   low3=min(p for _, p in before[-3:]) if before else None,
                   asks=sorted(e[0] for e in g.get("a", []) if EF.serial_key(e[2]) != mine)[:3],
                   stood=sorted(e[0] for e in g.get("w", []) if EF.serial_key(e[2]) != mine)[:3])
    rows.append(row)
print("bought       item                     paid      fair | fate            | identical sales before: all, 7d, 3d, newest | low of last 3 /fair | others' copies now (asks; unsold 3 d)")
for r in rows:
    fate = f"{r['fate']} {r['hours']:5.1f} h" + (f" at {r['got'] / r['fair']:.2f}" if r["got"] else "")
    if "n" not in r:
        print(f"{r['at']} {r['name'][:22]:22s} {r['paid']:>8,.0f} {r['fair']:>9,.0f} | {fate:20s} | (copy or group not found)"); continue
    age = f"{r['age']:.1f} d" if r["age"] is not None else "-"
    print(f"{r['at']} {r['name'][:22]:22s} {r['paid']:>8,.0f} {r['fair']:>9,.0f} | {fate:20s} | {r['n']:3d} {r['n7']:3d} {r['n3']:3d} {age:>7s} | "
          f"{(r['low3'] / r['fair'] if r['low3'] else 0):.2f} | {[f'{a / r[chr(102) + chr(97) + chr(105) + chr(114)]:.2f}' for a in r['asks']]} {[f'{a / r[chr(102) + chr(97) + chr(105) + chr(114)]:.2f}' for a in r['stood']]}")
json.dump(rows, open(sys.argv[1], "w"))
