"""The scrolls / NX style chart for the list-base rule (onegraph.py "list", 4 d, N+2): every replay offer at price / base
against base (base = min(our list fair, cheapest unsold) x N / (N + 2)), the refitted S and the 0.80 cap; the bought
ones marked; the live rule's curve (on its own, value-based base) dashed for reference."""
import json, math, pickle, sys, importlib.util
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("og", f"{H}/onegraph.py"); O = importlib.util.module_from_spec(spec); spec.loader.exec_module(O)
sc = json.load(open(f"{H}/onegraph_score.json"))
c, cl = sc["list_h4_a2"]["curve"], sc["value_h4_a2"]["curve"]
D = pickle.load(open(f"{O.A.S}/agree/pass_h4.pkl", "rb"))
xs, ys = [], []
for z in D["rows"]:
    v, N, *_, sd, sdl = z["x"]
    if v < 60_000: continue
    b = O.base("list", 2, v, N, sd, z["sell"], z["sv"])
    if b > 0: xs.append(b); ys.append(z["p"] / b)
xs, ys = np.array(xs), np.array(ys)
bx = np.array([b for *_, b, L, R in sc["list_h4_a2"]["1.0"]["bought"]], float)
by = np.array([p / b for _, p, _, b, L, R in sc["list_h4_a2"]["1.0"]["bought"]], float)
S = lambda x, c: np.minimum(O.CF.FB.S(x, c["floor"], c["ceiling"], np.log10(c["half_way"]), c["steepness"]), 0.8)
g = np.linspace(math.log10(2e4), math.log10(3e7), 400)
fig, ax = plt.subplots(figsize=(11, 6.2), facecolor="#fcfcfb"); ax.set_facecolor("#fcfcfb")
k = ys <= 1.2
ax.scatter(xs[k], ys[k], s=4, color="#c3c2b7", alpha=0.35, lw=0, label=f"Offers at 1.2 × base or under ({k.sum():,})")
ax.plot(10 ** g, S(g, c), color="#2a78d6", lw=2.5, label="Bid ÷ base: refitted 2% S, capped at 0.80")
ax.plot(10 ** g, S(g, cl), color="#8a8984", lw=1.8, ls="--", label="Live curve (on its value-based base)")
ax.axhline(0.8, color="#52514e", lw=1, ls=":")
ax.text(2.2e4, 0.815, "0.80 cap = never over 80% of what we expect to get", color="#52514e", fontsize=9.5)
ax.scatter(bx, by, s=42, color="#eb6834", edgecolor="#fcfcfb", lw=1.2, zorder=5, label=f"Bought ({len(bx)})")
ax.set_xscale("log"); ax.set_xlim(2e4, 3e7); ax.set_ylim(0, 1.2)
ax.set_xticks([3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7]); ax.set_xticklabels(["30k", "100k", "300k", "1M", "3M", "10M", "30M"])
ax.grid(True, color="#e6e5e1", lw=0.8); ax.set_axisbelow(True)
for s in ("top", "right"): ax.spines[s].set_visible(False)
for s in ("left", "bottom"): ax.spines[s].set_color("#c3c2b7")
ax.tick_params(colors="#52514e", labelsize=10)
ax.set_xlabel("Base = min(our list fair, cheapest unsold copy) × N ÷ (N + 2)   (mesos, log scale)", color="#52514e")
ax.set_ylabel("Price ÷ base", color="#52514e")
ax.set_title("Equipment on one graph, like scrolls and NX: base = what we expect to get", color="#0b0b0b", fontsize=13, loc="left")
ax.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor="#0b0b0b", bbox_to_anchor=(0, 0.95))
fig.tight_layout(); fig.savefig(f"{H}/onegraph_list.png", dpi=140, facecolor="#fcfcfb")
c0 = sc["list_h4_a2"]["curve"]
print("list h4 a2 share at 100k/300k/1m:", [round(float(S(math.log10(v), c0)), 2) for v in (1e5, 3e5, 1e6)])
for k_ in ("value_h4_a2", "list_h4_a2"):
    r = sc[k_]["1.0"]; pol = np.array(r["paid_over_list"]); cc = sc[k_]["curve"]
    at_cap = sum(1 for _, p, _, b, L, R in r["bought"] if float(S(math.log10(b), cc)) >= 0.7999)
    print(k_, "paid / our list: median %.2f max %.2f" % (np.median(pol), pol.max()), "| buys where the bid hit the 0.80 cap:", at_cap)
