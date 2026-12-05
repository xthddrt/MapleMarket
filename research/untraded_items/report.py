"""The table of research/untraded_items/untraded.py: per item and reason it isn't bought, the slots that sold (the
server's Fair tab series) and the offers seen and not seen sold (this PC's own scans) at MIN_DISCOUNT or more under the
fair of the time with MIN_SLOT_PROFIT or more for the slot. Writes work/results.json and work/results.csv; prints the
top of it.

Why a slot isn't bought today (the last is the yardstick, what the rules do buy):
  not on the list         an Etc, Use or Setup item that isn't one of the owner's (trade_items.buy_ids)
  time-limited item       an NX item, pet or coupon that expires (trade_items.time_limited_ids; OWNER_DECISIONS 34)
  time-limited copy       an expiring copy of an item we trade (the Fair tab lists those apart); judged against the
                          permanent copy's fair, so its "discount" is partly its shorter life
  NX, can't be traded on  untradable after a trade by its tooltip (nx_trade.py's labels): never resellable
  under a floor           a stackable under 10,000 of fair (buy_rule.STACK_MIN_FAIR), an NX piece or star set under
                          40,000 (PIECE_MIN_FAIR), an equipment copy under 60,000 (equip_feed.MIN_FAIR)
  equipment: thin item    an item of equip_excluded.json (under 2,000,000 mesos of market sales in 14 days)
  equipment: no price     a copy with under 3 identical sales: the equipment model has no fair for it, so it can't be
                          judged here either; its sales are only counted
An equipment copy's fair: the item's fair of the time x the copy's factor (the series' eq.sf; eq.sp says it is priced).
Equipment offers (quotes) aren't valued: this PC's scans don't carry a copy's factor."""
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
import equip_feed  # noqa: E402
import trade_items  # noqa: E402

LOCAL_DBS = [p for p in sorted(glob.glob(os.path.expanduser("~/MapleMarket-*/market.db"))) if os.path.getsize(p) > 50 << 20]
FAIR_OFF = 3.0       # a slot whose item fair of the time is this many times over (or under) the item's own 7-day price isn't
                     # counted: the fair line was broken then, not the offer cheap (Mushroom Spore, 11-28/29: a bait
                     # sale at 138,316 took the line there for a day, fair 47 before and after; Arrows for Bows: priced
                     # by the arrow in most shops, by the stack in others, the line jumping between the two)
NEAR_FAIR = 0.90     # a sale at this x the fair of the time or more shows the item sells at fair
BOUGHT = "bought by the rules (yardstick)"
NO_PRICE = "equipment: copy has no price"
STACKS = ("Scroll", "Etc")   # (the buy list's stackables: their floor is STACK_MIN_FAIR; the rest are pieces)


def slots_of(d, since_ms, equip):
    """The item's sales since since_ms as slots: [{t, ch, room, each, bundle, units, item_fair, fair, first_sight}].
    A listing sold in parts is one slot (same channel, room, price each and bundle, each part under SAME_SLOT_S after
    the one before), its fair the first part's. Equipment: a slot a sale (a copy), its fair the item's x the copy's
    factor, None for a copy the model doesn't price."""
    out, last = [], {}
    eq = d.get("eq") or {}
    sales = d.get("sales") or []
    rows = sorted(zip(sales, eq.get("sf") or [None] * len(sales), eq.get("sp") or [0] * len(sales)), key=lambda x: x[0][0])
    for (t, _after, kind, each, n, b, ch, rm, fair, _fl), factor, priced in rows:
        if t < since_ms or not fair or not each:
            continue
        if equip:
            ok = bool(priced and factor)
            out.append({"t": t, "t_last": t, "ch": ch, "room": rm, "each": each, "bundle": b, "units": n, "item_fair": fair,
                        "fair": fair * factor if ok else None, "norm": each / factor if ok else None,
                        "first_sight": kind in ("f", "pf")})
            continue
        k = (ch, rm, round(each, 4), b)
        s = last.get(k)
        if s is not None and t - s["t_last"] <= U.SAME_SLOT_S * 1000:
            s["units"] += n
            s["t_last"] = t
        else:
            s = {"t": t, "t_last": t, "ch": ch, "room": rm, "each": each, "bundle": b, "units": n, "item_fair": fair,
                 "fair": fair, "norm": each, "first_sight": kind in ("f", "pf")}
            last[k] = s
            out.append(s)
    return out


def ref_price(slots):
    """The item's own price over the window: the median price each of its sales, by units (an equipment copy's price
    brought to the clean copy's by its factor); None: no sale."""
    rows = sorted((s["norm"], s["units"]) for s in slots if s["norm"])
    half, run = sum(u for _, u in rows) / 2, 0
    for each, u in rows:
        run += u
        if run >= half:
            return each
    return None


def fair_ok(item_fair, ref):
    return ref is not None and ref / FAIR_OFF <= item_fair <= ref * FAIR_OFF


EDGE = os.environ.get("MM_EDGE", "20")   # "20": 20%+ under fair (the first run); "scurve": at or under the item's own S-curve
                                        # bid (owner, 2026-12-05: "instead of atleast 20% edge i want atleast the discount factor
                                        # S curve required edge for that item")
STACKABLE = {}                          # item id -> stacks (the game data's max stack over 1): which S-curve (main() fills it)


def bid_share(iid, fair, equip):
    """The share of fair the buy rule's S-curve bids for this item at this fair: equipment's (equip_feed.share, on the
    copy's fair as its base: no sell chance or rival cap, see the README), the Etc curve for the owner's Etc items, the
    stackable one for anything that stacks, the piece one (NX pieces) for the rest (buy_rule.s_share)."""
    if equip:
        return equip_feed.share(fair)
    return buy_rule.s_share(STACKABLE.get(iid, True), fair, iid)


def judge(each, fair, units, iid=None, equip=False):
    """(discount, expected profit of the slot, counted) by the owner's two conditions."""
    disc = 1 - each / fair
    profit = buy_rule.list_profit(fair, each, units)
    edge_ok = disc >= U.MIN_DISCOUNT if EDGE == "20" else each <= bid_share(iid, fair, equip) * fair
    return disc, profit, edge_ok and profit >= U.MIN_SLOT_PROFIT


def fair_at(series, t_ms):
    """The Fair tab's fair line at t_ms (the last point at or before it; before the line starts: its first)."""
    if not series:
        return None
    i = bisect.bisect_right([p[0] for p in series], t_ms) - 1
    return series[max(i, 0)][1]


def local_quotes(ids, since_iso):
    """{item id: [{seller, ch, room, each, bundle, first_ms, last_ms, units_last, timed}]}: the offers of these items
    this PC's scrapers saw unsold since since_iso, one per seller, room, price, bundle and position."""
    seen = {}
    ids = sorted(ids)
    for path in LOCAL_DBS:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            q = (f"SELECT l.item_id, s.seller, s.channel, s.room, l.price, l.bundle_size, l.position, l.quantity, s.scanned_at, "
                 f"l.expires_at FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.sold = 0 AND l.quantity > 0 AND "
                 f"l.price > 0 AND s.scanned_at >= ? AND l.item_id IN ({','.join('?' * len(part))}) ORDER BY s.scanned_at")
            for iid, seller, ch, rm, price, b, pos, qty, at, exp in db.execute(q, [since_iso] + part):
                if seller in trade_items.OUR_SELLERS:
                    continue
                b = b or 1
                t = int(datetime.fromisoformat(at).timestamp() * 1000)
                k = (iid, seller, ch, rm, price, b, pos)
                o = seen.get(k)
                if o is None:
                    seen[k] = {"seller": seller, "ch": ch, "room": rm, "each": price / b, "bundle": b, "first_ms": t,
                               "last_ms": t, "units_last": qty, "timed": bool(exp)}
                else:
                    if t < o["first_ms"]:
                        o["first_ms"] = t
                    if t >= o["last_ms"]:
                        o["last_ms"], o["units_last"] = t, qty
        db.close()
    out = collections.defaultdict(list)
    for (iid, *_), o in seen.items():
        out[iid].append(o)
    return out


def main():
    table = json.load(open(os.path.join(U.WORK, "items.json")))
    db = sqlite3.connect(f"file:{LOCAL_DBS[0]}?mode=ro", uri=True)
    buy, trad = trade_items.buy_ids(db), trade_items.tradeable_ids(db, etc=True)
    limited = trade_items.time_limited_ids(db)
    excluded = equip_feed.excluded()
    try:
        labels = json.load(open(os.path.join(U.WORK, "nx_trade.json")))["labels"]
        dead = {int(k) for k, v in labels.items() if v.get("untradable")}
    except (OSError, ValueError, KeyError):
        dead = set()
    info = {int(i["key"]): i for i in table["items"] if i["key"].isdigit()}
    for iid, it in info.items():   # (the feed's kind, as the live buyer takes it: "stackable", or a piece)
        STACKABLE[iid] = it.get("kind") == "stackable"
    now_ms = table["meta"]["snapshot_ms"]
    since_ms = now_ms - U.DAYS * 86400 * 1000
    since_iso = datetime.fromtimestamp(since_ms / 1000).astimezone().isoformat(timespec="seconds")

    def item_reason(iid):
        """The item's own reason (a slot's can still differ: a floor, a copy); None: on the buy list."""
        if iid in trad and iid in limited:
            return "time-limited item"
        if iid in buy:
            return "NX, can't be traded on" if iid in dead else None
        return f"not on the list ({info[iid].get('group')})"

    def slot_reason(iid, fair, timed=False):
        g = info[iid].get("group")
        if g == "Equipment":
            if fair is None:
                return NO_PRICE
            if iid in excluded:
                return "equipment: thin item (excluded)"
            return "equipment: copy under the 60k floor" if fair < equip_feed.MIN_FAIR else BOUGHT
        r = item_reason(iid)
        if r is not None:
            return r
        if timed:
            return "time-limited copy of a traded item"
        if g in STACKS:
            return "under the 10k floor (scroll, Etc)" if fair < buy_rule.STACK_MIN_FAIR else BOUGHT
        return "under the 40k floor (NX piece, stars)" if fair < buy_rule.PIECE_MIN_FAIR else BOUGHT

    quotes = local_quotes([i for i in info if info[i].get("group") != "Equipment"], since_iso)
    rows, left_out, unpriced, checked = {}, collections.Counter(), collections.Counter(), collections.Counter()

    def row(iid, reason, slots, ref, near_units):
        r = rows.get((iid, reason))
        if r is None:
            r = rows[(iid, reason)] = {
                "item_id": iid, "name": info[iid]["name"], "group": info[iid].get("group"), "reason": reason,
                "fair_now": info[iid].get("fair"), "market_slots_7d": len(slots), "market_units_7d": sum(s["units"] for s in slots),
                "market_mesos_7d": round(sum(s["units"] * s["each"] for s in slots)), "ref_price": ref,
                "near_fair_units_7d": near_units, "sold_slots": 0, "sold_units": 0, "sold_cost": 0, "sold_profit": 0,
                "sold_seen_slots": 0, "sold_seen_profit": 0, "quote_slots": 0, "quote_units": 0, "quote_cost": 0,
                "quote_profit": 0, "discounts": [], "examples": []}
        return r

    for iid in sorted(info):
        path = os.path.join(U.WORK, "item", f"{iid}.json")
        if not os.path.exists(path):
            continue
        d = json.load(open(path))
        equip = info[iid].get("group") == "Equipment"
        checked["equipment" if equip else item_reason(iid) or "on the buy list"] += 1
        slots = slots_of(d, since_ms, equip)
        ref = ref_price(slots)
        near_units = sum(s["units"] for s in slots if s["fair"] and fair_ok(s["item_fair"], ref) and s["each"] >= NEAR_FAIR * s["fair"])
        line = d.get("fair") or []
        timed = [{"t": t, "t_last": t, "ch": ch, "room": rm, "each": pe, "bundle": 1, "units": n, "first_sight": True,
                  "item_fair": fair_at(line, t), "fair": fair_at(line, t), "timed": True}
                 for t, kind, pe, n, _exp, ch, rm in (d.get("timed") or []) if kind == "sale" and t >= since_ms and pe]
        for s in slots + [t for t in timed if t["fair"]]:
            reason = slot_reason(iid, s["fair"], s.get("timed", False))
            if reason == NO_PRICE:
                unpriced[iid] += 1
                unpriced[("mesos", iid)] += s["each"] * s["units"]
                continue
            disc, profit, ok = judge(s["each"], s["fair"], s["units"], iid, equip)
            if not ok:
                continue
            if not fair_ok(s["item_fair"], ref):
                left_out[(iid, "slots")] += 1
                left_out[(iid, "profit")] += profit
                continue
            r = row(iid, reason, slots, ref, near_units)
            r["sold_slots"] += 1
            r["sold_units"] += s["units"]
            r["sold_cost"] += s["units"] * s["each"]
            r["sold_profit"] += profit
            if not s["first_sight"]:   # (a scraper saw it on offer before it sold: an order could have gone for it)
                r["sold_seen_slots"] += 1
                r["sold_seen_profit"] += profit
            r["discounts"].append(disc)
            r["examples"].append({"how": "sold" if s["first_sight"] else "sold, seen on offer first", "t": s["t"], "ch": s["ch"],
                                  "room": s["room"], "each": s["each"], "units": s["units"], "fair": s["fair"],
                                  "discount": round(disc, 3), "profit": round(profit)})
        for o in quotes.get(iid, ()):
            # (what of it the server then saw sold is counted above: the same room, price and bundle, after our last look)
            sold_after = sum(s["units"] for s in slots if (s["ch"], s["room"], s["bundle"]) == (o["ch"], o["room"], o["bundle"])
                             and abs(s["each"] - o["each"]) <= 1e-6 * max(1, o["each"]) and s["t_last"] >= o["last_ms"])
            units = max(0, o["units_last"] - sold_after)
            fair = fair_at(line, o["first_ms"])
            if not units or not fair:
                continue
            disc, profit, ok = judge(o["each"], fair, units, iid, False)
            if not ok:
                continue
            if not fair_ok(fair, ref):   # (no sale of it in the window: nothing shows it sells at that fair)
                left_out[(iid, "slots")] += 1
                left_out[(iid, "profit")] += profit
                continue
            r = row(iid, slot_reason(iid, fair, o["timed"] and iid not in limited), slots, ref, near_units)
            r["quote_slots"] += 1
            r["quote_units"] += units
            r["quote_cost"] += units * o["each"]
            r["quote_profit"] += profit
            r["discounts"].append(disc)
            r["examples"].append({"how": "offer", "t": o["first_ms"], "last": o["last_ms"], "ch": o["ch"], "room": o["room"],
                                  "each": o["each"], "units": units, "fair": fair, "discount": round(disc, 3),
                                  "profit": round(profit)})
    out = []
    for r in rows.values():
        r["total_profit"] = r["sold_profit"] + r["quote_profit"]
        # (what of it our store could sell on within a week: no more units than the market bought at fair in the 7 days)
        cheap = r["sold_units"] + r["quote_units"]
        r["resellable_profit"] = r["total_profit"] * min(1.0, r["near_fair_units_7d"] / cheap) if cheap else 0
        r["seen_profit"] = r["sold_seen_profit"] + r["quote_profit"]   # (what a scraper saw on offer: sold later, or not)
        r["median_discount"] = round(statistics.median(r.pop("discounts")), 3)
        r["examples"].sort(key=lambda e: -e["profit"])
        r["best"] = r["examples"][0]["profit"]
        r["examples"] = r["examples"][:8]
        for k in ("sold_cost", "sold_profit", "quote_cost", "quote_profit", "total_profit", "sold_seen_profit", "seen_profit",
                  "resellable_profit"):
            r[k] = round(r[k])
        out.append(r)
    out.sort(key=lambda r: -r["total_profit"])
    lo = sorted(({"item_id": i, "name": info[i]["name"], "group": info[i].get("group"), "fair_now": info[i].get("fair"),
                  "left_out_slots": left_out[(i, "slots")], "left_out_profit": round(left_out[(i, "profit")])}
                 for i in {k[0] for k in left_out}), key=lambda r: -r["left_out_profit"])
    np_rows = sorted(({"item_id": i, "name": info[i]["name"], "sales": n, "mesos": round(unpriced[("mesos", i)]),
                       "excluded": i in excluded} for i, n in unpriced.items() if isinstance(i, int)), key=lambda r: -r["mesos"])
    meta = {"snapshot_ms": now_ms, "since_ms": since_ms, "days": U.DAYS, "min_discount": U.MIN_DISCOUNT,
            "min_slot_profit": U.MIN_SLOT_PROFIT, "items_checked": dict(checked),
            "local_dbs": [os.path.basename(os.path.dirname(p)) for p in LOCAL_DBS]}
    meta["edge"] = EDGE
    tag = "" if EDGE == "20" else f"_{EDGE}"
    json.dump({"meta": meta, "rows": out, "left_out": lo, "unpriced": np_rows}, open(os.path.join(U.WORK, f"results{tag}.json"), "w"))
    cols = ["item_id", "name", "group", "reason", "fair_now", "total_profit", "resellable_profit", "seen_profit", "sold_slots",
            "sold_seen_slots", "sold_units", "sold_cost", "sold_profit", "quote_slots", "quote_units", "quote_cost", "quote_profit",
            "median_discount", "best", "market_slots_7d", "market_units_7d", "market_mesos_7d", "near_fair_units_7d"]
    with open(os.path.join(U.WORK, f"results{tag}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    # (everything we don't buy, one row an item and reason, owner 2026-12-05: "i want to see everything": the rows above
    #  but the yardstick's, every untraded item with nothing counted (0), and the equipment with unpriced copies only)
    have = {r["item_id"] for r in out}
    every = [r for r in out if r["reason"] != BOUGHT]
    nopr = {r["item_id"]: r for r in np_rows}
    for iid in sorted(info):
        if iid in have:
            continue
        reason = (item_reason(iid) if info[iid].get("group") != "Equipment" else
                  "equipment: thin item (excluded)" if iid in excluded else NO_PRICE if iid in nopr else None)
        if reason is None:
            continue
        it = info[iid]
        every.append({"item_id": iid, "name": it["name"], "group": it.get("group"), "reason": reason, "fair_now": it.get("fair"),
                      "total_profit": 0, "resellable_profit": 0, "seen_profit": 0, "sold_slots": 0, "quote_slots": 0,
                      "market_units_7d": it.get("units_24h") and None, "unpriced_sales": nopr.get(iid, {}).get("sales", 0),
                      "unpriced_mesos": nopr.get(iid, {}).get("mesos", 0), "sales_24h": it.get("sales_24h")})
    every.sort(key=lambda r: (-r["total_profit"], -(r.get("unpriced_mesos") or 0), r["name"]))
    ecols = ["item_id", "name", "group", "reason", "fair_now", "total_profit", "resellable_profit", "seen_profit", "sold_slots",
             "sold_seen_slots", "quote_slots", "median_discount", "best", "market_units_7d", "near_fair_units_7d",
             "unpriced_sales", "unpriced_mesos"]
    with open(os.path.join(U.WORK, f"everything{tag}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, ecols, extrasaction="ignore")
        w.writeheader()
        for r in every:
            w.writerow({k: (round(v) if k == "fair_now" and v else v) for k, v in r.items()})
    by = collections.defaultdict(collections.Counter)
    for r in out:
        g = by[r["reason"]]
        g["items"] += 1
        g["slots"] += r["sold_slots"] + r["quote_slots"]
        for k in ("sold_profit", "quote_profit", "total_profit", "resellable_profit", "seen_profit"):
            g[k] += r[k]
    print(f"window {U.DAYS} days to {datetime.fromtimestamp(now_ms / 1000):%Y-%m-%d %H:%M}; items checked: {dict(checked)}")
    print(f"{'why it is not bought':40s} {'items':>5s} {'slots':>6s} {'sold':>13s} {'offers':>13s} {'total':>13s} {'resellable':>13s} {'seen on offer':>13s}")
    for g, c in sorted(by.items(), key=lambda x: -x[1]["total_profit"]):
        print(f"{g:40s} {c['items']:5d} {c['slots']:6d} {c['sold_profit']:13,d} {c['quote_profit']:13,d} {c['total_profit']:13,d} "
              f"{c['resellable_profit']:13,d} {c['seen_profit']:13,d}")
    print(f"equipment copies with no price: {sum(r['sales'] for r in np_rows):,} sales, {sum(r['mesos'] for r in np_rows):,} mesos, "
          f"{len(np_rows)} items")
    print("left out:", [(r["name"], r["left_out_slots"], r["left_out_profit"]) for r in lo[:8]])
    print(f"{'item':32s} {'why':30s} {'fair':>10s} {'total':>11s} {'resell':>11s} {'seen':>11s} {'sold#':>5s} {'seen#':>5s} {'off#':>4s} {'disc':>5s}")
    for r in [r for r in out if r["reason"] != BOUGHT][:45]:
        print(f"{r['name'][:32]:32s} {r['reason'][:30]:30s} {r['fair_now'] or 0:10,.0f} {r['total_profit']:11,d} {r['resellable_profit']:11,d} "
              f"{r['seen_profit']:11,d} {r['sold_slots']:5d} {r['sold_seen_slots']:5d} {r['quote_slots']:4d} {r['median_discount']:5.0%}")


if __name__ == "__main__":
    main()
