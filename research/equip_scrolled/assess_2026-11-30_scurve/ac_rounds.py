"""The C fit again with each kind scored beside the others at their own picks, not live's rules, until the picks hold
(owner, 2026-12-01, why C is the same for one and two accounts on scrolls, NX and Etc but not equipment: equipment was
scored in a store that live's scroll buys crowd). A held at 30, 4, 0, 5.

    TTS_FILE=sale_time.json MM_SELL=0.99 EQ_ROWS=rows_now.pkl WIN_ALL=1 TAIL_DAYS=3 <repo>/.venv-research/bin/python ac_rounds.py <repo> <cache> <eq> <lean state>
"""
import refit_proposal as RP
import tabs_basic as TB
import flat_cost_all_kinds as FC
RP.A_FIX.update({0: 30, 1: 4, 2: 0, 3: 5}); D = TB.DAYS
for acc in (1, 2):
    bg = None
    for rnd in range(4):
        T = RP.score_table(acc, bg); cand, top = RP.path(T, acc); lam, b, r = RP.choice(cand, top, 0.95)
        print(f"{acc} account(s), round {rnd + 1} ({'others on live' if bg is None else 'others at their picks'}): C " + " / ".join(f"{b[k][1]:,}" for k in range(4))
              + f"; {sum(r['nb']) / D:.0f} trips a day, gained {FC.M(r['earned'])}, unsold {r['left'] / 1e6:.2f}M, a trip must earn {lam:,.0f}; bag peak {max(r['pk_all'][:acc]):.0f}", flush=True)
        if bg == b: break
        bg = b
