"""The website's Deviation tab (owner, 2026-10-17: "add Quotes by deviation from fair as another tab"): every distinct
offer of the items we buy, the rechargeable stars and bullets and the owner's EXTRA_IDS (owner, 2026-11-19: "add all
stars/bullet class of items so it will now include scrolls, nx and stars and bullets and others which i will add at my
discretion") seen in the last WINDOW_H hours, with how many standard deviations it is below fair, its ROI
if bought and sold at our list price, and the live buy rule's limit and discount. Run by refresh_scalp.py --fair right
after the Fair export (its fair and sigma lines: central/fair_web; no feed needed since 2026-11-19, the refresh as fast as
possible); deploy/push_backtest.py deviation copies it to the server.

    <repo>/.venv-research/Scripts/python research/optimize/export_deviation.py [--out central/deviation_web] [--db research.db]

Writes deviation_web/quotes.json {"meta", "cols", "rows"}; no seller names. An offer: one seller's listing of an item at
one price each, the first time it was seen (every slot of that shop at that price in that visit together: 'units'); our
own accounts' offers, items we don't buy (trade_items.buy_ids: time-limited ones left out), NX read as untradable after a transaction and items with fewer than buy_rule.MIN_SALES known
sales are left out (owner, 2026-11-19: "it needs to not show what is considered a deviation if its something not
tradable"): an offer is shown only when its item had MIN_SALES sales known before the offer was seen (a new item's
first offers never, every kind alike). Every item's latest fair, sigma and 24 h sales from the Fair tab
(central/fair_web/items.json; the feed's until 2026-11-19), its kind as the feed's: stackable (stackable(), strategy.stackable's rule), else
an NX piece; stars and bullets are bought since 2026-11-19 (trade_items, as an NX piece: one slot a set), EXTRA_IDS never (buys 0, the limit and ROI as if); a set is one unit at its full price, whatever its charge (fairprice/harness/data.recharge_unit). A time-limited copy (the game server's expires_at, 2026-11-15) is another product than the item's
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

CENTRAL = os.path.join(REPO, "central")
OUT = os.path.join(CENTRAL, "deviation_web")
FAIR = os.path.join(CENTRAL, "fair_web")
RECHARGE = (207, 233)    # item_id // 10000: throwing stars, bullets (kind "R")
# The owner's own additions (kind "O"): {item_id: name}, e.g. {2000005: "Power Elixir"}; shown with the same rules
EXTRA_IDS = {}
iso_ms = lambda s: int(datetime.fromisoformat(s).timestamp() * 1000)
WINDOW_H = 24
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
COLS = ["seen", "pc", "item", "kind", "price", "fair", "sd", "sigma_pct", "list", "roi", "roi_slot", "limit", "disc",
        "buys", "s24", "units", "lesser"]   # (lesser: 1 a Lesser stat scroll, its own slot charge: OWNER_DECISIONS 46)
# kinds: "S" stackable, "N" NX piece (the feed's), "R" stars / bullets, "O" EXTRA_IDS


def fair_line(key):
    """[(t ms, fair, sigma log10)] of a Fair-tab item (central/fair_web/item/<key>.json, its +1 sigma band), or None."""
    try:
        pts = json.load(open(os.path.join(FAIR, "item", f"{key}.json"), encoding="utf-8")).get("fair") or []
    except (OSError, ValueError):
        return None
    out = [(int(t), float(f), math.log10(h / f)) for t, f, lo, h in pts if f and h and f > 0 and h > f]
    return out or None


def stackable(db):
    """strategy.stackable's rule (the feed's kinds; not imported: strategy loads the backtest engine): Etc, Use and Setup
    items unless their max_stack is 1, and any item ever listed with quantity > 1."""
    return ({i for i, c, m in db.execute("SELECT item_id, category, max_stack FROM game_items")
             if c in ("Etc", "Use", "Setup") and str(m) not in ("1", "1.0")}
            | {i for (i,) in db.execute("SELECT DISTINCT item_id FROM listings WHERE quantity > 1 AND item_id IS NOT NULL")})


def items(db, buy):
    """{item_id: {fair, sigma_log10, n_sales, sales_24h, kind, stack}} of the items shown, from the Fair tab's items.json:
    the items we buy (S / N), every star and bullet (R) and EXTRA_IDS (O)."""
    fw = json.load(open(os.path.join(FAIR, "items.json"), encoding="utf-8"))["items"]
    stack_ids = stackable(db)
    have = {c[1] for c in db.execute("PRAGMA table_info(game_items)")}
    stack = (dict(db.execute("SELECT item_id, COALESCE(stack_limit, max_stack, 1) FROM game_items"))
             if {"stack_limit", "max_stack"} <= have else {})
    out = {}
    for r in fw:
        k = str(r.get("key", ""))
        if not k.isdigit() or not r.get("fair") or not r.get("sigma_pct"):
            continue
        iid = int(k)
        kind = ("R" if iid // 10000 in RECHARGE else "O" if iid in EXTRA_IDS
                else ("S" if iid in stack_ids else "N") if iid in buy else None)
        if kind:
            out[iid] = {"fair": r["fair"], "sigma_log10": math.log10(1 + r["sigma_pct"] / 100), "n_sales": r.get("sales"),
                        "sales_24h": r.get("sales_24h"), "kind": kind, "stack": (stack.get(iid) or 1) > 1}
    return out


def build(db_path, hours=WINDOW_H):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    buy = {int(i) for i in trade_items.buy_ids(db)}
    fi = items(db, buy)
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
        if seller in OURS or iid not in fi or iid in untr:
            continue
        r = fi[iid]
        sig = r.get("sigma_log10")
        if not sig or float(sig) <= 0 or not r.get("fair"):   # (a sigma at or below 0 flips the z-score)
            continue
        each, units = (price, 1) if r["kind"] == "R" else (price / (b or 1), (q or 1) * (b or 1))
        o = offers.get((seller, iid, each))
        if o is None:
            offers[(seller, iid, each)] = [scan, t, m, name, expires, units]
        elif o[0] == scan:   # (several slots of one shop at the same price each: one offer, their units together; owner
            o[5] += units    #  2026-11-16, 26k such slot groups a day were counted as their first slot only)
        # (else: the same offer read again, from the screen and the server's data or by a later visit: kept as first seen)
    # an offer only once its item had MIN_SALES known sales when it was seen (owner, 2026-11-19: "its not hide items
    # that aren't tradable its hide offers that are when the item is not tradable. so the new items like Moon Bunny Paws.
    # you need to wait until it hit 10 sales or more min lifetime before including their offers")
    sold = {}
    for iid, at in db.execute("SELECT item_id, seen_at FROM sales WHERE item_id IS NOT NULL AND seen_at IS NOT NULL"):
        if iid in fi:
            sold.setdefault(iid, []).append(iso_ms(at))
    for v in sold.values():
        v.sort()
    lines, young = {}, 0
    for (seller, iid, each), (_, t, m, name, expires, units) in offers.items():
        if bisect.bisect_left(sold.get(iid, []), iso_ms(t)) < BR.MIN_SALES:
            young += 1
            continue
        r = fi[iid]
        sig = r["sigma_log10"]
        if expires and iid in perm:
            timed.append([t[5:16].replace("T", " "), m, name, round(each), expires])
            continue
        kind = r["kind"]
        F, st = float(r["fair"]), kind == "S" or (kind == "O" and r.get("stack"))   # (st: a unit's slot charge, not a piece's)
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
        out.append([t[5:16].replace("T", " "), m, name, kind, round(each), round(F),
                    round(math.log10(each / F) / float(sig), 2), round(100 * (10 ** float(sig) - 1), 1), round(sell),
                    round(100 * (0.97 * sell - each) / each, 1), round(100 * (0.97 * sell - each - a) / each, 1),
                    round(lim), round(100 * (1 - lim / F), 1),
                    1 if iid in buy and BR.units_trigger(mf, st, units, F, each, M, float(sig), nm) > 0 else 0,
                    r.get("sales_24h") or 0, units, 1 if kind == "S" and BR.is_lesser(nm) else 0])
    out.sort(key=lambda x: x[6])
    meta = {"since": since, "until": last[:16], "hours": hours, "n": len(out), "n_timed": len(timed), "n_young": young,
            "min_sales": BR.MIN_SALES,
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "rule": BR.s_describe() if getattr(BR, "USE_S_CURVE", False) else
                    f"{BR.A_SCROLL_UNIT:,} a scroll unit ({BR.A_SCROLL_LESSER:,} a Lesser scroll's) / {BR.A_PIECE:,} an "
                    f"NX piece slot charge, cushion "
                    f"{BR.K_REF:.0%}, cap {BR.CAP:.2f} x fair, list at {mf['loc']:.2f} x fair rounded down to 3 digits then 9s"
                    + (f"; any offer at or below {BR.SIGMA_BUY:g} sd under fair"
                       + (f" and at or under {BR.SIGMA_BUY_MAX_RATIO:g} x fair"
                          if getattr(BR, "SIGMA_BUY_MAX_RATIO", None) is not None else "")
                       if BR.SIGMA_BUY is not None else "")
                    + (f"; any offer at or under {BR.RATIO_BUY:g} x fair" if getattr(BR, "RATIO_BUY", None) is not None else ""),
            "slot_charge": {"scroll": BR.A_SCROLL_UNIT, "lesser": BR.A_SCROLL_LESSER, "nx": BR.A_PIECE},
            # the live buyer's S-curve (the page's Live bid / Live buys; OWNER_DECISIONS 56)
            "live_curve": ({"hi": BR.S_CEILING, **{k: dict(zip(("lo", "mid", "g"), BR.S_CURVE[st])) for k, st in (("S", True), ("N", False))}}
                           if getattr(BR, "USE_S_CURVE", False) else None),
            "cushion": BR.K_REF, "cap": BR.CAP,
            "fee": mf["fee"], "sigma_buy": BR.SIGMA_BUY, "sigma_buy_max_ratio": getattr(BR, "SIGMA_BUY_MAX_RATIO", None),
            "ratio_buy": getattr(BR, "RATIO_BUY", None)}   # (the page's what-if controls start from these)
    return {"meta": meta, "cols": COLS, "rows": out, "timed": timed}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--hours", type=float, default=WINDOW_H)
    ap.add_argument("--db", default=os.path.join(CENTRAL, "central.db"))
    args = ap.parse_args(argv)
    data = build(args.db, args.hours)
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(args.out, "quotes.json"))
    print(f"deviation: {data['meta']['n']:,} offers ({data['meta']['since']} - {data['meta']['until']}) -> {args.out}",
          flush=True)


if __name__ == "__main__":
    main()
