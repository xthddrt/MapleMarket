"""Why C comes out the same for one account and two on scrolls, NX and Etc, but not on equipment (owner, 2026-12-01:
"investigate why its the same for stat scrolls, nx and etc. and see if logically it should also just be the same for
equipments"). With A held at the refit's (30, 4, 0, 5), per kind: every C's trips and gained, and what each step down
in C gains per extra trip, for one account (18 slots), two accounts (18 each), and one account given 36 slots (to see
whether the store's slots are what moves equipment's C). Then equipment's C swapped between the two setups.

    TTS_FILE=sale_time.json MM_SELL=0.99 EQ_ROWS=rows_now.pkl WIN_ALL=1 TAIL_DAYS=3 <repo>/.venv-research/bin/python ac_one_vs_two.py <repo> <cache> <eq> <lean state>
"""
import numpy as np
import refit_proposal as RP
import tabs_basic as TB
import flat_cost_all_kinds as FC

A = {0: 30, 1: 4, 2: 0, 3: 5}
RP.A_FIX.update(A); D = TB.DAYS; NAMES = RP.NAMES
SETUPS = (("one account, 18 slots", 1, 18), ("two accounts, 18 slots each", 2, 18), ("one account, 36 slots", 1, 36))

res = {}
for lab, acc, slots in SETUPS:
    TB.SLOTS = slots; T = RP.score_table(acc); cand, top = RP.path(T, acc); lam, b, r = RP.choice(cand, top, 0.95)
    res[lab] = (T, lam, b, r, acc)
    print(f"\n===== {lab}: the 95% pick (a trip must earn {lam:,.0f}): C " + " / ".join(f"{b[k][1]:,}" for k in range(4))
          + f"; {sum(r['nb']) / D:.0f} trips a day, gained {FC.M(r['earned'])}; the seller holds more than its slots {r.get('full', float('nan')):.0%} of the time")
    for k in range(4):
        n, g = T[k]; row = RP.AS.index(A[k]); n, g = n[row], g[row]
        out = []
        for j in range(len(RP.CS) - 1, -1, -1):
            if j < len(RP.CS) - 1 and n[j] > n[j + 1]:
                out.append(f"C {RP.CS[j]:,}: {n[j] / D:.1f}/day, {g[j] / 1e6:+.2f}M, next trip {(g[j] - g[j + 1]) / (n[j] - n[j + 1]):,.0f}")
        print(f"  {NAMES[k]:12s} " + " | ".join(out[-12:]))
TB.SLOTS = 18

print("\n===== equipment's C swapped (the other kinds at each setup's own pick)")
for lab, acc, _ in SETUPS[:2]:
    _, _, b, r, _ = res[lab]
    for c in (10000, 4000, 6000, 8000):
        r2 = RP.replay({**b, 3: (A[3], c)}, acc)
        print(f"  {lab}: equipment C {c:,}: {sum(r2['nb']) / D:.0f} trips a day, {r2['nb'][3] / D:.1f} equipment buys, gained {FC.M(r2['earned'])}, unsold {r2['left'] / 1e6:.2f}M, bag peak {max(r2['pk_all'][:acc]):.0f}")
