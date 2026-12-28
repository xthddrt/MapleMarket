"""Does the equipment proposal, bid = 0.80 x fair x N / (N + A) - C, carry over to stat scrolls and NX? (owner, 2026-12-01:
"i want to see what you proposed for equipments generalize for all our traded items. and how we paramterize it")

    <repo>/.venv-research/bin/python flat_cost_all_kinds.py --repo <repo> --cache <scratch dir> [--fresh] [--days 4]
    <repo>/.venv-research/bin/python flat_cost_all_kinds.py --selftest      (made-up data: checks the code runs)

Data: fit_bid_scurve.load's (every sale and offer of the traded stat scrolls, NX, stars and bullets with 10+ sales,
each against the Fair tab's fair just before it), but with EVERY offer under fair kept, not each item's cheapest quarter:
the rules here bid up to 0.80 x fair. --fresh first fetches the server's data and freezes the snapshot (fit_bid_scurve
.refresh). The load takes 4-6 GB; its result is kept in <cache>/all_offers.pkl.

Replay: an offer (a listing at a price, first seen; all its units) is bought when the rule's bid covers it. Judged by what
our store really gets: a unit nets 0.97 x list_price of min(fair, the middle of the item's sales in the next 24 h, at least its
next 5) - price (2026-12-01: checked on 221 real buys, which sold in 1.2 h (middle) at 0.977 of fair before the fee: this
judge is within 2% of what each got and calls none losing; the first one, the next 5 sales alone, put 14 of them 10%+ low:
right after a dumped lot the next 5 sales are the dump itself); never resold = no later sale; only offers with --days of
data after them, and, with --min-age, only items whose sales here began that many days before (a fair in its first days). N = the item's sales before the offer, each weighing
0.5 ^ (age in days / 4), as equip_feed's. A lot is bought under (A, C) when units x (0.80 x fair x N / (N + A) - price)
>= C: C is a cost per lot (one trip, one slot). shortcut: an offer repriced is a new offer here (the lots carry no
listing id), so a listing can be bought twice, the same for every rule; the owner's seven Etc items are not in this load.
"""
import argparse, os, pickle, sqlite3, sys
import numpy as np, pandas as pd

AS = (0, 0.5, 1, 2, 3.5, 5, 8, 12, 20)
CS = (0, 500, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 35000, 50000)
SELL = float(os.environ.get("MM_SELL", "0.98"))   # our store's price against fair (the real buys at 0.98: 0.977); MM_SELL=1: at fair


def list_price(x):
    """Our store's price for a fair x: SELL x fair rounded down to 3 leading digits then 9s, as buy_rule.store_price
    (MM_SELL=0.99: owner, 2026-12-01, "it is now 1% discount rounded down 3 digits + 999s"; before 2026-12-01 the 0.98
    runs here took 0.98 x fair unrounded, about 0.2% more)."""
    x = np.asarray(x, float)
    p = np.floor(SELL * np.nan_to_num(x, nan=1.0) + 1e-9); step = 10.0 ** np.maximum(np.floor(np.log10(np.maximum(p, 1))) + 1 - 3, 0)
    return np.where(np.isfinite(x), np.where(step == 1, np.maximum(p, 1), np.floor((p + 1) / step) * step - 1), np.nan)
KS = (0, 5000, 10000)          # the real cost of a buy the net is also shown after
HALF_D, CAP = 4.0, 0.80
M = lambda v: f"{v / 1e6:+.2f}M"


def load(repo, cache, fresh):
    sys.path[:0] = [os.path.join(repo, "research", "optimize"), repo]
    import fit_bid_scurve as FB
    if fresh:
        FB.refresh()
    FB.wq = lambda r, w, p: 2.0          # (the cut per item: every offer under fair, not its cheapest quarter)
    os.cpu_count = lambda: 2             # (the load's pool: 2 processes, for a machine with 8 GB)
    base = FB.load(sqlite3.connect(FB.mm_paths.ro_uri(), uri=True))
    d = base[(base.src == "sale") | (base.r <= CAP)][["key", "t", "lp", "units", "src", "fair", "stk"]].reset_index(drop=True)
    out = {"d": d, "t_end": float(base.attrs["t_end"])}
    pickle.dump(out, open(os.path.join(cache, "all_offers.pkl"), "wb"))
    return out


def prepare(d, t_end, days, repo, first=None, first_ms=None, judged=True):
    """The judged offers with price, fair F, the trigger's fair Ft (a new NX item's is cut: buy_rule.new_nx_share, with
    first: {key: first seen, ms}), N, the next 24 h of sales' middle, the live bid and the kind. Judged: an item that
    sells 5+ times a day needs one day of data after the offer (the judge's 24 h), any other item `days`."""
    sys.path[:0] = [repo]
    import buy_rule as BR
    d = d.copy(); d["price"] = 10 ** d.lp; d["F"] = 10 ** d.fair
    sales = d[d.src == "sale"].sort_values("t")
    by = {k: (g.t.values, g.price.values) for k, g in sales.groupby("key")}
    need = d.key.map({k: 1.0 if len(T) / max(T[-1] - T[0], 1.0) >= 5 else days for k, (T, P) in by.items()}).fillna(days)
    if not judged: need = 0.0                   # (every offer seen: for expected profit at our list price)
    # JUDGE_EARLY=1 (owner, 2026-12-01: "literarly all the data we have"): a newer offer counts too once 5 later sales of its item are seen
    early = os.environ.get("JUDGE_EARLY") == "1"; d["wait"] = d.t > t_end - need
    o = d[(d.src == "offer") & (early | ~d.wait) & (d.price <= CAP * d.F)].sort_values("t").reset_index(drop=True)
    later, N, age, seen = np.full(len(o), np.nan), np.zeros(len(o)), np.zeros(len(o)), np.zeros(len(o))
    for key, idx in o.groupby("key").indices.items():
        T, P = by.get(key, (np.array([]), np.array([])))
        if not len(T): continue
        t = o.t.values[idx]; i = np.searchsorted(T, t, "right")
        cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / HALF_D))])
        N[idx] = cum[i] * 2.0 ** (-(t - T[0]) / HALF_D); age[idx] = t - T[0]; seen[idx] = len(T) - i
        for j, ii, e in zip(idx, i, np.searchsorted(T, t + 1.0, "right")):
            if ii < len(T): later[j] = np.median(P[ii:max(ii + 5, e)])      # the next 24 h of sales, at least the next 5
    o["later"], o["N"], o["age"] = later, N, age
    o = o[~o.wait.values | (seen >= 5)].reset_index(drop=True)
    o["gain"] = np.where(o.later.notna(), o.units * (0.97 * list_price(np.fmin(o.F, o.later)) - o.price), np.nan)   # NaN: never resold
    import trade_items
    etc = np.array([trade_items.is_etc(k) for k in o.key.values], bool)       # (only lean_offers.py's lots hold them)
    share = np.ones(len(o))                                                   # the live trigger's cut of a new NX item's fair
    if first:
        for j in np.flatnonzero(~o.stk.values & ~etc & ~np.isin(o.key.astype(int).values // 10000, (207, 233))):
            share[j] = BR.new_nx_share(BR.first_seen_new(first.get(o.key.values[j]), first_ms), (o.t.values[j] - 2440587.5) * 86400e3)
    o["Ft"] = o.F * share
    Ft, live = o.Ft.values, np.zeros(len(o))
    for stk in (True, False):
        lo, top, mid, g = BR.s_curve(stk)
        k = (o.stk.values == stk) & (Ft >= (BR.STACK_MIN_FAIR if stk else BR.PIECE_MIN_FAIR))
        live[k] = np.minimum(BR.S_CEILING, lo + (top - lo) / (1 + (mid / Ft[k]) ** g)) * Ft[k]
    if etc.any():
        lo, top, mid, g = BR.s_curve(True, next(iter(trade_items.ETC_IDS)))
        live[etc] = np.where(Ft[etc] >= BR.STACK_MIN_FAIR, np.minimum(BR.S_CEILING, lo + (top - lo) / (1 + (mid / Ft[etc]) ** g)) * Ft[etc], 0)
    o["live"] = live
    o["kind"] = np.where(etc, "Etc (the owner's seven)", np.where(o.stk, "stackable (stat scrolls)", "non-stackable (NX, stars, bullets)"))
    return o, float(o.t.max() - o.t.min()) if len(o) else 0.0


def score(b):
    """(buys, units, paid, net, losing, lost mesos, never resold, their cost) of the lots bought."""
    un = b.gain.isna(); lose = b.gain < 0
    return (len(b), float(b.units.sum()), float((b.units * b.price).sum()), float(np.nansum(b.gain) - (b.units * b.price)[un].sum()),
            int(lose.sum()), float(-b.gain[lose].sum()), int(un.sum()), float((b.units * b.price)[un].sum()))


def line(s, full=True):
    out = f"{s[0]:6d} buys  paid {s[2] / 1e6:7.2f}M  net {M(s[3]):>9s}  losing {s[4]:4d} ({abs(s[5]) / 1e6:.2f}M)  never resold {s[6]:3d} ({s[7] / 1e6:.2f}M)"
    return out + (f"  {s[1]:,.0f} units; net after a cost a buy of " + " / ".join(f"{k / 1e3:.0f}k {M(s[3] - k * s[0])}" for k in KS[1:]) if full else "")


def rule(o, a, c):
    return o[o.units.values * (CAP * o.Ft.values * o.N.values / (o.N.values + a) - o.price.values) >= c] if a else o[o.units.values * (CAP * o.Ft.values - o.price.values) >= c]


def report(o, days_span):
    print(f"judged offers at or under 0.80 x fair: {len(o):,} of {o.key.nunique()} items over {days_span:.1f} days")
    for kind, g in o.groupby("kind"):
        print(f"\n===== {kind}: {len(g):,} offers, {g.key.nunique()} items; fair a unit: quarter {g.F.quantile(.25):,.0f}, middle {g.F.median():,.0f}, three quarters {g.F.quantile(.75):,.0f};"
              f" units a lot: middle {g.units.median():.0f}, mean {g.units.mean():.1f}; N: tenth {g.N.quantile(.1):.1f}, quarter {g.N.quantile(.25):.1f}, middle {g.N.median():.1f}")
        lv = g[(g.live > 0) & (g.price <= g.live)]
        print("  LIVE S-curve         " + line(score(lv)))
        print("  live's losing buys by the days since the item's sales began here: " + ", ".join(f"{lab} {int((x.gain < 0).sum())} of {len(x)}" for lab, x in
              (("under 1", lv[lv.age < 1]), ("1-2", lv[(lv.age >= 1) & (lv.age < 2)]), ("2-4", lv[(lv.age >= 2) & (lv.age < 4)]), ("4+", lv[lv.age >= 4]))))
        res = {}
        for a in AS:
            for c in CS:
                res[(a, c)] = score(rule(g, a, c))
        print("  THE GRID  bid = 0.80 x fair x N / (N + A) - C a lot   (* = no losing and no never-resold buy)")
        for a in AS:
            for c in CS:
                s = res[(a, c)]
                print(f"  {'*' if s[4] == 0 and s[6] == 0 else ' '} A {a:<4} C {c:>6,}  " + line(s, False))
        print(f"  the equipment pair (A 3.5, C 10,000): " + line(res[(3.5, 10000)]))
        for k in KS:
            best = max(res, key=lambda z: res[z][3] - k * res[z][0])
            clean = [z for z in res if res[z][4] == 0 and res[z][6] == 0 and res[z][0] > 0]
            bc = max(clean, key=lambda z: res[z][3] - k * res[z][0]) if clean else None
            print(f"  best after a real cost of {k:>6,} a buy: A {best[0]} C {best[1]:,}: {M(res[best][3] - k * res[best][0])} ({res[best][0]} buys, losing {res[best][4]}, never {res[best][6]});"
                  f" live {M(score(lv)[3] - k * len(lv))}; best with no bad buy: " + (f"A {bc[0]} C {bc[1]:,}: {M(res[bc][3] - k * res[bc][0])} ({res[bc][0]} buys)" if bc else "none"))
        # held out: each half's best pair (after 5,000 a buy) on the other half
        mt = (g.t.min() + g.t.max()) / 2
        for lab, f, t in (("first half's best on the second", g[g.t < mt], g[g.t >= mt]), ("second half's best on the first", g[g.t >= mt], g[g.t < mt])):
            if not len(f) or not len(t): continue
            b = max(((a, c) for a in AS for c in CS), key=lambda z: (lambda s: s[3] - 5000 * s[0])(score(rule(f, *z))))
            s, l = score(rule(t, *b)), score(t[(t.live > 0) & (t.price <= t.live)])
            print(f"  {lab}: A {b[0]} C {b[1]:,} -> {M(s[3] - 5000 * s[0])} after 5k a buy ({s[0]} buys, losing {s[4]}, never {s[6]}); live there {M(l[3] - 5000 * l[0])} ({l[0]} buys, losing {l[4]}, never {l[6]})")
        # where the bad buys sit: every offer under 0.80 x fair, by fair and by price / fair
        print("  every offer at or under 0.80 x fair, by fair a unit and price / fair: lots | net | losing | never resold")
        g = g.assign(r=g.price / g.F)
        for flo, fhi in ((0, 10e3), (10e3, 30e3), (30e3, 100e3), (100e3, 300e3), (300e3, 1e12)):
            row = []
            for rlo, rhi in ((0, 0.4), (0.4, 0.6), (0.6, 0.7), (0.7, 0.8001)):
                s = score(g[(g.F >= flo) & (g.F < fhi) & (g.r >= rlo) & (g.r < rhi)])
                row.append(f"{rlo:.1f}-{min(rhi, .8):.1f}: {s[0]:5d} | {M(s[3]):>8s} | {s[4]:4d} | {s[6]:3d}")
            print(f"    fair {flo / 1e3:>4.0f}k-{min(fhi, 9.99e6) / 1e3:>5.0f}k   " + "    ".join(row))
        print("  by N (flat 0.80, no cost): lots | net | losing | never resold")
        for nlo, nhi in ((0, 5), (5, 10), (10, 20), (20, 50), (50, 1e9)):
            s = score(g[(g.N >= nlo) & (g.N < nhi)])
            print(f"    N {nlo:>3}-{min(nhi, 999):>3.0f}: {s[0]:6d} | {M(s[3]):>8s} | {s[4]:4d} | {s[6]:3d}")
    print("\nEND OF REPORT")


def selftest():
    rng = np.random.default_rng(1); rows = []
    for key, stk, f in (("2040001", True, 4.5), ("2040002", True, 4.0), ("1002999", False, 5.3)):
        ts = np.sort(rng.uniform(0, 20, 300))
        rows += [dict(key=key, t=t, lp=f + rng.normal(0, .05), units=1.0, src="sale", fair=f, stk=stk) for t in ts]
        rows += [dict(key=key, t=t, lp=f + np.log10(rng.uniform(.3, .8)), units=float(rng.integers(1, 5)), src="offer", fair=f, stk=stk) for t in rng.uniform(1, 19, 200)]
    return {"d": pd.DataFrame(rows), "t_end": 20.0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.getcwd()); ap.add_argument("--cache", default="."); ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--days", type=float, default=4.0); ap.add_argument("--selftest", action="store_true"); ap.add_argument("--min-age", type=float, default=0.0)
    a = ap.parse_args()
    repo = os.path.abspath(a.repo)
    pk = os.path.join(a.cache, "all_offers.pkl")
    D = selftest() if a.selftest else pickle.load(open(pk, "rb")) if os.path.exists(pk) and not a.fresh else load(repo, a.cache, a.fresh)
    d = D["d"]
    print(f"data: {d.key.nunique()} items, {(d.src == 'sale').sum():,} sales, {(d.src == 'offer').sum():,} offers at or under 0.80 x fair, julian days {d.t.min():.2f} to {D['t_end']:.2f}; "
          f"judged: offers with {a.days:g}+ days after them")
    o, span = prepare(d, D["t_end"], a.days, repo, D.get("first"), D.get("first_ms"))
    if a.min_age:
        n0 = len(o); o = o[o.age >= a.min_age]; print(f"only items whose sales here began {a.min_age:g}+ days before the offer: {len(o):,} of {n0:,} offers")
    assert a.selftest is False or (len(o) > 100 and o.N.max() > 5 and np.isfinite(o.later).mean() > 0.9), "selftest: the replay rows look wrong"
    report(o, span)
