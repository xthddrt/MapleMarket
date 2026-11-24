"""The website's Equipment deviation tab (owner, 2026-11-17: "create another deviations page just for equipments. and have
just the std and price vs fair multiple as buy trigger toggles. i want to see if we see any good deal equipment
trades"), and the equipment model's factors for the Fair price tab's Stat-adjusted switch. Run by refresh_scalp.py
--fair before the Fair export; deploy/push_backtest.py equip_deviation copies the tab's data to the server.

    <repo>/.venv-research/bin/python research/optimize/export_equip_deviation.py [--out central/equip_deviation_web]

The model: research/equip_scrolled/model.py (the baseline; not used by buying), run once on the snapshot (MM_DB,
central/research.db: the Fair export's, so the sale and listing ids agree), ~90 s and 1.3 GB.

Writes
  <out>/quotes.json {"meta", "cols", "rows"}: every equipment copy first seen listed in the last WINDOW_H hours, one row
      per copy (the game server's serial and stats), at its first reading's price, with its seller and shop (owner,
      2026-11-17: "you don't hide seller ... channel room, date time, seller name, store everything"; the Sales tab
      shows them too). Left out: our own
      accounts' offers, time-limited copies (counted in meta), copies the model can't price (no clean price for the
      item yet; counted). fair: the model's price for that copy then, without the copy itself and without its seller's
      other sales and offers of it. sd = log10(price / fair) / sigma; sigma: the spread of the SALES' misses against
      the same model (half the 16th-84th percentile gap) for that kind of copy and that source of the price.
  central/equip_fair.pkl {"sale": {sale id: (factor, source)}, "listing": {listing id: (factor, source)}}, factor = the
      copy's fair / the item's clean normal price then; stamped with the snapshot (mm_paths.stamp_pickle): export_fair.py uses it only
      for the snapshot it was made from.
"""
import argparse
import json
import os
import pickle
import sys
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
REPO = os.path.dirname(RESEARCH)
sys.path[:0] = [RESEARCH, os.path.join(RESEARCH, "equip_scrolled")]
import mm_paths  # noqa: E402
sys.path.insert(0, REPO)
import equip_feed as EF  # noqa: E402

OUT = os.path.join(REPO, "central", "equip_deviation_web")
FACTORS = os.path.join(REPO, "central", "equip_fair.pkl")
WINDOW_H = 24
ASKS_SHOWN = 8      # the cheapest identical listings shown beside a fair price (the evidence; the 10th percentile is among them)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")      # (as export_deviation.py)
KINDS = ("clean", "clean, odd stats", "finished", "slots left", "no points")     # (model.py's segments, short)
COLS = ["seen", "pc", "ch", "rm", "item", "copy", "kind", "price", "fair", "sd", "sigma_pct", "src", "n", "s24",
        "iid", "t", "cell", "sn", "kn", "ev", "seller", "shop", "c1", "sold"]
# (sold: 1 for a copy seen sold, priced as when it sold (owner, 2026-11-21: "include sold copies in the equipments tab": most
#  bargains are bought before a visit sees them listed, so they are seen only sold), 0 for one seen listed)
# (c1: the cheapest identical copy other sellers listed when the offer was seen, any number of them; none: null. The page's
#  conservative fair is the lower of fair and c1: reselling, that copy is the one to undercut; owner, 2026-11-17: "i need
#  to know my fair price isn't skewed up". Of the 218 offers the default triggers picked, identical copies then sold at a
#  median 0.87 x fair: a cheap-looking offer is often one whose fair is too high for now)
# (iid, t ms, cell, sn / kn: the item, when, which identical-copy group, the seller's and the copy's anonymous numbers: the
#  page finds the earlier identical sales the fair price used in "sales" below, without the same seller's or the same
#  copy's, as model.py; ev: the rest of the evidence, see evidence())
local = lambda t: datetime.fromtimestamp(t / 1000).strftime("%m-%d %H:%M")


def copy_label(r, typ):
    """'+6 WATK, -1 DEX · 2/5 slots': the copy's stats against the item's normal clean copy, and its slots left."""
    d = [(s, r["final"].get(s, 0) - typ.get(s, 0)) for s in sorted(set(r["final"]) | set(typ))]
    return (", ".join(f"{v:+g} {s}" for s, v in d if v) or "normal stats") + f" · {r['L']}/{r['N']} slots"


def factors(m):
    """({sale id: (factor, source)}, {listing id: (factor, source)}): fair / the item's clean normal price then, where
    both are known; source "ident" (3+ identical sales) / "sales" / "asks" / "formula" (model.py)."""
    f = 10 ** (m["fair"] - m["base"])
    # A clean normal copy IS the item's clean normal copy: 1, not its own fair over the item's clean price. Those are two
    # estimates of one thing (the last identical sales, half-life 5, and asks; the median of the last 50 clean sales), and
    # their ratio is how far the price has moved, not what the copy is worth more: over 60,760 such sales it ran 0.83-1.19
    # (5th-95th percentile), and the Fair tab's line, drawn on price / factor, stayed at the 50-sale median (2026-11-22).
    # Other copies keep fair / base: against the clean copy's own fair instead it was no nearer the clean sales of the
    # next 6 h (20,524 sales: median miss 19.8% against 19.5%).
    f = np.where(m["seg"] == 0, 1.0, f)
    # ("ident": priced from 3+ identical sales, the copies we trade; the Fair tab's line uses only those, owner 2026-11-21)
    ok, src = np.isfinite(f), np.where(m["ident"], "ident", m["src"])
    sale = {m["rows"][i]["id"]: (float(f[i]), str(src[i])) for i in np.where(ok & m["real"])[0]}
    return sale, {lid: (float(f[i]), str(src[i])) for lid, i in m["listing"].items() if ok[i]}


def evidence(m, i, pos):
    """The rest of what offer i's fair price was made from: {"a": the identical live asks it used (price each, the same
    seller's left out; only when 3 or more: the cheapest ASKS_SHOWN, "an" how many, "ap" their 10th
    percentile, the price used), "b": the item's clean normal price then, and for a formula price "f": the
    formula alone, "g": after the move to the nearby sales, "l": the formula's price mixed into a price from identical copies,
    "wa": the weight the asks had in it, "s5": with 3+ identical sales, their weighted median (half the price; the asks the other half), "k": the factor a scrolled copy's formula started from (its group's rate a point ^ its points from the 8th on), "nb": those nearby sales (positions in the item's "sales" list)}."""
    D, ev = m["D"], {}
    if m["asks_used"][i]:
        p = np.sort(D.ak[i][0][~D.ak[i][1]])
        # (the cheapest ASKS_SHOWN, how many and their 10th percentile, the price used: every one made the file 4x as big)
        ev["a"], ev["an"], ev["ap"] = [round(10 ** v) for v in p[:ASKS_SHOWN]], len(p), round(10 ** float(np.percentile(p, 10)))
        ev["wa"] = round(float(m["wa"][i]), 1)
    if m["ident"][i]:      # 3+ identical sales: their weighted median (5-sale half-life), half and half with the asks
        ev["s5"] = round(10 ** float(m["S5"][i]))
        ev.pop("wa", None)
    if np.isfinite(m["base"][i]):
        ev["b"] = round(10 ** m["base"][i])
    if m["src"][i] != "formula" and not m["ident"][i] and np.isfinite(m["rule3"][i]):   # the formula's part in a price from identical copies
        ev["l"] = round(10 ** m["rule3"][i])
    if m["src"][i] == "formula":
        for k, v in (("f", m["F"][i]), ("g", m["G"][i])):
            if np.isfinite(v):
                ev[k] = round(10 ** v)
        if np.isfinite(m["start"][i]) and abs(m["start"][i]) > 1e-9:      # a scrolled copy with 8+ points: its group's rate ^ its points
            ev["k"] = round(10 ** float(m["start"][i]), 2)
        ev["nb"] = [pos[j] for j in m["nb"].get(i, ()) if j in pos]
    return ev


def cheapest_other(m, i):
    """The cheapest identical copy listed by another seller when offer i was seen (never itself), or None."""
    p, same = m["D"].ak[i]
    p = p[~same]
    return round(10 ** float(p.min())) if len(p) else None


def item_sales(m, details=None):
    """({item: [[t ms, price, cell, seller no, copy no, seller, shop title, channel, room, sold after ms]] in time order},
    {item: [each cell's label]}, {row: its position in its item's list}, seller numbers, copy numbers): every equipment
    sale. The numbers (per seller and per copy) let the page leave out the offer's own seller and copy exactly as the
    model does; details {sale id: (shop title, channel, room, sold after ms)} (sale_details())."""
    D, rows, typ = m["D"], m["rows"], m["typ"]
    sellers, copies, sales, pos = {}, {}, {}, {}
    num = lambda d, k: -1 if k is None else d.setdefault(k, len(d))
    for i in np.argsort([r["t"] for r in rows], kind="stable"):
        r = rows[i]
        if m["real"][i]:
            lst = sales.setdefault(r["item"], [])
            pos[i] = len(lst)
            shop, ch, rm, after = (details or {}).get(r["id"], (None, None, None, None))
            lst.append([int(r["t"]), round(r["price"]), int(r["cell"]), num(sellers, r["seller"]), num(copies, r["serial"]),
                        r["seller"], shop, ch, rm, after])
    slots = {r["item"]: r["N"] for r in rows}
    cells = {item: [copy_label({"final": f, "L": L, "N": slots[item]}, typ[item]) for f, L in D.finals[item]] for item in sales}
    return sales, cells, pos, sellers, copies


def sale_details(db_path, m):
    """({sale id: (shop title, channel, room, sold after ms)}, {row: the offer's shop title}) from the snapshot: what the
    model's rows don't carry."""
    import sqlite3
    sys.path.insert(0, os.path.join(RESEARCH, "equip_scrolled"))
    from build import ms
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    sale = {i: (shop, ch, rm, ms(after) if after else None)
            for i, shop, ch, rm, after in db.execute("SELECT id, shop_title, channel, room, sold_after FROM sales")}
    first = {}
    for lid, i in m["listing"].items():
        if i not in first or lid < first[i]:
            first[i] = lid
    title = dict(db.execute("SELECT l.id, s.shop_title FROM listings l JOIN scans s ON s.id = l.scan_id"))
    return sale, {i: title.get(lid) for i, lid in first.items()}


def build(m, hours=WINDOW_H, details=None, shops=None):
    rows, real, fair, sig = m["rows"], m["real"], m["fair"], m["sigma"]
    t = np.array([r["t"] for r in rows])
    until = int(max(t.max(), max(v[4] for v in m["info"].values())))
    since = until - hours * 3600 * 1000
    s24 = {}
    for i in np.where(real & (t >= since))[0]:
        s24[rows[i]["item"]] = s24.get(rows[i]["item"], 0) + 1
    sales, cells, pos, sellers, copies = item_sales(m, details)
    num = lambda d, k: d.get(k, -1) if k is not None else -1
    out, timed, unpriced, used = [], 0, 0, set()
    for i in np.where(t >= since)[0]:
        r = rows[i]
        if real[i]:      # a copy seen sold: where and when from the sale
            shop, ch, rm, _ = (details or {}).get(r["id"], (None, None, None, None))
            machine, expires = None, None
        else:
            machine, ch, rm, expires, _ = m["info"][r["id"]]
            shop = (shops or {}).get(i)
        if r["seller"] in OURS:
            continue
        if expires:
            timed += 1
        elif not np.isfinite(fair[i]):
            unpriced += 1
        else:
            F = 10 ** fair[i]
            out.append([local(r["t"]), machine, ch, rm, r["name"], copy_label(r, m["typ"][r["item"]]), KINDS[m["seg"][i]],
                        round(r["price"]), round(F), round(float(np.log10(r["price"] / F) / sig[i]), 2),
                        round(100 * (10 ** float(sig[i]) - 1), 1), str(m["src"][i]),
                        int(m["ns"][i]) if m["src"][i] == "sales" else int(m["na"][i]), s24.get(r["item"], 0),
                        int(r["item"]), int(r["t"]), int(r["cell"]), num(sellers, r["seller"]), num(copies, r["serial"]),
                        evidence(m, i, pos), r["seller"], shop, cheapest_other(m, i), int(real[i])])
            used.add(r["item"])
    out.sort(key=lambda x: x[9])
    ok = real & np.isfinite(fair)
    spread = {}     # the measured sigma by kind and source, for the page's note: {kind: {source: [sigma %, sales]}}
    for g, kind in enumerate(KINDS):
        for s in ("sales", "asks", "formula"):
            k = ok & (m["seg"] == g) & (m["src"] == s)
            if k.any():
                res = (m["y"] - fair)[k]
                spread.setdefault(kind, {})[s] = [round(100 * (10 ** (float(np.subtract(*np.percentile(res, [84, 16]))) / 2) - 1), 1), int(k.sum())]
    meta = {"since": local(since), "until": local(until), "hours": hours, "n": len(out), "n_timed": timed, "n_unpriced": unpriced,
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"), "fee": 0.03, "spread": spread,
            "sales": int(real.sum()), "listed": int((~real).sum())}
    return {"meta": meta, "cols": COLS, "rows": out, "sales": {str(k): v for k, v in sales.items() if k in used},
            "cells": {str(k): v for k, v in cells.items() if k in used}}


def equip_table(m, t_cut, items=None):
    """The live buyer's price table (equip_feed.py) as known just before t_cut (ms): per item and group (stats and slots
    left), every sale of a group with IDENT_MIN or more, oldest first, and the group's live asks then, each
    [price, seller, serial] (model.py: cells.Data's sc and live(); the buyer leaves out the offer's own seller and copy,
    as the model does). items: only these item ids (the parity test)."""
    from cells import LIVE_H, H
    D = m["D"]
    by = {}
    for i in np.argsort(D.t, kind="stable"):
        r = D.rows[i]
        if D.real[i] and D.t[i] < t_cut and (items is None or r["item"] in items):
            by.setdefault((r["item"], r["cell"]), []).append(i)
    out = {}
    for (item, cell), g in by.items():
        if len(g) >= EF.IDENT_MIN:
            final, L = D.finals[item][cell]
            out.setdefault(item, {})[cell] = (EF.key_of(final, L), {
                "s": [[D.rows[i]["price"], D.rows[i]["seller"], D.rows[i]["serial"]] for i in g], "a": []})
    seller_of = {v: k for k, v in D.sellers.items()}
    for item, groups in out.items():
        if item not in D.asks:
            continue
        T, P, S, G, W, C = D.asks[item]
        serial_of = {v: k for k, v in D.serial_no[item].items()}
        lo, hi = np.searchsorted(T, t_cut - LIVE_H * H), np.searchsorted(T, t_cut)
        idx = np.arange(lo, hi)[G[lo:hi] >= t_cut]
        if len(idx):
            _, last = np.unique(S[idx][::-1], return_index=True)      # (each copy's latest reading, as live())
            for j in idx[len(idx) - 1 - last]:
                if C[j] in groups:
                    groups[C[j]][1]["a"].append([round(10 ** float(P[j])), seller_of[W[j]], serial_of[S[j]]])
    return {str(item): dict(v for v in groups.values()) for item, groups in out.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--hours", type=float, default=WINDOW_H)
    args = ap.parse_args(argv)
    import model
    m = model.run(mm_paths.DB)
    sale, listing = factors(m)
    with open(FACTORS + ".tmp", "wb") as fh:
        pickle.dump({"sale": sale, "listing": listing}, fh)
    os.replace(FACTORS + ".tmp", FACTORS)
    mm_paths.stamp_pickle(FACTORS, mm_paths.fingerprint())
    data = build(m, args.hours, *sale_details(mm_paths.DB, m))
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(args.out, "quotes.json"))
    # the live buyer's table (equip_feed.py; owner, 2026-11-21: "whatever those logic would have said to bought we buy")
    t_end = int(np.max(m["D"].t))
    table = {"meta": {"snapshot_ms": t_end, "generated_ms": int(datetime.now().timestamp() * 1000), "curve": EF.CURVE,
                      "min_fair": EF.MIN_FAIR, "cons_n": EF.CONS_N}, "items": equip_table(m, t_end + 1)}
    with open(os.path.join(args.out, "equip_feed.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(table, fh, separators=(",", ":"))
    os.replace(os.path.join(args.out, "equip_feed.json.tmp"), os.path.join(args.out, "equip_feed.json"))
    print(f"equipment model: {len(sale):,} sales and {len(listing):,} listing readings with a factor -> {FACTORS}; equipment "
          f"deviation: {data['meta']['n']:,} offers ({data['meta']['since']} - {data['meta']['until']}; {data['meta']['n_timed']} "
          f"time-limited and {data['meta']['n_unpriced']} without a price left out) -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
