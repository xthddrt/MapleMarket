"""Check of the A, C choice (owner, 2026-12-01: "show me all the A, C sets for one and two accounts that were near the
best for retain 95% of profits ... it is intuitively wrong that A is ever smaller for 1 account vs 2 accounts").

    TTS_FILE=sale_time.json MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python ac_check.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

For each scenario: every pick along the L path that keeps 95% of the most gained; then, around the 95% pick, each kind's
A moved from 0 to 8 (its C the table's best for that A, the other kinds held), replayed with the four kinds together;
then the same A for both scenarios (C its own in each): the A per kind with the most gained - L x trips over the two.
"""
import numpy as np, pandas as pd
import refit_proposal as RP
FC, D, AS, CS, NAMES = RP.FC, RP.D, RP.AS, RP.CS, RP.NAMES
AA = (0, 1, 2, 3, 4, 5, 6, 8)


def table(acc):
    t = pd.read_csv(f"ac_table_{acc}.csv"); out = []
    for k in NAMES:
        g = t[t.kind == k]; out.append((g.pivot(index="A", columns="C", values="trips_a_day").loc[list(AS), list(CS)].values * D, g.pivot(index="A", columns="C", values="gained").loc[list(AS), list(CS)].values))
    return out


show = lambda b: "; ".join(f"{b[k][0]}/{b[k][1]:,}" for k in range(4))
PICK, PROF = {}, {}
for acc in (1, 2):
    T = table(acc); ls = np.arange(0, 60001, 100.0); cand = {}
    for lam in ls:
        b = RP.pick(T, lam)[0]; cand.setdefault(tuple(b[k] for k in range(4)), (lam, b))
    cand = [(lam, b, RP.replay(b, acc)) for lam, b in cand.values()]; top = max(r["earned"] for _, _, r in cand)
    near = sorted((x for x in cand if x[2]["earned"] >= 0.95 * top), key=lambda x: sum(x[2]["nb"]))
    lam0, b0, r0 = near[0]; PICK[acc] = (lam0, b0)
    print(f"\n===== {'ONE ACCOUNT' if acc == 1 else 'TWO ACCOUNTS'}: the most gained {FC.M(top)}; the picks that keep 95% of it, fewest trips first (the first is the choice)")
    print("  trips a day | gained (of the most) | bag slots average / peak | scrolls; NX; Etc; equipment (A/C) | a trip must earn")
    for lam, b, r in near:
        print(f"   {sum(r['nb']) / D:4.0f} | {FC.M(r['earned'])} ({r['earned'] / top:5.1%}) | {np.mean([r['avg'][a].sum() for a in range(acc)]):3.0f} / {max(r['pk_all'][:acc]):3.0f} | {show(b)} | {lam:,.0f}+")
    print(f"  around the choice (a trip must earn {lam0:,.0f}): one kind's A moved, its C the table's best for that A, the rest held; the four kinds replayed together")
    for k in range(4):
        row = []
        for a in AA:
            i = AS.index(a); j = int(np.argmax(T[k][1][i] - lam0 * T[k][0][i])); b = {**b0, k: (a, CS[j])}; r = RP.replay(b, acc); n = sum(r["nb"])
            PROF[acc, k, a] = (CS[j], n, r["earned"], lam0); row.append(f"A {a}: C {CS[j]:,}, {n / D:.0f} trips, {FC.M(r['earned'])}" + (" <-" if b[k] == b0[k] else ""))
        print(f"    {NAMES[k]:12s} " + " | ".join(row))
print("\n===== THE SAME A FOR BOTH SCENARIOS (C its own in each): per kind, gained - L x trips summed over the two, by A")
for k in range(4):
    sc = {a: sum(PROF[acc, k, a][2] - PROF[acc, k, a][3] * PROF[acc, k, a][1] for acc in (1, 2)) for a in AA}; best = max(sc, key=sc.get)
    print(f"  {NAMES[k]:12s} " + " | ".join(f"A {a}: {(sc[a] - sc[best]) / 1e6:+.2f}M" for a in AA) + f"   -> A {best}: C {PROF[1, k, best][0]:,} with one account, {PROF[2, k, best][0]:,} with two")
