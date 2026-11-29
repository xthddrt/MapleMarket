"""The one graph for each kind: price / fair against fair, the sales and cheap offers (a sample by mesos), the mesos-weighted
cheapest 2% at each fair (fit_bid_scurve.points), the buy curve capped at 0.80, the buy minimum shaded.
  Scrolls (stackable) and NX (non-stackable): the live curves (buy_rule.s_share) on the Deviation tab's lots.
  Equipment: the proposed rule (onegraph.py "list", 4 d, N+2): fair = base = min(our list fair, cheapest unsold) x N/(N+2),
  its refitted curve; the live rule's curve (on its value-based base) dashed for reference.
    python three_graphs.py <out.png>   (the scroll / NX lots cached at <S>/dev_lots.pkl: the first load takes ~4 GB)"""
import json, math, os, pickle, sqlite3, sys, importlib.util
import numpy as np, pandas as pd
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("og", f"{H}/onegraph.py"); O = importlib.util.module_from_spec(spec); spec.loader.exec_module(O)
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket/research/fairprice/work_v3", "/home/bob/MapleMarket"]
import fit_bid_scurve as FB, buy_rule as BR, equip_feed as EF
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter
CACHE = f"{O.A.S}/dev_lots.pkl"
if os.path.exists(CACHE):
    dev = pd.read_pickle(CACHE)
else:
    import mm_paths
    os.cpu_count = lambda: 2
    dev = FB.load(sqlite3.connect(mm_paths.ro_uri(), uri=True)); dev.to_pickle(CACHE)
FB.SHARE = 0.02
# equipment lots on the proposed base, as onegraph.run fits them
D = pickle.load(open(f"{O.A.S}/agree/pass_h4.pkl", "rb"))
L = pd.DataFrame(D["lots"], columns=O.A.LOT_COLS)
ref = np.where(L.sv.notna(), np.minimum(L.sell.astype(float), L.sv.astype(float).fillna(np.inf)), L.sell.astype(float))
L["base"] = ref * L.N / (L.N + 2)
d = L[(L.base > 0) & (L.sale | (L.p < L.base))].copy(); d["r"], d["w"] = d.p / d.base, d.base
off = d[~d.sale]
keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
eq = pd.concat([d[d.sale], keep]); eq = eq[(eq.F >= EF.MIN_FAIR) & np.isfinite(eq.base)].copy(); eq["x"] = np.log10(eq.base)
sc = json.load(open(f"{H}/onegraph_score.json"))
cap_c = lambda c: (lambda X: np.minimum(FB.S(X, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"]), 0.80))
s_live = lambda stk: (lambda X: np.array([BR.s_share(stk, 10 ** v) for v in X]))
sl, sm, sg = BR.S_CURVE[True]; nl, nm, ng = BR.S_CURVE[False]; ce = sc["list_h4_a2"]["curve"]
PANELS = [("Scrolls (stackable), live", dev[dev.stk], [(s_live(True), f"live: floor {sl:g}, top {BR.S_TOP[True]:g}, half-way {sm / 1e3:,.1f}k, steep {sg:g}", "#2a78d6", "-")], BR.STACK_MIN_FAIR, "Fair"),
          ("NX (non-stackable), live", dev[~dev.stk], [(s_live(False), f"live: floor {nl:g}, top {BR.S_TOP[False]:g}, half-way {nm / 1e3:,.0f}k, steep {ng:g}", "#2a78d6", "-")], 40_000, "Fair"),
          ("Equipment, proposed: fair = min(our list fair, cheapest unsold) × N ÷ (N + 2), 4-day half-life", eq,
           [(cap_c(ce), f"proposed, refitted: floor {ce['floor']:.2f}, top {ce['ceiling']:.2f}, half-way {ce['half_way'] / 1e3:,.0f}k, steep {ce['steepness']:.2f}", "#2a78d6", "-"),
            (cap_c(sc["value_h4_a2"]["curve"]), "live curve (on its value-based base, for reference)", "#8a8984", "--")], None, "Base (expected: our list fair × chance it sells)")]
ink, muted, grid, surf = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"
fig, axes = plt.subplots(3, 1, figsize=(12.5, 17), dpi=140, facecolor=surf)
rng = np.random.default_rng(7)
for ax, (title, dd, curves, buy_from, xlab) in zip(axes, PANELS):
    dd = dd.sort_values("x")
    x, r, w = dd.x.values, dd.r.values, dd.w.values
    i = rng.choice(len(x), min(len(x), 12000), replace=False, p=w / w.sum())
    ax.set_facecolor(surf)
    ax.scatter(10 ** x[i], r[i], s=3, color="#9aa7b3", alpha=0.2, lw=0, label="sales and cheap offers (a sample, by mesos)")
    G, Q, *_ = FB.points(dd, np.random.default_rng(7), boot=0)
    ax.plot(10 ** G, Q, "o", ms=4, color="#eb6834", mec=surf, mew=0.6, label="the mesos-weighted cheapest 2% at each fair")
    X = np.linspace(x.min() - 0.1, x.max() + 0.1, 600)
    for f, lab, col, ls in curves:
        ax.plot(10 ** X, f(X), color=col, ls=ls, lw=2.6 if ls == "-" else 1.8, label=lab)
    ax.axhline(0.8, color=ink, lw=0.8, ls=":")
    ax.set_xscale("log"); ax.set_ylim(0, 1.05)
    ax.set_xlim(*((10 ** (x.min() - 0.1), 10 ** (x.max() + 0.1)) if buy_from else (5e3, 3e7)))   # (equipment: a few lots with a near-zero chance sit far left)
    ax.text(ax.get_xlim()[0] * 1.12, 0.815, "0.80 cap", color=muted, fontsize=9)
    if buy_from:
        ax.axvspan(ax.get_xlim()[0], buy_from, color="#000000", alpha=0.05, lw=0)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e2: "100", 1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1M", 1e7: "10M", 1e8: "100M"}.get(v, "")))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_ylabel("Price ÷ " + ("fair" if buy_from else "base"), color=muted)
    ax.set_xlabel(f"{xlab} (log scale" + ("; shaded: under the buy minimum)" if buy_from else "; buys need a value of 60k+)"), color=muted)
    ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
    for s_ in ax.spines.values(): s_.set_visible(False)
    ax.legend(loc="lower right", frameon=True, facecolor=surf, edgecolor=grid, labelcolor=ink, fontsize=8.8, markerscale=2)
    ax.set_title(title, loc="left", color=ink, fontsize=12.5)
fig.tight_layout(); fig.savefig(sys.argv[1], facecolor=surf, bbox_inches="tight")
print("saved", sys.argv[1], "| lots: scrolls", int(dev.stk.sum()), "NX", int((~dev.stk).sum()), "equipment", len(eq))
if len(sys.argv) > 2:   # all three on one x and y axis: each kind's 2% dots and curve in its own color; dotted under its buy minimum
    fig, ax = plt.subplots(figsize=(13, 7), dpi=140, facecolor=surf); ax.set_facecolor(surf)
    KIND = [("Scrolls (live)", PANELS[0][1], PANELS[0][2][0][0], BR.STACK_MIN_FAIR, "#2a78d6"),
            ("NX (live)", PANELS[1][1], PANELS[1][2][0][0], 40_000, "#eb6834"),
            ("Equipment (proposed: x = our list fair × N ÷ (N+2))", PANELS[2][1], PANELS[2][2][0][0], 1, "#1baf7a")]   # (equipment: its minimum is a value of 60k, not a base: no dotted part)
    for name, dd, f, buy_from, col in KIND:
        dd = dd.sort_values("x")
        G, Q, *_ = FB.points(dd, np.random.default_rng(7), boot=0)
        ax.plot(10 ** G, Q, "o", ms=4.5, color=col, mec=surf, mew=0.7, alpha=0.75)
        lo, hi = (dd.x.min(), dd.x.max()) if name[0] != "E" else (np.log10(5e3), dd.x.max())
        X = np.linspace(lo, hi, 600); bf = np.log10(buy_from)
        ax.plot(10 ** X[X < bf], f(X[X < bf]), color=col, lw=1.6, ls=":")
        ax.plot(10 ** X[X >= bf], f(X[X >= bf]), color=col, lw=2.8, label=f"{name}: curve, dots = cheapest 2%")
    ax.axhline(0.8, color=ink, lw=0.9, ls="--"); ax.text(1.2e3, 0.815, "0.80 cap (all three)", color=muted, fontsize=9.5)
    ax.set_xscale("log"); ax.set_ylim(0, 1.05); ax.set_xlim(1e3, 3e7)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {1e3: "1k", 1e4: "10k", 1e5: "100k", 1e6: "1M", 1e7: "10M"}.get(v, "")))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Fair (equipment: base = our list fair × chance it sells)   log scale; a dotted curve: under that kind's buy minimum", color=muted)
    ax.set_ylabel("Price ÷ fair: the bid at or under the curve", color=muted)
    ax.grid(True, color=grid, lw=0.8); ax.set_axisbelow(True); ax.tick_params(colors=muted, length=0)
    for s_ in ax.spines.values(): s_.set_visible(False)
    ax.legend(loc="lower right", frameon=True, facecolor=surf, edgecolor=grid, labelcolor=ink, fontsize=9.5)
    ax.set_title("Buy curves for scrolls, NX and equipment on one axis", loc="left", color=ink, fontsize=13)
    fig.tight_layout(); fig.savefig(sys.argv[2], facecolor=surf, bbox_inches="tight"); print("saved", sys.argv[2])
