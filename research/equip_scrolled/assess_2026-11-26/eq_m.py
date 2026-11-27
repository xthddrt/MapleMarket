"""Our equipment buys: our listed price vs the identical copies other stores had up in the 12 h before the sale (or now,
for the held ones), from eq_l.json (the exact copies, eq_l.py)."""
import json, sqlite3, sys, time
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
SP = "/tmp/claude-1000/-home-bob-MapleMarket/1af15c91-8b4d-40d6-86b1-46166d5846f8/scratchpad/"
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
L4 = "/home/bob/MapleMarket-4/logs/"
held_price = {r["item_name"]: r["price"] for r in json.load(open(L4 + "store_open_rows.json"))["rows"]}
B = {(b["at"][5:16], b["name"]): b for b in map(json.loads, open(L4 + "buys.jsonl")) if b.get("outcome") == "bought"}
def key(stats):
    s = json.loads(stats)
    return s["Remaining Enhancements"]["value"], {EF.TIP[k]: v["value"] for k, v in s.items() if k in EF.TIP and isinstance(v, dict) and isinstance(v.get("value"), (int, float))}
for r in json.load(open(SP + "eq_l.json")):
    if r["fate"] == "npc" or "L" not in r: continue
    b = B[(r["at"], r["name"])]
    ours = r.get("got") or held_price.get(r["name"])
    T = datetime.fromisoformat(b["at"]).timestamp() + r["hours"] * 3600
    lo, hi = [datetime.fromtimestamp(x).astimezone().isoformat(timespec="seconds") for x in (T - 12 * 3600, T)]
    last = {}
    for sel, p, st in db.execute("SELECT s.seller, l.price, l.stats FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.item_id = ? AND s.scanned_at BETWEEN ? AND ? "
                                 "AND l.stats IS NOT NULL ORDER BY s.scanned_at", (r["item"], lo, hi)):
        if sel not in ("Brahma", b["seller"]) and key(st) == (r["L"], {k: v for k, v in r["final"].items()}): last[sel] = p
    others = sorted(last.values())
    cheaper = sum(p < ours for p in others)
    print(f'{r["name"][:24]:24s} {r["fate"]:4s} {r["hours"]:5.1f} h  ours {ours:>9,}  fair {r["fair"]:>9,}  others up: {len(others):3d}, cheaper than ours: {cheaper:3d}, cheapest {others[0] if others else "-":>9}')
