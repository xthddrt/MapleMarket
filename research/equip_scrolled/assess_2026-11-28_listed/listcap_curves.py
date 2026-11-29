"""The curves of listcap.py: bid / base = min(S, 1) with the cap on our list price, per base formula; the live curve
(cap 0.80 on the base) dashed in each. The 0.80 x list cap is per copy, so it isn't on this chart."""
import json, math, sys
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize"]
import fit_bid_scurve as FB
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
sc = json.load(open(f"{H}/listcap_score.json"))
S = lambda xs, c: FB.S(xs, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"])
COL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
CELLS = [(3, 1), (3, 2), (4, 1), (4, 2)]
xs = np.linspace(math.log10(3e4), math.log10(3e7), 400)
fig, axs = plt.subplots(1, 2, figsize=(14, 5.8), sharey=True, facecolor="#fcfcfb")
live = sc["now_h4_a2_base"]["curve"]
for ax, (m, lab) in zip(axs, [("now", "today's base: min(value, cheapest unsold) × N/(N+a)"), ("sd1", "spread base: the same × (1 − spread)")]):
    ax.set_facecolor("#fcfcfb")
    ax.plot(10 ** xs, np.minimum(S(xs, live), 0.8), color="#8a8984", lw=2, ls="--", label="Live: 4 d, N+2, cap 0.80 on base")
    for (h, a), col in zip(CELLS, COL):
        k = f"{m}_h{h}_a{a}_list"
        ax.plot(10 ** xs, np.minimum(S(xs, sc[k]["curve"]), 1.0), color=col, lw=2, label=f"{h} d, N+{a}, cap 0.80 on list")
    ax.set_xscale("log"); ax.set_ylim(0, 1.05); ax.set_xlim(3e4, 3e7)
    ax.set_xticks([3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7]); ax.set_xticklabels(["30k", "100k", "300k", "1M", "3M", "10M", "30M"])
    ax.axhline(0.8, color="#c3c2b7", lw=1)
    ax.grid(True, color="#e6e5e1", lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#c3c2b7")
    ax.tick_params(colors="#52514e", labelsize=10)
    ax.set_title(lab, color="#0b0b0b", fontsize=11.5, loc="left")
    ax.set_xlabel("Base (mesos, log scale)", color="#52514e")
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor="#0b0b0b")
axs[0].set_ylabel("Bid ÷ base (before the 0.80 × our list price cap)", color="#52514e")
fig.suptitle("Refitted 2% buy curves with the 0.80 cap moved onto our list price", color="#0b0b0b", fontsize=14, x=0.01, ha="left")
fig.tight_layout(); fig.savefig(f"{H}/scurve_listcap.png", dpi=140, facecolor="#fcfcfb")
