"""Every listing and sale of the equipment items we bought (the central database's copy), and our own store's listings."""
import json, sqlite3, sys
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
buys = [r for r in map(json.loads, open("/home/bob/MapleMarket-4/logs/buys.jsonl")) if r.get("outcome") == "bought" and r.get("kind") == "equip piece"]
ids = sorted({r["item_id"] for r in buys})
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
q = ",".join(map(str, ids))
L = db.execute(f"SELECT l.id, l.item_id, l.price, l.sold, l.stats, l.serial, l.upgrades, s.scanned_at, s.seller, s.channel, s.room, s.session_id "
               f"FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.item_id IN ({q}) AND s.excluded IS NOT 1").fetchall()
SA = db.execute(f"SELECT item_id, unit_price, seller, stats, serial, sold_after, seen_at, channel, room FROM sales WHERE item_id IN ({q})").fetchall()
json.dump({"ids": ids, "listings": L, "sales": SA}, open(f"{S}/market.json", "w"))
print(len(ids), "items;", len(L), "listings;", len(SA), "sales")
