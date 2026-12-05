"""The table of research/untraded_items/untraded.py: per item, the slots that sold (the server's Fair tab series) and
the offers seen and not seen sold (this PC's own scans) at MIN_DISCOUNT or more under the fair of the time with
MIN_SLOT_PROFIT or more for the slot. Writes work/results.json and work/results.csv; prints the top of it."""
import bisect
import collections
import csv
import glob
import json
import os
import sqlite3
import statistics
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import untraded as U  # noqa: E402
import buy_rule  # noqa: E402
import trade_items  # noqa: E402

LOCAL_DBS = [p for p in sorted(glob.glob(os.path.expanduser("~/MapleMarket-*/market.db"))) if os.path.getsize(p) > 50 << 20]


def slots_of(sales, since_ms):
    """The item's sales since since_ms as slots: [{t, ch, room, each, bundle, units, fair, flags, rows}]. Rows of one
    listing sold in parts (same channel, room, price each and bundle, each under SAME_SLOT_S after the one before) are
    one slot, its fair the first row's."""
    out, last = [], {}
    for t, _after, kind, each, n, b, ch, rm, fair, fl in sorted(sales, key=lambda r: r[0]):
        if t < since_ms or not fair or not each:
            continue
        k = (ch, rm, round(each, 4), b)
        s = last.get(k)
        if s is not None and t - s["t_last"] <= U.SAME_SLOT_S * 1000:
            s["units"] += n
            s["t_last"] = t
            s["rows"] += 1
            s["flags"] |= set(fl)
        else:
            s = {"t": t, "t_last": t, "ch": ch, "room": rm, "each": each, "bundle": b, "units": n, "fair": fair,
                 "flags": set(fl), "rows": 1, "first_sight": kind in ("f", "pf")}
            last[k] = s
            out.append(s)
    return out


def judge(each, fair, units):
    """(discount, expected profit of the slot, counted) by the owner's two conditions."""
    disc = 1 - each / fair
    profit = buy_rule.list_profit(fair, each, units)
    return disc, profit, disc >= U.MIN_DISCOUNT and profit >= U.MIN_SLOT_PROFIT


FAIR_OFF = 3.0       # a slot whose fair of the time is this many times over (or under) the item's own 7-day price isn't
                     # counted: the fair line was broken then, not the offer cheap (Mushroom Spore, 11-28/29: a bait
                     # sale at 138,316 took the line there for a day, fair 47 before and after; Arrows for Bows: priced
                     # by the arrow in most shops, by the stack in others, the line jumping between the two)
NEAR_FAIR = 0.90     # a sale at this x the fair of the time or more shows the item sells at fair


def ref_price(slots):
    """The item's own price over the window: the median price each of its sales, by units; None: no sale."""
    rows = sorted((s["each"], s["units"]) for s in slots)
    half, run = sum(u for _, u in rows) / 2, 0
    for each, u in rows:
        run += u
        if run >= half:
            return each
    return None


def fair_ok(fair, ref):
    return ref is not None and ref / FAIR_OFF <= fair <= ref * FAIR_OFF


def fair_at(series, t_ms):
    """The Fair tab's fair line at t_ms (the last point at or before it; before the line starts: its first)."""
    if not series:
        return None
    i = bisect.bisect_right([p[0] for p in series], t_ms) - 1
    return series[max(i, 0)][1]


def local_quotes(ids, since_iso):
    """{item id: [{seller, ch, room, each, bundle, first_ms, last_ms, units_last, units_max}]}: the offers of these
    items this PC's scrapers saw unsold since since_iso, one per seller, room, price, bundle and position."""
    seen = {}
    marks = ",".join("?" * len(ids))
    for path in LOCAL_DBS:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        q = (f"SELECT l.item_id, s.seller, s.channel, s.room, l.price, l.bundle_size, l.position, l.quantity, s.scanned_at "
             f"FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.sold = 0 AND l.quantity > 0 AND l.price > 0 AND "
             f"s.scanned_at >= ? AND l.item_id IN ({marks}) ORDER BY s.scanned_at")
        for iid, seller, ch, rm, price, b, pos, qty, at in db.execute(q, [since_iso] + list(ids)):
            if seller in trade_items.OUR_SELLERS:
                continue
            b = b or 1
            t = int(datetime.fromisoformat(at).timestamp() * 1000)
            k = (iid, seller, ch, rm, price, b, pos)
            o = seen.get(k)
            if o is None:
                seen[k] = {"seller": seller, "ch": ch, "room": rm, "each": price / b, "bundle": b, "first_ms": t,
                           "last_ms": t, "units_last": qty, "units_max": qty}
            else:
                if t < o["first_ms"]:
                    o["first_ms"] = t
                if t >= o["last_ms"]:
                    o["last_ms"], o["units_last"] = t, qty
                o["units_max"] = max(o["units_max"], qty)
        db.close()
    out = collections.defaultdict(list)
    for (iid, *_), o in seen.items():
        out[iid].append(o)
    return out


def main():
    table = json.load(open(os.path.join(U.WORK, "items.json")))
    db = sqlite3.connect(f"file:{LOCAL_DBS[0]}?mode=ro", uri=True)
    cls = {**U.traded(table["items"], db), **U.classes(table["items"], db)}
    info = {int(i["key"]): i for i in table["items"] if i["key"].isdigit()}
    now_ms = table["meta"]["snapshot_ms"]
    since_ms = now_ms - U.DAYS * 86400 * 1000
    since_iso = datetime.fromtimestamp(since_ms / 1000).astimezone().isoformat(timespec="seconds")
    quotes = local_quotes(sorted(cls), since_iso)
    rows, left_out = [], []
    for iid, group in sorted(cls.items()):
        path = os.path.join(U.WORK, "item", f"{iid}.json")
        if not os.path.exists(path):
            continue
        d = json.load(open(path))
        slots = slots_of(d.get("sales") or [], since_ms)
        all_units = sum(s["units"] for s in slots)
        all_mesos = sum(s["units"] * s["each"] for s in slots)
        ref = ref_price(slots)
        near_units = sum(s["units"] for s in slots if fair_ok(s["fair"], ref) and s["each"] >= NEAR_FAIR * s["fair"])
        r = {"item_id": iid, "name": info[iid]["name"], "group": group, "fair_now": info[iid].get("fair"),
             "market_slots_7d": len(slots), "market_units_7d": all_units, "market_mesos_7d": round(all_mesos),
             "ref_price": ref, "near_fair_units_7d": near_units, "left_out_profit": 0, "left_out_slots": 0,
             "sold_slots": 0, "sold_units": 0, "sold_cost": 0, "sold_profit": 0, "sold_profit_fat_finger": 0,
             "sold_seen_slots": 0, "sold_seen_profit": 0,
             "quote_slots": 0, "quote_units": 0, "quote_cost": 0, "quote_profit": 0, "discounts": [], "best": None,
             "examples": []}
        for s in slots:
            disc, profit, ok = judge(s["each"], s["fair"], s["units"])
            if not ok:
                continue
            if not fair_ok(s["fair"], ref):
                r["left_out_profit"] += profit
                r["left_out_slots"] += 1
                continue
            r["sold_slots"] += 1
            r["sold_units"] += s["units"]
            r["sold_cost"] += s["units"] * s["each"]
            r["sold_profit"] += profit
            if "x" in s["flags"]:
                r["sold_profit_fat_finger"] += profit
            if not s["first_sight"]:   # (a scraper saw it on offer before it sold: an order could have gone for it)
                r["sold_seen_slots"] += 1
                r["sold_seen_profit"] += profit
            r["discounts"].append(disc)
            ex = {"how": "sold" if s["first_sight"] else "sold, seen on offer first", "t": s["t"], "ch": s["ch"], "room": s["room"], "each": s["each"], "units": s["units"],
                  "fair": s["fair"], "discount": round(disc, 3), "profit": round(profit), "flags": "".join(sorted(s["flags"]))}
            r["examples"].append(ex)
        for o in quotes.get(iid, ()):
            # (what of it the server then saw sold is counted above: the same room, price and bundle, after our last look)
            sold_after = sum(s["units"] for s in slots if (s["ch"], s["room"], s["bundle"]) == (o["ch"], o["room"], o["bundle"])
                             and abs(s["each"] - o["each"]) <= 1e-6 * max(1, o["each"]) and s["t_last"] >= o["last_ms"])
            units = max(0, o["units_last"] - sold_after)
            fair = fair_at(d.get("fair") or [], o["first_ms"])
            if not units or not fair:
                continue
            disc, profit, ok = judge(o["each"], fair, units)
            if not ok:
                continue
            if not fair_ok(fair, ref):   # (no sale of it in the window: nothing shows it sells at that fair)
                r["left_out_profit"] += profit
                r["left_out_slots"] += 1
                continue
            r["quote_slots"] += 1
            r["quote_units"] += units
            r["quote_cost"] += units * o["each"]
            r["quote_profit"] += profit
            r["discounts"].append(disc)
            r["examples"].append({"how": "offer", "t": o["first_ms"], "last": o["last_ms"], "ch": o["ch"], "room": o["room"],
                                  "each": o["each"], "units": units, "fair": fair, "discount": round(disc, 3),
                                  "profit": round(profit), "flags": ""})
        r["total_profit"] = r["sold_profit"] + r["quote_profit"]
        r["left_out_profit"] = round(r["left_out_profit"])
        if not r["sold_slots"] and not r["quote_slots"]:
            if r["left_out_slots"]:
                left_out.append(r)
            continue
        # (what of it our store could sell on within a week: no more units than the market bought at fair in the 7 days)
        cheap = r["sold_units"] + r["quote_units"]
        r["resellable_profit"] = round(r["total_profit"] * min(1.0, near_units / cheap)) if cheap else 0
        r["median_discount"] = round(statistics.median(r.pop("discounts")), 3)
        r["examples"].sort(key=lambda e: -e["profit"])
        r["best"] = r["examples"][0]["profit"]
        r["examples"] = r["examples"][:8]
        r["seen_profit"] = r["sold_seen_profit"] + r["quote_profit"]   # (what a scraper saw on offer: sold later, or not)
        for k in ("sold_cost", "sold_profit", "sold_profit_fat_finger", "quote_cost", "quote_profit", "total_profit",
                  "sold_seen_profit", "seen_profit"):
            r[k] = round(r[k])
        rows.append(r)
    rows.sort(key=lambda r: -r["total_profit"])
    meta = {"snapshot_ms": now_ms, "since_ms": since_ms, "days": U.DAYS, "min_discount": U.MIN_DISCOUNT,
            "min_slot_profit": U.MIN_SLOT_PROFIT, "items_checked": collections.Counter(cls.values()),
            "local_dbs": [os.path.basename(os.path.dirname(p)) for p in LOCAL_DBS]}
    left_out.sort(key=lambda r: -r["left_out_profit"])
    json.dump({"meta": meta, "rows": rows, "left_out": [{k: r[k] for k in ("item_id", "name", "group", "fair_now", "ref_price",
               "left_out_slots", "left_out_profit", "market_units_7d")} for r in left_out]},
              open(os.path.join(U.WORK, "results.json"), "w"))
    cols = ["item_id", "name", "group", "fair_now", "total_profit", "resellable_profit", "seen_profit", "sold_seen_slots",
            "sold_seen_profit", "sold_slots", "sold_units", "sold_cost", "sold_profit",
            "sold_profit_fat_finger", "quote_slots", "quote_units", "quote_cost", "quote_profit", "median_discount", "best",
            "market_slots_7d", "market_units_7d", "market_mesos_7d", "near_fair_units_7d", "left_out_slots", "left_out_profit"]
    with open(os.path.join(U.WORK, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    by = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for r in rows:
        g = by[r["group"]]
        g[0] += 1
        g[1] += r["sold_profit"]
        g[2] += r["quote_profit"]
        g[3] += r["sold_slots"] + r["quote_slots"]
        g[4] += r["resellable_profit"]
        g[5] += r["seen_profit"]
    print(f"{len(rows)} items with a counted slot, of {len(cls)} checked; window {U.DAYS} days to "
          f"{datetime.fromtimestamp(now_ms / 1000):%Y-%m-%d %H:%M}")
    for g, (n, sp, qp, k, rp, seen) in sorted(by.items(), key=lambda x: -(x[1][1] + x[1][2])):
        print(f"  {g:16s} {n:4d} items  {k:5d} slots  sold {sp:13,d}  offers {qp:13,d}  total {sp + qp:13,d}  resellable {rp:13,d}  "
              f"seen on offer {seen:13,d}")
    print("left out (the fair of the time over 3x off the item's own 7-day price, or no sale to show it):",
          [(r["name"], r["left_out_slots"], r["left_out_profit"]) for r in sorted(rows + left_out, key=lambda r: -r["left_out_profit"])[:8] if r["left_out_slots"]])
    print(f"{'item':34s} {'grp':6s} {'fair':>10s} {'total':>12s} {'resellable':>12s} {'sold#':>5s} {'sold profit':>12s} {'off#':>4s} "
          f"{'offer profit':>12s} {'med disc':>8s} {'best':>11s} {'mkt units':>9s} {'at fair':>8s}")
    for r in [r for r in rows if r["group"] != "traded"][:45]:
        print(f"{r['name'][:34]:34s} {r['group'][:6]:6s} {r['fair_now'] or 0:10,.0f} {r['total_profit']:12,d} {r['resellable_profit']:12,d} "
              f"{r['sold_slots']:5d} {r['sold_profit']:12,d} {r['quote_slots']:4d} {r['quote_profit']:12,d} "
              f"{r['median_discount']:8.0%} {r['best']:11,d} {r['market_units_7d']:9,d} {r['near_fair_units_7d']:8,d}")


if __name__ == "__main__":
    main()
