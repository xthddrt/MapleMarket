"""Per kind, the A and B of   bid for a lot = 0.80 x fair x N / (N + A) - B   that earn the most with no losing and no
never-resold buy (owner, 2026-12-01: "per each category you can choose a and b ... that maximizes profit while having no
losing trades"; "a good thorough search backed by a logical intuitive reasoning (so don just search all pairs and overfit
that way)"; "i want it to be fitted over all data").

    <repo>/.venv-research/bin/python fit_ab.py <repo> <cache dir with all_offers.pkl> [<equipment scratch: rows_zero.pkl, state.db> [floor]]

floor: B never under what a buy costs us (owner, 2026-12-01: "for C value, there is a floor. the floor is cost of the trip
to go buy it and the cost of listing it and holding a slot up ... use that as a limit"): FLOOR, from floor_cost.py.

What each number is for, and how it is found (no grid of pairs):
  A  how many recent sales' worth of doubt the fair carries: with few sales the fair overstates what a lot resells for.
     MEASURED first: per band of N, the share of lots that lose at a flat 0.80 x fair and the low end (5%) of
     resale / fair, and the A whose N / (N + A) follows that low end.
  B  what a share of fair cannot cover, a fixed amount per buy. SOLVED for each A: the smallest B that leaves no bad
     buy is the largest margin (0.80 x fair x N / (N + A) - price, x units) among the bad lots, + 1. So every A has one
     best clean B, and the search is one line over 100 values of A.
  The pick: not the line's single highest point (one lot decides it) but, in the stretch of A that earns within 5% of
  it, the A nearest the measured one (the stretch's middle when nothing could be measured); B as solved there.
  Held out: each day left out in turn, the same pick made on the other days and counted on the day left out, with B as
  solved and with a margin on it (x 1.5, x 2).
Lots: flat_cost_all_kinds.prepare's (its judge; a new NX item's fair cut as the live trigger does); equipment: fit_zero.py's
rows (copies with 4+ days after them; a copy is bought at its first listing or price cut the bid covers).
"""
import os, pickle, sqlite3, sys
import numpy as np, pandas as pd
import flat_cost_all_kinds as FC

CAP = FC.CAP
AG = np.unique(np.round(np.concatenate([[0.0], np.geomspace(0.25, 300, 99)]), 2))
BANDS = (0, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1e9)
M = FC.M
FLOOR = {"stackable": 7000, "Etc": 7000, "non-stackable": 9000, "equipment": 17000}   # floor_cost.py, 2026-12-01 (7,126 / 9,163 / 16,714)


def margin(g, a):
    n = g.N.values
    return g.units.values * (CAP * g.Ft.values * np.where(n + a > 0, n / np.maximum(n + a, 1e-12), 1.0) - g.price.values)   # (A 0: a flat 0.80)


def take(g, m, b):
    """The lots bought at margin >= b: every lot, or a copy's first one (equipment: cid)."""
    k = np.flatnonzero(m >= b)
    if "cid" in g and len(k):
        k = k[np.unique(g.cid.values[k], return_index=True)[1]]
    return k


def score(g, k):
    gain, cost = g.gain.values[k], (g.units.values * g.price.values)[k]
    un = np.isnan(gain); lose = gain < 0
    return dict(buys=len(k), paid=float(cost.sum()), net=float(np.nansum(gain) - cost[un].sum()), losing=int(lose.sum()),
                lost=float(-gain[lose].sum()), never=int(un.sum()))


def line(s):
    return f"{s['buys']:5d} buys  paid {s['paid'] / 1e6:6.2f}M  net {M(s['net']):>8s}  losing {s['losing']:3d} ({s['lost'] / 1e6:.2f}M)  never resold {s['never']:2d}"


def solve_b(g, a, bad, floor=0.0):
    """The clean B that earns the most at this A, and its lots: the smallest one that drops every bad lot; for copies
    (a higher B can move a buy to a later, cheaper cut) each bad lot's margin + 1 is tried."""
    m = margin(g, a)
    if "cid" not in g:
        b = max(floor, float(m[bad].max()) + 1) if bad.any() else float(floor)
        return b, take(g, m, b)
    best = None
    for b in sorted({float(floor)} | {float(x) + 1 for x in m[bad] if x + 1 >= floor}):
        k = take(g, m, b)
        if not bad[k].any():
            n = float(np.nansum(g.gain.values[k]))
            if best is None or n > best[0]:
                best = (n, b, k)
    return best[1], best[2]


def clean_line(g, floor=0.0):
    """[A, B*, buys, net] for every A of the grid."""
    bad = (g.gain.isna() | (g.gain < 0)).values
    out = []
    for a in AG:
        b, k = solve_b(g, a, bad, floor)
        out.append((a, b, len(k), float(np.nansum(g.gain.values[k]))))
    return np.array(out)


def pick(L, a_meas=None):
    """In the stretch around the best A that earns within 5% of it: the A nearest the measured one (its middle, in log A,
    without one)."""
    i = int(L[:, 3].argmax()); ok = L[:, 3] >= 0.95 * L[i, 3]
    lo = hi = i
    while lo > 0 and ok[lo - 1]: lo -= 1
    while hi < len(L) - 1 and ok[hi + 1]: hi += 1
    aim = np.log1p(a_meas) if a_meas is not None else (np.log1p(L[lo, 0]) + np.log1p(L[hi, 0])) / 2
    j = lo + int(np.abs(np.log1p(L[lo:hi + 1, 0]) - aim).argmin())
    return j, lo, hi, i


def measured(g):
    """Per band of N: lots, the share losing at a flat 0.80 x fair, the 5% low of resale / fair; and the A (with a level c)
    whose c x N / (N + A) follows that low end."""
    rows = []
    for lo, hi in zip(BANDS, BANDS[1:]):
        x = g[(g.N >= lo) & (g.N < hi)]
        if len(x) >= 20:
            rows.append((float(x.N.median()), len(x), float((x.gain.isna() | (x.gain < 0)).mean()), float(x.rho.quantile(.05)), lo, hi))
    if len(rows) < 3:
        return rows, None
    n, w, low = (np.array([r[i] for r in rows]) for i in (0, 1, 3))
    best = None
    for a in AG:
        f = n / (n + a); c = min(1.0, float((w * f * low).sum() / (w * f * f).sum()))
        e = float((w * (low - c * f) ** 2).sum())
        if best is None or e < best[0]:
            best = (e, a, c)
    return rows, best


def judged(R, end):
    """The rows whose resale can be known: 4 days old, or (JUDGE_EARLY=1, rows_now.pkl) 5 later identical sales seen."""
    old = (end - R.t) / 86400e3 >= 4.0
    return R[old | (R.nxn >= 5)] if os.environ.get("JUDGE_EARLY") == "1" and "nxn" in R else R[old]


def equipment(scratch, repo):
    sys.path[:0] = [repo]
    import equip_feed as EF
    R = pd.read_pickle(os.path.join(scratch, os.environ.get("EQ_ROWS", "rows_zero.pkl")))   # (EQ_ROWS=rows_all.pkl: every list fair, 2026-12-01)
    end = sqlite3.connect(f"file:{scratch}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
    R = judged(R, end).sort_values("t", kind="stable").reset_index(drop=True)
    fc = np.fmin(R.sell, R.sv)
    st_ = sqlite3.connect(f"file:{scratch}/state.db?mode=ro", uri=True); grp = []      # (a copy's identical-copies group: copies of one group sell one after the other)
    for item, serial, seller in R["copy"]:
        c = st_.execute("SELECT cell FROM e_copy WHERE item = ? AND serial = ? AND seller = ? LIMIT 1", (int(item), serial, seller)).fetchone()
        grp.append(f"{item}:{c[0]}" if c and c[0] is not None else f"{item}:{serial}:{seller}")
    g = pd.DataFrame({"key": R["item"].astype(str), "t": R.t / 86400e3 + 2440587.5, "price": R.p, "units": 1.0, "Ft": fc, "F": R["list"], "N": R.N, "grp": grp,
                      "later": R.R, "cid": R.cid, "kind": "equipment", "sell": R.sell, "next_h": R.next_h})
    # (R["list"] is the store's price at 0.98 of the copy's list fair, R.sell; at fair: the store's price of R.sell itself)
    # (was 0.97 x SELL x min(R["list"], R.R) until 2026-12-01: R["list"] already is the store's price, so the discount was taken twice)
    g["gain"] = np.where(R.R.notna(), 0.97 * np.fmin(FC.list_price(R.sell), R.R) - R.p, np.nan)
    c = EF.CURVE; base = fc * R.N / (R.N + EF.CHANCE_A)
    g["live"] = np.where(R.sell >= EF.MIN_FAIR, np.minimum(c["cap"], c["lo"] + (c["hi"] - c["lo"]) / (1 + (c["mid"] / base) ** c["g"])) * base, 0.0)   # (live: list fair 60,000+)
    return g


if __name__ == "__main__":
    repo = os.path.abspath(sys.argv[1])
    D = pickle.load(open(sys.argv[2] + "/all_offers.pkl", "rb"))
    o, span = FC.prepare(D["d"], D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms"))
    o = o[o.price <= CAP * o.Ft]                 # (no A or B bids over 0.80 x the trigger's fair)
    kinds = [(k, g.reset_index(drop=True)) for k, g in o.groupby("kind")]
    if len(sys.argv) > 3:
        kinds.append(("equipment (3+ identical sales, list fair 60k+)", equipment(sys.argv[3], repo)))
    day = lambda t: pd.Timestamp((t - 2440587.5) * 86400, unit="s").tz_localize("UTC").tz_convert("America/Chicago").strftime("%m-%d %H:%M")
    use_floor = len(sys.argv) > 4 and sys.argv[4].startswith("floor")
    if use_floor and ":" in sys.argv[4]:          # floor:<scrolls>,<Etc>,<NX>,<equipment> (two_accounts.py's: floor:3000,3000,4500,8500)
        FLOOR.update(zip(("stackable", "Etc", "non-stackable", "equipment"), map(float, sys.argv[4].split(":")[1].split(","))))
    for kind, g in kinds:
        floor = float(next(v for k, v in FLOOR.items() if kind.startswith(k))) if use_floor else 0.0
        g = g.copy(); g["rho"] = np.fmin(1.0, (np.fmin(g.F, g.later) / g.Ft).fillna(0.0))
        bad = (g.gain.isna() | (g.gain < 0)).values
        lk = np.flatnonzero((g.live > 0) & (g.price <= g.live).values)
        if "cid" in g and len(lk):
            lk = lk[np.unique(g.cid.values[lk], return_index=True)[1]]
        print(f"\n===== {kind}: {len(g):,} judged lots at or under 0.80 x fair, {day(g.t.min())} to {day(g.t.max())}; bad if bought: {int(bad.sum())}")
        print(f"  live S-curve:            {line(score(g, lk))}")
        rows, fit = measured(g)
        print("  by N: lots | losing at a flat 0.80 x fair | the 5% low of resale / fair")
        for n, cnt, lose, low, lo, hi in rows:
            print(f"    N {lo:>3.0f}-{min(hi, 9999):<4.0f} (middle {n:6.1f}): {cnt:5d} | {lose:5.1%} | {low:.2f}")
        if fit:
            print(f"  measured: the low end follows {fit[2]:.2f} x N / (N + {fit[1]:g})")
        L = clean_line(g, floor)
        if use_floor: print(f"  B never under the floor of {floor:,.0f} a buy")
        j, lo, hi, i = pick(L, fit[1] if fit else None)
        print("  the clean line (A: its B, buys, net): " + "; ".join(f"{a:g}: {b:,.0f}, {n:.0f}, {M(v)}" for a, b, n, v in L[::4]))
        print(f"  its highest point: A {L[i, 0]:g}, B {L[i, 1]:,.0f}: {M(L[i, 3])}; within 5% of it from A {L[lo, 0]:g} to {L[hi, 0]:g}")
        a, b = float(L[j, 0]), float(L[j, 1])
        sp, sl = score(g, take(g, margin(g, a), b)), score(g, lk)
        print(f"  THE PICK  A {a:g}, B {b:,.0f}:  {line(sp)}")
        if use_floor: print(f"  after the floor cost of every buy: the pick {M(sp['net'] - floor * sp['buys'])}, live {M(sl['net'] - floor * sl['buys'])}")
        m0 = margin(g, a); worst = np.argsort(-np.where(bad, m0, -np.inf))[:3]
        print("  what sets B there (the bad lots with the largest margin): " + "; ".join(
            f"{g.key.values[w]} {day(g.t.values[w])} price {g.price.values[w]:,.0f} fair {g.Ft.values[w]:,.0f} N {g.N.values[w]:.1f} margin {m0[w]:,.0f}" for w in worst if bad[w]))
        # each day left out: the pick made on the other days, counted on that day
        d = np.floor(g.t.values - 0.25).astype(int)          # (days in US Central time, about)
        tot = {f: dict(buys=0, paid=0.0, net=0.0, losing=0, lost=0.0, never=0) for f in (1.0, 1.5, 2.0)}
        picks = []
        for dd in np.unique(d):
            tr, te = g[d != dd].reset_index(drop=True), g[d == dd].reset_index(drop=True)
            ft = measured(tr)[1]; Lt = clean_line(tr, floor); jt = pick(Lt, ft[1] if ft else None)[0]; picks.append((float(Lt[jt, 0]), float(Lt[jt, 1])))
            for f in tot:
                s = score(te, take(te, margin(te, Lt[jt, 0]), max(floor, f * Lt[jt, 1])))
                for kk in s: tot[f][kk] += s[kk]
        pa = np.array(picks)
        print(f"  held out, a day at a time ({len(pa)} days): the picks' A from {pa[:, 0].min():g} to {pa[:, 0].max():g} (middle {np.median(pa[:, 0]):g}), B from {pa[:, 1].min():,.0f} to {pa[:, 1].max():,.0f} (middle {np.median(pa[:, 1]):,.0f})")
        for f, s in tot.items():
            print(f"    B x {f:g}: {line(s)}")
