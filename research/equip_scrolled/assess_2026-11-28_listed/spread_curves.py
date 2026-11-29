"""The spread rule's refitted 2% curves (agree_score_sd.json) on one chart per formula, the live curve in each for reference,
and the +10 attack Work Gloves' bid under each (now, with the 26,999,999 copy unsold; 9 days after its last sale)."""
import json, math, sys, importlib.util
from datetime import datetime
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket"]
import scurve_cap_fit as CF
H = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed"
spec = importlib.util.spec_from_file_location("agree", f"{H}/agree.py"); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
sc = json.load(open(f"{H}/agree_score.json")); sc.update(json.load(open(f"{H}/agree_score_sd.json")))
T = lambda s: datetime.fromisoformat(s).timestamp() * 1000
WG = [(33_000_000, T("2026-11-15T18:15:00")), (28_499_999, T("2026-11-24T01:53:00")), (26_499_999, T("2026-11-25T08:33:00")),
      (26_400_000, T("2026-11-25T23:31:00")), (29_999_999, T("2026-11-25T23:50:00"))]
def wg_bid(m, h, a, c, now, stood):
    P = np.array([p for p, _ in WG], float); W = 0.5 ** (np.maximum(0.0, now - np.array([t for _, t in WG])) / (h * A.D_))
    x = A.parts(P, W, stood); b = float(A.base(m, a, *x[1:]))
    return min(0.95, float(CF.bid(math.log10(b), c))) * b, x
FORMS = [("sd1", "× (1 − spread)"), ("sd0.5", "× (1 − half spread)"), ("logsd1", "× e^(−log spread)")]
CELLS = [(3, 1), (3, 2), (4, 1), (4, 2)]
rows = [("now", "Live", 4, 2)] + [(m, lab, h, a) for m, lab in FORMS for h, a in CELLS]
for m, lab, h, a in rows:
    r = sc[f"{m}_h{h}_a{a:.1f}"]; c = r["curve"]
    now, _ = wg_bid(m, h, a, c, T("2026-11-28T08:17:00"), 26_999_999)
    later, x = wg_bid(m, h, a, c, T("2026-12-04T23:50:00"), None)
    r1, r15 = r["1.0"], r["1.5"]
    bad = ", ".join(b[0] for b in r1["bad"]) or "0"
    print(f"| {lab} | {h} d | N+{a} | {r1['buys']} | +{r1['gain'] / 1e6:.2f}M | {len(r1['bad'])}{' (' + bad + ')' if r1['bad'] else ''} | "
          f"{r15['losing']} ({r15['lost'] / 1e6:.2f}M) / {r15['unsold']} ({r15['unsold_paid'] / 1e6:.2f}M) | {now / 1e6:.1f}M | {later / 1e6:.1f}M | "
          f"{'✓' if r['Titan'][0] else '✗'} {r['Titan'][1]:,} | {'✓' if r['Brown Sonata'][0] else '✗'} {r['Brown Sonata'][1]:,} | {r['ours']['bought']}, +{r['ours']['profit'] / 1e6:.2f}M |")
print("WG spread (h3):", round(wg_bid("sd1", 3, 1, sc["sd1_h3_a1.0"]["curve"], T("2026-12-04T23:50:00"), None)[1][6], 3))
# the chart: one panel per formula, its four cells, the live curve dashed gray in each
COL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
xs = np.linspace(math.log10(3e4), math.log10(3e7), 400)
fig, axs = plt.subplots(1, 3, figsize=(16, 5.6), sharey=True, facecolor="#fcfcfb")
live = sc["now_h4_a2.0"]["curve"]
for ax, (m, lab) in zip(axs, FORMS):
    ax.set_facecolor("#fcfcfb")
    ax.plot(10 ** xs, CF.bid(xs, live), color="#8a8984", lw=2, ls="--", label="Live (4 d, N+2, no spread)")
    for (h, a), col in zip(CELLS, COL):
        pick = (m, h, a) == ("sd1", 3, 1)
        ax.plot(10 ** xs, CF.bid(xs, sc[f"{m}_h{h}_a{a:.1f}"]["curve"]), color=col, lw=3.5 if pick else 2,
                label=f"{h} d, N+{a}" + ("  (pick)" if pick else ""))
    ax.set_xscale("log"); ax.set_ylim(0, 0.85); ax.set_xlim(3e4, 3e7)
    ax.set_xticks([3e4, 1e5, 3e5, 1e6, 3e6, 1e7, 3e7]); ax.set_xticklabels(["30k", "100k", "300k", "1M", "3M", "10M", "30M"])
    ax.grid(True, color="#e6e5e1", lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#c3c2b7")
    ax.tick_params(colors="#52514e", labelsize=10)
    ax.set_title(f"base {lab}", color="#0b0b0b", fontsize=12, loc="left")
    ax.set_xlabel("Base (mesos, log scale)", color="#52514e")
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", labelcolor="#0b0b0b")
axs[0].set_ylabel("Bid ÷ base", color="#52514e")
fig.suptitle("Refitted 2% buy curves with the sales' spread in the base", color="#0b0b0b", fontsize=14, x=0.01, ha="left")
fig.tight_layout()
fig.savefig(f"{H}/scurve_spread.png", dpi=140, facecolor="#fcfcfb")
