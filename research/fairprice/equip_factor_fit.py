"""Fit equip_value's per-point stat factors on SALES AND ASKS (owner, 2026-10-11: "fit on both"), scrolled copies and
copies without verified stats left out. Within each item, a copy's log10 price is regressed on its stats as deviations
from the item's mean copy of the same kind (sale or ask: so each item's own price level, and the gap between
asking and selling, drop out):
    weapons:  dlog10(price) = a x d(attack)                       (Magic Attack for wands and staves)
    armor:    dlog10(price) = m x d(STR+DEX+INT+LUK) + w x d(Weapon Def.)
on (1) unscrolled verified SALES, (2) unscrolled verified ASKS, one per physical listing (its first reading: lineage
in the quote events), (3) both together. Items with at least MIN_PER_ITEM observations in the set. Prints the factors
(10^coefficient) and an out-of-sample check (fitted on the first 70% of time, median |error| of the last 30%'s sales
against the item's earlier median, with and without the factors).

    .venv-research/Scripts/python.exe research/fairprice/equip_factor_fit.py
"""
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path[:0] = [RESEARCH, os.path.join(RESEARCH, "deepdive", "quotes")]
import mm_paths  # noqa: E402
sys.path.insert(0, mm_paths.REPO)
import equip_value as EV  # noqa: E402

MIN_PER_ITEM = 8


def copies(db, slots):
    """Unscrolled verified copies: sales and first readings of listings, with their stats and log10 price."""
    import quote_book
    ev = pd.read_pickle(quote_book.quote_events_path())[["listing_id", "lineage_id", "t"]]
    first = ev.sort_values(["t", "listing_id"]).drop_duplicates("lineage_id")[["listing_id", "t"]]
    out = []
    for kind, sql in (("sale", "SELECT id, item_id, stats, unit_price, julianday(seen_at) FROM sales "
                               "WHERE stats_checked = 1 AND stats IS NOT NULL AND item_id IS NOT NULL AND unit_price > 0"),
                      ("ask", "SELECT id, item_id, stats, price * 1.0 / bundle_size, NULL FROM listings "
                              "WHERE stats_checked = 1 AND stats IS NOT NULL AND item_id IS NOT NULL AND price > 0 AND sold = 0")):
        rows = db.execute(sql).fetchall()
        for i, iid, st, p, t in rows:
            if iid not in slots:
                continue
            s = json.loads(st)
            if EV.scrolled(s, slots[iid]) is not False or not s.get("Type"):
                continue
            weapon = s["Type"] in EV.WEAPONS
            v = lambda k: EV._value(s, k)
            if weapon:
                atk = v("Magic Attack" if s["Type"] in EV.MAGIC_WEAPONS else "Weapon Attack")
                if atk is None:
                    continue
                x = (atk, 0.0, 0.0)
            else:
                x = (0.0, sum(v(k) or 0 for k in EV.MAIN_STATS), v("Weapon Def.") or 0)
            out.append((kind, int(i), int(iid), weapon, *x, np.log10(p), t))
    d = pd.DataFrame(out, columns=["kind", "id", "item_id", "weapon", "atk", "main", "wdef", "lp", "t"])
    asks = d[d.kind == "ask"].merge(first, left_on="id", right_on="listing_id", how="inner")   # one per physical listing
    asks["t"] = asks.t_y
    return pd.concat([d[d.kind == "sale"], asks[d.columns]], ignore_index=True)


def fit(d):
    """{weapon: a, armor: (m, w)} log10 coefficients, from within-item deviations."""
    res = {}
    for weapon, cols in ((True, ["atk"]), (False, ["main", "wdef"])):
        x = d[d.weapon == weapon]
        x = x[x.groupby("item_id").item_id.transform("size") >= MIN_PER_ITEM]
        if len(x) < 30:
            res[weapon] = None
            continue
        # deviations within item AND kind: asks sit above sale prices, so a sale and an ask each against their own mean
        dev = x[cols + ["lp"]] - x.groupby(["item_id", "kind"])[cols + ["lp"]].transform("mean")
        coef, *_ = np.linalg.lstsq(dev[cols].values, dev.lp.values, rcond=None)
        res[weapon] = (coef, len(x), x.item_id.nunique())
    return res


def show(label, r):
    w, a = r[True], r[False]
    print(f"{label:22} weapons x{10 ** w[0][0]:.3f} per attack (n {w[1]:,}, {w[2]} items) | armor x{10 ** a[0][0]:.3f} "
          f"per main stat, x{10 ** a[0][1]:.3f} per W.Def (n {a[1]:,}, {a[2]} items)")


if __name__ == "__main__":
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    slots = EV.load_slots(db)
    d = copies(db, slots)
    print(f"copies: {int((d.kind == 'sale').sum()):,} sales, {int((d.kind == 'ask').sum()):,} asks (one per listing)")
    fits = {name: fit(x) for name, x in (("sales only", d[d.kind == "sale"]), ("asks only", d[d.kind == "ask"]),
                                         ("sales + asks", d))}
    for name, r in fits.items():
        show(name, r)
    print(f"now in equip_value: weapons x{EV.ATTACK_FACTOR}, armor x{EV.MAIN_FACTOR} / x{EV.WDEF_FACTOR}")
    # out of sample: fit on the first 70% of time (sales + asks), score the last 30%'s SALES against each item's
    # earlier median sale price, scaled by the copy's stats relative to the item's earlier median copy
    t_cut = d.t.quantile(0.7)
    early, late = d[d.t < t_cut], d[(d.t >= t_cut) & (d.kind == "sale")]
    for name, sub in (("sales only", early[early.kind == "sale"]), ("sales + asks", early)):
        r = fit(sub)
        es = early[early.kind == "sale"]
        med = es.groupby("item_id").lp.median()
        errs, base = [], []
        for weapon in (True, False):
            coef = r[weapon][0]
            cols = ["atk"] if weapon else ["main", "wdef"]
            sc = lambda x: x[cols].values @ coef
            e_w = es[es.weapon == weapon]
            typ = e_w.assign(sc=sc(e_w)).groupby("item_id").sc.median()
            l_w = late[(late.weapon == weapon) & late.item_id.isin(typ.index) & late.item_id.isin(med.index)]
            l_w = l_w[l_w.item_id.map(es.groupby("item_id").size()) >= MIN_PER_ITEM]
            pred = l_w.item_id.map(med) + sc(l_w) - l_w.item_id.map(typ)
            errs += list((l_w.lp - pred).abs())
            base += list((l_w.lp - l_w.item_id.map(med)).abs())
        print(f"out of sample ({name} factors): median |error| of {len(errs):,} later sales {np.median(errs):.4f} "
              f"log10 ({10 ** np.median(errs) - 1:.1%}); without stats {np.median(base):.4f} ({10 ** np.median(base) - 1:.1%})")
