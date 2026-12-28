"""(Was eq_q.py until 2026-11-27; that name is now the unsold-copy study.) Equipment buys replayed under the S-curve refitted at 1-4% (scurve_share_compare.py's fits) and the live one: every copy
listed Nov 15-25 (fair 40k+, 3+ identical sales by others), bought when its ask is at or under the curve's bid on fair used
(the lower of fair and the cheapest unsold identical copy of the 3 days before; no identical sale in 24 h: also the lowest
of the last 3, as live since 53612cb), judged by the middle of the next 5 identical sales by others.
    python eq_scurve_replay.py <state.db> [fits.json of research/optimize/scurve_free_fit.py --out]"""
import bisect, collections, json, math, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF

CURVES = {"live (0.25)": (0.25, 1_097_637, 1.90),                    # (floor, half-way, steepness), fitted under a 0.75 ceiling
          "1% (0.25)": (0.25, 2_887_417, 3.45), "2% (0.25)": (0.25, 1_778_954, 2.45),
          "3% (0.25)": (0.25, 926_121, 1.60), "4% (0.25)": (0.25, 501_899, 1.22),
          "1% (0.20)": (0.20, 2_632_566, 3.24), "2% (0.20)": (0.20, 1_474_415, 1.97), "2.5% (0.20)": (0.20, 971_269, 1.47),   # (0.20 floor: owner, 2026-11-27)
          "3% (0.20)": (0.20, 705_156, 1.28), "4% (0.20)": (0.20, 379_691, 1.03)}
HI = EF.CURVE["hi"]
CURVES = {k: (v[0], HI, v[1], v[2]) for k, v in CURVES.items()}   # (floor, ceiling, half-way, steepness)
if len(sys.argv) > 2:   # (that file's equipment fits too)
    for k, c in json.load(open(sys.argv[2]))["equipment"].items():
        if k != "live":
            CURVES[k] = (c["floor"], c["ceiling"], c["half_way"], c["steepness"], c.get("cap", 9.0))
CURVES = {k: v if len(v) == 5 else (*v, 9.0) for k, v in CURVES.items()}   # (and a cap on the bid / fair: 9, none)
HI_MAX = max(min(v[1], v[4]) for v in CURVES.values())
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_ = 3600e3
sales = collections.defaultdict(list); sold_at = collections.defaultdict(list); listed = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
    if ser: sold_at[(item, ser)].append(t)
C = []
for item, c, t, p, s, ser, fair, ns in st.execute("SELECT item, cell, t, price, seller, serial, fair, ns FROM e_copy ORDER BY t, cid"):
    listed[(item, c)].append((t, p, s, ser))
    if fair is not None and ns >= 3 and fair >= math.log10(EF.MIN_FAIR) and s not in OURS and p <= HI_MAX * 10 ** fair:  # (every curve's bid is under this)
        C.append((item, c, t, p, s, ser, 10 ** fair))
t_end = max(t for g in sales.values() for t, *_ in g)
cands = []
for item, c, t, p, s, ser, f in C:
    if t > t_end - 48 * H_: continue
    L = listed[(item, c)]
    stood = [q for tt, q, s2, ser2 in L[bisect.bisect_left(L, (t - 72 * H_,)):bisect.bisect_left(L, (t,))]
             if s2 != s and ser2 != ser and not any(x < t for x in sold_at.get((item, ser2), ()))]
    G = sales[(item, c)]; k = bisect.bisect_left(G, (t,))
    prior = [(tt, q) for tt, q, s2, ser2 in G[:k] if s2 != s and ser2 != ser][-20:]
    if len(prior) < 3: continue
    fu = min([f] + stood)
    if (t - prior[-1][0]) / H_ > 24: fu = min(fu, min(q for _, q in prior[-3:]))
    nxt = [q for tt, q, s2, ser2 in G[k:] if s2 != s and ser2 != ser][:5]
    cands.append((p, f, fu, float(np.median(nxt)) if nxt else None))
days = (t_end - 48 * H_ - min(r[2] for r in C)) / 86400e3
print(f"{len(cands):,} copies at or under {HI_MAX:.2f} x fair, {days:.1f} days of offers")
print("curve        buys/day  paid/day | judged  lost (mesos)   gain    gain/day | no later sale (paid) | gain per mesos paid")
for nm, (LO, HI, mid, g, CAP) in CURVES.items():
    sh = lambda v: min(LO + (HI - LO) / (1 + (mid / v) ** g), CAP)
    B = [x for x in cands if x[0] <= sh(x[2]) * x[2]]
    J = [x for x in B if x[3] is not None]
    gg = np.array([0.98 * x[3] - x[0] for x in J])
    paid = sum(x[0] for x in B); U = [x for x in B if x[3] is None]
    print(f"{nm:16s} {len(B)/days:7.1f} {paid/days/1e6:8.2f}M | {len(J):4d} {int((gg < 0).sum()):3d} ({-gg[gg < 0].sum()/1e6:5.2f}M) {gg.sum()/1e6:+7.2f}M {gg.sum()/days/1e6:+6.2f}M"
          f" | {len(U):3d} ({sum(x[0] for x in U)/1e6:5.2f}M) | {gg.sum()/max(paid, 1):5.2f}")
