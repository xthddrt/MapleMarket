"""Which C earns most once the store's 18 slots and the time a lot takes to sell are counted, for one account and for two,
with one A per kind in both (owner, 2026-12-01: "i want it refit where A is the same for all situations and C can vary
across the one account vs two account scenarios"; "what i care about is max profit considering realistic turnover"; "if
you actually remove C value in terms of a floor, what the ideal max profit outcome would be and on average at any one
point in time how many inventory in each account will have").

    MM_SELL=0.99 <repo>/.venv-research/bin/python turnover.py <repo> <cache dir with all_offers.pkl> <equipment scratch> [<the buyer's logs>]

What is maximized: the profit of the lots that are SOLD, not of the lots bought. Every lot the rule buys in the window all
four kinds share enters a replay of the store: 18 slots, each lot listed until it has had the selling time one of our
real lots of its kind needed (drawn from the buyer's log), the lots that don't fit waiting, the most profit an hour of
its kind's usual hold first. A lot counts when it sells within 3 days of the window's end; what is left is stock.
  A     one per kind, both cases: fit_ab.py's pick with no floor (measured from how the loss share falls with N).
  C     per kind = the larger of the smallest C with no losing buy at that A, and L x the slot-hours the lot uses
        (its kind's mean hours held, + one slot-hour for the trip with one account): L, what a slot-hour is charged, is
        the one number searched, 0 upward. L = 0 is "no floor".
  one account    every buy stops the store 3.3 minutes (closed for the trip, then selling again).
  two accounts   one buys, one stands as the store, each sells only what it bought; they change over when the buyer's
                 bag would fill 4+ more of the 18 slots than the seller's, 5 minutes without a store. "one store" is the
                 same with every lot on one always-open store: the most two accounts could do.
The store sells RHO of the clock while up, set so one account replays today's 29% of the time with 18+ lots.
"""
import contextlib, heapq, io, os, pickle, runpy, sys
import numpy as np
import flat_cost_all_kinds as FC, fit_ab as FA

repo = os.path.abspath(sys.argv[1]); cache, eqdir = sys.argv[2], sys.argv[3]
L = sys.argv[4] if len(sys.argv) > 4 else "/home/bob/MapleMarket-4/logs"
SLOTS, TRIP_MIN, SWAP_MIN, RHO, SELLING_NOW = 18, 3.3, 5.0, 0.80, 0.40
SLOW = {"stackable": 1 / 0.95, "NX piece": 1 / 0.92, "equip piece": 1 / 0.95} if FC.SELL == 0.99 else {}
REAL = {"stackable (stat scrolls)": "stackable", "Etc (the owner's seven)": "stackable", "non-stackable (NX, stars, bullets)": "NX piece", "equipment": "equip piece"}
argv = sys.argv[:]; sys.argv = argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_losers.py"))["buys"]
sys.argv = argv
t1r = max(b["t"] for b in buys)
med = {k: float(np.median([(max(s[3] for s in b["sold"]) - b["t"]) / 3600 for b in buys if b["kind"] == k and b["left"] == 0 and b["sold"]])) for k in set(REAL.values())}
NEED = {k: np.array([((max(s[3] for s in b["sold"]) - b["t"]) / 3600 if b["left"] == 0 and b["sold"] else (t1r - b["t"]) / 3600 + med[k]) * SELLING_NOW * SLOW.get(k, 1.0)
                     for b in buys if b["kind"] == k]) for k in set(REAL.values())}
HOLD = {k: float(np.mean([(max(s[3] for s in b["sold"]) - b["t"]) / 3600 for b in buys if b["kind"] == k and b["left"] == 0 and b["sold"]])) * SLOW.get(k, 1.0) for k in set(REAL.values())}

D = pickle.load(open(cache + "/all_offers.pkl", "rb"))
o, _ = FC.prepare(D["d"], D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms")); o = o[o.price <= FC.CAP * o.Ft]
K = {k: g.reset_index(drop=True) for k, g in o.groupby("kind")}; K["equipment"] = FA.equipment(eqdir, repo)
W0, W1 = max(g.t.min() for g in K.values()), min(g.t.max() for g in K.values()); DAYS = W1 - W0
FIT = {}
for k, g in K.items():
    g["rho"] = np.fmin(1.0, (np.fmin(g.F, g.later) / g.Ft).fillna(0.0)); fit = FA.measured(g)[1]
    Lk = FA.clean_line(g); j = FA.pick(Lk, fit[1] if fit else None)[0]; FIT[k] = (float(Lk[j, 0]), float(Lk[j, 1]))
day = lambda t: __import__("pandas").Timestamp((t - 2440587.5) * 86400, unit="s").strftime("%m-%d")
print(f"list price {FC.SELL:g} x fair; the window all four kinds share: {day(W0)} to {day(W1)} ({DAYS:.1f} days)")
print("one A per kind (no floor), the smallest C with no losing buy there, mean hours a lot holds its slot:")
for k, (a, b) in FIT.items(): print(f"  {k:36s} A {a:g}  C at least {b:,.0f}  {HOLD[REAL[k]]:.1f} h")


def bought(lam, trip):
    """Every kind's lots bought in the window at slot-hour charge lam: [(t in minutes, gain, cost, need h, priority, kind)]."""
    rng = np.random.default_rng(7); out = []; cs = {}
    for k, g in K.items():
        a, bmin = FIT[k]; c = max(bmin, lam * (HOLD[REAL[k]] + (SLOTS * TRIP_MIN / 60 if trip else 0.0))); m = FA.margin(g, a)
        idx = FA.take(g, m, c); bad = (g.gain.isna() | (g.gain < 0)).values
        while bad[idx].any():                                  # (copies: a higher C can move a buy to a bad later cut)
            c = float(m[idx][bad[idx]].max()) + 1; idx = FA.take(g, m, c)
        cs[k] = c; idx = idx[(g.t.values[idx] >= W0) & (g.t.values[idx] <= W1)]; need = rng.choice(NEED[REAL[k]], len(idx))
        stk = REAL[k] == "stackable"
        out += [((g.t.values[i] - W0) * 1440, float(g.gain.values[i]), float(g.units.values[i] * g.price.values[i]), float(n), float(g.gain.values[i]) / HOLD[REAL[k]], k,
                 str(g.key.values[i]) if stk else (k, int(i))) for i, n in zip(idx, need)]
    return sorted(out, key=lambda x: x[0]), cs


def replay(lots, mode):
    """mode "one": one account, a trip stops the store; "two": buyer and seller, own stock; "store": one always-open store.
    A slot holds every lot of one stackable item (a scroll, an Etc item: lots[i][6] is the item), in the bag and in the
    store; an NX piece or an equipment copy takes a slot each. The lots in a slot sell each at its own pace (a stack of s
    sells about s times as fast as one: mesos_filter's R(s))."""
    end = int(DAYS * 1440 + 3 * 1440); bag = [{}, {}]; listed = {}; s = 0; down = 0.0; i = 0
    sold_n = 0; sold_gain = 0.0; wait = 0.0; inv = [0.0, 0.0]; lot_n = [0.0, 0.0]; peak = [0, 0]; full = 0; n = 0; used = 0; all18 = 0
    best = lambda b: max(b, key=lambda k: max(lots[x[1]][4] for x in b[k]))
    for t in range(end):
        got = False
        while i < len(lots) and lots[i][0] <= t:
            bag[(1 - s) if mode == "two" else s].setdefault(lots[i][6], []).append([lots[i][3], i]); i += 1; got = True
        if got and mode == "one": down = TRIP_MIN
        if down > 0: down -= 1
        else:
            for k in list(listed):
                for x in listed[k]: x[0] -= RHO / 60
                for x in [x for x in listed[k] if x[0] <= 0]:
                    sold_n += 1; sold_gain += lots[x[1]][1]; wait += (t - lots[x[1]][0]) / 60
                listed[k] = [x for x in listed[k] if x[0] > 0]
                if not listed[k]: del listed[k]
            if mode == "two" and min(SLOTS, len(bag[1 - s])) - min(SLOTS, len(set(listed) | set(bag[s]))) >= 4:
                for k, v in listed.items(): bag[s].setdefault(k, []).extend(v)
                listed = {}; s = 1 - s; down = SWAP_MIN
            for k in [k for k in listed if k in bag[s]]: listed[k] += bag[s].pop(k)      # (more of an item already in the store)
            while len(listed) < SLOTS and bag[s]:
                k = best(bag[s]); listed[k] = bag[s].pop(k)
        if t < DAYS * 1440:
            n += 1; a_, b_ = len(listed) + len(bag[s]), len(bag[1 - s]); inv[s] += a_; inv[1 - s] += b_; peak[s] = max(peak[s], a_); peak[1 - s] = max(peak[1 - s], b_)
            lot_n[s] += sum(map(len, listed.values())) + sum(map(len, bag[s].values())); lot_n[1 - s] += sum(map(len, bag[1 - s].values()))
            full += len(listed) == SLOTS and len(bag[s]) > 0; used += len(listed); all18 += len(listed) == SLOTS
    left = [x[1] for v in listed.values() for x in v] + [x[1] for b in bag for v in b.values() for x in v]
    return dict(sold=sold_n, gain=sold_gain, hours=wait / max(sold_n, 1), inv=(inv[0] / n, inv[1] / n), lots=(lot_n[0] / n, lot_n[1] / n), peak=peak, full=full / n, used=used / n, all18=all18 / n,
                left=len(left), left_cost=sum(lots[j][2] for j in left), left_gain=sum(lots[j][1] for j in left))


def live_lots():
    """The live S-curves' buys in the window, the same way."""
    rng = np.random.default_rng(7); out = []
    for k, g in K.items():
        idx = np.flatnonzero(((g.live > 0) & (g.price <= g.live)).values)
        if "cid" in g and len(idx): idx = idx[np.unique(g.cid.values[idx], return_index=True)[1]]
        idx = idx[(g.t.values[idx] >= W0) & (g.t.values[idx] <= W1)]; need = rng.choice(NEED[REAL[k]], len(idx)); gn = np.nan_to_num(g.gain.values, nan=0.0)
        stk = REAL[k] == "stackable"
        out += [((g.t.values[i] - W0) * 1440, float(gn[i]), float(g.units.values[i] * g.price.values[i]), float(n), float(gn[i]) / HOLD[REAL[k]], k,
                 str(g.key.values[i]) if stk else (k, int(i))) for i, n in zip(idx, need)]
    return sorted(out, key=lambda x: x[0])


LAMS = tuple(int(x) for x in os.environ["TURN_LAMS"].split(",")) if os.environ.get("TURN_LAMS") else (0, 100, 250, 350, 500, 750, 1000, 2000)   # (TURN_LAMS, TURN_MODES: a finer look)
MODES = os.environ.get("TURN_MODES", "one,two,store").split(",")
for mode, lab, trip in (("one", "ONE ACCOUNT (every buy stops the store 3.3 min)", True), ("two", "TWO ACCOUNTS (buyer and seller, each sells its own)", False), ("store", "one always-open store, every lot on it (the most two accounts could do)", False)):
    print(f"\n{lab}\n  slot-hour charged | C: scrolls, NX, Etc, equipment | bought (a day), paid | profit if all sold | SOLD: lots, profit (a day) | left: lots, cost | slots held an account, lots in them | store full | hours buy to sale")
    if mode not in MODES: continue
    best = None; lots = live_lots(); r = replay(lots, mode)
    inv = f"{r['inv'][0]:.0f} slots, {r['lots'][0]:.0f} lots (peak {r['peak'][0]} slots)" if mode != "two" else f"{r['inv'][0]:.0f} and {r['inv'][1]:.0f} slots, {r['lots'][0]:.0f} and {r['lots'][1]:.0f} lots (peak {max(r['peak'])} slots)"
    print(f"  LIVE S-curves                              | {len(lots):5d} ({len(lots) / DAYS:4.0f}), {sum(x[2] for x in lots) / 1e6:6.2f}M | {FC.M(sum(x[1] for x in lots)):>8s} |"
          f" {r['sold']:5d}, {FC.M(r['gain']):>8s} ({r['gain'] / DAYS / 1e6:.2f}M) | {r['left']:5d}, {r['left_cost'] / 1e6:5.2f}M | {inv} | {r['full']:4.0%} | {r['hours']:5.1f}")
    for lam in LAMS:
        lots, cs = bought(lam, trip); r = replay(lots, mode)
        c = [cs[k] for k in ("stackable (stat scrolls)", "non-stackable (NX, stars, bullets)", "Etc (the owner's seven)", "equipment")]
        inv = f"{r['inv'][0]:.0f} slots, {r['lots'][0]:.0f} lots (peak {r['peak'][0]} slots)" if mode != "two" else f"{r['inv'][0]:.0f} and {r['inv'][1]:.0f} slots, {r['lots'][0]:.0f} and {r['lots'][1]:.0f} lots (peak {max(r['peak'])} slots)"
        print(f"  {lam:>5,} | {c[0]:>6,.0f}, {c[1]:>6,.0f}, {c[2]:>6,.0f}, {c[3]:>6,.0f} | {len(lots):5d} ({len(lots) / DAYS:4.0f}), {sum(x[2] for x in lots) / 1e6:6.2f}M | {FC.M(sum(x[1] for x in lots)):>8s} |"
              f" {r['sold']:5d}, {FC.M(r['gain']):>8s} ({r['gain'] / DAYS / 1e6:.2f}M) | {r['left']:5d}, {r['left_cost'] / 1e6:5.2f}M | {inv} | {r['full']:4.0%} | {r['hours']:5.1f} | slots in use {r['used']:4.1f} of 18, all 18 {r['all18']:.0%} of the time")
        if best is None or r["gain"] > best[0]: best = (r["gain"], lam, c)
    print(f"  most profit SOLD at a slot-hour of {best[1]:,}: C scrolls {best[2][0]:,.0f}, NX {best[2][1]:,.0f}, Etc {best[2][2]:,.0f}, equipment {best[2][3]:,.0f}")
