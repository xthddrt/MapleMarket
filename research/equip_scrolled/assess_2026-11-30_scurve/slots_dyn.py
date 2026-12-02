"""slots_sim.py's store with the buying tied to the stock held (owner, 2026-12-01: "you want atleast 18 on the selling
account of the two accounts at any one point in time ... as long as you don't have over 50 ... for peak slots").

    MM_SELL=0.99 <repo>/.venv-research/bin/python slots_dyn.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

A fixed A and C cannot hold the stock between 18 and 50 slots: the offers come in bursts. Here the cut follows the bag:

    a lot is bought when   units x (0.80 x fair x N / (N + A) - price)  >=  C x f(slots the buying account holds)
    f = 0 under 18 slots, (slots - 17) / (50 - slots) from 18 to 49 (about 1 at 34 slots), nothing new at 50

A and C per kind as before; more units of a scroll or Etc item the account already holds take no slot, so they pay no C;
and no item is stocked past DMAX days of what the store sells of it (PHI x its daily volume). The accounts change over
when the buyer's best 18 items would bring 25% more a day than the seller's (30 minutes apart at least).
"""
import sys
from collections import deque
import numpy as np
import flat_cost_all_kinds as FC, fit_ab as FA
import slots_sim as SS

SLOTS, PEAK, DT, DMAX, SWAP_MIN = 18, 50, 10.0, 2.0, 5.0
AS = (0, 2, 5, 10, 20, 40, 80); CS = (0, 500, 1000, 2000, 4000, 8000)
K, KINDS, STK, W0, DAYS, MULT = SS.K, SS.KINDS, SS.STK, SS.W0, SS.DAYS, SS.MULT
CAND = []
for ki, kind in enumerate(KINDS):
    g = K[kind]; m = (g.t.values >= W0) & (g.t.values <= SS.W1)
    key = g.key.values if kind != "equipment" else np.array([f"e{i}" for i in range(len(g))], object)
    cid = g.cid.values if "cid" in g else np.full(len(g), -1)
    live = ((g.live > 0) & (g.price <= g.live)).values
    CAND += [((g.t.values[i] - W0) * 1440, ki, f"{kind[:2]}{key[i]}", float(g.units.values[i]), float(g.gain.values[i] / g.units.values[i]), float(g.price.values[i]), float(g.V.values[i]) * MULT[kind],
              float(g.Ft.values[i]), float(g.N.values[i]), int(cid[i]), bool(live[i])) for i in np.flatnonzero(m)]
CAND.sort(key=lambda x: x[0])


def f(h):
    return 0.0 if h < SLOTS else (h - 17) / (PEAK - h) if h < PEAK else float("inf")


def sim(par, phi, rule="stock"):
    """par: {kind index: (A, C)}; rule "stock": the cut follows the bag; "fixed": C as it is; "live": the live S-curves' buys."""
    end = int(DAYS * 1440 + 3 * 1440); st = [{}, {}]; listed = set(); s = 0; down = 0.0; i = 0; t = 0.0; last = -1e9; seen = set()
    prof = 0.0; n = 0; full = 0; used = 0.0; inv = [0.0, 0.0]; peak = [0, 0]; nb = [0] * 4; paid = 0.0; paper = 0.0
    slots = lambda a: sum(1 if it[2] else int(np.ceil(it[3] - 1e-9)) for it in st[a].values())
    rate = lambda it: it[1] * it[0][0][1]
    top = lambda a: sum(sorted((rate(it) for it in st[a].values()), reverse=True)[:SLOTS])
    while t < end:
        while i < len(CAND) and CAND[i][0] <= t:
            _, ki, key, u, ug, pc, v, ft, nn, cid, lv = CAND[i]; i += 1; b = 1 - s
            if cid >= 0 and (ki, cid) in seen: continue
            if rule == "live": ok = lv
            else:
                a, c = par[ki]; held = st[b].get(key); marg = u * (0.8 * ft * (nn / (nn + a) if nn + a > 0 else 1.0) - pc)
                if rule == "fixed": ok = marg >= c
                else:
                    ok = marg >= (0.0 if held is not None and STK[KINDS[ki]] else c * f(slots(b))) and (held[3] if held else 0.0) + u <= max(phi * v * DMAX, 1.0)
            if not ok: continue
            if cid >= 0: seen.add((ki, cid))
            it = st[b].setdefault(key, [deque(), v, STK[KINDS[ki]], 0.0]); it[0].append([u, ug, pc]); it[1] = v; it[3] += u; nb[ki] += 1; paid += u * pc; paper += u * ug
        if down > 0: down -= DT
        else:
            for key in list(listed):
                it = st[s][key]; sell = phi * it[1] * DT / 1440
                while sell > 1e-12 and it[0]:
                    lot = it[0][0]; x = min(sell, lot[0]); prof += x * lot[1]; lot[0] -= x; it[3] -= x; sell -= x
                    if lot[0] <= 1e-9: it[0].popleft()
                if not it[0]: del st[s][key]; listed.discard(key)
            if st[1 - s] and t - last >= 30 and top(1 - s) > 1.25 * top(s):
                s = 1 - s; listed = set(); down = SWAP_MIN; last = t
            if len(listed) < SLOTS and len(st[s]) > len(listed):
                for key in sorted((k for k in st[s] if k not in listed), key=lambda k: -rate(st[s][k]))[:SLOTS - len(listed)]: listed.add(key)
        if 1440 <= t < DAYS * 1440:
            n += 1; full += len(st[s]) >= SLOTS; used += len(listed); a_, b_ = slots(s), slots(1 - s); inv[s] += a_; inv[1 - s] += b_; peak[s] = max(peak[s], a_); peak[1 - s] = max(peak[1 - s], b_)
        t += DT
    left_c = sum(l[0] * l[2] for a in st for it in a.values() for l in it[0])
    return dict(prof=prof, full=full / max(n, 1), used=used / max(n, 1), inv=(inv[0] / max(n, 1), inv[1] / max(n, 1)), peak=max(peak), left_c=left_c, buys=sum(nb), nb=nb, paid=paid, paper=paper)


def show(lab, r):
    print(f"  {lab:44s} {r['buys']:5d} buys ({r['buys'] / DAYS:4.0f} a day: " + ", ".join(f"{x / DAYS:.0f}" for x in r["nb"]) + f"), paid {r['paid'] / 1e6:6.2f}M | SOLD {FC.M(r['prof'])} ({r['prof'] / DAYS / 1e6:.2f}M a day) | left {r['left_c'] / 1e6:.2f}M"
          f" | seller has 18+ items {r['full']:.0%} of the time, {r['used']:.1f} of 18 slots in use | slots held {r['inv'][0]:.0f} and {r['inv'][1]:.0f}, peak {r['peak']}")


if __name__ == "__main__":
    print(f"{len(CAND):,} offers at or under 0.80 x fair in the {DAYS:.1f} days (buys a day in the order scrolls, NX, Etc, equipment)")
    for phi in SS.PHIS:
        print(f"\n===== our store sells {phi:g} of a scroll's daily volume (NX {phi * MULT[KINDS[1]]:.2f}, equipment {phi * MULT[KINDS[3]]:.1f} of theirs)")
        show("live S-curves", sim(None, phi, "live"))
        for rule, start in (("fixed", {0: (20, 4000), 1: (2, 2000), 2: (0, 0), 3: (5, 500)}), ("stock", {0: (20, 1000), 1: (2, 1000), 2: (0, 0), 3: (5, 500)})):
            best = dict(start); score = lambda r: r["prof"] if r["peak"] <= PEAK else -1e18 + r["prof"] - 1e9 * r["peak"]; cur = score(sim(best, phi, rule))
            for rnd in range(1 if rule == "fixed" else 2):
                for ki in range(4):
                    for a in (AS if ki != 3 else AS[1:]):
                        for c in CS:
                            if (a, c) == best[ki]: continue
                            sc = score(sim({**best, ki: (a, c)}, phi, rule))
                            if sc > cur: cur, best = sc, {**best, ki: (a, c)}
            show(("FIXED A and C, no account over 50: " if rule == "fixed" else "C FOLLOWING THE STOCK: ") + "; ".join(f"{best[ki][0]}/{best[ki][1]:,}" for ki in range(4)), sim(best, phi, rule))
