"""A least fair on top of bid = 0.80 x fair x N / (N + A) - C: which cutoff per kind uses the mesos and the slots best
(owner, 2026-12-01: "this is as if we don't have the S part of the S curve. and no price limit minimum on the items we
buy ... what different minimum fair cutoffs is most capital efficient and slot efficent. i imagine with 2 accounts, the
minimum can be lower for the categories vs what we have live. but how much lower at what benefit").

    MM_SELL=0.99 <repo>/.venv-research/bin/python min_fair.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

tabs_basic.py's replay (two accounts, 0.25 of daily volume, stacks to their limit), A and C as fitted with C never under
100 a slot-hour, one kind's least fair moved at a time with the others at none. Live's: scrolls and Etc 10,000, NX
40,000, equipment 60,000 (the equipment rows hold nothing under 60,000: only higher cutoffs can be tried there).
"""
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB

BASE = {0: (10, 1000), 1: (2, 370), 2: (1, 750), 3: (2, 1000)}
GRID = {0: (0, 1000, 2000, 3000, 5000, 7500, 10000, 15000, 20000, 30000), 1: (0, 5000, 10000, 20000, 30000, 40000, 60000, 80000),
        2: (0, 5000, 10000, 20000, 30000), 3: (0, 5000, 10000, 20000, 30000, 40000, 60000, 80000, 100000)}
LIVE = {0: 10000, 1: 40000, 2: 10000, 3: 60000}
D = TB.DAYS
BASE_MIN = {0: 0, 1: 0, 2: 0, 3: 60000}      # the others while one moves: none; equipment at live's 60,000
r0 = TB.sim({k: (*BASE[k], BASE_MIN[k]) for k in range(4)})
print(f"scrolls, NX and Etc with no least fair, equipment at 60,000: {sum(r0['nb']) / D:.0f} buys a day, paid {r0['paid'] / 1e6:.2f}M, earned {FC.M(r0['earned'])}; stock held on average {r0['stock'] / 1e6:.2f}M; bag slots an account {r0['avg'].sum(1).mean():.0f} on average, {max(r0['pk_all'])} at the peak")
for ki in range(4):
    print(f"\n{TB.KINDS[ki]}  (A {BASE[ki][0]}, C {BASE[ki][1]:,}; live's least fair {LIVE[ki]:,})")
    print("  least fair | this kind: buys a day, paid, profit if sold, profit per meso paid | ALL KINDS: earned, stock held on average, earned a day per 1M of stock | bag slots an account: average, peak | of the lots this step adds: profit per meso paid, earned a day per slot added")
    prev = None
    for fmin in reversed(GRID[ki]):
        pair = BASE[ki]
        if ki == 3:                       # equipment: the pair that earns most at each cutoff
            pair = max(((a_, c_) for a_ in (2, 3, 5) for c_ in (500, 1000, 2000, 4000, 8000)), key=lambda z: TB.sim({**{k: (*BASE[k], BASE_MIN[k]) for k in range(4)}, 3: (*z, fmin)})["earned"])
        r = TB.sim({k: ((*pair, fmin) if k == ki else (*BASE[k], BASE_MIN[k])) for k in range(4)})
        slots = r["avg"].sum(1).mean(); line = (f"  {fmin:>7,} | {r['nb'][ki] / D:6.1f}, {r['paid_k'][ki] / 1e6:6.2f}M, {FC.M(r['paper_k'][ki]):>8s}, {r['paper_k'][ki] / max(r['paid_k'][ki], 1):.2f}"
                                               f" | {FC.M(r['earned']):>8s}, {r['stock'] / 1e6:5.2f}M, {r['earned'] / D / max(r['stock'], 1) * 1e6 / 1e6:.2f}M | {slots:5.1f}, {max(r['pk_all']):3.0f}")
        if prev is not None:
            dp, dc, ds = r["paper_k"][ki] - prev["paper_k"][ki], r["paid_k"][ki] - prev["paid_k"][ki], slots - prev["avg"].sum(1).mean()
            line += f" | {dp / dc:.2f}" if dc > 0 else " | -"
            line += f", {(r['earned'] - prev['earned']) / D / ds:,.0f}" if ds > 0.05 else ", -"
        print(line + (f"   A {pair[0]} C {pair[1]:,}" if ki == 3 else "") + (f" | equip tab: {r['avg'][:, 0].mean():.0f} on average, {r['pk'][:, 0].max():.0f} at the peak" if ki == 3 else "") + ("   <- live" if fmin == LIVE[ki] else "")); prev = r
