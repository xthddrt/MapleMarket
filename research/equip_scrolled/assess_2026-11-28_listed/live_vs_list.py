"""Live (value base) vs list-fair base, both 4 d, N+2, each with its refitted curve (onegraph_score.json): how far the base
moves on every replay offer, and the bids on every copy either rule buys."""
import json, math, pickle, sqlite3, importlib.util
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("og", f"{H}/onegraph.py"); O = importlib.util.module_from_spec(spec); spec.loader.exec_module(O)
sc = json.load(open(f"{H}/onegraph_score.json"))
cv, cl = sc["value_h4_a2"]["curve"], sc["list_h4_a2"]["curve"]
D = pickle.load(open(f"{O.A.S}/agree/pass_h4.pkl", "rb"))
ratio, base_v = [], []
by = {}
for z in D["rows"]:
    v, N, *_, sd, sdl = z["x"]
    if v < 60_000: continue
    bv, bl = O.base("value", 2, v, N, sd, z["sell"], z["sv"]), O.base("list", 2, v, N, sd, z["sell"], z["sv"])
    if bv > 0 and bl > 0:
        ratio.append(bl / bv); base_v.append(bv)
    by[(O.names.get(z["copy"][0], "?"), round(z["p"]), round(z["t"]))] = (z, bv, bl)
ratio = np.array(ratio)
key = lambda b: (b[0], b[1], b[2])
live = {key(b) for b in sc["value_h4_a2"]["1.0"]["bought"]}; lst = {key(b) for b in sc["list_h4_a2"]["1.0"]["bought"]}
NET = O.NET
fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 6.2), facecolor="#fcfcfb", gridspec_kw={"width_ratios": [1, 1.25]})
for ax in (a1, a2):
    ax.set_facecolor("#fcfcfb"); ax.grid(True, color="#e6e5e1", lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#c3c2b7")
    ax.tick_params(colors="#52514e", labelsize=10)
bins = np.linspace(0, 1.6, 65)
a1.hist(np.clip(ratio, 0, 1.6), bins=bins, color="#2a78d6", edgecolor="#fcfcfb", lw=0.6)
med = float(np.median(ratio))
a1.axvline(1.0, color="#52514e", lw=1, ls=":"); a1.axvline(med, color="#eb6834", lw=2)
a1.text(med - 0.02, a1.get_ylim()[1] * 0.92, f"median {med:.2f}", color="#0b0b0b", ha="right", fontsize=10)
a1.set_title("Base: list fair ÷ live's value, every offer (value 60k+)", color="#0b0b0b", fontsize=12, loc="left")
a1.set_xlabel("List-fair base ÷ live base   (under 1: list fair is lower)", color="#52514e"); a1.set_ylabel("Offers", color="#52514e")
pts = {"Both buy": [], "Live only": [], "List fair only": []}
for k in live | lst:
    z, bv, bl = by[k]
    lab = "Both buy" if k in live and k in lst else ("Live only" if k in live else "List fair only")
    pts[lab].append((O.bid(bv, cv) / z["p"], O.bid(bl, cl) / z["p"], k, z))
col = {"Both buy": "#c3c2b7", "Live only": "#eb6834", "List fair only": "#2a78d6"}
for lab, P in pts.items():
    if P:
        a2.scatter([p[0] for p in P], [p[1] for p in P], s=60 if lab != "Both buy" else 34, color=col[lab], edgecolor="#fcfcfb", lw=1, zorder=3, label=f"{lab} ({len(P)})")
    for x, y, k, z in P:
        if lab != "Both buy":
            g = "no later sale" if z["R"] is None else f"{NET * z['R'] - z['p']:+,.0f}"
            a2.annotate(f"{k[0]} {k[1]:,} ({g})", (x, y), textcoords="offset points", xytext=(6, -3 if lab == "Live only" else 4), fontsize=8.5, color="#0b0b0b")
a2.set_xscale("log"); a2.set_yscale("log")
lim = (0.6, 60); a2.set_xlim(*lim); a2.set_ylim(*lim)
a2.plot(lim, lim, color="#8a8984", lw=1, ls="--")
a2.axvline(1, color="#52514e", lw=1, ls=":"); a2.axhline(1, color="#52514e", lw=1, ls=":")
a2.set_xticks([1, 2, 5, 10, 20, 50]); a2.set_xticklabels(["1", "2", "5", "10", "20", "50"]); a2.set_yticks([1, 2, 5, 10, 20, 50]); a2.set_yticklabels(["1", "2", "5", "10", "20", "50"])
a2.set_title("Copies either rule buys: bid ÷ price under each", color="#0b0b0b", fontsize=12, loc="left")
a2.set_xlabel("Live: bid ÷ price   (1 or more = buys)", color="#52514e"); a2.set_ylabel("List fair: bid ÷ price", color="#52514e")
a2.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor="#0b0b0b")
fig.suptitle("Live (value base) vs list-fair base, both 4 days, N+2", color="#0b0b0b", fontsize=14, x=0.01, ha="left")
fig.tight_layout(); fig.savefig(f"{H}/live_vs_list.png", dpi=140, facecolor="#fcfcfb")
print("ratio percentiles 10/25/50/75/90:", np.round(np.percentile(ratio, [10, 25, 50, 75, 90]), 2), "| share under 0.95:", round(float((ratio < 0.95).mean()), 2), "over 1.05:", round(float((ratio > 1.05).mean()), 2))
for lab in ("Live only", "List fair only"):
    for x, y, k, z in pts[lab]:
        print(lab, k[0], f"{k[1]:,}", "value", f"{z['x'][0]:,.0f}", "list fair", f"{z['sell']:,.0f}", "unsold", z["sv"], "N", round(z["x"][1], 1),
              "bid live/list", f"{O.bid(by[k][1], cv):,.0f} / {O.bid(by[k][2], cl):,.0f}", "result", "no later sale" if z["R"] is None else f"{NET * z['R'] - z['p']:+,.0f}")
