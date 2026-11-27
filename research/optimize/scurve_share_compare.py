"""The buy S-curves refitted at 1% and at 2% of the mesos (owner, 2026-11-27: "refit it based on 1% which i think it is
right now AND 2%. i feel like we have more mesos than inventory and im not sure if we are too selective"): the Deviation
tab's two kinds (fit_bid_scurve.py's data and fit) and equipment (fit_equip_scurve.py's), each with the live floor and
ceiling, against the live curves; what each would buy a day (offers only: what the scrapers saw listed); one chart.

    .venv-research/bin/python research/optimize/scurve_share_compare.py --part dev   --cache DIR   (~ the deviation load)
    .venv-research/bin/python research/optimize/scurve_share_compare.py --part equip --cache DIR --state LEAN/state.db
    .venv-research/bin/python research/optimize/scurve_share_compare.py --chart out.png --cache DIR
Each part writes DIR/<part>.pkl (its fits, points and a sample of its lots); the chart reads them.
"""
import argparse
import os
import pickle
import sqlite3
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "equip_scrolled"), REPO]
import fit_bid_scurve as FB  # noqa: E402
import buy_rule  # noqa: E402
import equip_feed as EF  # noqa: E402

SHARES = (0.01, 0.02)
DAY_MS = 86400e3


def kinds_live():
    """{kind: (floor, ceiling, half-way, steepness, fit-from fair, buy-from fair)}: today's live curves and minimums."""
    (sl, sm, sg), (nl, nm, ng) = buy_rule.S_CURVE[True], buy_rule.S_CURVE[False]
    c = EF.CURVE
    return {"stackable": (sl, buy_rule.S_CEILING, sm, sg, FB.MIN_FAIR["stackable"], buy_rule.STACK_MIN_FAIR),
            "non-stackable": (nl, buy_rule.S_CEILING, nm, ng, FB.MIN_FAIR["non-stackable"], 40_000),
            "equipment": (c["lo"], c["hi"], c["mid"], c["g"], EF.MIN_FAIR, EF.MIN_FAIR)}


def study(kind, x, r, w, offer, days, rng, shares=SHARES, floor=None):
    """The fits at each share (the live ceiling; the live floor, or floor), the points, and what each curve buys (the
    live one on its own floor)."""
    lo0, hi, mid, g, fit_from, buy_from = kinds_live()[kind]
    lo = lo0 if floor is None else floor
    fitm = x >= np.log10(fit_from)
    buym = offer & (x >= np.log10(buy_from))
    out = {"kind": kind, "floor": lo, "ceiling": hi, "days": days, "curves": {}}
    curves = {"live": (lo0, np.log10(mid), g)}
    for s in shares:
        FB.SHARE = s
        lm, gg, _ = FB.fit(x[fitm], r[fitm], w[fitm], lo, hi)
        curves[f"{s * 100:g}%"] = (lo, lm, gg)
    for name, (lo, lm, gg) in curves.items():
        bid = FB.S(x, lo, hi, lm, gg)
        k = buym & (r <= bid)
        out["curves"][name] = {"floor": lo, "half_way": 10 ** lm, "steepness": gg,
                               "bought_pct": 100 * w[fitm & (r <= bid)].sum() / w[fitm].sum(),
                               "offers_day": k.sum() / days, "spend_day": (w[k] * r[k]).sum() / days,
                               "gain_day": (w[k] * (1 - r[k])).sum() / days,
                               "at": {v: float(FB.S(np.log10(v), lo, hi, lm, gg)) for v in (1e4, 3e4, 1e5, 3e5, 1e6, 3e6, 1e7)}}
    out["points"] = {}
    import pandas as pd
    d = pd.DataFrame({"x": x, "r": r, "w": w, "key": KEYS})
    for s in shares:
        FB.SHARE = s
        G, Q, _, a, b = FB.points(d, rng, boot=30)
        out["points"][f"{s * 100:g}%"] = (G, Q, a, b)
    i = rng.choice(len(x), min(len(x), 12000), replace=False, p=w / w.sum())   # (a sample for the chart, by mesos)
    out["sample"] = (x[i], r[i])
    return out


KEYS = None


def replay(d, k):
    """The Deviation tab's offers under each curve's bid, as buys (every unit), judged by the item's next 5 sales after
    the offer (each unit at 0.98 x their middle): per curve the buys and mesos a day, the gain, the losing buys and the
    buys with no later sale. Offers of the snapshot's last 2 days are left out (no time to see a sale)."""
    hi = k["ceiling"]
    sales = d[d.src == "sale"].sort_values("t")
    by = {key: (g.t.values, 10 ** g.lp.values) for key, g in sales.groupby("key")}
    t_end = d.attrs.get("t_end", d.t.max())
    off = d[(d.src == "offer") & (d.x >= np.log10(kinds_live()[k["kind"]][5])) & (d.t <= t_end - 2)]
    days = float(off.t.max() - off.t.min())
    later = np.full(len(off), np.nan)
    for j, (key, t) in enumerate(zip(off.key.values, off.t.values)):
        T, P = by.get(key, ((), ()))
        i = np.searchsorted(T, t, "right")
        if i < len(T):
            later[j] = np.median(P[i:i + 5])
    price, units = 10 ** off.lp.values, off.units.values
    for c in k["curves"].values():
        m = off.r.values <= FB.S(off.x.values, c.get("floor", k["floor"]), c.get("ceiling", hi), np.log10(c["half_way"]), c["steepness"])
        j = m & np.isfinite(later)
        g = (units * (0.98 * later - price))[j]
        c["replay"] = {"days": days, "buys_day": m.sum() / days, "spend_day": (units * price)[m].sum() / days,
                       "gain": g.sum(), "lost": int((g < 0).sum()), "lost_mesos": -g[g < 0].sum(),
                       "no_sale": int((m & ~np.isfinite(later)).sum()), "judged": int(j.sum())}


def part_dev(cache, shares=SHARES, floors=None):
    global KEYS
    import pandas as pd
    lots = os.path.join(cache, "dev_lots.pkl")   # (the loaded lots: another share needs no load, which takes ~4 GB)
    if os.path.exists(lots):
        base = pd.read_pickle(lots)
    else:
        os.cpu_count = lambda: 2   # (fit_bid_scurve.load's pool: 2 processes, not 8, beside three game displays)
        base = FB.load(sqlite3.connect(FB.mm_paths.ro_uri(), uri=True))
        base.to_pickle(lots)
    days = float(base.t.max() - base.t.min())   # (Julian days)
    print(f"deviations: {base.key.nunique()} items, {(base.src == 'sale').sum():,} sales + {(base.src == 'offer').sum():,} offers, {days:.1f} days", flush=True)
    rng = np.random.default_rng(7)
    res = []
    for kind, d in (("stackable", base[base.stk]), ("non-stackable", base[~base.stk])):
        KEYS = d.key.values
        res.append(study(kind, d.x.values, d.r.values, d.w.values, (d.src == "offer").values, days, rng, shares,
                         (floors or {}).get(kind)))
        d.attrs["t_end"] = base.attrs["t_end"]
        replay(d, res[-1])
    pickle.dump(res, open(os.path.join(cache, "dev.pkl"), "wb"))


def part_equip(cache, state, shares=SHARES, floor=None):
    """Equipment from a lean refresh state (research/lean: the live table's model, fair as known at each sale and listing;
    model.run on central.db needs more memory than this PC has beside three game displays): every sale and the cheapest
    quarter of each item's copies listed below fair, priced from 3+ identical sales (fit_equip_scurve.lots' data)."""
    global KEYS
    import pandas as pd
    st = sqlite3.connect(f"file:{state}?mode=ro", uri=True)
    q = "SELECT item, t, price, fair FROM {} WHERE fair IS NOT NULL AND ns >= 3"
    s = pd.DataFrame(st.execute(q.format("e_sale")).fetchall(), columns=["key", "t", "p", "x"]).assign(sale=True)
    c = pd.DataFrame(st.execute(q.format("e_copy")).fetchall(), columns=["key", "t", "p", "x"]).assign(sale=False)
    d = pd.concat([s, c], ignore_index=True)
    d["r"] = d.p / 10 ** d.x
    d["w"] = 10 ** d.x
    off = d[~d.sale & (d.r < 1)]
    keep = off.groupby("key", group_keys=False).apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * FB.OFFER_SHARE))), "r"))
    d = pd.concat([d[d.sale], keep]).reset_index(drop=True)
    days = (c.t.max() - c.t.min()) / DAY_MS   # (the listings' span: the offers that could have been bought)
    print(f"equipment: {int(d.sale.sum()):,} sales + {int((~d.sale).sum()):,} offers, {days:.1f} days of listings", flush=True)
    KEYS = d.key.values
    res = [study("equipment", d.x.values, d.r.values, d.w.values, (~d.sale).values, days, np.random.default_rng(7), shares, floor)]
    pickle.dump(res, open(os.path.join(cache, "equip.pkl"), "wb"))


def report(res):
    for k in res:
        print(f"\n== {k['kind']} (floor {k['floor']:.2f}, ceiling {k['ceiling']:.2f}; {k['days']:.1f} days)")
        print("   curve floor  half-way    steep | mesos bought | bid/fair at 10k 30k 100k 300k 1m 3m 10m | offers/day  spend/day  gain at fair/day")
        for name, c in k["curves"].items():
            print(f"   {name:5s} {c.get('floor', k['floor']):.2f} {c['half_way']:>10,.0f} {c['steepness']:5.2f} | {c['bought_pct']:5.2f}% | "
                  + " ".join(f"{v:.2f}" for v in c["at"].values())
                  + f" | {c['offers_day']:7.1f} {c['spend_day'] / 1e6:8.2f}M {c['gain_day'] / 1e6:8.2f}M")
        if "replay" in next(iter(k["curves"].values())):
            print("   replay (offers under the bid bought, judged by the next 5 sales): buys/day  spend/day | judged  losing (mesos)  gain  gain/day | no later sale")
            for name, c in k["curves"].items():
                p_ = c["replay"]
                print(f"   {name:5s} {p_['buys_day']:7.1f} {p_['spend_day'] / 1e6:8.2f}M | {p_['judged']:5d} {p_['lost']:4d} ({p_['lost_mesos'] / 1e6:5.2f}M)"
                      f" {p_['gain'] / 1e6:+7.2f}M {p_['gain'] / p_['days'] / 1e6:+6.2f}M | {p_['no_sale']}")


def chart(path, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, PercentFormatter
    ink, muted, grid, surf = "#1f1f1e", "#6b6b68", "#e6e6e3", "#fcfcfb"
    col = {"live": "#6b6b68", "1%": "#2a78d6", "1.5%": "#d4a017", "2%": "#c0392b", "2.5%": "#1a9e77", "3%": "#eb6834", "4%": "#7b4fb3", "5%": "#1a9e77"}
    fig, axes = plt.subplots(len(res), 1, figsize=(13, 6.4 * len(res)), dpi=150, facecolor=surf, squeeze=False)
    for ax, k in zip(axes[:, 0], res):
        sx, sr = k["sample"]
        ax.scatter(10 ** sx, sr, s=3, color="#9aa7b3", alpha=0.18, lw=0, label="lots (sample, by mesos)")
        for s, (G, Q, a, b) in k["points"].items():
            c = col[s]
            ax.vlines(10 ** G, a, b, color=c, alpha=0.18, lw=2)
            ax.plot(10 ** G, Q, "o", ms=3.8, color=c, mec=surf, mew=0.6, alpha=0.85, label=f"mesos-weighted cheapest {s} points")
        X = np.linspace(sx.min() - 0.1, sx.max() + 0.1, 500)
        for name, c in k["curves"].items():
            ax.plot(10 ** X, FB.S(X, c.get("floor", k["floor"]), k["ceiling"], np.log10(c["half_way"]), c["steepness"]), color=col[name],
                    lw=2.6 if name != "live" else 1.8, ls="-" if name != "live" else "--",
                    label=f"{name} curve: floor {c.get('floor', k['floor']):.2f}, half-way {c['half_way'] / 1e3:,.0f}k, steep {c['steepness']:.2f}; "
                          f"{c['offers_day']:.0f} buys/day, {c['spend_day'] / 1e6:.1f}M/day")
        lo_buy = kinds_live()[k["kind"]][5]
        ax.set_xscale("log"); ax.set_ylim(0, 1.05)
        ax.axvspan(ax.get_xlim()[0], lo_buy, color="#000000", alpha=0.05, lw=0)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e2: "100", 1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1m", 1e7: "10m", 1e8: "100m"}.get(v, "")))
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.set_xlabel("Fair price (log scale; shaded: under the buy minimum)", color=muted)
        ax.set_ylabel("Price ÷ fair", color=muted)
        ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, labelcolor=ink, fontsize=8.5, markerscale=2)
        ax.set_title(f"{k['kind'].capitalize()}: floor {k['floor']:.2f}, ceiling {k['ceiling']:.2f}, fitted on fair "
                     f"{kinds_live()[k['kind']][4]:,.0f}+", loc="left", color=ink, fontsize=12.5)
    fig.suptitle("Buy S-curves refitted on the mesos-weighted cheapest share (dots: that share's points by fair, bars 16-84%)",
                 x=0.01, ha="left", color=ink, fontsize=13.5)
    fig.savefig(path, facecolor=surf, bbox_inches="tight")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--part", choices=("dev", "equip"))
    ap.add_argument("--cache", required=True)
    ap.add_argument("--state", help="--part equip: a lean refresh state.db (research/lean/refresh.py --state)")
    ap.add_argument("--shares", default="0.01,0.02", help="the shares to fit")
    ap.add_argument("--floor", type=float, help="--part equip: fit on this floor, not the live one")
    ap.add_argument("--floor-stackable", type=float, help="--part dev: the stackables' floor (default: the live one)")
    ap.add_argument("--floor-nonstackable", type=float, help="--part dev: the non-stackables' floor (default: the live one)")
    ap.add_argument("--chart")
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    if a.part == "dev":
        part_dev(a.cache, tuple(float(v) for v in a.shares.split(",")),
                 {"stackable": a.floor_stackable, "non-stackable": a.floor_nonstackable})
    elif a.part == "equip":
        part_equip(a.cache, a.state, tuple(float(v) for v in a.shares.split(",")), a.floor)
    res = [k for p in ("dev", "equip") if os.path.exists(os.path.join(a.cache, f"{p}.pkl"))
           for k in pickle.load(open(os.path.join(a.cache, f"{p}.pkl"), "rb"))]
    report(res)
    if a.chart:
        chart(a.chart, res)
        print("chart:", a.chart)


if __name__ == "__main__":
    main()
