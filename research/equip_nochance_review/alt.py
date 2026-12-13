import json, sys
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF
ALL = json.load(open("feat4.json")); R = [r for r in ALL if not r["live"]]; LIVE = [r for r in ALL if r["live"]]; C = EF.CURVE
W, U = sum(r["want"] for r in R), sum(1 - r["want"] for r in R); Wm = sum(r["price"] for r in R if r["want"]) / 1e6; Um = sum(r["price"] for r in R if not r["want"]) / 1e6
def bid(r, cap, A=0.0):
    base = r["fair"] * r["nn"] / (r["nn"] + A); return min(cap, C["lo"] + (C["hi"] - C["lo"]) / (1 + (C["mid"] / base) ** C["g"])) * base
def show(name, f):
    b = [r for r in R if f(r)]; w = sum(r["want"] for r in b); u = len(b) - w; wm = sum(r["price"] for r in b if r["want"]) / 1e6; um = sum(r["price"] for r in b if not r["want"]) / 1e6
    print(f"{name:66s} want {w:4d} ({w/W:.0%}) not {u:4d} ({u/U:.0%}) prec {w/max(1,len(b)):.2f} | {wm:4.0f}M ({wm/Wm:.0%}) vs {um:4.0f}M ({um/Um:.0%}) prec {wm/max(1,wm+um):.2f} | live kept {sum(1 for r in LIVE if f(r))}")
base = lambda r, cap=0.75, P=60e3, A=0.0: r["price"] <= bid(r, cap, A) and r["profit"] >= P
cloud = lambda r, q=0.15: (r["U30d1.25"] + 1) / (r["N30d"] + 1) <= q
show("no chance, nothing else", lambda r: True)
show("cap 0.75 + profit 60k", base)
show("  + cloud 30d cheapest 15%", lambda r: base(r) and cloud(r))
show("  + cloud 30d cheapest 10%", lambda r: base(r) and cloud(r, 0.10))
show("  + cloud 15% + chance A 0.25", lambda r: base(r, A=0.25) and cloud(r))
show("  + cloud 15% + 2 sales min -> 3", lambda r: base(r) and cloud(r) and r["n"] >= 3)
show("  + 12.5% under 60-min low (live line)", lambda r: base(r) and (r["d_low_1h"] is None or r["d_low_1h"] <= 0.875))
show("  + 12.5% under 24-h low", lambda r: base(r) and (r["d_low_24h"] is None or r["d_low_24h"] <= 0.875))
show("  + 12.5% under 7-day low", lambda r: base(r) and (r["d_low_7d"] is None or r["d_low_7d"] <= 0.875))
show("  + 12.5% under 7-day credible low (none known: buy)", lambda r: base(r) and (r["d_cl7"] is None or r["d_cl7"] <= 0.875))
show("  + 12.5% under 7-day credible low (none known: no buy)", lambda r: base(r) and r["d_cl7"] is not None and r["d_cl7"] <= 0.875)
show("  + 20% under 7-day credible low (none known: no buy)", lambda r: base(r) and r["d_cl7"] is not None and r["d_cl7"] <= 0.80)
show("  + cloud 15% + 12.5% under 60-min low", lambda r: base(r) and cloud(r) and (r["d_low_1h"] is None or r["d_low_1h"] <= 0.875))
show("cap 0.80 + profit 40k + cloud 15% (cloud alone)", lambda r: cloud(r))
show("cap 0.75 + profit 40k + cloud 15% (no profit change)", lambda r: base(r, P=40e3) and cloud(r))
show("cap 0.80 + profit 60k + cloud 15% (no cap change)", lambda r: base(r, cap=0.80) and cloud(r))
# who is left out / let in by the pick, by kind and size
pick = lambda r: base(r) and cloud(r)
for name, g in (("offers", lambda r: r["kind"] == "offer"), ("sales", lambda r: r["kind"] == "sale"), ("1M+", lambda r: r["price"] >= 1e6), ("200k-1M", lambda r: 2e5 <= r["price"] < 1e6), ("under 200k", lambda r: r["price"] < 2e5)):
    x = [r for r in R if g(r)]; b = [r for r in x if pick(r)]
    print(f"pick on {name:10s}: wants {sum(r['want'] for r in b)}/{sum(r['want'] for r in x)}, not-wants {sum(1 - r['want'] for r in b)}/{sum(1 - r['want'] for r in x)}")
