import json, math, numpy as np
ALL = json.load(open("feat5.json")); R = [r for r in ALL if not r["live"]]; LIVE = [r for r in ALL if r["live"]]
for r in ALL:
    r["disc"] = math.log(r["fair"] / r["price"]); r["qv"] = r["q_sd"] if r["q_sd"] is not None else r["s_sd"]
    r["vol"] = max(r["qv"], r["s_sd"])
K = [r for r in R if not r["q_cut"]]; CUT = [r for r in R if r["q_cut"]]
base = lambda r: r["d_fair"] <= 0.75 and r["profit"] >= 60e3
W, U = sum(r["want"] for r in K), sum(1 - r["want"] for r in K); Wm = sum(r["price"] for r in K if r["want"]) / 1e6; Um = sum(r["price"] for r in K if not r["want"]) / 1e6
tmid = np.median([r["t"] for r in K])
def show(name, f, S=K, tot=None):
    b = [r for r in S if f(r)]; w = sum(r["want"] for r in b); u = len(b) - w; wm = sum(r["price"] for r in b if r["want"]) / 1e6; um = sum(r["price"] for r in b if not r["want"]) / 1e6
    tw, tu, twm, tum = tot or (W, U, Wm, Um)
    h = [np.mean([r["want"] for r in b if (r["t"] < tmid) == e] or [0]) for e in (True, False)]
    nx = [0.97 * r["next_sale"] - r["price"] for r in b if r["next_sale"]]
    print(f"{name:44s} want {w:4d} ({w/tw:4.0%}) not {u:4d} ({u/tu:4.0%}) prec {w/max(1,len(b)):.2f} | {wm:4.0f}M ({wm/twm:4.0%}) vs {um:4.0f}M ({um/tum:4.0%}) prec {wm/max(1,wm+um):.2f} | halves {h[0]:.2f} {h[1]:.2f} | lose {np.mean([x < 0 for x in nx]) if nx else 0:.2f}")
print(f"points with offers known: {len(K)}: want {W} ({Wm:.0f}M) not {U} ({Um:.0f}M)")
show("no chance only", lambda r: True)
show("1+2: cap 0.75, profit 60k", base)
show("1+2+3: + 30-day line 15% (dropped)", lambda r: base(r) and (r["U30d1.25"] + 1) / (r["N30d"] + 1) <= 0.15)
for k in (0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5):
    show(f"1+2 + discount >= {k} x volatility", lambda r, k=k: base(r) and r["disc"] >= k * r["vol"])
print("-- with N in it")
for A in (0.5, 1.0, 2.0): show(f"  k 1.25, volatility x (1 + {A}/n sales)", lambda r, A=A: base(r) and r["disc"] >= 1.25 * r["vol"] * (1 + A / r["n"]))
for Q in (3, 10): show(f"  k 1.25, volatility x (1 + {Q}/quote N)", lambda r, Q=Q: base(r) and r["disc"] >= 1.25 * r["vol"] * (1 + Q / max(r["qN"], 0.5)))
show("  k 1.25, and 3+ sales", lambda r: base(r) and r["disc"] >= 1.25 * r["vol"] and r["n"] >= 3)
print("-- which volatility")
show("  k 1.25 on quote volatility alone", lambda r: base(r) and r["disc"] >= 1.25 * r["qv"])
show("  k 1.25 on sales volatility alone", lambda r: base(r) and r["disc"] >= 1.25 * r["s_sd"])
show("  k 1.5 on the mean of the two", lambda r: base(r) and r["disc"] >= 1.5 * (r["qv"] + r["s_sd"]) / 2)
print("-- with the fair in it (dear items need fewer sigmas)")
for c in (0.1, 0.2): show(f"  disc >= 1.25 x vol - {c} x ln(fair/400k)", lambda r, c=c: base(r) and r["disc"] >= 1.25 * r["vol"] - c * math.log(r["fair"] / 4e5))
print("-- without the cap or the profit floor")
show("  cap 0.80, profit 40k, k 1.25", lambda r: r["disc"] >= 1.25 * r["vol"])
show("  cap 0.75, profit 40k, k 1.25", lambda r: r["d_fair"] <= 0.75 and r["disc"] >= 1.25 * r["vol"])
print("-- the 503 points whose earlier offers are cut off (sales volatility only)")
tc = (sum(r["want"] for r in CUT), sum(1 - r["want"] for r in CUT), sum(r["price"] for r in CUT if r["want"]) / 1e6, sum(r["price"] for r in CUT if not r["want"]) / 1e6)
show("  1+2", base, CUT, tc); show("  1+2 + k 1.25", lambda r: base(r) and r["disc"] >= 1.25 * r["vol"], CUT, tc)
pick = lambda r: base(r) and r["disc"] >= 1.25 * r["vol"]
print("today's 2,593 live buys kept if the rule replaced today's:", sum(1 for r in LIVE if pick(r)), "| by 1+2 alone:", sum(1 for r in LIVE if base(r)))
import statistics
print("volatility: median", round(statistics.median(r["vol"] for r in K), 2), "fifths", [round(float(x), 2) for x in np.quantile([r["vol"] for r in K], [.2, .4, .6, .8])])
