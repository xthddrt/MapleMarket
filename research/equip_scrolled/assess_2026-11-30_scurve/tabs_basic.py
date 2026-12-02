"""Back to basics (owner, 2026-12-01): bid = 0.80 x fair x N / (N + A) - C with A and C free (0 allowed), two accounts, a
stackable stacked to its limit in one slot, the store selling 0.25 of an item's daily volume: the A and C that earn most,
and the bag slots that takes in each tab (equip, use, etc, deco), on average and at the peak, for each account.

    MM_SELL=0.99 <repo>/.venv-research/bin/python tabs_basic.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

Selling: an item in the store (18 slots, one per item, the items that bring most a day first) sells PHI = 0.25 of its
daily volume; an equipment copy at 3.0 x its identical sales a day instead (what our own copies sold at: 0.25 of them
would be a copy every 2 days, against the 2.7 h we see). Two accounts: one buys, one is the store, each sells what it
bought, changing over when the buyer's best 18 items would bring 25% more a day (30 minutes apart at least).
Earned = profit of the units sold within 3 days of the window's end, less what was paid for the units still unsold then.
Slots: units / the item's stack limit, rounded up (scrolls and Etc 100, Mushmom Spore 200; a star set, an NX piece and an
equipment copy 1 each); tabs by the item's id (1: equip, or deco when it is a cash item; 2: use; 4: etc; 5: cash).
"""
import os, sqlite3, sys
from collections import deque
import numpy as np
import flat_cost_all_kinds as FC
import slots_sim as SS, slots_dyn as SD

PHI, EQ_RATE, SLOTS, DT, SWAP_MIN, TRIP_MIN = 0.25, 3.0, 18, 10.0, 5.0, 3.3
TAIL = float(os.environ.get("TAIL_DAYS", "3"))      # days after the window in which what was bought may still sell
AS = (0, 1, 2, 3, 5, 8, 10, 15, 20, 30, 40, 60, 80); CS = (0, 250, 500, 750, 1000, 1500, 2000, 3000, 4000, 8000)
LMIN = float(os.environ.get("TAB_L", "0"))      # the least a slot-hour is charged: C never under LMIN x the hours a lot of the kind holds its slot
HOLD = (2.5, 3.7, 2.5, 7.5)                       # scrolls, NX, Etc, equipment (our real sales, at the 1% price)
TABS = ("equip", "use", "etc", "deco", "cash")
WAIT = None       # speed_fit.waits: the minutes each lot of C2 waits, listed, before it sells whole (the market's real later sales x our ratio to the market); None: PHI / EQ_RATE as before
TRIP_OPEN = 1.3   # with WAIT, the minutes a buy closes one account's store (measured: 79 s)
UNSOLD_LOSS = os.environ.get("UNSOLD_LOSS", "1") == "1"      # what is still unsold at the end: lost at cost (1, as before) or worth nothing either way (0; owner, 2026-12-01: "it should just be zero not a loss")
NEXT_H = {}       # an equipment copy's key -> hours from its offer to the market's next identical sale (nan: none seen)
db = sqlite3.connect(f"file:{sys.argv[1]}/central/central.db?mode=ro", uri=True)
LIM = dict(db.execute("SELECT item_id, stack_limit FROM game_items")); CASH = {r[0] for r in db.execute("SELECT item_id FROM game_items WHERE is_cash = 1")}
KINDS, DAYS, MULT = SD.KINDS, SD.DAYS, SD.MULT
EQ_GROUP = os.environ.get("EQ_GROUP", "1") == "1"      # equipment copies of one identical group sell one after the other (0: every copy on its own, as before)
C2 = []
for t, ki, key, u, ug, pc, v, ft, nn, cid, lv in SD.CAND:
    v /= MULT[KINDS[ki]]
    fcut = ft
    if ki == 3: tab, lim, v, fcut = 0, 1, v * EQ_RATE / PHI, float(SS.K["equipment"].sell.values[int(key[3:])])   # (equipment's least fair is on its list fair, as live's)
    else:
        iid = int(key[2:]); rech = iid // 10000 in (207, 233)
        tab = 1 if iid // 1000000 == 2 else 2 if iid // 1000000 == 4 else 4 if iid // 1000000 == 5 else 3 if iid in CASH else 0
        lim = 1 if rech or not SS.STK[KINDS[ki]] else max(int(LIM.get(iid) or 1), 1)
    if ki == 3:
        NEXT_H[key] = float(SS.K["equipment"].next_h.values[int(key[3:])])
        if EQ_GROUP: key = "eq" + str(SS.K["equipment"].grp.values[int(key[3:])])      # (the store's item is the identical-copies group)
    C2.append((t, ki, key, u, ug, pc, v, ft, nn, cid, lv, tab, lim, fcut))



LIST_ORDER = os.environ.get("LIST_ORDER", "rate")   # which items take the 18 slots when a store holds more: "rate" (what brings most a day, as before), "slow" (the longest to sell first), "value" (the most profit per hour on the shelf first), "fifo" (the oldest first)
TWO = os.environ.get("TWO", "turns")                # two accounts: "turns" (one buys while the other sells, changing over; each sells its own) or "both" (both stores open; each buy made by the account holding fewer items, its store closed TRIP_OPEN for it)


def sim(par, live=False, accounts=2):
    """accounts 1: one account buys and sells, every buy stopping its store; 2: see TWO."""
    one = accounts == 1; both = accounts == 2 and TWO == "both"; end = int(DAYS * 1440 + TAIL * 1440); st = [{}, {}]; listed = [set(), set()]; down = [0.0, 0.0]; s = 0; i = 0; t = 0.0; last = -1e9; seen = set()
    prof = 0.0; n = 0; used = 0.0; nb = [0] * 4; paid = 0.0; full = 0; paper = 0.0; paid_k = [0.0] * 4; paper_k = [0.0] * 4; stock = 0.0
    tot = np.zeros((2, 5)); pk = np.zeros((2, 5)); pk_all = [0, 0]; both_pk = 0; hold = [0.0] * 4; cnt = [0] * 4; trip = TRIP_MIN if WAIT is None else TRIP_OPEN
    def slots(a):
        z = np.zeros(5)
        for it in st[a].values(): z[it[4]] += np.ceil(it[3] / it[5] - 1e-9)
        return z
    rate = lambda it: it[1] * it[0][0][1]
    per_min = lambda it: it[0][0][0] * it[0][0][1] / max(it[0][0][5], 1.0)       # (the head lot's profit per minute of its wait)
    def order(it):                                                               # (larger: listed first)
        if WAIT is None or LIST_ORDER == "rate": return rate(it)
        return it[0][0][5] if LIST_ORDER == "slow" else -it[0][0][4] if LIST_ORDER == "fifo" else per_min(it)
    worth = rate if WAIT is None or LIST_ORDER == "rate" else per_min
    top = lambda a: sum(sorted((worth(it) for it in st[a].values()), reverse=True)[:SLOTS])
    while t < end:
        trips = [set(), set()]
        while i < len(C2) and C2[i][0] <= t:
            _, ki, key, u, ug, pc, v, ft, nn, cid, lv, tab, lim, fcut = C2[i]; i += 1
            if cid >= 0 and (ki, cid) in seen: continue
            if live or par[ki] is None: ok = lv          # (None: this kind on live's rule)
            else:
                a, c = par[ki][:2]; ok = u * (0.8 * ft * (nn / (nn + a) if nn + a > 0 else 1.0) - pc) >= c and (len(par[ki]) < 3 or fcut >= par[ki][2])   # (a third number: the least fair bought)
            if not ok: continue
            if cid >= 0: seen.add((ki, cid))
            b = 0 if one else (0 if len(st[0]) <= len(st[1]) else 1) if both else 1 - s; w = WAIT[i - 1] if WAIT is not None else 0.0
            it = st[b].setdefault(key, [deque(), v, ki, 0.0, tab, lim]); it[0].append([u, ug, pc, w, t, w]); it[1] = v; it[3] += u; nb[ki] += 1; paid += u * pc; paper += u * ug; paid_k[ki] += u * pc; paper_k[ki] += u * ug
            trips[b].add(int(C2[i - 1][0]))
        for a in ((0,) if one else (0, 1) if both else ()): down[a] += trip * len(trips[a])          # (a buy trip stops the store of the account that makes it)
        for a in ((0,) if one else (0, 1) if both else (s,)):
            frac = max(0.0, DT - down[a]) / DT; down[a] = max(0.0, down[a] - DT)      # (the share of this step the store is up)
            if frac <= 0: continue
            for key in list(listed[a]):
                it = st[a][key]; sell = PHI * it[1] * DT / 1440 * frac
                if WAIT is not None: it[0][0][3] -= DT * frac; sell = 1e9      # (an item's lots sell one after the other, each whole once its wait is over)
                while sell > 1e-12 and it[0] and it[0][0][3] <= 0:
                    lot = it[0][0]; x = min(sell, lot[0]); prof += x * lot[1]; lot[0] -= x; it[3] -= x; sell -= x
                    if lot[0] <= 1e-9: it[0].popleft(); hold[it[2]] += t - lot[4]; cnt[it[2]] += 1
                if not it[0]: del st[a][key]; listed[a].discard(key)
            if not one and not both and st[1 - s] and t - last >= 30 and top(1 - s) > 1.25 * top(s):
                s = 1 - s; listed = [set(), set()]; down[s] = SWAP_MIN; last = t; a = s
            if len(listed[a]) < SLOTS and len(st[a]) > len(listed[a]):
                for key in sorted((k for k in st[a] if k not in listed[a]), key=lambda k: -order(st[a][k]))[:SLOTS - len(listed[a])]: listed[a].add(key)
        if 1440 <= t < DAYS * 1440 and int(t) % 30 == 0:
            n += 1; used += len(listed[0]) + len(listed[1]); full += any(len(st[a]) >= SLOTS for a in ((0, 1) if both else (s,))); z = [slots(0), slots(1)]
            for a in (0, 1): tot[a] += z[a]; pk[a] = np.maximum(pk[a], z[a]); pk_all[a] = max(pk_all[a], z[a].sum())
            stock += sum(l[0] * l[2] for a in st for it in a.values() for l in it[0])
            both_pk = max(both_pk, z[0].sum() + z[1].sum())
        t += DT
    left = sum(l[0] * l[2] for a in st for it in a.values() for l in it[0])
    return dict(hold=[h / 60 / max(c, 1) for h, c in zip(hold, cnt)], prof=prof, left=left, earned=prof - (left if UNSOLD_LOSS else 0.0), paper=paper, paid_k=paid_k, paper_k=paper_k, stock=stock / max(n, 1), nb=nb, paid=paid, used=used / max(n, 1), full=full / max(n, 1), avg=tot / max(n, 1), pk=pk, pk_all=pk_all, both_pk=both_pk)


def show(lab, r):
    print(f"\n{lab}\n  {sum(r['nb']) / DAYS:.0f} buys a day (scrolls {r['nb'][0] / DAYS:.0f}, NX {r['nb'][1] / DAYS:.0f}, Etc {r['nb'][2] / DAYS:.0f}, equipment {r['nb'][3] / DAYS:.0f}), paid {r['paid'] / 1e6:.2f}M; if every unit sold {FC.M(r['paper'])}; profit sold {FC.M(r['prof'])}, "
          f"unsold stock {r['left'] / 1e6:.2f}M, EARNED {FC.M(r['earned'])} ({r['earned'] / DAYS / 1e6:.2f}M a day); store: {r['used']:.1f} of 18 slots in use, the seller has 18+ items {r['full']:.0%} of the time")
    print("  bag slots by tab, for an account: average | peak")
    for j, tab in enumerate(TABS):
        if r["pk"][:, j].max() > 0: print(f"    {tab:6s} {r['avg'][:, j].mean():6.1f} | {r['pk'][:, j].max():4.0f}")
    print(f"    all    {r['avg'].sum(1).mean():6.1f} | {max(r['pk_all']):4.0f}   (the two accounts together at the peak: {r['both_pk']:.0f})")


if __name__ == "__main__":
    print(f"the store sells {PHI} of an item's daily volume (an equipment copy {EQ_RATE} x its identical sales a day); {len(C2):,} offers at or under 0.80 x fair in {DAYS:.1f} days")
    show("LIVE S-curves", sim(None, live=True))
    show("A 0, C 0 for every kind (everything at or under 0.80 x fair)", sim({k: (0, 0) for k in range(4)}))
    fl = [LMIN * h for h in HOLD]; cs = [sorted({f} | {c for c in CS if c >= f}) for f in fl]
    if LMIN: print(f"\nC never under {LMIN:g} a slot-hour: scrolls {fl[0]:,.0f}, NX {fl[1]:,.0f}, Etc {fl[2]:,.0f}, equipment {fl[3]:,.0f}")
    best = {0: (20, max(1000, fl[0])), 1: (2, max(1000, fl[1])), 2: (0, fl[2]), 3: (5, max(500, fl[3]))}; cur = sim(best)["earned"]
    for rnd in range(2):
        for ki in range(4):
            for a in (AS if ki != 3 else AS[1:]):
                for c in cs[ki]:
                    if (a, c) == best[ki]: continue
                    e = sim({**best, ki: (a, c)})["earned"]
                    if e > cur: cur, best = e, {**best, ki: (a, c)}
    r = sim(best); show("THE MOST EARNED: " + "; ".join(f"{KINDS[ki].split(' (')[0]} A {best[ki][0]} C {best[ki][1]:,.0f}" for ki in range(4)), r)
    print("  by kind at that set (buys a day, paid, profit if sold): " + "; ".join(f"{KINDS[ki].split(' (')[0]} {x['nb'][ki] / DAYS:.0f}, {x['paid'] / 1e6:.2f}M, {FC.M(x['paper'])}" for ki in range(4) for x in [sim({k: (best[k] if k == ki else (0, 1e18)) for k in range(4)})]))
