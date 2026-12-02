"""The floor cost of a buy with TWO accounts that each keep their own store and sell only what they buy, both with mesos
for every order, no hand-over (owner, 2026-12-01: "no there won't be any swaps. each account will only list and sell what
they buy. so re-assess the floor c in that case. assuming both accounts has full meso buy all all the buy orders").

    <repo>/.venv-research/bin/python two_stores.py <repo> <cache dir with all_offers.pkl> <equipment scratch> [<the buyer's logs folder>]

The model: an order goes to the account holding fewer lots; that account's store is down for the trip and its restart
(TRIP_MIN), the other's stands. The cost of a buy is floor_cost.py's: a slot-hour costs only while the account's 18 slots
are full, (share of the time an account holds 18+ lots) x (what the weakest quarter of our lots earns an hour held), for
the hours the lot is held + the slot-hours its trip stops. Half the lots and half the trips on each account make "full"
rare at today's buys, but a lower floor buys more, which fills the stores: so the floor is taken where the two meet
(the buys the fitted rule makes at a floor = the buys that make that floor).
Replay: the real buys at their real times (x a volume multiple: copies shifted in time), each lot needing the selling
time it really took (hours held x 40%); a store up sells RHO of the clock, set so one account replays today's 29% full.
"""
import contextlib, io, os, pickle, runpy, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[:]
L = argv[4] if len(argv) > 4 else "/home/bob/MapleMarket-4/logs"
sys.argv = argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(HERE, "real_losers.py"))["buys"]
sys.argv = argv
t0, t1 = buys[0]["t"], max(b["t"] for b in buys)
days = (t1 - t0) / 86400
SELLING_NOW, SLOTS, TRIP_MIN, DT, FULL_NOW = 0.40, 18, 3.3, 60.0, 0.29
# MM_SELL=1 (the store lists at fair, not 2% under): a lot takes longer to sell, as the market's rows do right at fair
# against 1-5% under (research/sell_price/README.md, middle hours 3.1 against 1.6; equipment 9.7 against 9.5), and brings 2% more
AT_FAIR = float(os.environ.get("MM_SELL", "0.98")) >= 1
SLOW = {"stackable": 3.1 / 1.6, "NX piece": 3.1 / 1.6, "equip piece": 9.7 / 9.5} if AT_FAIR else {}
slow = lambda k: SLOW.get(k, 3.1 / 1.6) if AT_FAIR else 1.0
HOLD = {"stackable": 2.4 * slow("stackable"), "Etc": 2.4 * slow("stackable"), "non-stackable": 3.4 * slow("NX piece"), "equipment": 7.0 * slow("equip piece")}   # mean hours a lot is held (floor_cost.py's, slowed at fair)
_done = [b for b in buys if b["left"] == 0 and b["sold"]]
WEAK = float(np.quantile([(b["got"] * (1 / 0.98 if AT_FAIR else 1) - b["units"] * b["price_each"]) / max((max(s[3] for s in b["sold"]) - b["t"]) / 3600 * slow(b["kind"]), 0.05) for b in _done], .25))   # the weakest quarter's profit a lot-hour
med = {k: float(np.median([(max(s[3] for s in b["sold"]) - b["t"]) / 3600 for b in buys if b["kind"] == k and b["left"] == 0 and b["sold"]])) for k in ("stackable", "NX piece", "equip piece")}
LOTS = sorted((b["t"], ((max(s[3] for s in b["sold"]) - b["t"]) / 3600 if b["left"] == 0 and b["sold"] else (t1 - b["t"]) / 3600 + med.get(b["kind"], 1.0)) * SELLING_NOW, slow(b["kind"]))
              for b in buys)


def stream(mult, slowed=True):
    """The real buys x mult: whole copies shifted by 97 minutes each, the last one thinned."""
    out = []
    for c in range(int(np.ceil(mult))):
        keep = 1.0 if c + 1 <= mult else mult - c
        for i, (t, need, sl) in enumerate(LOTS):
            if (i * 0.6180339887) % 1.0 < keep:
                out.append((t0 + (t - t0 + c * 97 * 60) % (t1 - t0), need * (sl if slowed else 1.0)))
    return sorted(out)


def replay(mult, accounts, rho, slowed=True):
    """(share of account-time with 18+ lots, mean lots an account, mean hours from buy to sale)."""
    lots = stream(mult, slowed); acc = [[] for _ in range(accounts)]; down = [0.0] * accounts
    i = full = n = 0; held = []; waits = []
    for t in np.arange(t0, t1, DT):
        while i < len(lots) and lots[i][0] <= t:
            a = min(range(accounts), key=lambda k: len(acc[k]))
            acc[a].append([lots[i][1], lots[i][0]]); down[a] = TRIP_MIN * 60; i += 1
        for a in range(accounts):
            if down[a] > 0:
                down[a] -= DT
            else:
                for x in acc[a][:SLOTS]:
                    x[0] -= DT / 3600 * rho
                waits += [(t - x[1]) / 3600 for x in acc[a][:SLOTS] if x[0] <= 0]
                acc[a] = [x for x in acc[a] if x[0] > 0]
            full += len(acc[a]) >= SLOTS; n += 1; held.append(len(acc[a]))
    return full / n, float(np.mean(held)), float(np.mean(waits)) if waits else float("nan")


rho = min((abs(replay(1.0, 1, r, False)[0] - FULL_NOW), r) for r in (0.50, 0.60, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00))[1]
one = replay(1.0, 1, rho, False)
print(f"{len(LOTS)} real buys over {days:.1f} days ({len(LOTS) / days:.0f} a day). One account replayed: a store up sells {rho:.0%} of the clock -> 18+ lots {one[0]:.0%} of the time (really {FULL_NOW:.0%}), {one[1]:.1f} lots held, {one[2]:.1f} h from buy to sale")
print(("LISTING AT FAIR: lots held " + ", ".join(f"{k} x {v:.2f}" for k, v in SLOW.items()) + f" as long; the weakest quarter earns {WEAK:,.0f} a lot-hour\n" if AT_FAIR else f"the weakest quarter earns {WEAK:,.0f} a lot-hour\n") + "two accounts, each its own store: buys a day (x today's) | an account holds 18+ lots | lots an account | hours from buy to sale | floor: scrolls and Etc, NX, equipment")
floor = lambda f: {k: f * WEAK * (h + SLOTS * TRIP_MIN / 60) for k, h in HOLD.items()}
MULTS = (0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0); FULL = {}
for m in MULTS:
    f, h, w = replay(m, 2, rho); FULL[m] = f; fl = floor(f)
    print(f"  {m * len(LOTS) / days:5.0f} (x {m:4.2f}) | {f:5.1%} | {h:5.1f} | {w:4.1f} | {fl['stackable']:>6,.0f}, {fl['non-stackable']:>6,.0f}, {fl['equipment']:>6,.0f}")

# where the two meet: the rule fitted at a floor, the buys it makes against live's
if len(argv) > 3:
    sys.path[:0] = [HERE]
    import flat_cost_all_kinds as FC, fit_ab as FA
    repo = os.path.abspath(argv[1]); D = pickle.load(open(argv[2] + "/all_offers.pkl", "rb"))
    o, _ = FC.prepare(D["d"], D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms")); o = o[o.price <= FC.CAP * o.Ft]
    K = [(k, g.reset_index(drop=True)) for k, g in o.groupby("kind")] + [("equipment", FA.equipment(argv[3], repo))]
    live = 0.0; meas = {}
    for k, g in K:
        lk = np.flatnonzero(((g.live > 0) & (g.price <= g.live)).values)
        if "cid" in g: lk = lk[np.unique(g.cid.values[lk], return_index=True)[1]]
        live += len(lk) / (g.t.max() - g.t.min())
        g["rho"] = np.fmin(1.0, (np.fmin(g.F, g.later) / g.Ft).fillna(0.0)); fit = FA.measured(g)[1]; meas[k] = fit[1] if fit else None
    print(f"\nthe replay's live S-curves make {live:.0f} buys a day (the buyer really made {len(LOTS) / days:.0f}). The rule fitted at each floor:")
    print("share full assumed | floor: scrolls and Etc, NX, equipment | buys a day it makes (x live's) | share full those buys give")
    best = None
    for f in (0.0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.13, 0.17, 0.22):
        fl = floor(f); per = 0.0; picks = []
        for k, g in K:
            fk = next(v for n, v in fl.items() if k.startswith(n)); Lk = FA.clean_line(g, fk); j = FA.pick(Lk, meas[k])[0]
            per += Lk[j, 2] / (g.t.max() - g.t.min()); picks.append((k[:6], float(Lk[j, 0]), float(Lk[j, 1])))
        m = per / live; got = float(np.interp(m, MULTS, [FULL[x] for x in MULTS]))
        print(f"  {f:5.0%} | {fl['stackable']:>6,.0f}, {fl['non-stackable']:>6,.0f}, {fl['equipment']:>6,.0f} | {per:5.0f} (x {m:4.2f}) | {got:5.1%}   " + "; ".join(f"{k} A {a:g} C {b:,.0f}" for k, a, b in picks))
        if best is None or abs(got - f) < best[0]: best = (abs(got - f), f, fl, m)
    _, f, fl, m = best
    print(f"\nTHEY MEET near {f:.0%} full: floor scrolls and Etc {fl['stackable']:,.0f}, NX {fl['non-stackable']:,.0f}, equipment {fl['equipment']:,.0f} (at x {m:.2f} live's buys)")
