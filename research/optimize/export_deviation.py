"""The website's Deviation tab (owner, 2026-10-17: "add Quotes by deviation from fair as another tab"): every distinct
offer of the items we buy seen in the last WINDOW_H hours, with how many standard deviations it is below fair, its ROI
if bought and sold at our list price, and the live buy rule's limit and discount. Run by refresh_scalp.py --feed right
after the feed (its fair and sigma); deploy/push_backtest.py deviation copies it to the server.

    <repo>/.venv-research/Scripts/python research/optimize/export_deviation.py [--out central/deviation_web]

Writes deviation_web/quotes.json {"meta", "cols", "rows"}; no seller names. An offer: one seller's listing of an item at
one price each, the first time it was seen (every slot of that shop at that price in that visit together: 'units'); our
own accounts' offers, items we don't buy (trade_items.buy_ids: time-limited ones left out), NX read as untradable after a transaction and items with fewer than buy_rule.MIN_SALES known
sales are left out. A time-limited copy (the game server's expires_at, 2026-11-15) is another product than the item's
fair price is for: left out of the rows and listed apart, flagged ("timed": [seen, pc, item, price each, expires_at]).
"""
import argparse
import bisect
import json
import math
import os
import sqlite3
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
import buy_rule as BR  # noqa: E402
import trade_items  # noqa: E402
from export_item_deviation import fair_line, iso_ms  # noqa: E402

CENTRAL = os.path.join(REPO, "central")
OUT = os.path.join(CENTRAL, "deviation_web")
WINDOW_H = 24
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
COLS = ["seen", "pc", "item", "kind", "price", "fair", "sd", "sigma_pct", "list", "roi", "roi_slot", "limit", "disc",
        "buys", "s24", "units", "lesser"]   # (lesser: 1 a Lesser stat scroll, its own slot charge: OWNER_DECISIONS 46)


def build(db_path, feed_path, hours=WINDOW_H):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    feed = json.load(open(feed_path, encoding="utf-8"))
    fi = {int(r["item_id"]): r for r in feed["items"] if r.get("item_id") is not None}
    buy = {int(i) for i in trade_items.buy_ids(db)}
    untr = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
    gname = dict(db.execute("SELECT item_id, name FROM game_items"))   # (the full game name: a listing's can be cut short)
    mf, M = dict(BR.SAVED), BR.SAVED["trading_mesos"]   # (the live rule: buyer.rule_params / trading_mesos)
    last = db.execute("SELECT max(scanned_at) FROM scans").fetchone()[0]
    since = (datetime.fromisoformat(last) - timedelta(hours=hours)).isoformat()[:16]
    have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}   # (a copy from before listings had expires_at)
    rows = db.execute(f"""SELECT s.id, s.scanned_at, s.machine, s.seller, l.item_id, l.item_name, l.price, l.bundle_size, l.quantity,
               {"l.expires_at" if "expires_at" in have else "NULL"}
        FROM listings l JOIN scans s ON s.id = l.scan_id
        WHERE s.scanned_at >= ? AND l.item_id IS NOT NULL AND l.price > 0 AND l.sold = 0 ORDER BY s.scanned_at""",
                      (since,)).fetchall()
    # (a time-limited copy is set apart only for an item the game server's data has also shown permanent; one only
    #  ever time-limited, e.g. Item Megaphone, is compared with its fair price as usual: fairprice/harness/data.py)
    perm = ({r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE listed_quantity IS NOT NULL "
                                      "AND expires_at IS NULL")} if {"listed_quantity", "expires_at"} <= have else set())
    offers, out, timed = {}, [], []
    for scan, t, m, seller, iid, name, price, b, q, expires in rows:
        if seller in OURS or iid not in buy or iid not in fi or iid in untr:
            continue
        r = fi[iid]
        sig = r.get("sigma_log10")
        if r.get("kind") not in ("stackable", "NX piece") or (r.get("n_sales") or 0) < BR.MIN_SALES or not sig or float(sig) <= 0 or not r.get("fair"):   # (a sigma at or below 0 flips the z-score)
            continue
        each, units = price / (b or 1), (q or 1) * (b or 1)
        o = offers.get((seller, iid, each))
        if o is None:
            offers[(seller, iid, each)] = [scan, t, m, name, expires, units]
        elif o[0] == scan:   # (several slots of one shop at the same price each: one offer, their units together; owner
            o[5] += units    #  2026-11-16, 26k such slot groups a day were counted as their first slot only)
        # (else: the same offer read again, from the screen and the server's data or by a later visit: kept as first seen)
    lines = {}
    for (seller, iid, each), (_, t, m, name, expires, units) in offers.items():
        r = fi[iid]
        sig = r["sigma_log10"]
        if expires and iid in perm:
            timed.append([t[5:16].replace("T", " "), m, name, round(each), expires])
            continue
        F, st = float(r["fair"]), r["kind"] == "stackable"
        # the fair and sigma when the offer was seen (the Fair tab's line), not the feed's latest: 2026-11-18, Pink Rabbit
        # Puppet rose 540k -> 704k in a day and yesterday's 550k asks all showed as -3.9 sigma (feed's: no line)
        if iid not in lines:
            lines[iid] = fair_line(str(iid))
        L = lines[iid]
        k = bisect.bisect_right([p[0] for p in L], iso_ms(t)) if L else 0
        if k:
            _, F, sig = L[k - 1]
        sell = BR.store_price(F, mf["loc"])
        nm = gname.get(iid, name)
        lim = BR.limit_price(mf, st, F, M, nm)
        a = BR.slot_charge(st, M, F, nm)
        out.append([t[5:16].replace("T", " "), m, name, "S" if st else "N", round(each), round(F),
                    round(math.log10(each / F) / float(sig), 2), round(100 * (10 ** float(sig) - 1), 1), round(sell),
                    round(100 * (0.97 * sell - each) / each, 1), round(100 * (0.97 * sell - each - a) / each, 1),
                    round(lim), round(100 * (1 - lim / F), 1),
                    1 if BR.units_trigger(mf, st, units, F, each, M, float(sig), nm) > 0 else 0,
                    r.get("sales_24h") or 0, units, 1 if st and BR.is_lesser(nm) else 0])
    out.sort(key=lambda x: x[6])
    meta = {"since": since, "until": last[:16], "hours": hours, "n": len(out), "n_timed": len(timed),
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "rule": f"{BR.A_SCROLL_UNIT:,} a scroll unit ({BR.A_SCROLL_LESSER:,} a Lesser scroll's) / {BR.A_PIECE:,} an "
                    f"NX piece slot charge, cushion "
                    f"{BR.K_REF:.0%}, cap {BR.CAP:.2f} x fair, list at {mf['loc']:.2f} x fair rounded down to 3 digits then 9s"
                    + (f"; any offer at or below {BR.SIGMA_BUY:g} sd under fair"
                       + (f" and at or under {BR.SIGMA_BUY_MAX_RATIO:g} x fair"
                          if getattr(BR, "SIGMA_BUY_MAX_RATIO", None) is not None else "")
                       if BR.SIGMA_BUY is not None else "")
                    + (f"; any offer at or under {BR.RATIO_BUY:g} x fair" if getattr(BR, "RATIO_BUY", None) is not None else ""),
            "slot_charge": {"scroll": BR.A_SCROLL_UNIT, "lesser": BR.A_SCROLL_LESSER, "nx": BR.A_PIECE},
            "cushion": BR.K_REF, "cap": BR.CAP,
            "fee": mf["fee"], "sigma_buy": BR.SIGMA_BUY, "sigma_buy_max_ratio": getattr(BR, "SIGMA_BUY_MAX_RATIO", None),
            "ratio_buy": getattr(BR, "RATIO_BUY", None)}   # (the page's what-if controls start from these)
    return {"meta": meta, "cols": COLS, "rows": out, "timed": timed}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--hours", type=float, default=WINDOW_H)
    ap.add_argument("--db", default=os.path.join(CENTRAL, "central.db"))
    ap.add_argument("--feed", default=os.path.join(CENTRAL, "feed_web", "items.json"))
    args = ap.parse_args(argv)
    data = build(args.db, args.feed, args.hours)
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(args.out, "quotes.json"))
    print(f"deviation: {data['meta']['n']:,} offers ({data['meta']['since']} - {data['meta']['until']}) -> {args.out}",
          flush=True)


if __name__ == "__main__":
    main()
