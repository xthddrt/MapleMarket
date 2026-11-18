"""The website's Stackables and Non-stackables tabs (owner, 2026-11-18: "anything that is not an equipment can be
included in the deviations tab. so all use, etc everything. i do want a price filter like what we had for equipments
deviations tab. and i want there to be two one for stackables and one for non-stackables ... main reason is to have
items that we should be trading like steelies in"). Run by refresh_scalp.py --fair after the Fair export (it reads
it); deploy/push_backtest.py item_deviation copies it to the server.

    <repo>/.venv-research/bin/python research/optimize/export_item_deviation.py [--out central/item_deviation_web]

Every offer of an item that is not regular equipment (regular equipment: the Equipment tab) seen in the last WINDOW_H
hours: one row per seller's listing of an item at one price each, the first time it was seen (every slot of that shop
at that price in that visit together), with its seller and shop. Left out: our own accounts' offers, NX read as
untradable after a transaction, items with no fair price (counted), and time-limited copies of items also seen
permanent (listed apart, as export_deviation.py).

Fair and sigma at the time the offer was first seen:
  - every item the Fair price tab prices: its line then (central/fair_web/item/<key>.json, the last point at or before
    the offer; sigma = log10(hi / fair), its +1 sigma band). Same numbers as the Fair tab's chart.
  - rechargeable stars and bullets (item_id // 10000 in 207, 233), which the Fair tab leaves out: priced PER SET (a
    listing is one set; a part-used set sells as a full one, it is recharged: Steely Throwing Knives 631 stars
    10,999,999, 1,000 stars 11,999,999), by the Fair tab's own rule unsmoothed: 0.4 x the median of the item's last 20
    sales + 0.6 x the 10th percentile of its asks read in the 6 h before (3 or more of them; else the median x 1.05);
    sigma: half the 16th-84th percentile gap of its last 50 sales against that fair just before each (10 or more
    sales; else 0.1).
Stackable: game_items.stack_limit over 1. Non-stackables: the rest, with the rechargeables (a set takes a slot of its own),
NX equipment and other single items. Pets have no fair price (the Fair tab leaves them out): counted, not shown.

Writes <out>/stack.json and <out>/single.json, each {"meta", "cols", "rows", "timed"}.
"""
import argparse
import bisect
import json
import math
import os
import sqlite3
import sys
from datetime import datetime, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
import buy_rule as BR  # noqa: E402

CENTRAL = os.path.join(REPO, "central")
OUT = os.path.join(CENTRAL, "item_deviation_web")
FAIR = os.path.join(CENTRAL, "fair_web")
WINDOW_H = 24
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")      # (as export_deviation.py)
RECHARGE = (207, 233)          # item_id // 10000: throwing stars, bullets
N_SALES, ASK_W, ASK_Q, MIN_ASKS, ASK_AGE_H = 20, 0.6, 10, 3, 6.0      # (fair_simple's rule for the items outside its groups)
N_MISS, MIN_ITEM_SALES, SIGMA_DEFAULT, SIGMA_MIN = 50, 10, 0.1, 0.005
COLS = ["seen", "t", "pc", "ch", "rm", "seller", "shop", "key", "item", "cat", "price", "units", "fair", "sigma_pct", "n",
        "s24", "src"]
iso_ms = lambda s: int(datetime.fromisoformat(s).timestamp() * 1000)


def fair_line(key):
    """[(t ms, fair, sigma log10)] of a Fair-tab item, or None."""
    try:
        pts = json.load(open(os.path.join(FAIR, "item", f"{key}.json"), encoding="utf-8")).get("fair") or []
    except (OSError, ValueError):
        return None
    out = [(int(t), float(f), math.log10(h / f)) for t, f, lo, h in pts if f and h and f > 0 and h > f]
    return out or None


class Sets:
    """The per-set fair price of a rechargeable item at any time, from its sales and asks before it."""

    def __init__(self, sales, asks):
        self.st = [t for t, _ in sales]
        self.sp = [math.log10(p) for _, p in sales]
        self.asks = sorted(asks)       # [(t ms, seller, price)]
        self.at = [a[0] for a in self.asks]
        self.n = len(sales)
        miss = [self.sp[i] - f for i in range(len(self.st)) if (f := self.raw(self.st[i])) is not None][-N_MISS:]
        self.sigma = max(SIGMA_MIN, float(np.subtract(*np.percentile(miss, [84, 16])) / 2)) \
            if len(miss) >= MIN_ITEM_SALES else SIGMA_DEFAULT

    def raw(self, t):
        k = bisect.bisect_left(self.st, t)
        if not k:
            return None
        S = float(np.median(self.sp[max(0, k - N_SALES):k]))
        a, b = bisect.bisect_left(self.at, t - ASK_AGE_H * 3.6e6), bisect.bisect_left(self.at, t)
        live = {}
        for tt, seller, p in self.asks[a:b]:      # (each seller's latest price: one listing once)
            live[seller] = p
        if len(live) < MIN_ASKS:
            return S + math.log10(1.05)
        A = float(np.percentile([math.log10(p) for p in live.values()], ASK_Q))
        return (1 - ASK_W) * S + ASK_W * A


def build(db_path, hours=WINDOW_H):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    fw = {r["key"]: r for r in json.load(open(os.path.join(FAIR, "items.json"), encoding="utf-8"))["items"]}
    gi = {r[0]: r[1:] for r in db.execute("SELECT item_id, name, category, is_cash, stack_limit, max_stack FROM game_items")}
    untr = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
    last = db.execute("SELECT max(scanned_at) FROM scans").fetchone()[0]
    since = (datetime.fromisoformat(last) - timedelta(hours=hours)).isoformat()[:16]
    have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
    perm = ({r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE listed_quantity IS NOT NULL "
                                      "AND expires_at IS NULL")} if {"listed_quantity", "expires_at"} <= have else set())
    rows = db.execute(f"""SELECT s.id, s.scanned_at, s.machine, s.channel, s.room, s.seller, s.shop_title, l.item_id,
               l.item_name, l.price, l.bundle_size, l.quantity, {"l.expires_at" if "expires_at" in have else "NULL"}
        FROM listings l JOIN scans s ON s.id = l.scan_id
        WHERE s.scanned_at >= ? AND l.item_id IS NOT NULL AND l.price > 0 AND l.sold = 0 AND s.excluded IS NULL
        ORDER BY s.scanned_at, l.id""", (since,)).fetchall()
    recharge = lambda iid: iid // 10000 in RECHARGE
    equip = lambda iid: 1000000 <= iid < 2000000 and not (gi.get(iid) or (None, None, 0))[2]
    offers = {}
    for scan, t, m, ch, rm, seller, shop, iid, name, price, b, q, expires in rows:
        if seller in OURS or iid in untr or equip(iid):
            continue
        rc = recharge(iid)
        each, units = (price, 1) if rc else (price / (b or 1), (q or 1) * (b or 1))
        k = (seller, iid, each)
        o = offers.get(k)
        if o is None:
            offers[k] = [scan, t, m, ch, rm, shop, name, expires, units]
        elif o[0] == scan:      # (several slots of one shop at one price each: one offer, their units together)
            o[8] += units
    # rechargeables: every sale and ask of theirs before the window's end
    rc_ids = {iid for _, iid, _ in offers if recharge(iid)}
    sets = {}
    for iid in rc_ids:
        sales = [(iso_ms(t), p) for t, p in db.execute(
            "SELECT seen_at, unit_price FROM sales WHERE item_id = ? AND unit_price > 0 ORDER BY seen_at", (iid,))]
        asks = [(iso_ms(t), s, p) for t, s, p in db.execute(
            "SELECT s.scanned_at, s.seller, l.price FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.item_id = ? "
            "AND l.price > 0 AND l.sold = 0 AND s.excluded IS NULL", (iid,))]
        sets[iid] = Sets(sales, asks)
    lines, out, timed, nofair = {}, {"stack": [], "single": []}, {"stack": [], "single": []}, {"stack": 0, "single": 0}
    for (seller, iid, each), (_, t, m, ch, rm, shop, name, expires, units) in offers.items():
        g = gi.get(iid) or (name, "", 0, None, None)
        nm, cat, cash, sl, ms = g
        rc = recharge(iid)
        tab = "single" if rc or (sl or ms or 1) <= 1 else "stack"
        seen = t[5:16].replace("T", " ")
        if expires and iid in perm:
            timed[tab].append([seen, m, nm or name, round(each), expires])
            continue
        tm, key = iso_ms(t), str(iid)
        if rc:
            f = sets[iid].raw(tm)
            if f is None:
                nofair[tab] += 1
                continue
            F, sig, n, s24, src = 10 ** f, sets[iid].sigma, sets[iid].n, None, "sets"
            cat = "Stars / bullets"
        else:
            if key not in lines:
                lines[key] = fair_line(key) if key in fw else None
            L = lines[key]
            k = bisect.bisect_right([p[0] for p in L], tm) if L else 0
            if not k:
                nofair[tab] += 1
                continue
            _, F, sig = L[k - 1]
            r = fw[key]
            n, s24, src = r.get("sales") or 0, r.get("sales_24h") or 0, "fair"
            cat = "NX" if r.get("kind") == "NX" else (r.get("category") or cat or "")
        if not (each > 0 and F > 0):
            continue
        r3 = lambda v: float(f"{v:.4g}") if v < 1000 else round(v)      # (a stack's 0.3 mesos each stays 0.3)
        out[tab].append([seen, tm, m, ch, rm, seller, shop, key, nm or name, cat, r3(each), units, r3(F),
                         round(100 * (10 ** sig - 1), 1), n, s24, src])
    res = {}
    for tab in ("stack", "single"):
        rows_ = sorted(out[tab], key=lambda x: math.log10(x[10] / x[12]) / math.log10(1 + x[13] / 100))
        res[tab] = {"meta": {"since": since, "until": last[:16], "hours": hours, "n": len(rows_), "n_timed": len(timed[tab]),
                             "n_nofair": nofair[tab], "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
                             "fee": BR.SAVED["fee"]},
                    "cols": COLS, "rows": rows_, "timed": timed[tab]}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--hours", type=float, default=WINDOW_H)
    ap.add_argument("--db", default=os.path.join(CENTRAL, "central.db"))
    args = ap.parse_args(argv)
    data = build(args.db, args.hours)
    os.makedirs(args.out, exist_ok=True)
    for tab, d in data.items():
        tmp = os.path.join(args.out, f"{tab}.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, separators=(",", ":"))
        os.replace(tmp, os.path.join(args.out, f"{tab}.json"))
        print(f"item deviation, {tab}: {d['meta']['n']:,} offers ({d['meta']['n_nofair']:,} without a fair price, "
              f"{d['meta']['n_timed']:,} time-limited) -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
