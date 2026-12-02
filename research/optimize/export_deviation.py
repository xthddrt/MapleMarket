"""The website's Deviation tab (owner, 2026-10-17: "add Quotes by deviation from fair as another tab"): every distinct
offer of the items we buy (the owner's seven Etc items among them since 2026-11-30, kind "E", on their own S-curve), the
rechargeable stars and bullets and the owner's EXTRA_IDS (owner, 2026-11-19: "add all
stars/bullet class of items so it will now include scrolls, nx and stars and bullets and others which i will add at my
discretion") seen in the last WINDOW_H hours, with how many standard deviations it is below fair, its ROI
if bought and sold at our list price; and every sale of those items seen in the same hours, listed before or not
("sold": 1; owner, 2026-11-26). Run by refresh_scalp.py --fair right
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
# the live buyer's minimum fairs (the page's buys; owner, 2026-11-26): a stackable's and a piece's (NX, star sets), buy_rule's
# (equipment's own 60,000, equip_feed.MIN_FAIR, is the Equipment tab's; it was used here by mistake from 11-28 to 11-29)
LIVE_MIN = {"S": BR.STACK_MIN_FAIR, "N": BR.PIECE_MIN_FAIR, "E": BR.STACK_MIN_FAIR}   # (an Etc item: a stackable's)
WINDOW_H = 24
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma", "Counterfeits")   # (our own stores: Counterfeits, :8, 2026-12-01)
COLS = ["seen", "pc", "item", "kind", "price", "fair", "sd", "sigma_pct", "list", "roi", "s24", "units", "cut", "n4", "sold"]
# (n4: the item's N, its sales each weighing half every 4 days, at the Fair tab's table time: the live rule's N since
#  2026-12-01 (buy_rule.USE_NAC). shortcut: the table's N for every offer of the window, not N at the offer's own time;
#  upgrade if the tab's live bids need to match the buyer's to the mesos)
# (sold: 1 for a sale seen in the window, at the price and units it sold at, its fair and sigma those when it was seen
#  sold; 0 for an offer seen listed. Owner, 2026-11-26: "all sold including what we haven't seen before and ones we would
#  have bought": most bargains are bought before a visit sees them listed, so they are seen only sold)
# (cut: the share of fair the buy trigger decides by, under 1 for a new NX item when the offer was seen:
#  buy_rule.new_nx_share, owner 2026-11-25; the page's bids are on fair x cut)
# (only what review/deviation.html reads, owner 2026-11-24: "remove all the excess"; the old rule's roi_slot, limit, disc,
#  buys and lesser went: the page works out its S-curve and live bids itself)
# kinds: "S" stackable, "N" NX piece (the feed's), "R" stars / bullets, "O" EXTRA_IDS, "E" the owner's Etc items
# (trade_items.ETC_IDS, 2026-11-30: "in deviations tab, include etc items that we trade and which offers we would have
# bought"), bought on their own S-curve (buy_rule.S_CURVE_ETC)


def live_curve():
    """The live buyer's S-curves for the page (meta "live_curve"; OWNER_DECISIONS 56): the cap "hi" and each kind's floor,
    half-way, steepness and top: "S" a stackable's, "N" a non-stackable's, "E" the owner's Etc items' (2026-11-30). None
    when the S-curve isn't the live rule."""
    if not getattr(BR, "USE_S_CURVE", False):
        return None
    side = lambda st: dict(zip(("lo", "top", "mid", "g"), BR.s_curve(st)))
    return {"hi": BR.S_CEILING, "S": side(True), "N": side(False),
            "E": dict(zip(("lo", "top", "mid", "g"), BR.s_curve(True, next(iter(trade_items.ETC_IDS)))))}


def live_rule():
    """The live buyer's N / (N + A) - C rule for the page (meta "live_rule"; since 2026-12-01): the cap and each kind's A and
    C by the page's kinds ("S" a stat scroll, "N" an NX piece, "R" stars and bullets, "E" the owner's Etc items); None
    when it isn't the live rule."""
    if not getattr(BR, "USE_NAC", False):
        return None
    k = {"S": "scroll", "N": "nx", "R": "nx", "E": "etc"}
    c = BR.RULE_C[BR.ACCOUNTS]
    return {"cap": BR.RULE_CAP, "A": {p: BR.RULE_A[q] for p, q in k.items()}, "C": {p: c[q] for p, q in k.items()},
            "C_sets": {str(n): {p: cs[q] for p, q in k.items()} for n, cs in BR.RULE_C.items()},   # (each setup's C: the page's choice)
            "half_d": BR.RULE_HALF_D, "accounts": BR.ACCOUNTS}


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
    """{item_id: {fair, sigma_log10, sales_24h, kind}} of the items shown, from the Fair tab's items.json: the items we
    buy (S / N; the owner's Etc items E), every star and bullet (R) and EXTRA_IDS (O)."""
    table = json.load(open(os.path.join(FAIR, "items.json"), encoding="utf-8"))
    fw, first_ms = table["items"], (table.get("meta") or {}).get("first_ms")
    stack_ids = stackable(db)
    out = {}
    for r in fw:
        k = str(r.get("key", ""))
        if not k.isdigit() or not r.get("fair") or not r.get("sigma_pct"):
            continue
        iid = int(k)
        kind = ("R" if iid // 10000 in RECHARGE else "O" if iid in EXTRA_IDS
                else "E" if iid in buy and trade_items.is_etc(iid)
                else ("S" if iid in stack_ids else "N") if iid in buy else None)
        if kind:
            out[iid] = {"fair": r["fair"], "sigma_log10": math.log10(1 + r["sigma_pct"] / 100),
                        "sales_24h": r.get("sales_24h"), "kind": kind, "n4": r.get("n4"),
                        # (a new NX piece: cut for the trigger; stars and bullets not, as buy_rule.trigger_fair)
                        "new_seen": BR.first_seen_new(r.get("first_seen"), first_ms) if kind == "N" else None}
    return out


def sales_seen(db, last, hours, since, fi, untr):
    """The window's sales of the items shown, each as build()'s offers are kept: (item, price each, [None, seen_at, machine,
    name, expires_at, units sold]). Left out as the offers are: our own, NX untradable after a trade, an item without a
    sigma. By the scans' time index (the scan that saw it sold), as the lean refresh reads its listings."""
    out = []
    for t, m, seller, iid, name, price, b, q, expires in db.execute(
            "SELECT x.seen_at, s.machine, x.seller, x.item_id, x.item_name, x.unit_price, x.bundle_size, x.quantity, x.expires_at "
            "FROM scans s CROSS JOIN sales x ON x.scan_id = s.id WHERE julianday(s.scanned_at) >= julianday(?) - ? AND "
            "x.seen_at >= ? AND x.unit_price > 0 AND x.item_id IN (SELECT value FROM json_each(?)) ORDER BY x.seen_at, x.id",
            (last, hours / 24 + 0.05, since, json.dumps(sorted(fi)))):
        r = fi[iid]
        if seller in OURS or iid in untr or not r.get("sigma_log10") or float(r["sigma_log10"]) <= 0 or not r.get("fair"):
            continue
        each, units = (price, 1) if r["kind"] == "R" else (price / (b or 1), q or 1)
        out.append((iid, each, [None, t, m, name, expires, units]))
    return out


def build(db_path, hours=WINDOW_H):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    buy = {int(i) for i in trade_items.buy_ids(db)}
    fi = items(db, buy)
    untr = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
    mf = dict(BR.SAVED)   # (the live rule's list price and fee: buyer.rule_params)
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
    lines = {}
    seen = ([(iid, each, v, 0) for (seller, iid, each), v in offers.items()]
            + [(iid, each, v, 1) for iid, each, v in sales_seen(db, last, hours, since, fi, untr)])
    for iid, each, (_, t, m, name, expires, units), was_sold in seen:
        if bisect.bisect_left(sold.get(iid, []), iso_ms(t)) < BR.MIN_SALES:
            continue
        r = fi[iid]
        sig = r["sigma_log10"]
        if expires and iid in perm:
            if not was_sold:
                timed.append([t[5:16].replace("T", " "), m, name, round(each), expires])
            continue
        kind, F = r["kind"], float(r["fair"])
        # the fair and sigma when the offer was seen (the Fair tab's line), not the feed's latest: 2026-11-18, Pink Rabbit
        # Puppet rose 540k -> 704k in a day and yesterday's 550k asks all showed as -3.9 sigma (feed's: no line)
        if iid not in lines:
            lines[iid] = fair_line(str(iid))
        L = lines[iid]
        k = bisect.bisect_right([p[0] for p in L], iso_ms(t)) if L else 0
        if k:
            _, F, sig = L[k - 1]
        sell = BR.store_price(F, BR.LIST_AT)   # (what our store lists at: LIST_AT x fair, rounded down)
        out.append([t[5:16].replace("T", " "), m, name, kind, round(each), round(F),
                    round(math.log10(each / F) / float(sig), 2), round(100 * (10 ** float(sig) - 1), 1), round(sell),
                    round(100 * (0.97 * sell - each) / each, 1), r.get("sales_24h") or 0, units,
                    round(BR.new_nx_share(r.get("new_seen"), iso_ms(t)), 3), r.get("n4"), was_sold])
    out.sort(key=lambda x: x[6])
    meta = {"since": since, "until": last[:16], "hours": hours, "n": sum(1 for x in out if not x[-1]),
            "n_sold": sum(x[-1] for x in out),
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            # the live buyer's S-curve (the page's Live bid / Live buys; OWNER_DECISIONS 56), the Etc items' too
            "live_curve": live_curve(), "live_rule": live_rule(),
            "live_min": LIVE_MIN, "fee": mf["fee"]}   # (the page's what-if controls start from these)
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
