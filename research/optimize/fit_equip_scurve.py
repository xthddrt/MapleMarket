"""The Deviation tab's S-curve research, for equipment (owner, 2026-11-20: "do the exact same research project we did for
deviations tab in terms of discount needed vs price. plot the dots for me and use 1/4 lowest quotes below fair and all
sales"). Research only: nothing on the website, no buyer.

    <repo>/.venv-research/bin/python research/optimize/fit_equip_scurve.py --chart central/equip_scurve.png [--all]

  - Copies: equipment priced from 3 or more earlier identical sales (model.py IDENT_MIN: the ones we trade; --all: every
    priced copy), each against the equipment model's fair when it was seen (central.db).
  - Data: every such sale, and per item the cheapest quarter of its listed copies below fair (each copy once, at its first
    reading); each weighs its mesos at fair (one copy: fair).
  - The 1% points and the fit as fit_bid_scurve.py (its S, points, fit): the mesos-weighted 1% every 0.05 decade of fair,
    their 16-84% range by resampling items; the half-way fair and steepness minimizing the mesos-weighted 1% pinball
    loss, the ceiling the owner's for the other kinds (fit_bid_scurve's CEILING: 0.75 then, 0.80 since 2026-11-26) and the
    floor at the lowest 1% point.
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "equip_scrolled")]
import fit_bid_scurve as FB  # noqa: E402
import model  # noqa: E402

DB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "central", "central.db")


def lots(m, every=False):
    """DataFrame (x log10 fair, r price / fair, w mesos, key item, sale) of the sales and the offers kept."""
    ok = np.isfinite(m["fair"]) & (m["ident"] if not every else True)
    d = pd.DataFrame({"x": m["fair"], "r": 10 ** (m["y"] - m["fair"]), "w": 10 ** m["fair"],
                      "key": [r["item"] for r in m["rows"]], "sale": m["real"]})[ok]
    # offers: the copies seen listed below fair (a copy seen listed and then sold is one too), as the Deviation tab's fit; a
    # copy seen only sold is a sale alone (as an offer too, every sold bargain would count twice)
    off = d[~d.sale & (d.r < 1)]
    keep = off.groupby("key", group_keys=False).apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * FB.OFFER_SHARE))), "r"))
    return pd.concat([d[d.sale], keep]).reset_index(drop=True)


def chart(path, d, pts, cur, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, PercentFormatter
    ink, muted, grid, surf = "#1f1f1e", "#6b6b68", "#e6e6e3", "#fcfcfb"
    fig, ax = plt.subplots(figsize=(12, 7.5), dpi=150, facecolor=surf)
    for m_, c, lab in ((d.sale.values, "#2a78d6", "sales"), (~d.sale.values, "#eb6834", "cheapest quarter of each item's offers below fair")):
        ax.scatter(10 ** d.x[m_], d.r[m_], s=3, color=c, alpha=0.12, lw=0, label=f"{lab} ({int(m_.sum()):,})")
    x, q, _, lo, hi = pts
    ax.vlines(10 ** x, lo, hi, color=ink, alpha=0.3, lw=2.2)
    ax.plot(10 ** x, q, "o", ms=5.5, color=ink, mec=surf, mew=0.9, label=f"the mesos-weighted {FB.SHARE:.1%} points (bar: 16-84% range)")
    X = np.linspace(x.min() - 0.2, x.max() + 0.2, 600)
    ax.plot(10 ** X, FB.S(X, cur["floor"], cur["ceiling"], np.log10(cur["half_way"]), cur["steepness"]), color="#c0392b", lw=3,
            label=f"S-curve fit: {cur['floor']:.2f} + {cur['ceiling'] - cur['floor']:.2f} / (1 + ({cur['half_way'] / 1e3:,.0f}k / fair)^"
                  f"{cur['steepness']:.2f}), buys {cur['bought']:.2f}% of the mesos")
    ax.axhline(1, color=ink, lw=0.8, ls=":")
    ax.set_xscale("log"); ax.set_ylim(0, 1.6)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e2: "100", 1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1m", 1e7: "10m", 1e8: "100m"}.get(v, "")))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylabel("Price ÷ fair", color=muted); ax.set_xlabel("Fair price (mesos, log scale)", color=muted)
    ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
    for s_ in ax.spines.values():
        s_.set_visible(False)
    leg = ax.legend(loc="upper right", frameon=False, labelcolor=ink, fontsize=9, markerscale=4)
    for h in leg.legend_handles[:2]:
        h.set_alpha(0.8)
    ax.set_title(title, loc="left", color=ink, fontsize=12.5, pad=12)
    fig.savefig(path, facecolor=surf, bbox_inches="tight")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--all", action="store_true", help="every priced copy, not only those from 3+ identical sales")
    ap.add_argument("--ceiling", type=float, default=FB.CEILING)
    ap.add_argument("--share", type=float, default=0.01, help="the cheapest share of the mesos (default 0.01)")
    ap.add_argument("--sales-only", action="store_true", help="the sales alone, no offers")
    ap.add_argument("--floor", type=float, help="the floor (default: the lowest 1%% point)")
    ap.add_argument("--chart")
    ap.add_argument("--lots", help="a pickle of the lots: read it if it exists, else write it after the model run")
    a = ap.parse_args(argv)
    FB.SHARE = a.share      # (fit_bid_scurve's points() and fit() read it)
    if a.lots and os.path.exists(a.lots):
        d = pd.read_pickle(a.lots)
    else:
        m = model.run(DB)
        d = lots(m, a.all)
        del m
        if a.lots:
            d.to_pickle(a.lots)
    if a.sales_only:
        d = d[d.sale].reset_index(drop=True)
    pts = FB.points(d, np.random.default_rng(0))
    floor = a.floor if a.floor is not None else float(np.floor(np.nanmin(pts[1]) * 100) / 100)
    lm, g, _ = FB.fit(d.x.values, d.r.values, d.w.values, floor, a.ceiling)
    bid = FB.S(d.x.values, floor, a.ceiling, lm, g)
    cur = {"floor": floor, "ceiling": a.ceiling, "half_way": 10 ** lm, "steepness": g,
           "bought": 100 * float(d.w[d.r <= bid].sum() / d.w.sum())}
    print(f"{'every priced copy' if a.all else 'copies priced from 3+ identical sales'}: {int(d.sale.sum()):,} sales and {int((~d.sale).sum()):,} "
          f"offers (the cheapest quarter of each item's under fair), {d.w.sum() / 1e9:.2f}B mesos at fair")
    print(f"the mesos-weighted {FB.SHARE:.1%} points (price / fair) by fair:")
    for x, q, ms_, lo, hi in zip(*pts):
        if abs(x * 2 - round(x * 2)) < 1e-6:
            print(f"   fair {10 ** x:>12,.0f}: {q:5.2f}  ({lo:.2f}-{hi:.2f})")
    print(f"lowest point {np.nanmin(pts[1]):.2f} at fair {10 ** pts[0][np.nanargmin(pts[1])]:,.0f}; floor {floor:.2f}, ceiling {a.ceiling:.2f}")
    print(f"S-curve: half-way {10 ** lm:,.0f}, steepness {g:.2f}; buys {cur['bought']:.2f}% of the mesos")
    for lo_, hi_ in FB.RANGES:
        k = (d.x >= lo_) & (d.x < hi_)
        if k.sum():
            print(f"   fair {10 ** lo_:>11,.0f}-{10 ** hi_:<11,.0f} {int(k.sum()):6,} lots: bid {FB.S((lo_ + hi_) / 2, floor, a.ceiling, lm, g):.2f} x fair, "
                  f"buys {100 * d.w[k & (d.r <= bid)].sum() / d.w[k].sum():.2f}% of its mesos")
    if a.chart:
        chart(a.chart, d, pts, cur, "Equipment: price ÷ fair against fair, sales and the cheapest quarter of offers below fair"
              + ("" if a.all else " (copies priced from 3+ identical sales)"))
        print("chart:", a.chart)


if __name__ == "__main__":
    main()
