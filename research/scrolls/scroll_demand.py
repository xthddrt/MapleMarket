"""Which stat scrolls sell (owner, 2026-10-12: "some items just don't sell ... cheap scrolls at good edge ... seemingly
don't sell ... my intuition tells me that it is the scrolls that add offensive stats that sell the most"). On the frozen
central snapshot (central/research.db, refresh_scalp.py) and the live feed's fair:

  per scroll and per stat group:
    units offered  = the distinct offers seen (seller, price), each at the most units it showed
    units sold     = the sales watched happen (kind sold / partial; 'sold on first sight' is inferred, shown apart)
    sell-through   = units sold / units offered (how likely an offered unit sells while we watch)
    at our price   = units sold per day at or above fair - 6% (what our store could have sold)
    median sale price vs fair

    .venv\\Scripts\\python.exe research\\scrolls\\scroll_demand.py [--csv out.csv]
"""
import argparse
import csv
import os
import re
import sqlite3
import statistics as st
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import sync_client  # noqa: E402

GROUPS = [   # (group, a pattern on the stat part of the name), first match wins
    ("attack", r"\bmagic attack\b|\battack\b"),
    ("main stat", r"\b(str|dex|int|luk)\b"),
    ("accuracy", r"\baccuracy\b"),
    ("evasion", r"\bevasion\b|\bavoid"),
    ("crit", r"\bcrit"),
    ("speed/jump", r"\bspeed\b|\bjump\b"),
    ("hp/mp", r"\bhp\b|\bmp\b"),
    ("defence", r"\bdef\b|\bdef\.|\bdefense\b|\bdefence\b"),
]


def group_of(name):
    n = name.lower()
    if n.startswith("pet equip"):
        return "pet"
    stat = n.split(" scroll")[0]
    for g, pat in GROUPS:
        if re.search(pat, stat):
            return g
    return "other"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    args = ap.parse_args(argv)
    db = sqlite3.connect(f"file:{os.path.join(ROOT, 'central', 'research.db')}?mode=ro", uri=True)
    t0, t1 = db.execute("SELECT julianday(MIN(scanned_at)), julianday(MAX(scanned_at)) FROM scans").fetchone()
    days = t1 - t0
    fair = {r["item_id"]: r["fair"] for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
    names = dict(db.execute("SELECT item_id, MAX(item_name) FROM listings WHERE item_id BETWEEN 2040000 AND 2049999 "
                            "GROUP BY item_id"))
    offered = dict(db.execute(
        "SELECT item_id, SUM(q) FROM (SELECT l.item_id, s.seller, l.price, MAX(l.quantity) q FROM listings l "
        "JOIN scans s ON s.id = l.scan_id WHERE l.item_id BETWEEN 2040000 AND 2049999 AND l.quantity > 0 "
        "GROUP BY l.item_id, s.seller, l.price) GROUP BY item_id"))
    sales = {}
    for iid, kind, q, p in db.execute("SELECT item_id, kind, COALESCE(quantity, 1), unit_price FROM sales "
                                      "WHERE item_id BETWEEN 2040000 AND 2049999"):
        sales.setdefault(iid, []).append((kind, q or 1, p))
    rows = []
    for iid, name in names.items():
        f = fair.get(iid)
        ss = sales.get(iid, [])
        seen = [(q, p) for k, q, p in ss if k in ("sold", "partial")]
        u_seen = sum(q for q, _ in seen)
        u_fs = sum(q for k, q, _ in ss if k in ("sold_on_first_sight", "partial_on_first_sight"))
        at_ours = sum(q for q, p in seen if f and p >= 0.94 * f * 0.995)
        rows.append({"item_id": iid, "name": name, "group": group_of(name), "fair": round(f) if f else None,
                     "offered": offered.get(iid, 0), "sold_seen": u_seen, "sold_first_sight": u_fs,
                     "sell_through": u_seen / offered[iid] if offered.get(iid) else 0.0,
                     "per_day_at_our_price": at_ours / days,
                     "median_sale_vs_fair": (st.median(p for _, p in seen) / f) if seen and f else None})
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"{days:.1f} days of data, {len(rows)} scrolls\n")
    print(f"{'group':11} {'scrolls':>7} {'offered':>8} {'sold':>6} {'sell-thru':>9} {'/day at our price':>17} "
          f"{'med sale/fair':>13} {'1st-sight':>9}")
    order = ["attack", "main stat", "accuracy", "evasion", "crit", "speed/jump", "hp/mp", "defence", "pet", "other"]
    for g in order:
        rs = [r for r in rows if r["group"] == g]
        if not rs:
            continue
        off, sold = sum(r["offered"] for r in rs), sum(r["sold_seen"] for r in rs)
        meds = [r["median_sale_vs_fair"] for r in rs if r["median_sale_vs_fair"]]
        print(f"{g:11} {len(rs):>7} {off:>8,} {sold:>6,} {sold / off if off else 0:>9.0%} "
              f"{sum(r['per_day_at_our_price'] for r in rs):>17.1f} {st.median(meds) if meds else 0:>13.0%} "
              f"{sum(r['sold_first_sight'] for r in rs):>9,}")
    return rows


if __name__ == "__main__":
    main()
