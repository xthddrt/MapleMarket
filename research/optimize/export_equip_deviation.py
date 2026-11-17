"""The website's Equipment deviation tab (owner, 2026-11-17: "create another deviations page just for equipments. and have
just the std and price vs fair multiple as buy trigger toggles. i want to see if we see any good deal equipment
trades"), and the equipment model's factors for the Fair price tab's Stat-adjusted switch. Run by refresh_scalp.py
--fair before the Fair export; deploy/push_backtest.py equip_deviation copies the tab's data to the server.

    <repo>/.venv-research/bin/python research/optimize/export_equip_deviation.py [--out central/equip_deviation_web]

The model: research/equip_scrolled/model.py (the baseline; not used by buying), run once on the snapshot (MM_DB,
central/research.db: the Fair export's, so the sale and listing ids agree), ~90 s and 1.3 GB.

Writes
  <out>/quotes.json {"meta", "cols", "rows"}: every equipment copy first seen listed in the last WINDOW_H hours, one row
      per copy (the game server's serial and stats), at its first reading's price; no seller names. Left out: our own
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

OUT = os.path.join(REPO, "central", "equip_deviation_web")
FACTORS = os.path.join(REPO, "central", "equip_fair.pkl")
WINDOW_H = 24
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")      # (as export_deviation.py)
KINDS = ("clean", "clean, odd stats", "finished", "slots left", "no points")     # (model.py's segments, short)
COLS = ["seen", "pc", "ch", "rm", "item", "copy", "kind", "price", "fair", "sd", "sigma_pct", "src", "n", "s24"]
local = lambda t: datetime.fromtimestamp(t / 1000).strftime("%m-%d %H:%M")


def copy_label(r, typ):
    """'+6 WATK, -1 DEX · 2/5 slots': the copy's stats against the item's normal clean copy, and its slots left."""
    d = [(s, r["final"].get(s, 0) - typ.get(s, 0)) for s in sorted(set(r["final"]) | set(typ))]
    return (", ".join(f"{v:+g} {s}" for s, v in d if v) or "normal stats") + f" · {r['L']}/{r['N']} slots"


def factors(m):
    """({sale id: (factor, source)}, {listing id: (factor, source)}): fair / the item's clean normal price then, where
    both are known; source "sales" / "asks" / "formula" (model.py)."""
    f = 10 ** (m["fair"] - m["base"])
    ok, src = np.isfinite(f), m["src"]
    sale = {m["rows"][i]["id"]: (float(f[i]), str(src[i])) for i in np.where(ok & m["real"])[0]}
    return sale, {lid: (float(f[i]), str(src[i])) for lid, i in m["listing"].items() if ok[i]}


def build(m, hours=WINDOW_H):
    rows, real, fair, sig = m["rows"], m["real"], m["fair"], m["sigma"]
    t = np.array([r["t"] for r in rows])
    until = int(max(t.max(), max(v[4] for v in m["info"].values())))
    since = until - hours * 3600 * 1000
    s24 = {}
    for i in np.where(real & (t >= since))[0]:
        s24[rows[i]["item"]] = s24.get(rows[i]["item"], 0) + 1
    out, timed, unpriced = [], 0, 0
    for i in np.where(~real & (t >= since))[0]:
        r = rows[i]
        machine, ch, rm, expires, _ = m["info"][r["id"]]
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
                        int(m["ns"][i]) if m["src"][i] == "sales" else int(m["na"][i]), s24.get(r["item"], 0)])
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
    return {"meta": meta, "cols": COLS, "rows": out}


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
    data = build(m, args.hours)
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(args.out, "quotes.json"))
    print(f"equipment model: {len(sale):,} sales and {len(listing):,} listing readings with a factor -> {FACTORS}; equipment "
          f"deviation: {data['meta']['n']:,} offers ({data['meta']['since']} - {data['meta']['until']}; {data['meta']['n_timed']} "
          f"time-limited and {data['meta']['n_unpriced']} without a price left out) -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
