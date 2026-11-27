"""The buy S-curves at the cheapest 2.5% of the mesos, two ways (owner, 2026-11-27: "can we see what 2.5% looks like in
terms of plots and lets say you fit a S-curve on all data points with no ceiling and floor. plot it"):
  fixed  the live floor and ceiling, fitted on the usual fairs (fit_bid_scurve's cutoffs; equipment 40k+)
  free   floor, ceiling, half-way and steepness all fitted, on every lot whatever its fair
each the mesos-weighted 2.5% pinball fit (fit_bid_scurve.fit's loss), against the live curve; the 2.5% points; a replay of
the deviation offers (scurve_share_compare.replay). Equipment's replay: equip_scrolled/assess_2026-11-26/eq_q.py.

    .venv-research/bin/python research/optimize/scurve_free_fit.py --dev-lots DEV_LOTS.pkl --state LEAN/state.db
        --chart central/scurve_free_2p5.png [--share 0.025]
(DEV_LOTS.pkl: scurve_share_compare.py --part dev's cached lots.)"""
import argparse
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
import fit_bid_scurve as FB  # noqa: E402
import scurve_share_compare as C  # noqa: E402


def fit_free(x, r, w, share, starts):
    """(lo, hi, log10 half-way, steepness) minimizing the mesos-weighted pinball loss at share, all four free."""
    ws = w / w.sum()

    def loss(th):
        lo, hi, lm, g = th
        e = r - FB.S(x, lo, hi, lm, max(g, 0.05))
        return float(np.sum(ws * np.where(e >= 0, share * e, (share - 1) * e)))
    best = min((minimize(loss, s, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-12, "maxiter": 1500})
                for s in starts), key=lambda m: m.fun)
    lo, hi, lm, g = best.x
    return float(lo), float(hi), float(lm), float(max(g, 0.05)), float(best.fun)


def equip_lots(state):
    """Equipment lots from a lean state (scurve_share_compare.part_equip's)."""
    st = sqlite3.connect(f"file:{state}?mode=ro", uri=True)
    q = "SELECT item, t, price, fair FROM {} WHERE fair IS NOT NULL AND ns >= 3"
    s = pd.DataFrame(st.execute(q.format("e_sale")).fetchall(), columns=["key", "t", "p", "x"]).assign(sale=True)
    c = pd.DataFrame(st.execute(q.format("e_copy")).fetchall(), columns=["key", "t", "p", "x"]).assign(sale=False)
    d = pd.concat([s, c], ignore_index=True)
    d["r"], d["w"] = d.p / 10 ** d.x, 10 ** d.x
    off = d[~d.sale & (d.r < 1)]
    keep = off.groupby("key", group_keys=False)[["key", "t", "p", "x", "sale", "r", "w"]].apply(
        lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * FB.OFFER_SHARE))), "r"))
    return pd.concat([d[d.sale], keep]).reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dev-lots", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--share", type=float, default=0.025)
    ap.add_argument("--chart")
    ap.add_argument("--out", help="the fits as JSON")
    a = ap.parse_args()
    FB.SHARE = a.share
    name = f"{a.share * 100:g}%"
    base = pd.read_pickle(a.dev_lots)
    eq = equip_lots(a.state)
    live = C.kinds_live()
    kinds = [("stackable", base[base.stk].copy()), ("non-stackable", base[~base.stk].copy()), ("equipment", eq)]
    starts = [(lo, hi, lm, 1.5) for lo in (0.1, 0.3, 0.5) for hi in (0.8, 1.0) for lm in (4.0, 5.0, 6.0)]
    res, out = [], {}
    for kind, d in kinds:
        x, r, w = d.x.values, d.r.values, d.w.values
        lo0, hi0, mid0, g0, fit_from, buy_from = live[kind]
        m = x >= np.log10(fit_from)
        lm_f, g_f, _ = FB.fit(x[m], r[m], w[m], lo0, hi0)
        lo, hi, lm, g, L = fit_free(x, r, w, a.share, starts + [(lo0, hi0, lm_f, g_f)])
        curves = {"live": (lo0, hi0, np.log10(mid0), g0), f"{name} fixed": (lo0, hi0, lm_f, g_f), f"{name} free": (lo, hi, lm, g)}
        k = {"kind": kind, "floor": lo0, "ceiling": hi0, "curves": {}, "points": {}}
        for nm, (l_, h_, lm_, g_) in curves.items():
            bid = FB.S(x, l_, h_, lm_, g_)
            k["curves"][nm] = {"floor": l_, "ceiling": h_, "half_way": 10 ** lm_, "steepness": g_,
                               "bought_all": 100 * w[r <= bid].sum() / w.sum(),
                               "at": {v: float(FB.S(np.log10(v), l_, h_, lm_, g_)) for v in (1e3, 1e4, 4e4, 1e5, 3e5, 1e6, 3e6, 1e7)}}
        P = FB.points(d, np.random.default_rng(7), boot=30)
        k["points"][name] = (P[0], P[1], P[3], P[4])
        i = np.random.default_rng(7).choice(len(x), min(len(x), 12000), replace=False, p=w / w.sum())
        k["sample"] = (x[i], r[i])
        if kind != "equipment":
            d.attrs["t_end"] = base.attrs.get("t_end", base.t.max())
            C.replay(d, k)
        res.append(k)
        out[kind] = {nm: {kk: vv for kk, vv in c.items() if kk != "replay"} | ({"replay": c["replay"]} if "replay" in c else {})
                     for nm, c in k["curves"].items()}
        print(f"\n== {kind}")
        print("   curve            floor  ceil   half-way   steep | mesos bought (all lots) | bid/fair at 1k 10k 40k 100k 300k 1m 3m 10m")
        for nm, c in k["curves"].items():
            print(f"   {nm:16s} {c['floor']:5.2f} {c['ceiling']:5.2f} {c['half_way']:>10,.0f} {c['steepness']:6.2f} | {c['bought_all']:5.2f}% | "
                  + " ".join(f"{v:.2f}" for v in c["at"].values()))
        if kind != "equipment":
            print("   replay: buys  spent  gain  losing (mesos)")
            for nm, c in k["curves"].items():
                p = c["replay"]
                print(f"   {nm:16s} {p['judged'] + p['no_sale']:5d} {p['spend_day'] * p['days'] / 1e6:6.2f}M {p['gain'] / 1e6:+7.2f}M {p['lost']:4d} ({p['lost_mesos'] / 1e6:.2f}M)")
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1, default=float)
    if a.chart:
        chart(a.chart, res, name)
        print("chart:", a.chart)


def chart(path, res, name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, PercentFormatter
    ink, muted, grid, surf = "#1f1f1e", "#6b6b68", "#e6e6e3", "#fcfcfb"
    col = {"live": ("#6b6b68", "--", 1.8), f"{name} fixed": ("#2a78d6", "-", 2.6), f"{name} free": ("#c0392b", "-", 2.8)}
    fig, axes = plt.subplots(len(res), 1, figsize=(13, 6.2 * len(res)), dpi=140, facecolor=surf, squeeze=False)
    for ax, k in zip(axes[:, 0], res):
        sx, sr = k["sample"]
        ax.scatter(10 ** sx, sr, s=3, color="#9aa7b3", alpha=0.18, lw=0, label="sales and cheap offers (a sample, by mesos)")
        G, Q, a_, b_ = k["points"][name]
        ax.vlines(10 ** G, a_, b_, color="#7b4fb3", alpha=0.22, lw=2.2)
        ax.plot(10 ** G, Q, "o", ms=4.2, color="#7b4fb3", mec=surf, mew=0.6, label=f"the mesos-weighted cheapest {name} at each fair (bar: 16-84%)")
        X = np.linspace(sx.min() - 0.1, sx.max() + 0.1, 600)
        for nm, c in k["curves"].items():
            cl, ls, lw = col[nm]
            ax.plot(10 ** X, FB.S(X, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"]), color=cl, ls=ls, lw=lw,
                    label=f"{nm}: floor {c['floor']:.2f}, ceiling {c['ceiling']:.2f}, half-way {c['half_way'] / 1e3:,.1f}k, steep {c['steepness']:.2f}")
        lo_buy = C.kinds_live()[k["kind"]][5]
        ax.set_xscale("log"); ax.set_ylim(0, 1.05)
        ax.axvspan(ax.get_xlim()[0], lo_buy, color="#000000", alpha=0.05, lw=0)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e2: "100", 1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1m", 1e7: "10m", 1e8: "100m"}.get(v, "")))
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.set_ylabel("Price ÷ fair", color=muted); ax.set_xlabel("Fair price (log scale; shaded: under the buy minimum)", color=muted)
        ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.legend(loc="lower right", frameon=True, facecolor=surf, edgecolor=grid, labelcolor=ink, fontsize=8.5, markerscale=2)
        ax.set_title(f"{k['kind'].capitalize()}: the cheapest {name}, live floor and ceiling (blue) vs all four fitted on all data (red)",
                     loc="left", color=ink, fontsize=12.5)
    fig.tight_layout()
    fig.savefig(path, facecolor=surf, bbox_inches="tight")


if __name__ == "__main__":
    main()
