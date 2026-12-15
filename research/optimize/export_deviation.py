"""The website's Deviation tab (owner, 2026-10-17: "add Quotes by deviation from fair as another tab"): every distinct
offer of the items we buy (the Etc and Use items among them since 2026-11-30, kind "E"), the rechargeable stars and
bullets and the owner's EXTRA_IDS (owner, 2026-11-19: "add all
stars/bullet class of items so it will now include scrolls, nx and stars and bullets and others which i will add at my
discretion") seen in the last WINDOW_H hours, with how many standard deviations it is below fair, its ROI
if bought and sold at our list price; and every sale of those items seen in the same hours, listed before or not
("sold": 1; owner, 2026-11-26). Run by refresh_scalp.py --fair right
after the Fair export (its fair and sigma lines: central/fair_web; no feed needed since 2026-11-19, the refresh as fast as
possible); deploy/push_backtest.py deviation copies it to the server.

    <repo>/.venv-research/Scripts/python research/optimize/export_deviation.py [--out central/deviation_web] [--db research.db]

Writes deviation_web/quotes.json {"meta", "cols", "rows"}; no seller names. An offer: one seller's listing of an item at
one price each, the first time it was seen (every slot of that shop at that price in that visit together: 'units'); our
own accounts' offers, items we don't buy (trade_items.buy_ids: time-limited ones left out), NX read as untradable after a transaction and items with fewer known
sales than the buy rule asks (min_sales: pricing.KINDS's "sales") are left out (owner, 2026-11-19: "it needs to not show what is considered a deviation if its something not
tradable"): an offer is shown only when its item had that many sales known before the offer was seen (a new item's
first offers never). Every item's latest fair, sigma and 24 h sales from the Fair tab
(central/fair_web/items.json; the feed's until 2026-11-19), its kind as the feed's: stackable (stackable(), strategy.stackable's rule), else
an NX piece; stars and bullets are bought since 2026-11-19 (trade_items, as an NX piece: one slot a set), EXTRA_IDS never (buys 0, the limit and ROI as if); a set is one unit at its full price, whatever its charge (fairprice/harness/data.recharge_unit). A time-limited copy (the game server's expires_at, 2026-11-15) is another product than the item's
fair price is for: left out of the rows and listed apart, flagged ("timed": [seen, pc, item, price each, expires_at]).

The page (review/deviation.html) works out each row's bid itself, as pricing.bid does, from the row's fair, its new-item
share ("cut"), its pricing kind ("pkind") and the rule's numbers in the meta ("rule": rule_meta()). No bid curve since
2026-12-14 (pricing.py).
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
import pricing  # noqa: E402
import trade_items  # noqa: E402

CENTRAL = os.path.join(REPO, "central")
OUT = os.path.join(CENTRAL, "deviation_web")
FAIR = os.path.join(CENTRAL, "fair_web")
RECHARGE = (207, 233)    # item_id // 10000: throwing stars, bullets (kind "R")
# The owner's own additions (kind "O"): {item_id: name}, e.g. {2000005: "Power Elixir"}; shown with the same rules
EXTRA_IDS = {}
iso_ms = lambda s: int(datetime.fromisoformat(s).timestamp() * 1000)
WINDOW_H = 24
OURS = trade_items.OUR_SELLERS   # (our own stores)
COLS = ["seen", "pc", "item", "kind", "price", "fair", "sd", "sigma_pct", "list", "roi", "s24", "units", "cut", "sold", "pkind",
        "chance"]
SOLD = COLS.index("sold")
# (sold: 1 for a sale seen in the window, at the price and units it sold at, its fair and sigma those when it was seen
#  sold; 0 for an offer seen listed. Owner, 2026-11-26: "all sold including what we haven't seen before and ones we would
#  have bought": most bargains are bought before a visit sees them listed, so they are seen only sold)
# (cut: the share of its list price a new item is bid on when the offer was seen, under 1 for a new item of a kind with
#  a new-item cut: pricing.new_share, the item's own kind's as the live rule takes it (stars and bullets: none); the
#  page's bid is on fair x cut)
# (only what review/deviation.html reads, owner 2026-11-24: "remove all the excess": the page works out its bids itself)
# kind, how it is sold: "S" stackable, "N" NX piece (the feed's), "R" stars / bullets, "O" EXTRA_IDS, "E" the Etc and Use
# items (trade_items.is_etc; owner, 2026-11-30: "in deviations tab, include etc items that we trade and which offers we
# would have bought")
# pkind, the last column: the pricing.KINDS row the rule bids it by ("NX", "Scroll", "Use", "Etc", "Stars"), from the
# game's item table as the pricing feed's rows get theirs (rule_kinds). Not the letter's: an NX item that stacks (a
# megaphone, a crate) is kind "S" and bid as NX, minimum profit 10,000


def rule_meta():
    """The buy rule for the page (meta "rule"): the fee, each kind's cap, minimum profit and sales needed (the page's
    bid: pricing.bid written out in review/deviation.html) and the rule in words. Equipment's is the Equipment tab's."""
    return {"fee": pricing.FEE,
            "kinds": {k: {"cap": v["cap"], "min_profit": v["min_profit"], "sales": v["sales"]}
                      for k, v in pricing.KINDS.items() if k != "Equipment"},
            "text": pricing.describe()}


UNKNOWN_KIND = pricing.kind("Unknown")   # (an item the game's table doesn't have)


def rule_kinds(db):
    """{item_id: its pricing.KINDS row} of every item in the game's table (trade_items.item_group, as the pricing feed:
    research/lean/feed.py); one not in it: UNKNOWN_KIND."""
    return {i: pricing.kind(trade_items.item_group(i, c, cash))
            for i, c, cash in db.execute("SELECT item_id, category, is_cash FROM game_items")}


def min_sales(pkind):
    """The known sales an item of this pricing kind needs before the rule buys it, and before its offers are shown."""
    return pricing.KINDS[pkind]["sales"]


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


def items(db, buy, kinds=None):
    """{item_id: {fair, sigma_log10, sales_24h, kind, pkind, new_seen}} of the items shown, from the Fair tab's
    items.json: the items we buy (S / N; the Etc and Use items E), every star and bullet (R) and EXTRA_IDS (O). kinds:
    rule_kinds(db), when the caller has it."""
    table = json.load(open(os.path.join(FAIR, "items.json"), encoding="utf-8"))
    fw, first_ms = table["items"], (table.get("meta") or {}).get("first_ms")
    stack_ids = stackable(db)
    if kinds is None:
        kinds = rule_kinds(db)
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
                        "sales_24h": r.get("sales_24h"), "kind": kind, "pkind": kinds.get(iid, UNKNOWN_KIND),
                        # (the chance it sells, the table's now: the bid x it, OWNER_DECISIONS 222; not as of each
                        #  offer's moment, which the Fair tab's line doesn't keep)
                        "chance": r.get("chance"),
                        # (a new item's first sale, as the pricing feed's first_seen_ms: pricing.new_share cuts by it)
                        "new_seen": pricing.first_seen_new(r.get("first_seen"), first_ms)}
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


def row(t, m, name, r, each, F, sig, units, was_sold):
    """One row (COLS) of an offer or sale of items()'s item r seen at t (ISO) on machine m, at `each` a unit, against
    the fair F and sigma (log10) when it was seen."""
    sell = pricing.store_price(F)   # (what our store lists at: fair, rounded down)
    return [t[5:16].replace("T", " "), m, name, r["kind"], round(each), round(F),
            round(math.log10(each / F) / float(sig), 2), round(100 * (10 ** float(sig) - 1), 1), round(sell),
            round(100 * ((1 - pricing.FEE) * sell - each) / each, 1), r.get("sales_24h") or 0, units,
            round(pricing.new_share(r["pkind"], r.get("new_seen"), iso_ms(t)), 3), was_sold, r["pkind"],
            round(pricing.row_chance(r), 4)]


def meta_of(rows, since, last, hours):
    """The file's meta: the window, the offers and the sales counted, and the buy rule for the page (rule_meta)."""
    return {"since": since, "until": last[:16], "hours": hours, "n": sum(1 for x in rows if not x[SOLD]),
            "n_sold": sum(x[SOLD] for x in rows),
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "rule": rule_meta(), "fee": pricing.FEE}


def build(db_path, hours=WINDOW_H):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    buy = {int(i) for i in trade_items.buy_ids(db)}
    fi = items(db, buy)
    untr = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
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
    # an offer only once its item had the sales the rule asks (min_sales) when it was seen (owner, 2026-11-19: "its not
    # hide items that aren't tradable its hide offers that are when the item is not tradable. so the new items like Moon
    # Bunny Paws. you need to wait until it hit 10 sales or more min lifetime before including their offers"; 5 since
    # 2026-12-13)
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
        r = fi[iid]
        if bisect.bisect_left(sold.get(iid, []), iso_ms(t)) < min_sales(r["pkind"]):
            continue
        sig = r["sigma_log10"]
        if expires and iid in perm:
            if not was_sold:
                timed.append([t[5:16].replace("T", " "), m, name, round(each), expires])
            continue
        F = float(r["fair"])
        # the fair and sigma when the offer was seen (the Fair tab's line), not the feed's latest: 2026-11-18, Pink Rabbit
        # Puppet rose 540k -> 704k in a day and yesterday's 550k asks all showed as -3.9 sigma (feed's: no line)
        if iid not in lines:
            lines[iid] = fair_line(str(iid))
        L = lines[iid]
        k = bisect.bisect_right([p[0] for p in L], iso_ms(t)) if L else 0
        if k:
            _, F, sig = L[k - 1]
        out.append(row(t, m, name, r, each, F, sig, units, was_sold))
    out.sort(key=lambda x: x[6])
    return {"meta": meta_of(out, since, last, hours), "cols": COLS, "rows": out, "timed": timed}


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
