"""The equipment buy curve with no losing buy and no never-resold buy, at the most profit (owner, 2026-12-01: "whatever S
curve you buy with must have zero losers and zero never resolds. so find the fit that gets me that while maximizing total
profit").

  python fit_zero.py <scratch> look      the bad offers (losing or never resold at our list) under 0.80 x base
  python fit_zero.py <scratch> fit       the search: all days, and each half fitted alone and scored on the other

The replay and the judge are assess.py's: a copy is bought at its first listing or price cut at or under
min(0.80, S(base)) x base; profit = 0.97 x min(our list, 0.98 x middle of the next 5 identical sales) - price; never
resold = no later identical sale. shortcut: the search is a grid then random nudges on a step-shaped score, not a proof of
the best curve; rerun with more nudges if the answer is to be built on.
"""
import math, os, pickle, sqlite3, sys
from datetime import datetime
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [ROOT]
import equip_feed as EF   # noqa: E402
S, MODE = sys.argv[1], sys.argv[2]
A, D_ = EF.CHANCE_A, 86400e3
CACHE = f"{S}/rows_zero.pkl"


def rows():
    """assess.py's replay rows (our list fair 60k+), kept small: one line per listing or price cut under 0.80 x base."""
    if os.path.exists(CACHE): return pd.read_pickle(CACHE)
    D = pickle.load(open(f"{S}/agree/pass_h4.pkl", "rb"))
    R = pd.DataFrame([{"copy": z["copy"], "item": z["copy"][0], "t": z["t"], "p": z["p"], "N": z["x"][1], "R": z["R"], "next_h": z["next_h"],
                       "list": z["list"], "sell": z["sell"], "sv": z["sv"]} for z in D["rows"]]).sort_values("t", kind="stable")
    del D
    for c in ("sell", "sv", "list"): R[c] = pd.to_numeric(R[c], errors="coerce")
    R["base"] = np.fmin(R.sell, R.sv) * R.N / (R.N + A)
    R["gain"] = np.where(R.R.notna(), 0.97 * np.fmin(R["list"], 0.98 * R.R) - R.p, np.nan)
    R = R[(R.sell >= EF.MIN_FAIR) & (R.base > 0) & (R.p <= 0.8 * R.base)].reset_index(drop=True)
    R["cid"] = pd.factorize(R["copy"])[0]
    R["r"] = R.p / R.base
    R["bad"] = R.gain.isna() | (R.gain < 0)
    R.to_pickle(CACHE)
    return R


R = rows()
T0, T1 = R.t.min(), R.t.max()
days = (T1 - T0) / D_
LIVE = (EF.CURVE["lo"], EF.CURVE["hi"], EF.CURVE["mid"], EF.CURVE["g"])
M = lambda v: f"{v / 1e6:+.2f}M"


def share(c, x):
    lo, hi, mid, g = c
    return np.minimum(0.8, lo + (hi - lo) / (1 + (mid / x) ** g))


def thin(c, n):
    """The thin-group factor of a 6-number curve (.., A, k): 1 / (1 + (A / N)^k), 0 for no recent sale to 1 for many; a
    4-number curve has none."""
    return 1.0 if len(c) < 6 else 1 / (1 + (c[4] / np.maximum(n, 1e-9)) ** c[5])


class Replay:
    """One set of rows as arrays; score(curve) = (net, buys, losing, never resold) of the copies' first row at or under it."""
    def __init__(self, d):
        self.d = d.reset_index(drop=True)
        self.x, self.r, self.cid = self.d.base.values, self.d.r.values, self.d.cid.values
        self.gain, self.p, self.n = self.d.gain.values, self.d.p.values, self.d.N.values
        self.lose = np.nan_to_num(self.gain, nan=0.0) < 0
        self.un = np.isnan(self.gain)

    def take(self, c):
        i = np.flatnonzero(self.r <= share(c[:4], self.x) * thin(c, self.n))
        return i[np.unique(self.cid[i], return_index=True)[1]]

    def score(self, c):
        i = self.take(c)
        return float(np.nansum(self.gain[i]) - self.p[i][self.un[i]].sum()), len(i), int(self.lose[i].sum()), int(self.un[i].sum())


def cv(c):
    return f"{c[0]:.4f} / {c[1]:.4f} / {c[2]:>9,.0f} / {c[3]:.3f}" + (f"  thin A {c[4]:.3f} k {c[5]:.2f}" if len(c) > 4 else "")


def at(c):
    return "  ".join(f"{float(share(c[:4], v)):.2f}" for v in (60e3, 100e3, 200e3, 300e3, 500e3, 1e6, 3e6))


def line(rp, c):
    net, n, lose, un = rp.score(c)
    return f"{n:4d} buys, net {M(net)}, losing {lose}, never resold {un}"


def search(rp, seed=0, nudges=6000, thins=((),)):
    """The zero-bad curve with the most net: a grid over (floor, top, half-way, steepness), then random nudges on the best."""
    best = (-1e18, None)
    pool = []
    for lo in np.arange(0.05, 0.801, 0.05):
        for hi in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 1.5, 2.0):
            if hi < lo: continue
            for mid in 10 ** np.arange(math.log10(60e3), math.log10(6e6), 0.08):
                for g in (1, 1.5, 2, 3, 4, 6, 9, 14, 20, 40):
                    for th in thins:
                        net, n, lose, un = rp.score((lo, hi, mid, g) + tuple(th))
                        if lose == 0 and un == 0: pool.append((net, (lo, hi, mid, g) + tuple(th)))
    pool.sort(key=lambda z: -z[0])
    rng = np.random.default_rng(seed)
    tops = pool[:12]
    best = tops[0] if tops else best
    for _net, c0 in tops:
        cur_net, cur = _net, c0
        for k in range(nudges // max(1, len(tops))):
            s = 0.15 if k % 3 else 0.04
            lo = float(np.clip(cur[0] + rng.normal(0, 0.05 * s / 0.15), 0.0, 0.8))
            hi = float(max(lo, cur[1] * math.exp(rng.normal(0, s))))
            c = (lo, hi, cur[2] * math.exp(rng.normal(0, s)), float(np.clip(cur[3] * math.exp(rng.normal(0, s)), 0.5, 60)))
            if len(cur) > 4: c += (cur[4] * math.exp(rng.normal(0, s)), float(np.clip(cur[5] * math.exp(rng.normal(0, s)), 0.5, 60)))
            net, n, lose, un = rp.score(c)
            if lose == 0 and un == 0 and net >= cur_net: cur_net, cur = net, c
        if cur_net > best[0]: best = (cur_net, cur)
    return best[1]


if MODE == "look":
    names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
    print(f"rows under 0.80 x base: {len(R):,} of {R.cid.nunique():,} copies, {days:.1f} days; bad rows {int(R.bad.sum()):,} "
          f"(never resold {int(R.gain.isna().sum()):,}, losing {int((R.gain < 0).sum()):,})")
    b = R[R.bad].sort_values("r").drop_duplicates("cid")
    print("the bad copies, cheapest against the base first (price / base, base, N, list fair, price, profit at list):")
    for z in b.head(40).itertuples():
        print(f"  r {z.r:.2f}  base {z.base:>10,.0f}  N {z.N:5.1f}  fair {z.sell:>10,.0f}  price {z.p:>9,.0f}  "
              f"{'never resold' if pd.isna(z.gain) else f'{z.gain:+,.0f}':>12s}  {datetime.fromtimestamp(z.t / 1e3):%m-%d}  {names.get(z.item, z.item)}")
    print("by base band: rows, good profit there, the cheapest bad price / base")
    for lo, hi in [(0, 60e3), (60e3, 100e3), (100e3, 200e3), (200e3, 400e3), (400e3, 800e3), (800e3, 2e6), (2e6, 1e12)]:
        g = R[(R.base >= lo) & (R.base < hi)].drop_duplicates("cid")
        gb = g[g.bad]
        print(f"  base {lo / 1e3:>5,.0f}k-{min(hi, 99e6) / 1e3:>6,.0f}k: {len(g):5,} copies, good profit {M(g.gain[g.gain > 0].sum())}, bad {len(gb):4d}, "
              f"cheapest bad r {gb.r.min() if len(gb) else float('nan'):.2f}")
    print("by N: copies, bad, the cheapest bad price / base")
    for lo, hi in [(0, 1), (1, 2), (2, 3), (3, 4), (4, 6), (6, 8), (8, 99)]:
        g = R[(R.N >= lo) & (R.N < hi)].drop_duplicates("cid"); gb = g[g.bad]
        print(f"  N {lo}-{hi}: {len(g):5,} copies, good profit {M(g.gain[g.gain > 0].sum())}, bad {len(gb):4d} ({int(gb.gain.isna().sum())} never resold), "
              f"cheapest bad r {gb.r.min() if len(gb) else float('nan'):.2f}")

if MODE == "fit":
    mid_t = (T0 + T1) / 2
    assert Replay(R).score(LIVE)[1] == 59, Replay(R).score(LIVE)   # the live rule's 59 buys, as assess.py counted them
    print(f"{'':30s} floor / top / half-way / steep            share at 60k 100k 200k 300k 500k 1M 3M")
    res = {}
    for nmin in (0, 4, 6, 8):                                      # the group's recent identical sales N at least this
        d = R[R.N >= nmin]
        allr, h1, h2 = Replay(d), Replay(d[d.t < mid_t]), Replay(d[d.t >= mid_t])
        out = {"live curve": LIVE, "flat 0.80": (0.8, 0.8, 1.0, 1.0), "zero-bad, all days": search(allr),
               "zero-bad, first half": search(h1), "zero-bad, second half": search(h2)}
        print(f"\nN >= {nmin}: {d.cid.nunique()} copies under 0.80 x base")
        for k, c in out.items():
            print(f"  {k:28s} {cv(c)}   {at(c)}")
            print(f"{'':8s}all days:    {line(allr, c)}\n{'':8s}first half:  {line(h1, c)}\n{'':8s}second half: {line(h2, c)}")
        res[nmin] = out
    pickle.dump(res, open(f"{S}/zero_fits.pkl", "wb"))

if MODE == "byN":
    # 1. each band of N on its own flat share: the highest with no bad buy, and the same with thinner never looser
    print("each band of recent sales N on its own flat share of the base (the highest with no losing or never-resold buy)")
    bands = [(0, 2), (2, 3), (3, 4), (4, 6), (6, 8), (8, 12), (12, 1e9)]
    own = []
    for lo, hi in bands:
        g = R[(R.N >= lo) & (R.N < hi)]
        own.append(min(0.8, g.r[g.bad].min() - 1e-6) if g.bad.any() else 0.8)
    mono = [min(own[i:]) for i in range(len(own))]
    tot = [0.0, 0.0]; nb = [0, 0]
    for (lo, hi), s_own, s_mono in zip(bands, own, mono):
        g = R[(R.N >= lo) & (R.N < hi)]
        o = [g[g.r <= v].drop_duplicates("cid") for v in (s_own, s_mono)]
        assert not o[0].bad.any() and not o[1].bad.any()
        for j in (0, 1): tot[j] += o[j].gain.sum(); nb[j] += len(o[j])
        print(f"  N {lo:>2}-{min(hi, 99):>2}: {g.cid.nunique():4d} copies, {int(g.drop_duplicates('cid').bad.sum()):2d} bad | own share {s_own:.2f}: {len(o[0]):3d} buys {M(o[0].gain.sum())} "
              f"| thinner never looser {s_mono:.2f}: {len(o[1]):3d} buys {M(o[1].gain.sum())}")
    print(f"  total: own {nb[0]} buys {M(tot[0])}; thinner never looser {nb[1]} buys {M(tot[1])}")
    # 2. one formula: the curve times a thin-group factor 1 / (1 + (A / N)^k), all six numbers fitted
    mid_t = (T0 + T1) / 2
    allr, h1, h2 = Replay(R), Replay(R[R.t < mid_t]), Replay(R[R.t >= mid_t])
    TH = [(a, k) for a in (2, 3, 4, 5, 6, 8) for k in (2, 4, 8, 16)]
    out = {"curve x thin factor, all days": search(allr, thins=TH), "the same, first half": search(h1, thins=TH), "the same, second half": search(h2, thins=TH)}
    for k, c in out.items():
        print(f"  {k:30s} {cv(c)}   share at 60k 100k 200k 300k 500k 1M 3M: {at(c)}")
        print(f"{'':8s}factor at N 2 3 4 5 6 8 12: " + "  ".join(f"{float(thin(c, np.array([v]))[0]):.2f}" for v in (2, 3, 4, 5, 6, 8, 12)))
        print(f"{'':8s}all days:    {line(allr, c)}\n{'':8s}first half:  {line(h1, c)}\n{'':8s}second half: {line(h2, c)}")
    pickle.dump(out, open(f"{S}/zero_fits_thin.pkl", "wb"))

if MODE == "simple":
    # The simplest rules with no bad buy (owner, 2026-12-01: "just give me the most simple formulation possible that has no
    # unsold and no loss trades that maximizes profit"). fair = min(our list fair, the cheapest unsold copy); base = fair x N / (N + 2).
    fc = np.fmin(R.sell, R.sv).values
    mid_t = (T0 + T1) / 2

    def gate(d, ratio, cap_of, grid=np.arange(0, 12.01, 0.25)):
        """Every cut n on N with its highest clean flat share s: [(net, n, s, buys)], the rows bought where ratio <= s."""
        out = []
        for n in grid:
            k = (d.N.values >= n); g = d[k]; q = ratio[k]; cap = cap_of(n)
            s = min(cap, q[g.bad.values].min() - 1e-6) if g.bad.any() else cap
            b = g[q <= s].drop_duplicates("cid")
            assert not b.bad.any()
            out.append((float(b.gain.sum()), float(n), float(s), len(b)))
        return out

    def apply(d, ratio, n, s):
        b = d[(d.N.values >= n) & (ratio <= s)].drop_duplicates("cid")
        return f"{len(b):3d} buys, net {M(np.nansum(b.gain) - b.p[b.gain.isna()].sum())}, losing {int((b.gain < 0).sum())}, never resold {int(b.gain.isna().sum())}"

    for name, ratio, cap_of in (("A. bid = s x base, only if N >= n", R.r.values, lambda n: 0.8),
                                ("B. bid = s x fair, only if N >= n (no N / (N + 2))", (R.p / fc).values, lambda n: 0.8 * n / (n + 2))):
        res = gate(R, ratio, cap_of)
        print(f"\n{name}: the cut n, its highest clean share s, buys, net")
        for net, n, s, nb in res:
            if n in (0, 2, 3, 3.5, 3.75, 4, 4.5, 5, 5.5, 5.75, 6, 7, 8, 10, 12): print(f"   n {n:5.2f}  s {s:.3f}  {nb:4d} buys  {M(net)}")
        net, n, s, nb = max(res)
        print(f"   best: n {n:.2f}, s {s:.4f}: {nb} buys, {M(net)}")
        h1, h2 = (R.t < mid_t).values, (R.t >= mid_t).values
        for lab, fit_k, test_k in (("first half's fit on the second half", h1, h2), ("second half's fit on the first half", h2, h1)):
            _net, n_, s_, _nb = max(gate(R[fit_k], ratio[fit_k], cap_of))
            print(f"   {lab}: n {n_:.2f}, s {s_:.3f} -> {apply(R[test_k], ratio[test_k], n_, s_)}")
        for n_ in (4.0, 6.0):
            s_ = [z for z in res if z[1] == n_][0][2]
            print(f"   n {n_:.0f}, s {s_:.3f} by half: first {apply(R[h1], ratio[h1], n_, s_)}; second {apply(R[h2], ratio[h2], n_, s_)}")

    print("\nC. bid = s x fair x N / (N + A), no cut (the live N term, its A refitted): A, the highest clean s, buys, net")
    resC = []
    for a in np.arange(2, 40.01, 0.5):
        q = (R.p / (fc * R.N / (R.N + a))).values
        s = min(0.8, q[R.bad.values].min() - 1e-6)
        b = R[q <= s].drop_duplicates("cid"); assert not b.bad.any()
        resC.append((float(b.gain.sum()), float(a), float(s), len(b)))
    for net, a, s, nb in resC:
        if a in (2, 4, 8, 12, 16, 20, 24, 30, 40): print(f"   A {a:4.1f}  s {s:.3f}  {nb:4d} buys  {M(net)}")
    net, a, s, nb = max(resC); print(f"   best: A {a:.1f}, s {s:.4f}: {nb} buys, {M(net)}")

    print("\nD. the live formula, its five numbers refitted (the S-curve on base = fair x N / (N + A)), no cut")
    for a in (2, 4, 8, 12, 16, 24):
        d = R.copy(); d["base"] = fc * d.N / (d.N + a); d["r"] = d.p / d.base
        rp = Replay(d); c = search(rp)
        print(f"   A {a:2d}: {cv(c)}   {line(rp, c)}")

if MODE == "every":
    # A price for every group (owner, 2026-12-01: "for these items there should be a price at which i buy them. at the
    # minimum i should be willing to buy them for like 30% of fair or so"): no cut on N. A buy is judged only if the data
    # runs H days past it (argv 3, default 4): the thin groups' resales took up to 4 days, so "never resold" in the last
    # days of the data is only "not yet".
    H = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0
    end = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
    names = dict(sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True).execute("SELECT item_id, name FROM game_items"))
    R["fc"] = np.fmin(R.sell, R.sv)
    R["left"] = (end - R.t) / D_
    J, TAIL = R[R.left >= H].reset_index(drop=True), R[R.left < H].reset_index(drop=True)
    jd = (J.t.max() - J.t.min()) / D_
    print(f"data to {datetime.fromtimestamp(end / 1e3):%m-%d %H:%M}; judged: the {J.cid.nunique()} copies offered at or under 0.80 x base with {H:g}+ days after them "
          f"({jd:.1f} days), bad {int(J.drop_duplicates('cid').bad.sum())} (never resold {int(J.drop_duplicates('cid').gain.isna().sum())}); the last {H:g} days: {TAIL.cid.nunique()} copies")

    def buy(d, ratio, s, k=None):
        m = (ratio <= s) if k is None else ((ratio <= s) & k)
        return d[m].drop_duplicates("cid")

    def say(b):
        return (f"{len(b):3d} buys, paid {b.p.sum() / 1e6:5.2f}M, net {M(np.nansum(b.gain) - b.p[b.gain.isna()].sum())}, losing {int((b.gain < 0).sum())}, "
                f"never resold {int(b.gain.isna().sum())}")

    def tail(ratio_of, s, k_of=None):
        b = buy(TAIL, ratio_of(TAIL), s, None if k_of is None else k_of(TAIL))
        return f"{len(b)} buys, {int(b.gain.notna().sum())} resold since, {int(b.gain.isna().sum())} not yet"

    def clean(d, ratio, cap=0.8, k=None):
        bad = d.bad.values if k is None else (d.bad.values & k)
        return min(cap, ratio[bad].min() - 1e-6) if bad.any() else cap

    r_base = lambda d: d.r.values
    r_A = lambda a: (lambda d: (d.p / (d.fc * d.N / (d.N + a))).values)
    print("\nrule                                              judged days                                               | the last days (not judged)")
    lv = J[J.r <= share(LIVE, J.base.values)].drop_duplicates("cid")
    print(f"  live                                            {say(lv)}")
    s4 = clean(J, r_base(J), k=(J.N.values >= 4))
    print(f"  {s4:.3f} x base, only N >= 4                      {say(buy(J, r_base(J), s4, J.N.values >= 4))} | {tail(r_base, s4, lambda d: d.N.values >= 4)}")
    s0 = clean(J, r_base(J))
    print(f"  {s0:.3f} x base, every N                          {say(buy(J, r_base(J), s0))} | {tail(r_base, s0)}")
    res = []
    for a in np.arange(2, 16.01, 0.25):
        q = r_A(a)(J); s = clean(J, q); b = buy(J, q, s)
        res.append((float(b.gain.sum()), float(a), float(s), len(b)))
    print("  s x fair x N / (N + A), every N: A, the highest clean s, buys, net")
    for net, a, s, nb in res:
        if a in (2, 3, 4, 5, 6, 8, 10, 12, 16): print(f"     A {a:5.2f}  s {s:.3f}  {nb:4d} buys  {M(net)}   share of fair at N 1 / 3 / 6 / 15: " + " / ".join(f"{s * n / (n + a):.2f}" for n in (1, 3, 6, 15)))
    net, a, s, nb = max(res)
    print(f"  best: s {s:.4f}, A {a:.2f}                         {say(buy(J, r_A(a)(J), s))} | {tail(r_A(a), s)}")
    mt = (J.t.min() + J.t.max()) / 2
    for lab, f, t in (("first half's fit on the second", J.t < mt, J.t >= mt), ("second half's fit on the first", J.t >= mt, J.t < mt)):
        df, dt = J[f.values].reset_index(drop=True), J[t.values].reset_index(drop=True)
        rr = []
        for a_ in np.arange(2, 16.01, 0.25):
            q = r_A(a_)(df); s_ = clean(df, q); rr.append((float(buy(df, q, s_).gain.sum()), float(a_), float(s_)))
        _n, a_, s_ = max(rr)
        print(f"     {lab}: s {s_:.3f}, A {a_:.2f} -> {say(buy(dt, r_A(a_)(dt), s_))}")
    pickle.dump({"s": s, "A": a, "H": H}, open(f"{S}/every_fit.pkl", "wb"))
    print("\nthe bad copies of the judged days that bind (price / fair, N):")
    bb = J[J.bad].drop_duplicates("cid").copy(); bb["pf"] = bb.p / bb.fc
    for z in bb.sort_values("pf").head(8).itertuples():
        print(f"     p/fair {z.pf:.2f}  N {z.N:4.1f}  price {z.p:>8,.0f}  fair {z.fc:>9,.0f}  {'never resold' if pd.isna(z.gain) else f'{z.gain:+,.0f}'}  had {z.left:.1f} d  {names.get(z.item, z.item)}")

if MODE == "trip":
    # A cost per buy trip, so cheap items get a deeper discount (owner, 2026-12-01: "i do want more of a discount for
    # cheaper items than for more expensive items. as there is inherently a cost to each buy trip"). Two one-number forms
    # on top of 0.80 x fair x N / (N + A): minus a fixed cost C, or times fair / (fair + K). Judged as in "every".
    H = 4.0
    end = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
    R["fc"] = np.fmin(R.sell, R.sv); R["left"] = (end - R.t) / D_
    J, TAIL = R[R.left >= H].reset_index(drop=True), R[R.left < H].reset_index(drop=True)
    FORMS = {"minus C": lambda d, a, c: 0.8 * d.fc * d.N / (d.N + a) - c,
             "x fair/(fair+K)": lambda d, a, c: 0.8 * d.fc * d.N / (d.N + a) * d.fc / (d.fc + c)}

    def take(d, bid):
        return d[d.p.values <= np.asarray(bid)].drop_duplicates("cid")

    for form, f in FORMS.items():
        print(f"\n0.80 x fair x N / (N + A) {form}: the cost, the best clean A, buys, paid, net, net after the cost per buy | the last 4 days | bid / fair at fair 60k, 150k, 500k, 3M (N 3 ; N 15)")
        for c in (0, 5e3, 10e3, 15e3, 20e3, 30e3, 40e3, 50e3, 75e3, 100e3) if form == "minus C" else (0, 10e3, 25e3, 50e3, 100e3, 200e3, 400e3):
            best = None
            for a in np.arange(2, 12.01, 0.25):
                b = take(J, f(J, a, c))
                if b.bad.any(): continue
                z = (float(b.gain.sum()), -float(a))
                if best is None or z > best[0]: best = (z, float(a), b)
            if best is None: print(f"   {c:>8,.0f}: no clean A"); continue
            _z, a, b = best
            t = take(TAIL, f(TAIL, a, c))
            ex = lambda n: " ".join(f"{float(f(pd.DataFrame({'fc': [v], 'N': [n]}), a, c).iloc[0]) / v:.2f}" for v in (60e3, 150e3, 500e3, 3e6))
            after = f"{M(b.gain.sum() - c * len(b))}" if form == "minus C" else "   n/a"
            print(f"   {c:>8,.0f}: A {a:5.2f}  {len(b):3d} buys  paid {b.p.sum() / 1e6:5.2f}M  net {M(b.gain.sum())}  after {after}  mid gain {b.gain.median():>7,.0f} "
                  f"| {len(t):2d} buys, {int(t.gain.isna().sum())} not yet | {ex(3)} ; {ex(15)}")
        # the same with A held at 5
        print("   A held at 5:")
        for c in (0, 10e3, 20e3, 30e3, 50e3) if form == "minus C" else (0, 25e3, 50e3, 100e3):
            b = take(J, f(J, 5.0, c))
            print(f"   {c:>8,.0f}: {len(b):3d} buys  paid {b.p.sum() / 1e6:5.2f}M  net {M(np.nansum(b.gain) - b.p[b.gain.isna()].sum())}  losing {int((b.gain < 0).sum())}  never resold {int(b.gain.isna().sum())}"
                  f"  small buys (profit under 20k): {int((b.gain < 20e3).sum())}")
