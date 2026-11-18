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

Fair and sigma at the time the offer was first seen: the Fair price tab's line then (central/fair_web/item/<key>.json,
the last point at or before the offer; sigma = log10(hi / fair), its +1 sigma band): the same numbers as its chart.
Rechargeable stars and bullets (item_id // 10000 in 207, 233) one set a unit, as the Fair tab prices them
(fairprice/harness/data.recharge_unit, owner 2026-11-18: "the charge amount doesn't matter").
Stackable: game_items.stack_limit over 1. Non-stackables: the rest, with the rechargeables (a set takes a slot of its own),
pets, NX equipment and other single items.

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
RECHARGE = (207, 233)          # item_id // 10000: throwing stars, bullets (one set a unit)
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
        cat = ("Stars / bullets" if rc else "Pet" if cat == "Pet" else "NX" if r.get("kind") == "NX"
               else (r.get("category") or cat or ""))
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
