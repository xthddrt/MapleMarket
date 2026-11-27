"""The Deviation tab's 4th way to buy, the S-curve: fits its numbers (owner, 2026-11-19: "this is a very good fit. please
add this ... as the fourth filter ... save the logics and steps ... so i can refit when i have more data").
Why and how, step by step: research/optimize/DEVIATION_SCURVE.md.

    <repo>/.venv-research/bin/python research/optimize/fit_bid_scurve.py --fresh --chart central/bid_scurve.png
        --fresh   first: the server's data now (deploy/fetch_central.py), frozen as the research snapshot
                  (refresh_scalp.py --freeze-only), and its asks (quote_book.py --pkl-only --incremental: only what's new); without it, the snapshot as is
        --chart   the 1% points, the fitted curves and what they buy, as a picture
        --ceiling 0.80   the cap: never a bid over it (owner, 2026-11-27); --floor-stackable / --floor-nonstackable only
                         start the fit since then (the floors are fitted)
        --min-fair-stackable 2500 --min-fair-nonstackable 100000          (fit only right of the divot; the defaults)
        --out     the numbers, the points and the shares bought as JSON
    It ends with the line to put into review/deviation.html (const CURVE = ...).

    bid / fair = min(cap, floor + (top - floor) / (1 + (half-way / fair) ^ steepness))   per kind, one cap for both
    Since 2026-11-27 (owner: "i like the fit of C: fit with the cap in the fit. at 2%"): each kind's floor, top, half-way
    and steepness are fitted for the capped curve (fit_capped: the pinball loss of min(cap, S) at SHARE, every lot of the
    kind); before, the floors and one ceiling were the owner's and only the half-way and steepness were fitted (fit()).

  - Items: the ones we trade (trade_items.tradeable_ids: stat scrolls, NX, stars and bullets) less NX read as untradable
    after a trade (nx_trade_reads, as export_deviation.py); time-limited item types kept (owner: "we can include it ...
    even though we don't trade it yet"); time-limited copies of permanent items stay out (another product: harness
    data.timed_apart). An item counts once it has buy_rule.MIN_SALES known sales (its fair needs them).
  - Data: every sale, and the cheapest quarter of each item's offers below fair (each offer once: a listing at a price,
    first seen; the quarter by the item's units), each against the Fair tab's fair just before it (fair_simple); each
    lot weighs its mesos at fair, units x fair (the price paid would make the bargains count less).
  - Kinds: stackable (the game's stack limit over 1; stars and bullets not, one set a slot) and non-stackable.
  - The fit: the owner sets the ceiling and each kind's floor (at or under the kind's lowest 1% point, checked here);
    the half-way fair and the steepness minimize the mesos-weighted 1% quantile (pinball) loss over every lot of the
    kind: the curve that best buys the cheapest 1% of its mesos (owner: "the entire curve is to optimize mesoweighed 1%
    curve minimal deviation"). Not fitted to the points: the points are for looking (and for the floor check).
  - The points: the mesos-weighted 1% every 0.05 decade of fair (a Gaussian window in log fair, widened only where
    thin), their 16-84% range by resampling items.
On the 2026-11-19 11:59 snapshot (2026-11-11 to 11-19): stackable (138 stat scrolls) half-way 19,976, steepness 0.93,
buys 0.93% of its mesos; non-stackable (291 NX, 8 stars) 78,801, 0.67, 0.95%. Read-only, apart from --fresh's refresh of
central/ (central.db, research.db) and the caches.
"""
import argparse
import json
import multiprocessing as mp
import os
import sqlite3
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
REPO = os.path.dirname(RESEARCH)
for p_ in (RESEARCH, os.path.join(RESEARCH, "fairprice"), os.path.join(RESEARCH, "fairprice", "harness"), REPO):
    if p_ not in sys.path:
        sys.path.insert(0, p_)
import mm_paths                 # noqa: E402

CEILING = 0.80                                        # the owner's (2026-11-26; 0.75 on 11-19), both kinds
FLOOR = {"stackable": 0.20, "non-stackable": 0.50}    # the owner's (2026-11-26; stackable 0.25 on 11-19)
# fit only on lots at or over this fair: the owner, 2026-11-26, "cut it off at the bottom of the divot so all left of it is
# just not used as fitting data" (the points left of it are still drawn, and the curve still buys there)
MIN_FAIR = {"stackable": 0, "non-stackable": 0}   # (since 2026-11-27 the fit under the cap takes every lot: 0 = no cutoff;
#  it was 2,500 / 100,000, "cut it off at the bottom of the divot", for the fits with the floors set by hand)
SHARE = 0.02                    # the cheapest 2% of the mesos (owner, 2026-11-27: "we will run the 2% fit"; 1.5% that
                                #  morning, 1% until then)
OFFER_SHARE = 0.25              # an item's offers below fair: its cheapest quarter (by units)
RECHARGE = (207, 233)           # stars, bullets: one set a slot (not stackable)
STEP, HS, MIN_N, MIN_ITEMS, BOOT = 0.05, (0.08, 0.10, 0.13, 0.17, 0.22, 0.30), 600, 8, 150
RANGES = ((2, 3.5), (3.5, 4), (4, 4.5), (4.5, 5), (5, 5.5), (5.5, 6), (6, 8))   # (log10 fair, for the report)


def S(x, lo, hi, lm, g):
    """bid / fair at log10 fair x (lm = log10 half-way)."""
    return lo + (hi - lo) / (1 + 10 ** (g * (lm - np.asarray(x, float))))


def wq(r, w, p):
    i = np.argsort(r, kind="stable")
    c = np.cumsum(w[i])
    return r[i][np.searchsorted(c, p * c[-1])]


def refresh():
    """The data now: the server's database, frozen as the research snapshot, its asks (the events cache rebuilds by
    itself when the snapshot changed: harness data.py)."""
    py = sys.executable
    for step in ([py, os.path.join(REPO, "deploy", "fetch_central.py")],
                 [py, os.path.join(HERE, "refresh_scalp.py"), "--freeze-only", "--source-db",
                  os.path.join(REPO, "central", "central.db")],
                 [py, os.path.join(RESEARCH, "deepdive", "quotes", "quote_book.py"), "--pkl-only", "--incremental"]):
        print("==", " ".join(os.path.relpath(a, REPO) if os.path.isabs(a) and a.startswith(REPO) else a for a in step[1:]),
              flush=True)
        subprocess.run(step, check=True, cwd=REPO)


EV = M = None


def _item(key):
    """Every sale and every offer (a listing at a price, first seen) of an item with the fair just before it."""
    import buy_rule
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
    """The fitting data: the traded items' sales + the cheapest quarter of their offers below fair, with x (log10 fair),
    r (price / fair), w (mesos at fair), stk (stackable)."""
    global EV, M
    import data as H
    import fair_v3
    import fair_simple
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
    base.attrs["t_end"] = H.T_END
    return base


def points(d, rng, boot=BOOT):
    """The mesos-weighted 1% points of a kind: log10 fair, the 1% point, the window's mesos, the 16-84% range."""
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
    boots = np.full((max(boot, 1), len(pts)), np.nan)
    for b in range(boot):
        mult = np.bincount(rng.integers(0, len(keys), len(keys)), minlength=len(keys))[kinv].astype(float)
        for j, (g, lo, hi, k) in enumerate(pts):
            ww = w[lo:hi] * k * mult[lo:hi]
            boots[b, j] = wq(r[lo:hi], ww, SHARE) if ww.sum() > 0 else np.nan
    lo_b, hi_b = (np.nanpercentile(boots, [16, 84], axis=0) if boot else (q, q))
    return np.array([p[0] for p in pts]), q, mass, lo_b, hi_b


def fit_capped(x, r, w, cap, starts):
    """(floor, top, log10 half-way, steepness, loss) minimizing the mesos-weighted pinball loss at SHARE of the bid we run,
    min(cap, S): every number of the S fitted for the capped curve (owner, 2026-11-27: "i like the fit of C: fit with the
    cap in the fit. at 2%"; research/optimize/scurve_cap_fit.py: fitting freely then capping, or dropping the lots over the
    cap first, fit worse)."""
    ws = w / w.sum()

    def loss(th):
        lo, top, lm, g = th
        e = r - np.minimum(S(x, lo, top, lm, max(g, 0.05)), cap)
        return float(np.sum(ws * np.where(e >= 0, SHARE * e, (SHARE - 1) * e)))
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 1500})
                for s in starts), key=lambda m: m.fun)
    lo, top, lm, g = best.x
    return float(lo), float(top), float(lm), float(max(g, 0.05)), float(best.fun)


def fit(x, r, w, lo, hi):
    """(log10 half-way, steepness) minimizing the mesos-weighted pinball loss at SHARE: the curve whose cheapest-1%-of-
    mesos line fits best (a 1% quantile regression with the floor and ceiling fixed)."""
    ws = w / w.sum()

    def loss(th):
        e = r - S(x, lo, hi, th[0], max(th[1], 0.05))
        return float(np.sum(ws * np.where(e >= 0, SHARE * e, (SHARE - 1) * e)))
    starts = [(a, b) for a in (3.6, 4.0, 4.4, 4.8, 5.2, 5.6, 6.0) for b in (0.7, 1.5, 3.0, 6.0)]
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-5, "fatol": 1e-12, "maxiter": 2000})
                for s in starts), key=lambda m: m.fun)
    return float(best.x[0]), float(max(best.x[1], 0.05)), float(best.fun)


def chart(path, res, hi):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, PercentFormatter
    ink, muted, grid, surf = "#1f1f1e", "#6b6b68", "#e6e6e3", "#fcfcfb"
    col = {"stackable": "#2a78d6", "non-stackable": "#eb6834"}
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(12, 9), dpi=150, facecolor=surf, sharex=True,
                                  gridspec_kw={"height_ratios": [2.8, 1.1], "hspace": 0.08})
    X = np.linspace(2.3, 7.2, 900)
    for k, c in res.items():
        G = 10 ** np.array(c["points"]["x"])
        nud = 1.012 if k == "non-stackable" else 1 / 1.012
        ax.vlines(G * nud, c["points"]["lo"], c["points"]["hi"], color=col[k], alpha=0.22, lw=2.2)
        ax.plot(G * nud, c["points"]["q"], "o", ms=5.5, color=col[k], mec=surf, mew=0.9, alpha=0.9)
        ax.plot(10 ** X, np.minimum(S(X, c["floor"], c.get("top", hi), np.log10(c["half_way"]), c["steepness"]), hi), color=col[k], lw=3.0,
                label=f"{k.capitalize()}: min({hi:.2f}, {c['floor']:.2f} + {c.get('top', hi) - c['floor']:.2f} ÷ (1 + ({c['half_way'] / 1e3:,.1f}k ÷ fair)"
                      f"^{c['steepness']:.2f})), buys {c['bought']:.2f}% of its mesos")
        ax2.plot(G, c["bought_around_points"], color=col[k], lw=2.0)
    ax.axhline(hi, color=ink, lw=0.8, ls=":")
    ax.set_xscale("log"); ax.set_xlim(200, 1.6e7); ax.set_ylim(0.15, 0.95)
    ax2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1m", 1e7: "10m"}.get(v, "")))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0)); ax.set_ylabel("Bid ÷ fair", color=muted)
    ax2.axhline(1, color=ink, lw=0.8, ls=":"); ax2.set_ylim(0, 3)
    ax2.set_ylabel("Mesos bought\n(% around each point)", color=muted); ax2.set_xlabel("Fair price (mesos, log scale)", color=muted)
    for a in (ax, ax2):
        a.grid(True, color=grid, lw=0.8); a.set_axisbelow(True); a.tick_params(colors=muted, length=0)
        for s_ in a.spines.values():
            s_.set_visible(False)
    ax.legend(loc="lower right", frameon=False, labelcolor=ink, fontsize=9)
    ax.set_title(f"The Deviation tab's S-curve: the cheapest {SHARE:.1%} of mesos of the items we trade", loc="left", color=ink, fontsize=12.5, pad=12)
    fig.savefig(path, facecolor=surf, bbox_inches="tight")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fresh", action="store_true", help="first fetch the server's data, freeze it, build its asks")
    ap.add_argument("--ceiling", type=float, default=CEILING)
    ap.add_argument("--floor-stackable", type=float, default=FLOOR["stackable"])
    ap.add_argument("--floor-nonstackable", type=float, default=FLOOR["non-stackable"])
    ap.add_argument("--min-fair-stackable", type=float, default=MIN_FAIR["stackable"],
                    help="fit only on lots at or over this fair (0: all)")
    ap.add_argument("--min-fair-nonstackable", type=float, default=MIN_FAIR["non-stackable"])
    ap.add_argument("--chart", help="draw the points, the curves and what they buy here (PNG)")
    ap.add_argument("--out", help="write the numbers, the points and the shares bought here (JSON)")
    args = ap.parse_args(argv)
    if args.fresh:
        refresh()
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    base = load(db)
    span = (pd.Timestamp((base.t.min() - 2440587.5) * 86400, unit="s").strftime("%Y-%m-%d"),
            pd.Timestamp((base.attrs["t_end"] - 2440587.5) * 86400, unit="s").strftime("%Y-%m-%d %H:%M"))
    print(f"snapshot {mm_paths.DB}: {span[0]} to {span[1]} UTC; {base.key.nunique()} items, {(base.src == 'sale').sum():,} sales "
          f"+ {(base.src == 'offer').sum():,} offers (the cheapest quarter below fair)", flush=True)
    hi, floors = args.ceiling, {"stackable": args.floor_stackable, "non-stackable": args.floor_nonstackable}
    rng = np.random.default_rng(7)
    res = {}
    for k, d in (("stackable", base[base.stk]), ("non-stackable", base[~base.stk])):
        x, r, w = d.x.values, d.r.values, d.w.values
        mf = args.min_fair_stackable if k == "stackable" else args.min_fair_nonstackable
        m = x >= np.log10(mf) if mf > 0 else np.ones(len(x), bool)   # (0, the default: every lot)
        starts = [(floors[k], hi, 4.5, 1.5), (0.2, 0.8, 4.5, 1.5), (0.5, 1.0, 5.5, 1.0), (0.2, 1.0, 5.0, 0.7), (0.5, 0.8, 4.0, 3.0),
                  (0.3, 0.9, 6.0, 1.5)]   # (floors[k]: the box's floor, now only a starting point)
        lo, top, lm, g, loss_ = fit_capped(x[m], r[m], w[m], hi, starts)
        f = np.minimum(S(x, lo, top, lm, g), hi)
        G, Q, mass, lo_b, hi_b = points(d, rng)
        K = np.exp(-0.5 * ((G[:, None] - x[None, :]) / 0.15) ** 2) * w[None, :]
        around = 100 * (K * (r <= f)[None, :]).sum(1) / K.sum(1)
        ranges = []
        for a_, b_ in RANGES:
            m = (x >= a_) & (x < b_)
            if m.sum() and w[m].sum() / w.sum() > 0.001:
                ranges.append([round(10 ** a_), round(10 ** b_), round(100 * w[m].sum() / w.sum(), 1),
                               round(100 * w[m][r[m] <= f[m]].sum() / w[m].sum(), 2)])
        res[k] = {"floor": round(lo, 2), "top": round(top, 2), "min_fair": mf, "half_way": round(10 ** lm, -2), "steepness": round(g, 2),
                  "pinball": loss_,
                  "bought": round(100 * w[r <= f].sum() / w.sum(), 2), "items": int(d.key.nunique()),
                  "lowest_point": [round(float(Q.min()), 3), round(float(10 ** G[Q.argmin()]))], "ranges": ranges,
                  "points": {"x": G.tolist(), "q": Q.tolist(), "lo": lo_b.tolist(), "hi": hi_b.tolist()},
                  "bought_around_points": around.round(3).tolist()}
        c = res[k]
        print(f"== {k}: {c['items']} items; under the cap {hi:.2f}: floor {lo:.2f}, top {top:.2f}, half-way {10 ** lm:,.0f}, "
              f"steepness {g:.2f}; buys {c['bought']:.2f}% of its mesos")
        print("   bid / fair: " + "  ".join(f"{v:,.0f} {float(min(S(np.log10(v), lo, top, lm, g), hi)):.2f}"
                                           for v in (1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6, 3e6)))
        for a_, b_, sh, bt in ranges:
            print(f"   fair {a_:>11,}-{b_:<12,} {sh:4.1f}% of its mesos, buys {bt:.2f}%")
    S_, N_ = res["stackable"], res["non-stackable"]
    line = (f"const CURVE = {{hi: {hi:.2f}, S: {{lo: {S_['floor']:.2f}, top: {S_['top']:.2f}, mid: {S_['half_way']:.0f}, g: {S_['steepness']:.2f}}}, "
            f"N: {{lo: {N_['floor']:.2f}, top: {N_['top']:.2f}, mid: {N_['half_way']:.0f}, g: {N_['steepness']:.2f}}}}};")
    print("\nreview/deviation.html, the S-curve's opening numbers (replace the line starting 'const CURVE'):\n" + line)
    if args.out:
        from datetime import datetime, timezone
        until = datetime.fromtimestamp((base.attrs["t_end"] - 2440587.5) * 86400, timezone.utc)
        json.dump({"snapshot": mm_paths.DB, "span_utc": span, "data_until": until.isoformat(timespec="seconds"),
                   "fitted_at": datetime.now().astimezone().isoformat(timespec="seconds"), "ceiling": hi, "cap": hi, "share": SHARE, "kinds": res,
                   "page_line": line}, open(args.out, "w"), indent=1)
    if args.chart:
        chart(args.chart, res, hi)
        print(f"chart: {args.chart}")


if __name__ == "__main__":
    main()
