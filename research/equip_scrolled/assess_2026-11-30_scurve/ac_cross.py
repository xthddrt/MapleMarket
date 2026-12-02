"""One C set for both setups? Each setup's settled picks (ac_rounds.py) replayed in the other setup, and each kind's
trips and gained at both. A held at 30, 4, 0, 5."""
import refit_proposal as RP, tabs_basic as TB, flat_cost_all_kinds as FC
D = TB.DAYS; A = (30, 4, 0, 5)
SETS = {"one account's C (6,000 / 2,000 / 4,000 / 8,000)": (6000, 2000, 4000, 8000), "two accounts' C (4,000 / 250 / 1,000 / 4,000)": (4000, 250, 1000, 4000),
        "first fit's one-account C (3,000 / 500 / 1,000 / 10,000)": (3000, 500, 1000, 10000)}
for lab, cs in SETS.items():
    b = {k: (A[k], cs[k]) for k in range(4)}
    for acc in (1, 2):
        r = RP.replay(b, acc)
        print(f"{lab:58s} | {acc} account(s): {sum(r['nb']) / D:3.0f} trips a day, gained {FC.M(r['earned'])}, unsold {r['left'] / 1e6:.2f}M, bag peak {max(r['pk_all'][:acc]):.0f} | by kind buys a day " + ", ".join(f"{r['nb'][k] / D:.1f}" for k in range(4)), flush=True)
