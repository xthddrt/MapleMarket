# One table: each candidate buy filter against the owner's marks (want / not), by count and by mesos.
import json, sys, numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF
ALL = json.load(open("feat.json"))
R = [r for r in ALL if not r["live"]]; LIVE = [r for r in ALL if r["live"]]
for r in ALL:
    c = r["chance"]; r["nn"] = 2 * c / (1 - c) if c < 1 else 1e9   # the sales N the chance read
C = EF.CURVE
def bid(r, A=0.0, cap=C["cap"]):
    base = r["fair"] * r["nn"] / (r["nn"] + A)
    return min(cap, C["lo"] + (C["hi"] - C["lo"]) / (1 + (C["mid"] / base) ** C["g"])) * base
def line(r, w, L):          # the low line on a longer window: no other offer known = bought, as live
    v = r["d_low_" + w]; return v is None or v <= L
def score(name, f, out):
    b = [r for r in R if f(r)]; w = [r for r in b if r["want"]]; u = [r for r in b if not r["want"]]
    W, Wm = sum(r["want"] for r in R), sum(r["price"] for r in R if r["want"])
    wm, um = sum(r["price"] for r in w), sum(r["price"] for r in u)
    f1 = lambda tp, fp, tot: 2 * tp / (tp + fp + tot) if tp else 0.0
    nx = [0.97 * r["next_sale"] - r["price"] for r in b if r["next_sale"]]
    lv = sum(1 for r in LIVE if f(r))
    out.append((name, len(w), len(u), f1(len(w), len(u), W), wm / 1e6, um / 1e6, f1(wm, um, Wm), lv, sum(nx) / 1e6, sum(1 for x in nx if x < 0), len(nx)))
out = []
score("no chance (all reviewed)", lambda r: True, out)
for A in (0.25, 0.5, 1.0): score(f"chance A {A}", lambda r, A=A: r["price"] <= bid(r, A), out)
for cap in (0.75, 0.70, 0.65, 0.60): score(f"cap {cap}", lambda r, cap=cap: r["price"] <= bid(r, 0, cap), out)
for w in ("1h", "24h", "3d", "7d", "30d"):
    for L in (0.875, 0.80, 0.75, 0.70): score(f"line {w} x{L}", lambda r, w=w, L=L: line(r, w, L), out)
for L in (1.0, 0.875, 0.8, 0.75): score(f"cred low 7d x{L}", lambda r, L=L: r["d_cl7"] is None or r["d_cl7"] <= L, out)
for L in (0.9, 0.8, 0.7, 0.6): score(f"last sale x{L}", lambda r, L=L: r["d_last"] <= L, out)
for L in (0.9, 0.8, 0.7): score(f"low offer/sale 7d x{L}", lambda r, L=L: r["d_los7"] is None or r["d_los7"] <= L, out)
if len(sys.argv) > 1: exec(open(sys.argv[1]).read())
print(f"{'rule':28s} {'want':>5s} {'not':>5s} {'F1':>5s} | {'wantM':>6s} {'notM':>6s} {'F1m':>5s} | {'live':>5s} | next-sale: {'net M':>6s} {'losers':>6s} {'of':>5s}")
for o in out:
    print(f"{o[0]:28s} {o[1]:5d} {o[2]:5d} {o[3]:5.2f} | {o[4]:6.0f} {o[5]:6.0f} {o[6]:5.2f} | {o[7]:5d} | {o[8]:17.0f} {o[9]:6d} {o[10]:5d}")
