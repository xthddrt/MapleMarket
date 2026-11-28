"""Each chance factor N / (N + a) with its own refitted 2% curve, its bids x 1, 1.5, 2: buys, gain, losing and never resold."""
import json, math, pickle, sys
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket"]
import scurve_cap_fit as CF
import equip_feed as EF
S = "/tmp/claude-1000/-home-bob-MapleMarket/0bce0e9c-bbec-430d-b53f-15173a8f06ba/scratchpad/eq"
R = pickle.load(open(f"{S}/replay2.pkl", "rb")); rows, days = R["rows"], R["days"]
rows = sorted(rows, key=lambda z: z["t"])
NET = 0.97 * 0.98
print(f"{'factor':10s} {'bids':>5s} {'buys':>5s} {'paid':>8s} {'gain':>9s} {'losing (lost)':>16s} {'never resold (paid)':>21s} {'gain per mesos':>14s}")
for a in ("0.5", "1", "2", "3", "4", "5", "6"):
    c = json.load(open(f"{S}/" + ("scurve_new.json" if a == "0.5" else f"scurve_a{a}.json")))["new"]
    A = float(a)
    for m in (1.0, 1.5, 2.0):
        seen, B = set(), []
        for x in rows:
            if x["copy"] in seen or x["F"] < EF.MIN_FAIR: continue
            base = (min(x["F"], x["stood"]) if x["stood"] is not None else x["F"]) * x["N"] / (x["N"] + A)
            if x["p"] <= min(0.95, m * float(CF.bid(math.log10(base), c))) * base:
                seen.add(x["copy"]); B.append(x)
        J = [z for z in B if z["R"] is not None]; g = [NET * z["R"] - z["p"] for z in J]
        paid = sum(z["p"] for z in B); U = [z for z in B if z["R"] is None]
        lost = [v for v in g if v < 0]
        print(f"N/(N+{a:3s}) x{m:<4} {len(B):5d} {paid/1e6:7.2f}M {sum(g)/1e6:+8.2f}M {len(lost):4d} ({-sum(lost)/1e6:5.2f}M)    {len(U):4d} ({sum(z['p'] for z in U)/1e6:5.2f}M)       {sum(g)/max(paid, 1):6.2f}")
    print()
