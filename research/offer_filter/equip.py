"""Does "price <= b x the lowest other offer now" extend to equipment? (owner, 2026-12-08)
    .venv/bin/python equip.py <repo> <feed items.json> <orders.json> <buyer reports> <central.db>

Every equipment order we BOUGHT, with the other sellers' unsold offers of an IDENTICAL copy (equip_feed.copy_key: same
item, stats and slots left) read in the 30 min / 1 h / 3 h / 3 days before the scraper saw it, the copies we bought or
found sold left out of the 30 min. The copy's stats: its reading when we ordered it (a later owner may scroll it).
Outcome: our own sale after the fee: a buyer report's sale of that item at a price our store listed THAT copy at
(central.db, by serial); a buy with no such sale has no outcome here.
"""
import collections
import datetime as D
import json
import sqlite3
import sys

import numpy as np

repo, feed_p, orders_p, reports_p, db_p = sys.argv[1:6]
sys.path.insert(0, repo)
import equip_feed as EF  # noqa: E402
import trade_items  # noqa: E402

ms = lambda s: int(D.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
jd = lambda t: t / 86_400_000 + 2440587.5
W = (30, 60, 180, 4320)
fd = {r["item_id"]: r for r in json.load(open(feed_p))["items"]}
ours = {s.lower() for s in trade_items.OUR_SELLERS}
db = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True)
O = json.load(open(orders_p))
eq = [o for o in O if o["item_id"] in fd and fd[o["item_id"]]["kind"] == "equip piece"]
gone = [(ms(o["done_at"]), EF.serial_key(o["serial"])) for o in eq if o["done_at"] and o["serial"]
        and (o["result"] or "").startswith(("bought", "not bought: sold"))]
rows = []
for o in eq:
    if not (o["result"] or "").startswith("bought") or o["purpose"] == "npc":
        continue
    t = ms(o["seen_at"] or o["created_at"])
    r = dict(id=o["id"], item=o["item_id"], t=t, pe=o["price"], fair=o["fair"], name=fd[o["item_id"]]["name"], key=None, low=[None] * len(W), n=[0] * len(W), any3h=None)
    rows.append(r)
    if o["serial"]:
        own = [s for (s,) in db.execute("SELECT l.stats FROM listings l JOIN scans c ON c.id = l.scan_id WHERE l.serial = ? AND l.item_id = ? AND l.stats IS NOT NULL "
                                        "AND julianday(c.scanned_at) <= ? ORDER BY l.id DESC LIMIT 1", (o["serial"], o["item_id"], jd(t) + 2 / 1440))]
        r["listed"] = sorted({p for p, seller in db.execute("SELECT l.price, c.seller FROM listings l JOIN scans c ON c.id = l.scan_id WHERE l.serial = ? AND l.item_id = ? "
                                                              "AND julianday(c.scanned_at) > ?", (o["serial"], o["item_id"], jd(t))) if (seller or "").lower() in ours})
    else:   # (an order without its serial: the seller's listing of that item at that price, read within 3 minutes)
        own = [s for s, seller in db.execute("SELECT l.stats, c.seller FROM scans c JOIN listings l ON l.scan_id = c.id WHERE julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ? "
                                             "AND l.item_id = ? AND l.price = ? AND l.stats IS NOT NULL", (jd(t) - 3 / 1440, jd(t) + 3 / 1440, o["item_id"], o["price"])) if seller == o["seller"]]
        r["listed"] = []
    r["key"] = EF.copy_key(own[0]) if own else None
    if r["key"] is None:
        continue
    g = {s for d, s in gone if d <= t}
    sk = EF.serial_key(o["serial"])
    for price, stats, serial, age, sid, seller in db.execute(
            "SELECT l.price, l.stats, l.serial, (? - julianday(c.scanned_at)) * 1440, c.seller_id, c.seller FROM scans c JOIN listings l ON l.scan_id = c.id "
            "WHERE julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ? AND l.item_id = ? AND l.sold = 0 AND l.price > 0",
            (jd(t), jd(t) - max(W) / 1440, jd(t), o["item_id"])):
        if (o["seller_id"] and sid == o["seller_id"]) or (seller or "").lower() in ours | {(o["seller"] or "").lower()} or (sk and EF.serial_key(serial) == sk):
            continue
        if age <= 180 and (r["any3h"] is None or price < r["any3h"]):
            r["any3h"] = price
        if EF.copy_key(stats) != r["key"]:
            continue
        for k, w in enumerate(W):
            if age <= w and not (w == 30 and EF.serial_key(serial) in g):
                r["n"][k] += 1
                if r["low"][k] is None or price < r["low"][k]:
                    r["low"][k] = price

sales = []
for line in open(reports_p):
    sales += [[ms(x["at"]), x["item_id"], x["paid"] / max(x["units"], 1), x["net"] / max(x["units"], 1)] for x in json.loads(line.rstrip("\n").split("|", 2)[2])["sales"]]
sales.sort()
net = {}
for r in sorted(rows, key=lambda r: r["t"]):
    for x in sales:
        if x[1] == r["item"] and x[0] > r["t"] and round(x[2]) in r.get("listed", ()):
            net[r["id"]] = x[3]
            x[1] = None   # (a sale pays for one copy)
            break
for r in rows:
    r["profit"] = net[r["id"]] - r["pe"] if r["id"] in net else None
json.dump(rows, open("equip_rows.json", "w"))

M = lambda x: f"{sum(x) / 1e6:.1f}M"
keyed = [r for r in rows if r["key"]]
sold = [r for r in keyed if r["profit"] is not None]
good, bad = [r for r in sold if r["profit"] > 0], [r for r in sold if r["profit"] <= 0]
print(f"{len(rows)} equipment buys, {M(r['pe'] for r in rows)} paid ({sum(1 for o in eq if (o['result'] or '').startswith('bought') and not o['serial'])} orders without a serial); copy found in the database with its stats: {len(keyed)}")
print(f"our own sale on record: {len(sold)} ({len(good)} made {M(r['profit'] for r in good)}, {len(bad)} lost {M(r['profit'] for r in bad)}); none on record: {len(keyed) - len(sold)}, {M(r['pe'] for r in keyed if r['profit'] is None)} paid")
names = ("30 min", "1 h", "3 h", "3 days")
print("\nAN IDENTICAL COPY ON OFFER FROM ANOTHER SELLER, and our price / the lowest of them")
for k, nm in enumerate(names):
    x = np.array([r["pe"] / r["low"][k] for r in keyed if r["low"][k]])
    print(f"  in the last {nm:<7} {len(x):>4} of {len(keyed)} buys ({len(x) / len(keyed):4.0%}); ratio at the 50 / 75 / 90 / 95 / max: " + (" / ".join(f"{v:.2f}" for v in list(np.percentile(x, (50, 75, 90, 95))) + [x.max()]) if len(x) else "-"))
x = np.array([r["pe"] / r["any3h"] for r in keyed if r["any3h"]])
print(f"  (the same item with ANY stats, 3 h: {len(x)} buys; ratio 50 / 75 / 90 / 95: " + " / ".join(f"{v:.2f}" for v in np.percentile(x, (50, 75, 90, 95))) + ")")
print("\nTHE FILTER: buy only if price <= b x the lowest identical other offer of the window (none there: bought as now)")
print(f"{'window':<7} {'b':>5} | {'buys skipped':>12} {'paid':>7} | of those sold: {'good lost':>9} {'profit lost':>11} | {'losers skipped':>14} {'saved':>7} | {'unsold skipped':>14}")
for k, nm in enumerate(names):
    for b in (1.00, 0.90, 0.85, 0.80):
        sk = [r for r in keyed if r["low"][k] and r["pe"] / r["low"][k] > b]
        gl, ls = [r for r in sk if (r["profit"] or 0) > 0], [r for r in sk if r["profit"] is not None and r["profit"] <= 0]
        print(f"{nm:<7} {b:5.2f} | {len(sk):>12} {M(r['pe'] for r in sk):>7} |                {len(gl):>9} {M(r['profit'] for r in gl):>11} | {len(ls):>14} {M(-r['profit'] for r in ls):>7} | {sum(1 for r in sk if r['profit'] is None):>14}")
    print()
print("the buys that lost money, and the buys a 0.85 filter on 30 min, 1 h or 3 h skips:")
for r in sorted(keyed, key=lambda r: r["t"]):
    q = [f"{r['pe'] / l:.2f}" if l else " -  " for l in r["low"]]
    if (r["profit"] is not None and r["profit"] <= 0) or any(l and r["pe"] / l > 0.85 for l in r["low"][:3]):
        print(f"  {D.datetime.fromtimestamp(r['t'] / 1000, D.timezone.utc):%m-%d %H:%M} {r['name'][:30]:<30} paid {r['pe']:>10,} fair {r['fair']:>11,.0f} result {('%+.0f' % r['profit']) if r['profit'] is not None else 'no sale':>10} (our list prices {', '.join(f'{p:,}' for p in r.get('listed', [])[-2:]) or 'none'}) | price / lowest identical 30 min, 1 h, 3 h, 3 d: {' '.join(q)}")
