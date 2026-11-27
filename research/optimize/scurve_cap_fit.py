"""With a hard rule "never buy over 0.8 x fair" (owner, 2026-11-27: "assume that i will never buy an item unless price/fair is
0.8 or less. ... do you suggest we fit it then cut it off with 0.8 cap. or ... remove the 0.8 or higher data from the 2%
or the 2.5% and then fit on that"), three ways to fit the S-curve at a share q, each used as min(S, 0.8):
  A  fit then cap      floor, ceiling, half-way, steepness fitted on every lot (scurve_free_fit), then cut at 0.8
  B  drop then fit     the same fit on the lots priced at or under 0.8 x fair only (q of what's left)
  C  fit under the cap the four fitted for the capped curve itself: the pinball loss of min(S, 0.8) on every lot
judged by what the capped bid does on every lot: the share of the mesos it buys (the target is q) and its pinball loss at
q, in the fit's own days and, fitted on the first 60% of the days, on the last 40% (out of sample); the replay of the
deviation offers (scurve_share_compare.replay). The live curves for reference.

    .venv-research/bin/python research/optimize/scurve_cap_fit.py --dev-lots DEV_LOTS.pkl --state LEAN/state.db
        [--shares 0.02,0.025] [--out fits.json] [--chart out.png]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import fit_bid_scurve as FB  # noqa: E402
import scurve_share_compare as C  # noqa: E402
import scurve_free_fit as F  # noqa: E402

CAP = 0.80
STARTS = [(0.2, 0.8, 4.5, 1.5), (0.5, 1.0, 5.5, 1.0), (0.2, 1.0, 5.0, 0.7), (0.5, 0.8, 4.0, 3.0), (0.3, 0.9, 6.0, 1.5)]


def bid(x, c):
    return np.minimum(FB.S(x, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"]), c.get("cap", 9.0))


def pinball(r, w, b, q):
    e = r - b
    return float(np.sum(w * np.where(e >= 0, q * e, (q - 1) * e)) / w.sum())


def fit_capped(x, r, w, q, starts):
    """C: the four numbers minimizing the mesos-weighted pinball loss at q of min(S, CAP)."""
    ws = w / w.sum()

    def loss(th):
        lo, hi, lm, g = th
        e = r - np.minimum(FB.S(x, lo, hi, lm, max(g, 0.05)), CAP)
        return float(np.sum(ws * np.where(e >= 0, q * e, (q - 1) * e)))
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 1500})
                for s in starts), key=lambda m: m.fun)
    lo, hi, lm, g = best.x
    return float(lo), float(hi), float(lm), float(max(g, 0.05))


def fits(x, r, w, q, live_c):
    """{A, B, C}: curve dicts (each capped at CAP)."""
    st = STARTS + [(live_c["floor"], live_c["ceiling"], np.log10(live_c["half_way"]), live_c["steepness"])]
    out = {}
    lo, hi, lm, g, _ = F.fit_free(x, r, w, q, st)
    out["A fit then cap"] = (lo, hi, lm, g)
    k = r <= CAP
    lo, hi, lm, g, _ = F.fit_free(x[k], r[k], w[k], q, st)
    out["B drop then fit"] = (lo, hi, lm, g)
    out["C fit under cap"] = fit_capped(x, r, w, q, st + [out["A fit then cap"]])
    return {n: {"floor": v[0], "ceiling": v[1], "half_way": 10 ** v[2], "steepness": v[3], "cap": CAP} for n, v in out.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dev-lots", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--shares", default="0.02,0.025")
    ap.add_argument("--out")
    ap.add_argument("--chart")
    a = ap.parse_args()
    base = pd.read_pickle(a.dev_lots)
    eq = F.equip_lots(a.state)
    live = C.kinds_live()
    kinds = [("stackable", base[base.stk].copy(), "jd"), ("non-stackable", base[~base.stk].copy(), "jd"), ("equipment", eq, "ms")]
    allout, chart_rows = {}, []
    for kind, d, unit in kinds:
        x, r, w, t = d.x.values, d.r.values, d.w.values, d.t.values.astype(float)
        cut = t.min() + 0.6 * (t.max() - t.min())
        tr, te = t <= cut, t > cut
        lo0, hi0, mid0, g0, _, buy_from = live[kind]
        live_c = {"floor": lo0, "ceiling": hi0, "half_way": mid0, "steepness": g0, "cap": CAP}
        buym = x >= np.log10(buy_from)
        allout[kind] = {}
        for q in (float(s) for s in a.shares.split(",")):
            name = f"{q * 100:g}%"
            cs = {"live": live_c, **fits(x, r, w, q, live_c)}
            held = fits(x[tr], r[tr], w[tr], q, live_c)        # (fitted on the first 60% of the days)
            print(f"\n== {kind} at {name} (each curve capped at {CAP}; 'bought' = share of the mesos at or under the bid, target {name})")
            print("   curve            floor  ceil   half-way  steep | bid at 10k 40k 100k 300k 1m 3m 10m | in sample: bought  loss | later 40% (fit on first 60%): bought  loss")
            k = {"kind": kind, "floor": lo0, "ceiling": hi0, "curves": {}}
            for n, c in cs.items():
                b = bid(x, c)
                h = held.get(n, c)
                bt = bid(x[te], h)
                row = {**c, "bought_in": 100 * w[b >= r].sum() / w.sum(), "loss_in": pinball(r, w, b, q) * 1e4,
                       "bought_out": 100 * w[te][bt >= r[te]].sum() / w[te].sum(), "loss_out": pinball(r[te], w[te], bt, q) * 1e4,
                       "bought_buyable": 100 * w[buym & (b >= r)].sum() / w[buym].sum()}
                print(f"   {n:16s} {c['floor']:6.2f} {c['ceiling']:5.2f} {c['half_way']:>10,.0f} {c['steepness']:5.2f} | "
                      + " ".join(f"{float(bid(np.log10(v), c)):.2f}" for v in (1e4, 4e4, 1e5, 3e5, 1e6, 3e6, 1e7))
                      + f" | {row['bought_in']:5.2f}% {row['loss_in']:6.2f} | {row['bought_out']:5.2f}% {row['loss_out']:6.2f}")
                k["curves"][f"{n}"] = row
            if kind != "equipment":
                d.attrs["t_end"] = base.attrs.get("t_end", base.t.max())
                replay_capped(d, k)
                print("   replay: buys  spent  gain  losing (mesos)  gain per mesos")
                for n, c in k["curves"].items():
                    p = c["replay"]
                    sp = p["spend_day"] * p["days"]
                    print(f"   {n:16s} {p['judged'] + p['no_sale']:5d} {sp / 1e6:6.2f}M {p['gain'] / 1e6:+7.2f}M {p['lost']:4d} ({p['lost_mesos'] / 1e6:.2f}M) {p['gain'] / sp:5.2f}")
            allout[kind][name] = k["curves"]
            if name == "2%":
                FB.SHARE = q
                P = FB.points(d, np.random.default_rng(7), boot=0)
                i = np.random.default_rng(7).choice(len(x), min(len(x), 12000), replace=False, p=w / w.sum())
                chart_rows.append({"kind": kind, "curves": cs, "points": (P[0], P[1]), "sample": (x[i], r[i]), "buy_from": buy_from})
    if a.out:
        json.dump(allout, open(a.out, "w"), indent=1, default=float)
    if a.chart:
        chart(a.chart, chart_rows)
        print("chart:", a.chart)


def replay_capped(d, k):
    """scurve_share_compare.replay with each curve capped (its bids through bid())."""
    sales = d[d.src == "sale"].sort_values("t")
    by = {key: (g.t.values, 10 ** g.lp.values) for key, g in sales.groupby("key")}
    t_end = d.attrs.get("t_end", d.t.max())
    off = d[(d.src == "offer") & (d.x >= np.log10(C.kinds_live()[k["kind"]][5])) & (d.t <= t_end - 2)]
    days = float(off.t.max() - off.t.min())
    later = np.full(len(off), np.nan)
    for j, (key, t) in enumerate(zip(off.key.values, off.t.values)):
        T, P = by.get(key, ((), ()))
        i = np.searchsorted(T, t, "right")
        if i < len(T):
            later[j] = np.median(P[i:i + 5])
    price, units = 10 ** off.lp.values, off.units.values
    for c in k["curves"].values():
        m = off.r.values <= bid(off.x.values, c)
        j = m & np.isfinite(later)
        g = (units * (0.98 * later - price))[j]
        c["replay"] = {"days": days, "buys_day": m.sum() / days, "spend_day": (units * price)[m].sum() / days, "gain": g.sum(),
                       "lost": int((g < 0).sum()), "lost_mesos": -g[g < 0].sum(), "no_sale": int((m & ~np.isfinite(later)).sum()),
                       "judged": int(j.sum())}


def chart(path, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, PercentFormatter
    ink, muted, grid, surf = "#1f1f1e", "#6b6b68", "#e6e6e3", "#fcfcfb"
    col = {"live": ("#6b6b68", "--"), "A fit then cap": ("#eb6834", "-"), "B drop then fit": ("#1a9e77", "-"), "C fit under cap": ("#2a78d6", "-")}
    fig, axes = plt.subplots(len(rows), 1, figsize=(13, 6.0 * len(rows)), dpi=140, facecolor=surf, squeeze=False)
    for ax, k in zip(axes[:, 0], rows):
        sx, sr = k["sample"]
        ax.scatter(10 ** sx, sr, s=3, color="#9aa7b3", alpha=0.18, lw=0, label="sales and cheap offers (a sample, by mesos)")
        G, Q = k["points"]
        ax.plot(10 ** G, Q, "o", ms=4, color="#7b4fb3", mec=surf, mew=0.6, label="the mesos-weighted cheapest 2% at each fair")
        X = np.linspace(sx.min() - 0.1, sx.max() + 0.1, 600)
        for n, c in k["curves"].items():
            cl, ls = col[n]
            ax.plot(10 ** X, bid(X, c), color=cl, ls=ls, lw=2.6 if n != "live" else 1.8,
                    label=f"{n}: floor {c['floor']:.2f}, ceiling {c['ceiling']:.2f}, half-way {c['half_way'] / 1e3:,.0f}k, steep {c['steepness']:.2f}")
        ax.axhline(CAP, color=ink, lw=0.8, ls=":")
        ax.set_xscale("log"); ax.set_ylim(0, 1.05)
        ax.axvspan(ax.get_xlim()[0], k["buy_from"], color="#000000", alpha=0.05, lw=0)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e2: "100", 1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1m", 1e7: "10m"}.get(v, "")))
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.set_ylabel("Price ÷ fair", color=muted); ax.set_xlabel("Fair price (log scale; shaded: under the buy minimum)", color=muted)
        ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.legend(loc="lower right", frameon=True, facecolor=surf, edgecolor=grid, labelcolor=ink, fontsize=8.3, markerscale=2)
        ax.set_title(f"{k['kind'].capitalize()} at 2%, every curve capped at {CAP:.2f} x fair", loc="left", color=ink, fontsize=12.5)
    fig.tight_layout()
    fig.savefig(path, facecolor=surf, bbox_inches="tight")


if __name__ == "__main__":
    main()
