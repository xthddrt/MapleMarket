"""What every tradable item sells to an NPC for, next to its market price (owner, 2026-11-25: "i want to look into the
price of items if they were to be sold to a npc. can you find what that is for all items that are tradable?").

    python tools/npc_prices.py [fair_items.json cheapest.json]    writes research/npc_prices.csv

The NPC price is the game data's own (game_items.npc_price, the item's "price"; for throwing stars and bullets also
"unitPrice", what each one in the set adds). Tradable: not trade-blocked (game_items.untradeable), not a quest item,
not account-only, not an NX item (NX items can't be sold to an NPC), not a character's skin, face or hair. The market columns: the website's Fair tab data
(fair_web/items.json) and the cheapest real asking price each seen in the scrapers' shop reads of the last 6 hours
(central.db listings not marked sold; it may have sold since), both read on the server.
"""
import csv
import json
import os
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "research", "npc_prices.csv")


def fair_items(path=None):
    if path is None:
        path = os.path.join(tempfile.mkdtemp(), "items.json")
        subprocess.run(["scp", "-q", "-i", os.path.expanduser("~/.ssh/maple-lightsail.pem"),
                        "ubuntu@maplestory-market.com:/srv/market/data/fair_web/items.json", path], check=True)
    return {int(r["key"]): r for r in json.load(open(path))["items"] if str(r.get("key", "")).isdigit()}


CHEAPEST = """
import json, sqlite3, sys
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
json.dump({str(i): [p, n] for i, p, n in db.execute(
    "SELECT l.item_id, MIN(CAST(l.price AS REAL) / MAX(COALESCE(l.bundle_size, 1), 1)), COUNT(*) FROM scans s "
    "JOIN listings l ON l.scan_id = s.id WHERE julianday(s.scanned_at) >= julianday('now') - 6.0 / 24 "
    "AND l.item_id IS NOT NULL AND COALESCE(l.sold, 0) = 0 AND l.price > 0 GROUP BY l.item_id")}, sys.stdout)
"""


def cheapest(path=None):
    """{item_id: (the cheapest asking price each seen in the last 6 h, listings seen)} (~50 s on the server)."""
    if path is None:
        got = subprocess.run(["ssh", "-i", os.path.expanduser("~/.ssh/maple-lightsail.pem"),
                              "ubuntu@maplestory-market.com", "python3 -"], input=CHEAPEST.encode(), capture_output=True,
                             check=True).stdout
        return {int(k): v for k, v in json.loads(got).items()}
    return {int(k): v for k, v in json.load(open(path)).items()}


def rows(db, fair, asks):
    for iid, name, cat, sub, cash, untradeable, price, info in db.execute(
            "SELECT item_id, name, category, sub_category, is_cash, untradeable, npc_price, info FROM game_items "
            "ORDER BY item_id"):
        i = json.loads(info or "{}")
        if iid < 1_000_000 or cash or i.get("cash") or untradeable or i.get("tradeBlock") or i.get("quest") or i.get("pquest") \
                or i.get("accountSharable"):
            continue
        m = fair.get(iid) or {}
        f = m.get("fair")
        yield {"item_id": iid, "name": name, "category": cat, "sub_category": sub or "",
               "npc_price": price if price else "", "npc_unit_price": i.get("unitPrice", ""),
               "market_fair": round(f) if f else "", "sales_24h": m.get("sales_24h") or 0,
               "last_sale": m.get("last_price") or "", "cheapest_ask_6h": round(asks[iid][0]) if iid in asks else "",
               "listings_6h": asks[iid][1] if iid in asks else 0,
               "npc_over_fair": round(price / f, 2) if price and f else ""}


if __name__ == "__main__":
    db = sqlite3.connect(f"file:{os.path.join(ROOT, 'market.db')}?mode=ro", uri=True)
    a = sys.argv[1:] + [None, None]
    out = list(rows(db, fair_items(a[0]), cheapest(a[1])))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} tradable items, {sum(1 for r in out if r['npc_price'] != '')} with an NPC price: {OUT}")
