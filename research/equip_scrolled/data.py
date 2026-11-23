"""The data for the option-value formulation (ov.py): every equipment sale with its state (final stats, slots left),
the item's scroll families with each scroll's fair price at the sale, and clean base prices that use only what was
known before the sale.

    python research/equip_scrolled/data.py out.pkl [central/central.db]

A sale: a row the game shows greyed (sold) in a shop (sales.py); seen_at = the scan that saw it. 89% of equipment
sales were already greyed at the shop's first visit ("sold_on_first_sight"): sold some unknown time before seen_at.
"At the sale" below = at seen_at, from what was read strictly before it.

  rows     {id, item, name, type, t (ms), price, N slots, L left, k (packet scroll count or None), final {stat: value},
            typical: 1 when every stat a scroll of the type can raise equals the item's typical clean value}
  typ      {item: {stat: median over its clean sold copies}}  (clean = every slot left)
  fams     {type: [{fam, stat (the one its Lesser raises most), unit (Lesser's points), step (gcd of the tiers'
            points), tiers [(tier, rate, points, scroll id, destroys on failure)]}]}
  scroll fair at the sale: Fair.at (central/fair_web/item/<id>.json, the live fair_simple line: causal, 10-min ticks)
  B candidates per row (clean typical copies of the item only, strictly before t):
      S5/S10/S20/S50/Sall  median of its last n such sales (>= 3 of them, else nan)
      A10/A25, nA          10th / 25th percentile and count of its live asks: unsold listings (by serial) whose latest
                           reading is under 6 h before t and whose shop wasn't read again without it before t
      FS                   the exported fair_simple line of the item (every copy, scrolled or not, as read)
      Bweek                median of ALL its clean typical sales (not causal: for comparison with the earlier fits)
"""
import bisect
import collections
import json
import math
import os
import pickle
import sqlite3
import statistics
import sys
from functools import reduce

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import ARMOR_PREFIX, COL, ROOT, TIP, Fair, load_scrolls, ms, serial_key  # noqa: E402

H = 3600 * 1000


def families(db):
    by = collections.defaultdict(dict)
    for fam, sid, tier, p, gains in load_scrolls(db):
        by[fam][tier] = (p, gains, sid)
    out = {}
    for fam, t in by.items():
        ref = t.get("Lesser") or t.get("Intermediate")
        stat = max(ref[1], key=ref[1].get)
        pts = {tier: v[1].get(stat, 0) for tier, v in t.items()}
        unit = pts["Lesser"] if "Lesser" in pts else pts["Intermediate"] / 2
        step = reduce(math.gcd, [int(x) for x in pts.values() if x])
        out[fam] = {"fam": fam, "stat": stat, "unit": unit, "step": step,
                    "tiers": [(tier, v[0], v[1].get(stat, 0), v[2], tier == "Chaos") for tier, v in t.items() if v[1].get(stat)]}
    return out


def _middle(values):
    """The median as a value a copy has: of an even number's two middle values, the one more copies have (the lower on a
    tie). statistics.median gave their average, a stat like 5.5 that no copy equals: the item then had no typical copy,
    no clean price and no fair line at all (28 items with 725 sales, Blue Jangoon Armor's 119 among them; 2026-11-22),
    until its next clean sale made the count odd again."""
    v = sorted(values)
    lo, hi = v[(len(v) - 1) // 2], v[len(v) // 2]
    return hi if v.count(hi) > v.count(lo) else lo


def build(path, queries=()):
    """The dict main() pickles. queries [(id, item id, stats json, price, t ms, upgrades, seller, serial)]: copies to
    PRICE (model.py: listed copies), added as rows flagged "q" after everything is made from the sales; they never
    count as a sale (cells.Data.real)."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    gi = {r["item_id"]: r for r in db.execute("SELECT * FROM game_items WHERE category = 'Equip' AND is_cash = 0 "
                                               "AND upgrade_slots > 0")}
    fam_all = families(db)

    def fams_of(typ):
        pre = ARMOR_PREFIX.get(typ, typ.lower())
        return [f for name, f in fam_all.items() if name.startswith(pre + " ")]
    fams, touched = {}, {}

    def parse(stats):
        s = json.loads(stats)
        left = s.get("Remaining Enhancements")
        left = left.get("value") if isinstance(left, dict) else None
        final = {TIP[k]: v["value"] for k, v in s.items() if k in TIP and isinstance(v, dict)
                 and isinstance(v.get("value"), (int, float))}
        return s.get("Type"), left, final

    rows = []
    for r in db.execute("SELECT id, item_id, stats, unit_price, seen_at, upgrades, kind FROM sales WHERE stats_checked = 1 "
                        "AND stats IS NOT NULL AND unit_price > 0 AND item_id IS NOT NULL"):
        if r["item_id"] not in gi:
            continue
        typ_, L, final = parse(r["stats"])
        N = gi[r["item_id"]]["upgrade_slots"]
        if L is None or L > N or not typ_:
            continue
        if typ_ not in fams:
            fams[typ_] = fams_of(typ_)
            touched[typ_] = {f["stat"] for f in fams[typ_]}
        rows.append({"id": r["id"], "item": r["item_id"], "name": gi[r["item_id"]]["name"], "type": typ_, "t": ms(r["seen_at"]),
                     "price": r["unit_price"], "N": N, "L": L, "k": r["upgrades"], "final": final, "first_sight": r["kind"] != "sold"})
    clean = collections.defaultdict(list)
    for r in rows:
        if r["L"] == r["N"]:
            clean[r["item"]].append(r["final"])
    typ = {}
    for i, v in clean.items():
        if len(v) >= 3:
            typ[i] = {s: _middle([c.get(s, 0) for c in v]) for s in {s for c in v for s in c}}
    rows = [r for r in rows if r["item"] in typ]

    def typical(item, type_, final):
        return all(final.get(s, 0) == typ[item].get(s, 0) for s in touched[type_])
    for r in rows:
        r["typical"] = int(r["L"] == r["N"] and typical(r["item"], r["type"], r["final"]))

    # live asks of clean typical copies: per item, per serial, its unsold readings; per shop, its scan times
    shop_scans = collections.defaultdict(list)
    for sid, at in db.execute("SELECT COALESCE(shop_id, seller || '|' || channel || '|' || room), scanned_at FROM scans "
                              "WHERE excluded IS NULL AND complete IS NOT 0"):
        shop_scans[sid].append(ms(at))
    for v in shop_scans.values():
        v.sort()
    reads = collections.defaultdict(lambda: collections.defaultdict(list))   # item -> serial -> [(t, price, shop)]
    for r in db.execute("SELECT l.item_id, l.stats, l.price, l.serial, s.scanned_at, "
                        "COALESCE(s.shop_id, s.seller || '|' || s.channel || '|' || s.room) AS shop FROM listings l "
                        "JOIN scans s ON s.id = l.scan_id WHERE l.stats_checked = 1 AND l.stats IS NOT NULL AND l.price > 0 "
                        "AND l.serial IS NOT NULL AND l.sold = 0 AND s.excluded IS NULL"):
        if r["item_id"] in typ:
            type_, L, final = parse(r["stats"])
            if type_ in touched and L == gi[r["item_id"]]["upgrade_slots"] and typical(r["item_id"], type_, final):
                reads[r["item_id"]][serial_key(r["serial"])].append((ms(r["scanned_at"]), r["price"], r["shop"]))
    asks = {}   # item -> arrays over readings: t, price, serial index, gone-known time of the serial
    for i, by_serial in reads.items():
        T, P, S, G = [], [], [], []
        for n, v in enumerate(by_serial.values()):
            v.sort()
            scans = shop_scans.get(v[-1][2], [])
            j = bisect.bisect_right(scans, v[-1][0])
            gone = scans[j] if j < len(scans) else math.inf    # (the shop's next reading after its last unsold one)
            for t, p, _ in v:
                T.append(t), P.append(p), S.append(n), G.append(gone)
        o = np.argsort(T)
        asks[i] = tuple(np.array(x)[o] for x in (T, P, S, G))

    fair = Fair(db)
    hist = collections.defaultdict(list)   # item -> [(t, price)] of clean typical sales, in time order
    for r in sorted(rows, key=lambda r: r["t"]):
        if r["typical"]:
            hist[r["item"]].append((r["t"], r["price"]))
    week = {i: statistics.median([p for _, p in v]) for i, v in hist.items() if len(v) >= 3}
    for r in rows:
        h = hist.get(r["item"], [])
        prior = [p for t, p in h[:bisect.bisect_left(h, (r["t"], -1))]]
        B = {f"S{n}": (statistics.median(prior[-n:]) if len(prior) >= 3 else math.nan) for n in (5, 10, 20, 50)}
        B["Sall"] = statistics.median(prior) if len(prior) >= 3 else math.nan
        B["n_prior"] = len(prior)
        B["Bweek"] = week.get(r["item"], math.nan)
        B["FS"] = fair.at(str(r["item"]), r["t"] - 1) or math.nan
        B["A10"] = B["A25"] = math.nan
        B["nA"] = 0
        if r["item"] in asks:
            T, P, S, G = asks[r["item"]]
            lo, hi = np.searchsorted(T, r["t"] - 6 * H), np.searchsorted(T, r["t"])
            live = {}
            for j in range(lo, hi):        # the latest reading of each serial in the window (time order)
                if G[j] >= r["t"]:
                    live[S[j]] = P[j]
            if live:
                v = np.array(list(live.values()), float)
                B["A10"], B["A25"], B["nA"] = float(np.percentile(v, 10)), float(np.percentile(v, 25)), len(v)
        r["B"] = B
        r["scroll"] = {t[3]: fair.at(t[3], r["t"] - 1) for f in fams[r["type"]] for t in f["tiers"]}
    vol = {str(i): n for i, n in db.execute("SELECT item_id, COUNT(*) FROM sales GROUP BY item_id")}   # (sales per scroll)
    for qid, item, stats, price, t, up, seller, serial in queries:
        type_, L, final = parse(stats)
        if item in typ and type_ in touched and L is not None and L <= gi[item]["upgrade_slots"]:
            rows.append({"id": qid, "item": item, "name": gi[item]["name"], "type": type_, "t": t, "price": price,
                         "N": gi[item]["upgrade_slots"], "L": L, "k": up, "final": final, "first_sight": False, "B": {},
                         "typical": int(L == gi[item]["upgrade_slots"] and typical(item, type_, final)), "q": True,
                         "seller": seller, "serial": serial,
                         "scroll": {x[3]: fair.at(x[3], t - 1) for f in fams[type_] for x in f["tiers"]}})
    return {"rows": rows, "typ": typ, "fams": fams, "vol": vol}


def main(out, path):
    d = build(path)
    rows, typ = d["rows"], d["typ"]
    pickle.dump(d, open(out, "wb"))
    n_sc = sum(r["L"] < r["N"] for r in rows)
    print(f"{len(rows)} sales ({n_sc} with used slots, {sum(r['typical'] for r in rows)} clean typical), {len(typ)} items")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "central", "central.db"))
