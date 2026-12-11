"""Our share of the market's edge (owner, 2026-11-28: "over the period of last 5 hours, what percent of the total market's
edge did we get. market's edge as is total expected profit"; "in future i will ask for our edge of market edge").

The market: every listing our scrapers saw at a price the buy rule takes (the Deviations tab's S-curve for NX and
scrolls, buyer.py's checks; the Equipment tab's equip_feed.decide for equipment) that was still listed in the window
(last seen listed at or after its start) and sold in it, whoever bought it: the central database's sales. Plus our own
buys (the buyer's logs/buys.jsonl), which the sales table leaves out. Edge = (fair - price) x units.

Limits: the others' deals are judged by today's fairs and rule, not those of the moment they were listed; a listing
that came and sold between two scraper visits was never seen; a sale is placed by its last sighting, not its moment.

    .venv/bin/python deploy/fetch_central.py --delta          (the newest sales first)
    .venv/bin/python tools/market_edge.py [--hours 5] [--buys ~/MapleMarket-4/logs/buys.jsonl] [--top 12]
    .venv/bin/python tools/market_edge.py --selfcheck
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
P = datetime.fromisoformat
KINDS = {"dev": "deviations (NX, scrolls)", "equip": "equipment"}


def tally(others, ours):
    """{kind: (our buys, our edge, their buys, their edge)} from [(kind, edge)] each."""
    out = {}
    for k in KINDS:
        o = [e for kk, e in ours if kk == k]
        t = [e for kk, e in others if kk == k]
        out[k] = (len(o), sum(o), len(t), sum(t))
    return out


def judge(sale, feed, tab, units=None):
    """(kind, fair) when the buy rule takes this sale's listing at its price, else None. units: the sale's (an offer
    of any kind brings its kind's buy_rule.min_profit or more a unit at our list, buy_rule.lot_pays)."""
    import buy_rule
    import buyer
    import equip_feed
    iid, each, seller, stats, serial, t_ms = sale
    if buyer.is_equip(iid):
        if tab is None or not stats:
            return None
        ok, _, eq = equip_feed.decide(tab, iid, json.loads(stats), each, seller, serial, now_ms=t_ms)
        return ("equip", eq["sell"]) if ok and buy_rule.lot_pays(False, eq["sell"], each, equip=True) else None
    row = (feed or {}).get(iid)
    if not buyer.traded(iid) or row is None or row["kind"] == "equip piece":
        return None
    stackable = row["kind"] == "stackable"
    if not stackable and (row.get("fair") or 0) < buyer.PIECE_MIN_FAIR:
        return None
    fair = buy_rule.trigger_fair(row, t_ms)   # (the list fair: the profit's; the bid on the formula's, the credible low a cap: OWNER_DECISIONS 179)
    ok = (not row.get("cl") or each <= row["cl"]) and buy_rule.is_buy(None, stackable, buy_rule.bid_fair(row, t_ms), each, 0, item_id=iid) and (
        (units is None and stackable) or buy_rule.lot_pays(stackable, fair, each, units or 1, iid, nx=buy_rule.is_nx(row)))
    return ("dev", row["fair"]) if ok else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hours", type=float, default=5)
    ap.add_argument("--buys", default=os.path.expanduser("~/MapleMarket-4/logs/buys.jsonl"), help="the buyer's buys.jsonl")
    ap.add_argument("--db", default=os.path.join(ROOT, "central", "central.db"))
    ap.add_argument("--top", type=int, default=12, help="the others' biggest deals listed")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        got = tally([("dev", 10), ("equip", 30)], [("dev", 30), ("dev", 0)])
        assert got == {"dev": (2, 30, 1, 10), "equip": (0, 0, 1, 30)}, got
        return print("selfcheck: ok")
    import buyer
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    last = P(db.execute("SELECT max(seen_at) FROM sales").fetchone()[0])
    since = last - timedelta(hours=a.hours)
    feed, tab = buyer.feed(), buyer.equip_table()
    mine = [r for r in map(json.loads, open(a.buys)) if r.get("outcome") == "bought" and since <= P(r["at"]) <= last]
    ours = [("equip" if r["kind"] == "equip piece" else "dev", (r["fair"] - r["price_each"]) * r["units"]) for r in mine]
    others, deals, used = [], [], set()
    for after, seen, iid, name, each, qty, seller, stats, serial in db.execute(
            "SELECT sold_after, seen_at, item_id, item_name, unit_price, quantity, seller, stats, serial FROM sales "
            "WHERE sold_after >= ? AND item_id IS NOT NULL", (since.isoformat(),)):
        got = judge((iid, each, seller, stats, serial, P(seen).timestamp() * 1000), feed, tab, units=qty or 1)
        if got is None:
            continue
        # (one of our own buys, should the sales hold it: counted once, as ours)
        me = next((i for i, r in enumerate(mine) if i not in used and r["item_id"] == iid and r["seller"] == seller
                   and abs(r["price_each"] - each) < 1), None)
        if me is not None:
            used.add(me)
            continue
        kind, fair = got
        edge = (fair - each) * (qty or 1)
        others.append((kind, edge))
        deals.append((seen[11:16], kind, name, qty or 1, each, fair, edge))
    print(f"{since:%m-%d %H:%M} to {last:%H:%M} ({a.hours:g} h): our share of the edge the buy rule saw")
    t = tally(others, ours)
    rows = list(t.items()) + [("all", tuple(sum(v[i] for v in t.values()) for i in range(4)))]
    for k, (n, e, on, oe) in rows:
        print(f"  {KINDS.get(k, 'all'):26s} ours {n:3d} buys, edge {e:>12,.0f} | others {on:3d}, edge {oe:>12,.0f} | "
              f"our share {100 * n / max(n + on, 1):5.1f}% of buys, {100 * e / max(e + oe, 1):5.1f}% of edge")
    if a.top:
        print("the others' biggest deals:")
        for d in sorted(deals, key=lambda d: -d[6])[:a.top]:
            print(f"   {d[0]} {d[1]:5s} {d[2][:34]:34s} x{d[3]} at {d[4]:>10,.0f}, fair {d[5]:>11,.0f}, edge {d[6]:>11,.0f}")


if __name__ == "__main__":
    main()
