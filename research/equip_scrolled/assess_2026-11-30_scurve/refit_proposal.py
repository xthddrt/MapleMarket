"""The buy rule's fit (owner, 2026-12-01): buy a lot when u x (0.80 x fair x N / (N + A) - p) >= C, A and C per kind,
for ONE account and for TWO, on the last 14 days, the store listing at 0.99 x fair. Run again at every refit (3 minutes).

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python refit_proposal.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

Every (A, C) of a kind is scored ONCE (owner: "score it by mesos profit and number of runs per A, C choice and then
combine the end metrics"): the kind is replayed through tabs_basic.py's store, the other three kinds buying as live
does, for TRIPS, the lots it buys, and GAINED, what it adds: the profit of the units sold less what was paid for the
units still unsold TAIL_DAYS after the window. (Profit "if sold" alone will not do: a thin item's copies resell on paper
but sit in the store; nor the kind alone in the store: the kinds share its 18 slots.) No search and no C floor. One A per kind for one account and for two (the A with the most GAINED - L x TRIPS summed
over the two scenarios), then C per scenario: for each L (what a trip must earn at least) each kind's C with the most
GAINED - L x TRIPS, the four kinds replayed together; of those picks the fewest trips that keep 95% of the most gained.
The sale time is tts_blend.py's estimate (sale_time.json). What is still unsold counts as lost at cost.
"""
import os
os.environ.setdefault("TTS_FILE", "sale_time.json")      # the sale time: tts_blend.py's 50/50 of the market's curve and ours
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
import speed_fit as SF
# how the stores sell (owner, 2026-12-01: "yes i like that. for 2 accounts set that up as the logic of selling"): two
# accounts keep both stores open, the one holding fewer items makes each buy trip and sells what it buys; a store over
# 18 items lists the most profit per hour on the shelf first
TB.TWO = os.environ.get("TWO", "both"); TB.LIST_ORDER = os.environ.get("LIST_ORDER", "value")

AS = (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 40, 60, 80)
CS = (0, 250, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 12000, 16000, 20000, 24000, 32000, 48000)
LS = [float(x) for x in os.environ.get("LS", "0,500,1000,1500,2000,3000,4000,6000,8000,12000,16000,24000,32000").split(",")]
NAMES = ("Stat scrolls", "NX", "Etc", "Equipment"); D = TB.DAYS
RATIO = SF.ratios(); TB.WAIT = SF.waits(RATIO)
NONE = (0, 1e18)        # a kind that buys nothing
A_MIN = {}              # (equipment 2 for one run; owner, 2026-12-01: "you can remove A never under 2 constraint. we will see what is recommended")
A_FIX = {}              # kind -> the one A it may take (the A shared by one account and two)
KEEPS = [float(x) for x in os.environ.get("KEEP", "0.95,0.90").split(",")]
A_GIVEN = os.environ.get("A_GIVEN")      # "scrolls,NX,Etc,equipment": the A's measured from the data (a_from_data.py); only C is fitted then
if A_GIVEN: A_FIX.update({k: float(x) for k, x in enumerate(A_GIVEN.split(","))}); AS = tuple(sorted(set(AS) | set(A_FIX.values())))


def replay(best, accounts, live=False):
    return TB.sim(best, live=live, accounts=accounts)


def score_table(accounts, bg=None):
    """Per kind, arrays [A, C] of (trips, gained): what the pair adds with the other three kinds on live's rules (bg: on
    these (A, C) instead: a second round, the others at their own picks)."""
    out = []; bg = dict(bg) if bg else {k: None for k in range(4)}
    for ki in range(4):
        n, g = np.zeros((len(AS), len(CS))), np.zeros((len(AS), len(CS))); base = replay({**bg, ki: NONE}, accounts)["earned"]
        for i, a in enumerate(AS):
            if ki in A_FIX and a != A_FIX[ki]: continue      # (the A is given: only its row is needed)
            for j, c in enumerate(CS):
                r = replay({**bg, ki: (a, c)}, accounts); n[i, j], g[i, j] = r["nb"][ki], r["earned"] - base
        out.append((n, g))
    return out


def pick(T, lam):
    """Each kind's (A, C) with the most gained - lam x trips; and the trips and gained of the set."""
    best, n_, g_ = {}, 0.0, 0.0
    for ki, (n, g) in enumerate(T):
        ok = np.array([a >= A_MIN.get(ki, 0) and (ki not in A_FIX or a == A_FIX[ki]) for a in AS])[:, None]
        i, j = np.unravel_index(np.argmax(np.where(ok, g - lam * n, -np.inf)), n.shape); best[ki] = (AS[i], CS[j]); n_ += n[i, j]; g_ += g[i, j]
    return best, n_, g_


def table(lab, r, accounts, best=None):
    n = sum(r["nb"]); acc = range(accounts)
    print(f"\n  {lab}: {n / D:.0f} trips a day ({n:,}); spent {r['paid'] / 1e6:.2f}M; GAINED {FC.M(r['earned'])} ({r['earned'] / D / 1e6:.2f}M a day; unsold {r['left'] / 1e6:.2f}M); {r['earned'] / max(n, 1):,.0f} a trip; stock held {r['stock'] / 1e6:.2f}M; store {r['used']:.1f} of 18")
    for k in range(4):
        print(f"    {NAMES[k]:12s} | " + (f"A {best[k][0]:>3g} | C {best[k][1]:>6,} | " if best else "") + f"{r['nb'][k] / D:6.1f} a day | spent {r['paid_k'][k] / 1e6:6.2f}M | profit if sold {FC.M(r['paper_k'][k])} | {r['hold'][k]:.1f} h held")
    print("    bag slots an account, average | peak: " + "; ".join(f"{t} {np.mean([r['avg'][a, j] for a in acc]):.0f} | {max(r['pk'][a, j] for a in acc):.0f}" for j, t in enumerate(TB.TABS) if r["pk"][:, j].max() > 0)
          + f"; all tabs {np.mean([r['avg'][a].sum() for a in acc]):.0f} | {max(r['pk_all'][a] for a in acc):.0f}" + (f" (both accounts together at the peak {r['both_pk']:.0f})" if accounts == 2 else ""))


def path(T, accounts):
    """Every different pick along L, replayed with the four kinds together: [(L, pick, replay)], and the most gained."""
    cand = {}
    for lam in np.arange(0, 60001, 100.0):
        b = pick(T, lam)[0]; cand.setdefault(tuple(b[k] for k in range(4)), (lam, b))
    cand = [(lam, b, replay(b, accounts)) for lam, b in cand.values()]
    return cand, max(r["earned"] for _, _, r in cand)


def choice(cand, top, keep):
    """The fewest trips that still gain keep x the most."""
    return min((x for x in cand if x[2]["earned"] >= keep * top), key=lambda x: (sum(x[2]["nb"]), -x[2]["earned"]))


if __name__ == "__main__":
    KEEP = KEEPS[0]; slots = lambda x, a: f"{np.mean([x['avg'][k].sum() for k in range(a)]):.0f} / {max(x['pk_all'][:a]):.0f}"; show = lambda b: "; ".join(f"{b[k][0]:g}/{b[k][1]:,}" for k in range(4))
    print(f"list price {FC.SELL:g} x fair; the last {D:.1f} days every kind can be judged on; {len(TB.C2):,} offers at or under 0.80 x fair; what is still unsold {TB.TAIL:g} days after counts " + ("as lost at cost" if TB.UNSOLD_LOSS else "as nothing (no profit, no loss)"))
    print("ONE A PER KIND for one account and for two; C its own in each (owner, 2026-12-01)")
    T = {a: score_table(a) for a in (1, 2)}; L = {}
    for a in (1, 2):
        if A_GIVEN: break      # (the A's are given: no search for them)
        cand, top = path(T[a], a); L[a] = choice(cand, top, KEEP)[0]; print(f"  A free, {a} account(s): the most gained {FC.M(top)}; keeping {KEEP:.0%}: {show(choice(cand, top, KEEP)[1])} (a trip must earn {L[a]:,.0f})")
    for rnd in range(0 if A_GIVEN else 2):
        print(f"\n  round {rnd + 1}: each kind's A by gained - L x trips summed over the two scenarios (each with its best C), against the best A")
        for k in range(4):
            sc = {AS[i]: sum(float((T[a][k][1][i] - L[a] * T[a][k][0][i]).max()) for a in (1, 2)) for i in range(len(AS))}; best = max(sc, key=sc.get); A_FIX[k] = best
            print(f"    {NAMES[k]:12s} " + " | ".join(f"A {q}: {(sc[q] - sc[best]) / 1e6:+.2f}M" for q in AS[:9]) + f"   -> A {best}")
        res = {}
        for a in (1, 2):
            cand, top = path(T[a], a); res[a] = (cand, top, choice(cand, top, KEEP)); L[a] = res[a][2][0]
    if A_GIVEN:
        res = {}
        for a in (1, 2): cand, top = path(T[a], a); res[a] = (cand, top, choice(cand, top, KEEP))
    for a, lab in ((1, "ONE ACCOUNT"), (2, "TWO ACCOUNTS")):
        cand, top, (lam, b, r) = res[a]; live = replay(None, a, live=True)
        print(f"\n===== {lab}: A {', '.join(f'{NAMES[k]} {A_FIX[k]:g}' for k in range(4))}; the most gained {FC.M(top)}; every pick keeping {KEEP:.0%}, fewest trips first (the first is the choice)")
        print("  trips a day | gained (of the most) | still unsold at the end (cost) | bag slots an account, average / peak | scrolls; NX; Etc; equipment (A/C)")
        for lam_, b_, r_ in sorted((x for x in cand if x[2]["earned"] >= KEEP * top), key=lambda x: sum(x[2]["nb"])):
            print(f"   {sum(r_['nb']) / D:4.0f} | {FC.M(r_['earned'])} ({r_['earned'] / top:5.1%}) | {r_['left'] / 1e6:5.2f}M | {slots(r_, a)} | {show(b_)}")
        table(f"THE CHOICE (a trip must earn {lam:,.0f})", r, a, b); table("LIVE S-curves", live, a)
    A_FIX.clear()
