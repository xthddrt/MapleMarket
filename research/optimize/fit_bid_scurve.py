"""The Deviation tab's 4th way to buy, the S-curve (owner, 2026-11-19: "add filter 4"): fits its opening numbers.

    <repo>/.venv-research/bin/python research/optimize/fit_bid_scurve.py [--floor 0.30] [--ceiling 0.70] [--out curve.json]
                                                                                       (MM_DB: the snapshot)

    bid / fair = LO + (HI - LO) / (1 + (F_mid / fair) ^ gamma)      LO 0.30, HI 0.70 (the owner's floor and ceiling)

How it was reached (2026-11-19, with the owner): the cheapest 1% of what trades, by fair price, falls deeper for cheaper
items, and slots are scarce (a unit holds one for about as long whatever it is worth), so the bid is one smooth S in log
fair between the floor and the ceiling, no slot charge assumed, rising with fair.
  - Items: the ones we trade (trade_items.tradeable_ids: stat scrolls, NX, stars and bullets), less NX read as
    untradable after a trade (nx_trade_reads, as export_deviation.py); time-limited item types kept (owner: "we can
    include it ... even though we don't trade it yet"); time-limited copies of permanent items stay out (their fair is
    another product's: harness data.timed_apart). An item counts once it has buy_rule.MIN_SALES known sales.
  - Data: every sale, and the cheapest quarter of each item's offers below fair (each offer once: a listing at a price,
    first seen; the quarter by the item's units), each against the Fair tab's fair just before it (fair_simple); each
    lot weighs its units x fair (mesos at fair; the price paid would make the bargains count less).
  - Stackable (the game's stack limit over 1; stars and bullets not) and non-stackable apart. The 1% point every 0.05
    decade of fair (a Gaussian window in log fair, widened only where thin), its 16-84% range by resampling items.
  - gamma: the S fitted to the stackables' points (each weighed by its window's mesos x its precision); shared, the
    non-stackables' own points being too flat to fit one (cheap NX pieces stop near 30k mesos).
  - F_mid: per kind, so that the kind buys 1% of its mesos in all.
On the 2026-11-19 11:59 snapshot (2026-11-11 to 11-19): gamma 3.30, F_mid 12,600 (stackable, 138 stat scrolls) and
55,000 (non-stackable, 291 NX and 8 stars). Read-only.
"""
import argparse
import json
import multiprocessing as mp
import os
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.optimize import brentq, least_squares

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
for p_ in (RESEARCH, os.path.join(RESEARCH, "fairprice"), os.path.join(RESEARCH, "fairprice", "harness"),
           os.path.dirname(RESEARCH)):
    if p_ not in sys.path:
        sys.path.insert(0, p_)
import mm_paths                 # noqa: E402
import data as H                # noqa: E402
import fair_v3                  # noqa: E402
import fair_simple              # noqa: E402
import buy_rule                 # noqa: E402

LO, HI = 0.30, 0.70             # the owner's floor and ceiling (2026-11-19)
SHARE = 0.01                    # each kind buys this share of its mesos; the points are the 1% points
OFFER_SHARE = 0.25              # an item's offers below fair: its cheapest quarter (by units)
RECHARGE = (207, 233)           # stars, bullets: one set a slot (not stackable)
STEP, HS, MIN_N, MIN_ITEMS, BOOT = 0.05, (0.08, 0.10, 0.13, 0.17, 0.22, 0.30), 600, 8, 150


def S(x, lm, g):
    """bid / fair at log10 fair x (lm = log10 F_mid)."""
    return LO + (HI - LO) / (1 + 10 ** (g * (lm - np.asarray(x, float))))


def wq(r, w, p):
    i = np.argsort(r, kind="stable")
    c = np.cumsum(w[i])
    return r[i][np.searchsorted(c, p * c[-1])]


EV = M = None


def _item(key):
    """Every sale and every offer (a listing at a price, first seen) of an item with the fair just before it."""
    a, q = EV.sales_arrays(key), EV.quotes_arrays(key)
    ts = a["t_known"].astype(float) if len(a.get("t_known", ())) else np.array([])
    if len(ts) < buy_rule.MIN_SALES:
        return None
    parts = [pd.DataFrame({"t": ts, "lp": a["lp"].astype(float), "units": a["quantity"].astype(float), "src": "sale"})]
    if len(q["t"]):
        off = pd.DataFrame({"t": q["t"].astype(float), "lp": q["lp"].astype(float), "units": q["qty"].astype(float),
                            "lin": q["lineage_id"]}).sort_values("t", kind="stable").drop_duplicates(["lin", "lp"])
        parts.append(off.drop(columns="lin").assign(src="offer"))
    d = pd.concat(parts, ignore_index=True)
    d = d[np.searchsorted(ts, d.t.values, side="left") >= buy_rule.MIN_SALES]
    if not len(d):
        return None
    d["fair"] = M.predict(key, d.t.values)[0]
    d = d[np.isfinite(d.fair) & (d.units > 0)]
    return d.assign(key=key) if len(d) else None


def load(db):
    """The fitting data: the traded items' sales + the cheapest quarter of their offers below fair."""
    global EV, M
    sys.path.insert(0, mm_paths.REPO)
    import trade_items
    traded = trade_items.tradeable_ids(db)
    untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
    stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
    EV = fair_v3.item_events(H.load_events(index=False), equip_stats=False)
    keys = [str(k) for k in EV.all_keys() if "|" not in str(k) and int(k) in traded and int(k) not in untradable]
    M = fair_simple.FairModel.from_db(t_fit=H.T_END + 1e-6, item_events=EV, groups={k: traded[int(k)] for k in keys}, base=False)
    with mp.get_context("fork").Pool(min(8, os.cpu_count() or 1)) as p:
        o = pd.concat([d for d in p.imap_unordered(_item, keys, chunksize=8) if d is not None], ignore_index=True)
    o["r"] = 10 ** (o.lp - o.fair)
    o["x"] = o.fair
    o["fair_m"] = 10 ** o.fair
    iid = o.key.astype(int)
    o["stk"] = np.where((iid // 10000).isin(RECHARGE), False, iid.map(stack).fillna(1) > 1)
    off = o[(o.src == "offer") & (o.r < 1)]
    cut = off.groupby("key")[["r", "units"]].apply(lambda g: wq(g.r.values, g.units.values, OFFER_SHARE))
    base = pd.concat([o[o.src == "sale"], off[off.r <= off.key.map(cut)]], ignore_index=True)
    base["w"] = base.units * base.fair_m
    return base


def points(d, rng):
    """The 1% points of a kind: [(log10 fair, 1% point, window mesos)], their 16-84% ranges."""
    d = d.sort_values("x")
    x, r, w = d.x.values, d.r.values, d.w.values
    keys, kinv = np.unique(d.key.values, return_inverse=True)
    pts = []
    for g in np.arange(max(np.floor(x.min() / STEP) * STEP, 2.0), x.max() + STEP, STEP):
        for H_ in HS:
            lo2, hi2 = np.searchsorted(x, [g - 2 * H_, g + 2 * H_])
            if hi2 - lo2 >= MIN_N and len(np.unique(kinv[lo2:hi2])) >= MIN_ITEMS:
                break
        else:
            continue
        lo, hi = np.searchsorted(x, [g - 3 * H_, g + 3 * H_])
        k = np.exp(-0.5 * ((x[lo:hi] - g) / H_) ** 2)
        pts.append((g, lo, hi, k))
    q = np.array([wq(r[lo:hi], w[lo:hi] * k, SHARE) for g, lo, hi, k in pts])
    mass = np.array([(w[lo:hi] * k).sum() for g, lo, hi, k in pts])
    boots = np.empty((BOOT, len(pts)))
    for b in range(BOOT):
        mult = np.bincount(rng.integers(0, len(keys), len(keys)), minlength=len(keys))[kinv].astype(float)
        for j, (g, lo, hi, k) in enumerate(pts):
            ww = w[lo:hi] * k * mult[lo:hi]
            boots[b, j] = wq(r[lo:hi], ww, SHARE) if ww.sum() > 0 else np.nan
    lo_b, hi_b = np.nanpercentile(boots, [16, 84], axis=0)
    return np.array([p[0] for p in pts]), q, mass, lo_b, hi_b


def main(argv=None):
    global LO, HI
    ap = argparse.ArgumentParser()
    ap.add_argument("--floor", type=float, default=LO, help="bid / fair for the cheapest items (default %(default)s)")
    ap.add_argument("--ceiling", type=float, default=HI, help="bid / fair for the dearest items (default %(default)s)")
    ap.add_argument("--out", help="write the fitted numbers and the 1% points here (JSON)")
    args = ap.parse_args(argv)
    LO, HI = args.floor, args.ceiling
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    base = load(db)
    rng = np.random.default_rng(7)
    kinds = {"stackable": base[base.stk], "non-stackable": base[~base.stk]}
    pts = {k: points(d, rng) for k, d in kinds.items()}
    G, Q, mass, lo_b, hi_b = pts["stackable"]
    wt = np.sqrt(mass / mass.mean()) / np.maximum((hi_b - lo_b) / 2, 0.01)
    gamma = float(least_squares(lambda th: wt * (S(G, th[0], th[1]) - Q), x0=[4.4, 1.5], bounds=([1, 0.05], [8, 10])).x[1])
    out = {"lo": LO, "hi": HI, "gamma": round(gamma, 2), "snapshot": mm_paths.DB, "kinds": {}}
    for k, d in kinds.items():
        x, r, w = d.x.values, d.r.values, d.w.values
        lm = brentq(lambda m: w[r <= S(x, m, gamma)].sum() / w.sum() - SHARE, 1.0, 9.0)
        # where the 1% points themselves last rise through the S's half-way level (the data's step), for comparison
        Gk, Qk = pts[k][0], pts[k][1]
        half = (LO + HI) / 2
        below = np.flatnonzero(Qk < half)
        cross = float(10 ** Gk[below[-1] + 1]) if len(below) and below[-1] + 1 < len(Gk) else None
        sd = d.sort_values("x")
        xs, rs, ws = sd.x.values, sd.r.values, sd.w.values
        win = []
        for g in Gk:                                      # the mesos the S buys around each point (sd 0.15 decade)
            kk = ws * np.exp(-0.5 * ((xs - g) / 0.15) ** 2)
            win.append(round(float(100 * kk[rs <= S(xs, lm, gamma)].sum() / kk.sum()), 3))
        out["kinds"][k] = {"F_mid": round(10 ** lm, -2), "items": int(d.key.nunique()), "sales": int((d.src == "sale").sum()),
                           "data_step": round(cross, -2) if cross else None, "bought_around_points": win,
                           "offers": int((d.src == "offer").sum()),
                           "points": [[round(float(a), 3), round(float(b), 4)] for a, b in zip(pts[k][0], pts[k][1])]}
        print(f"{k}: {d.key.nunique()} items; F_mid {10 ** lm:,.0f} (buys {100 * SHARE:g}% of its mesos); the 1% points last "
              f"rise through {half:.2f} at {cross or float('nan'):,.0f}")
        print("  bid / fair: " + "  ".join(f"{F:,.0f} {float(S(np.log10(F), lm, gamma)):.2f}"
                                           for F in (1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6)))
    print(f"gamma {gamma:.2f} (the stackables' points), floor {LO}, ceiling {HI}")
    if args.out:
        json.dump(out, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
