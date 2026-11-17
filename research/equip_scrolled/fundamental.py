"""Round three: the first-principles formulation, tested as it was written down BEFORE any test (owner, 2026-11-16
night: "make this as simple as possible ... fundamentally accurate"; then "test it with real data").

The formula (a copy that doesn't trade), three chosen numbers r, lam, n0:

    W(E)    = plain value + m x (r^E - 1)      what a wearer pays for a finished copy with E points (E: points above the
              item's normal clean copy, the roll included; other stats' points through their scroll price per point,
              ov.py's conversion). Above the perfect 60% copy (E > 2 a slot) no more compounding: each further point
              adds the same mesos as the last one below. Under 0 points: plain value x r^E (ov.py's rule).
    V(E, L) = max( W(E),  best scroll kind at this node of  p x V(pass) + (1 - p) x V(fail) - the scroll's fair price )
              the scroller's value: a fair bet, no fee, no margin; Chaos destroys half its failures
    m       : per item and scroll family, so that V(a clean normal copy) = its clean price B (ov.py's bisection)
    fair    = W + lam x (V - W)                one market-wide lam: the share of the scrolling upside a buyer pays for
    a clean normal copy is the commodity: its fair price is B itself.
    B           : the median of the item's last 50 earlier clean normal sales; none: the 25th percentile of 3 or more
                  live clean normal asks (ov.base_price's order, with round two's "1 or 2 sales are enough")
    plain value : measured, not tuned: the median of the item's own earlier used-up no-point sales (3 or more); else
                  its type's measured share of the clean price (the median of sold / B over the type's used-up
                  no-point sales, 5 or more, else every type's). Never above B (a clean copy is a better copy).

Then real prices, every sale's and listed copy's price first divided by its shop's location factor (channel x room,
research/rooms/room_tables.py's sale table from the non-equipment items, against the whole market; the scored sale's
own factor is put back on its price):

    1. identical copies trade (same item, stats, slots left): the scroll recipe, fair_simple's:
         S = the median of the cell's last 20 earlier sales, A = the 10th percentile of its live asks
         an earlier sale and 3 or more live asks: half S, half A (log prices); an earlier sale and fewer asks: S x 1.05
         (fair_simple's rule); no earlier sale but a live ask: A alone (my reading: a listed copy counts as trading).
    2. none: the formula x (the median real / formula ratio of the item's earlier sales within reach 0.5 by stats and
       slots, round one's distance) ^ (n / (n + n0)), n = how many of them.
    3. better is never cheaper: never above the cheapest better copy of the same item, never below the dearest worse
       one, among the item's other cells' sale-based prices (the median of their last 20 earlier sales; where those
       two contradict each other the price stays).

THE BASELINE (owner, 2026-11-17: "Yes, make it baseline"; baseline() below): the formula above with r 1.5, lam 1.0,
n0 1, and two of the rules as round two had them: rule 1 with round two's weights (the median of every earlier
identical sale, each weighing 1, and the asks' 10th percentile weighing 2) and rule 3 on the gap price only (never on
a price identical sales or asks give). Found after the scores were seen (post-hoc): 20.4% against round two's 20.9%
and 20.7% as formulated; scrolled finished 18.6% (17.9% / 19.1%); the later half 19.4% (20.3%). Research only.

Everything is causal as in cells.py. Compared with round two's final (round2.py) on the same sales.

    python research/equip_scrolled/fundamental.py                              # the self-check alone
    python research/equip_scrolled/fundamental.py data.pkl [central.db] [round2.npy]
        round2.npy: round two's final prices, kept there after the first run (round two's own run takes ~20 min)
"""
import bisect
import collections
import contextlib
import io
import math
import os
import sqlite3
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "rooms"))
import cells  # noqa: E402
import ov  # noqa: E402
import report  # noqa: E402
import room_tables  # noqa: E402
import round2  # noqa: E402
from build import ROOT  # noqa: E402
from report import check, mix  # noqa: E402

pct = ov.pct
R, LAM, N0 = 1.5, 1.0, 1      # the numbers the check picked on 2026-11-16 (main() prints its own pick beside them)
GRID_R, GRID_LAM, GRID_N0 = (1.3, 1.4, 1.5, 1.6, 1.7), (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0), (1, 3, 10)


# post-hoc anchors (2026-11-17): which scroll kinds set the ladder's level in the fair bet on the clean copy (mix, tier)
ANCHORS = {"one kind (the best single one)": (False, "best"), "the 60% scroll alone": (False, "int"),
           "the most sold kind alone": (False, "vol"), "free mixing, kinds with 10+ sales only": (True, "traded")}


OWN = "as formulated, then each item's ladder moved once to its own finished sales"


class Fund(ov.Pairs):
    """ov.Pairs' (row, family) pairs with the wearer's ladder W, the fair-bet tree V and fair = W + lam (V - W).
    Each row carries its clean price "_b" and plain value "_u0". top: "linear" (the formulation), "exp" (ov.py's:
    compounding without end) or "cap" (round one's: flat above the perfect 60% copy). mix: the best scroll kind at
    each node (the formulation); False: ov.py's one kind from here on."""

    def __init__(self, d, rows, top="linear", mix=True, tier="best"):
        super().__init__(d, rows, bfun=lambda r: r["_b"], mix=mix, tier=tier)
        self.top = top
        self.share = np.minimum(np.array([rows[i]["_u0"] for i in self.ri], float) / self.Bp, 1.0)

    def _U(self, sel, E, m, u0, q):
        top = 2.0 * self.N[sel][:, None]            # the perfect 60% copy: 2 points a slot
        Ec = E if self.top == "exp" else np.minimum(E, top)
        U = np.where(E >= 0, u0[:, None] + m[:, None] * (q ** Ec - 1), u0[:, None] * q ** np.minimum(E, 0))
        if self.top == "linear":                    # above it each point adds what the last one below added
            U = U + np.maximum(E - top, 0) * m[:, None] * q ** (top - 1) * (q - 1)
        return U

    def solve(self, r, level=None):
        """level: the ladder's m of another Fund on the same rows (the post-hoc anchors), not this tree's own fair bet."""
        self.value(r, self.share, level=level)
        return self

    def fair(self, lam):
        """log10 fair of every row (its best family's), nan without a scroll family."""
        best = np.full(len(self.rows), -np.inf)
        np.maximum.at(best, self.ri, self.w0 + lam * (self.v - self.w0))
        return np.where(best > 0, np.log10(np.maximum(best, 1e-9)), np.nan)


def location(until_ms=math.inf):
    """{(channel, room): its price level against the whole market}, from the non-equipment sales before until_ms."""
    vol = room_tables.premiums(os.path.join(ROOT, "central", "fair_web"), room_tables.ms(room_tables.SINCE), until_ms)[4]
    cell, _, _, market = room_tables.factors({k: v for k, v in vol.items() if k[0] in range(1, 41) and k[1] in range(1, 21)})
    return {k: v / market for k, v in cell.items()}


def earlier(D, mask):
    """{item: (times, sale indices)} of the sales in mask, in time order."""
    by = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        if mask[i]:
            by[D.rows[i]["item"]].append(i)
    return {k: (D.t[np.array(g)], np.array(g)) for k, g in by.items()}


def clean_price(D):
    """log10 B per sale (see the top)."""
    hist = earlier(D, (D.seg == 0) & D.real)
    typ, fams, first = D.d["typ"], D.d["fams"], {}
    for r in D.rows:
        first.setdefault(r["item"], r)
    normal = {}     # item -> which of its cells are clean normal (round2.no_price's test)
    for item, cs in D.finals.items():
        touched = {f["stat"] for f in fams[first[item]["type"]]}
        normal[item] = np.array([L == first[item]["N"] and all(f.get(s, 0) == typ[item].get(s, 0) for s in touched) for f, L in cs])
    b = np.full(D.n, np.nan)
    for i, r in enumerate(D.rows):
        tg, g = hist.get(r["item"], ((), ()))
        k = bisect.bisect_left(tg, D.t[i])          # (strictly earlier)
        if k:
            b[i] = np.median(D.y[g[max(k - 50, 0):k]])
        else:
            P, _, C = D.live(i)
            a = P[normal[r["item"]][C]] if len(P) else P
            if len(a) >= 3:
                b[i] = np.percentile(a, 25)
    return b


def plain_value(D, b):
    """(log10 plain value per sale, {type: measured share}) (see the top)."""
    used_up = (D.seg == 4) & np.array([r["L"] == 0 for r in D.rows]) & D.real
    types = np.array([r["type"] for r in D.rows])
    ratio = D.y - b
    ok = used_up & np.isfinite(ratio)
    every = np.median(ratio[ok])
    share = {t: (np.median(ratio[ok & (types == t)]) if (ok & (types == t)).sum() >= 5 else every) for t in set(types)}
    hist = earlier(D, used_up)
    u = b + np.array([share[t] for t in types])
    for i, r in enumerate(D.rows):
        tg, g = hist.get(r["item"], ((), ()))
        k = bisect.bisect_left(tg, D.t[i])
        if k >= 3:
            u[i] = np.median(D.y[g[:k]])
    return u, dict(share, **{"every type": every})


def lookup(D, recipe=True):
    """Rule 1 (see the top). recipe False: round two's weights (every earlier sale 1, the asks' 10th percentile 2)."""
    A, na = D.ask_comp(10)
    if not recipe:
        return mix(D, [D.sales_comp(), (A, 2.0)])
    S = D.sales_comp(last=20)[0]
    return np.where(np.isfinite(S) & (na >= 3), (S + A) / 2, np.where(np.isfinite(S), S + math.log10(1.05), A))


def neighbours(D, idx):
    """{sale: the earlier sales of the same item within reach 0.5 by stats and slots (report.near_sales' distance)}."""
    cell = np.array([r["cell"] for r in D.rows])
    hist, out = earlier(D, D.real), {}
    for i in idx:
        item = D.rows[i]["item"]
        tg, g = hist[item]
        e = g[:np.searchsorted(tg, D.t[i])]
        if len(e):
            V = D.vec[item]
            out[i] = e[(np.abs(V[cell[e]] - V[cell[i]]) / np.maximum(V.max(0) - V.min(0), 1)).sum(1) <= 0.5]
    return out


def moved(D, F, nb, n0):
    """Rule 2: F moved to the level of each sale's nearby earlier sales, by n / (n + n0)."""
    G = F.copy()
    for i, e in nb.items():
        e = e[np.isfinite(F[e])]
        if len(e) and np.isfinite(F[i]):
            G[i] = F[i] + len(e) / (len(e) + n0) * np.median(D.y[e] - F[e])
    return G


def bounds(D, last=20, which=False, min_floor=1):
    """Rule 3: per sale (floor, ceiling), log10: the dearest worse and the cheapest better copy among the item's other
    cells' sale-based prices (the median of a cell's last 20 earlier sales). Better: no stat lower, no fewer slots.
    which: also (the floor's cell, the ceiling's cell), -1 for none (the Equipment deviation page shows their sales).
    min_floor: a worse copy raises a price (the floor) only once it has this many earlier sales; a better copy lowers it
    (the ceiling) from any (owner, 2026-11-17: "i want to be as conservative than not for fair price ... i need to know my
    fair price isn't skewed up": one worse Red Guiltian sold once at 99,999 had lifted 214 formula prices)."""
    lo, hi = np.full(D.n, -np.inf), np.full(D.n, np.inf)
    lo_c, hi_c = np.full(D.n, -1), np.full(D.n, -1)
    cell = np.array([r["cell"] for r in D.rows])
    for item, (tg, g) in earlier(D, np.ones(D.n, bool)).items():
        V, price, hist, k = D.vec[item], np.full(len(D.vec[item]), np.nan), collections.defaultdict(list), 0
        count = np.zeros(len(V), int)
        while k < len(g):
            j = np.searchsorted(tg, tg[k], side="right")       # (the sales of one scan don't see each other)
            known = np.where(np.isfinite(price))[0]
            if len(known):
                for i in g[k:j]:
                    other = known != cell[i]
                    ge, le = (V[known] >= V[cell[i]]).all(1) & other, (V[known] <= V[cell[i]]).all(1) & other
                    le &= count[known] >= min_floor
                    if ge.any():
                        hi[i], hi_c[i] = price[known][ge].min(), known[ge][np.argmin(price[known][ge])]
                    if le.any():
                        lo[i], lo_c[i] = price[known][le].max(), known[le][np.argmax(price[known][le])]
            for i in g[k:j][D.real[g[k:j]]]:       # (a copy to price is bounded like a sale, and bounds nothing)
                hist[cell[i]].append(D.y[i])
                count[cell[i]] += 1
                price[cell[i]] = np.median(hist[cell[i]][-last:])
            k = j
    return (lo, hi, lo_c, hi_c) if which else (lo, hi)


class Prep:
    """What the formulation needs from one Data (prices as given: divided by the location factors or not)."""

    def __init__(self, D, recipe=True, L=None, min_floor=1):
        """L: rule 1's prices when they are not lookup()'s (model.py: without the same seller's)."""
        self.D = D
        self.b = clean_price(D)
        self.u0, self.share = plain_value(D, self.b)
        self.L = lookup(D, recipe) if L is None else L
        self.lo, self.hi, self.lo_c, self.hi_c = bounds(D, which=True, min_floor=min_floor)
        self.sub = np.where((D.seg != 0) & np.isfinite(self.b))[0]
        self.rows = [dict(D.rows[i], _b=10 ** self.b[i], _u0=10 ** self.u0[i]) for i in self.sub]
        self.nb = neighbours(D, np.where(~np.isfinite(self.L))[0])
        self.funds, self.solved = {}, {}

    def formula(self, r, lam, top="linear", mixed=True, anchor=None, tier="best"):
        """log10 of the formula alone: B for a clean normal copy, W + lam (V - W) for every other. Post-hoc: anchor (a
        key of ANCHORS, or OWN): where the ladder's level m comes from, the copy still priced by this tree; tier "int":
        the 60% scroll alone everywhere (ov.Pairs' rule: the most sold kind where a family has no priced 60% scroll)."""
        if (top, mixed, tier) not in self.funds:
            self.funds[(top, mixed, tier)] = Fund(self.D.d, self.rows, top, mixed, tier)
        f = self.funds[(top, mixed, tier)]
        key = (r, top, mixed, tier, anchor)
        if key not in self.solved:
            level = None
            if anchor == OWN:       # the item's ladder moved once to its own earlier finished sales (n / (n + N0))
                res = self.D.y - self.formula(r, 1.0, top, mixed, None, tier)
                hist, k = earlier(self.D, (self.D.seg == 2) & np.isfinite(res)), np.zeros(self.D.n)
                for i in self.sub:
                    tg, g = hist.get(self.D.rows[i]["item"], ((), ()))
                    n = bisect.bisect_left(tg, self.D.t[i])
                    if n:
                        k[i] = n / (n + N0) * np.median(res[g[:n]])
                level = f.m * 10 ** k[self.sub[f.ri]]
            elif anchor:            # every (row, family)'s m from the anchor's own fair bet (it doesn't depend on the copy's stats)
                typ = self.D.d["typ"]
                a = Fund(self.D.d, [dict(q, final=dict(typ[q["item"]])) for q in self.rows], top, *ANCHORS[anchor]).solve(r)
                at = {(i, nm): m for i, nm, m in zip(a.ri, a.names, a.m)}
                level = np.array([at[(i, nm)] for i, nm in zip(f.ri, f.names)])
            f.solve(r, level)
            self.solved[key] = (f.w0, f.v, f.E0)
        f.w0, f.v, f.E0 = self.solved[key]
        F = np.where(self.D.seg == 0, self.b, np.nan)
        F[self.sub] = f.fair(lam)
        return F

    def price(self, F, n0, move=True, clip=True, L=None):
        """The three rules on the formula F: (final log10 prices, the gap price before rule 3). clip "gap" (post-hoc):
        rule 3 on the gap price only, never on a price identical sales or asks give."""
        rule3 = lambda P: np.where(self.lo <= self.hi, np.clip(P, self.lo, self.hi), P)
        G = moved(self.D, F, self.nb, n0) if move else F
        L = self.L if L is None else L
        P = np.where(np.isfinite(L), L, rule3(G) if clip == "gap" else G)
        return (rule3(P) if clip is True else P), G


def baseline(X, Dn):
    """The baseline's log10 prices (see the top), location taken out: X = Prep(Dn). Add each sale's own location
    factor back to score it."""
    return X.price(X.formula(R, LAM), N0, clip="gap", L=lookup(Dn, False))[0]


def round_two(D, db):
    """Round two's final log10 prices on this data (its own printout swallowed)."""
    with contextlib.redirect_stdout(io.StringIO()):
        report.main(D)
        round2.tables(D, round2.scroll_kinds(db, {r["type"] for r in D.rows}))
        round2.slots_left(D)
        V2 = round2.no_price(D, dict(db.execute("SELECT item_id, req_level FROM game_items WHERE req_level IS NOT NULL")))
        return round2.final(D, V2, round2.KEEP1, round2.KEEP2)


def versus(D, a, b, names, mask=None):
    """Two versions side by side, per segment: price-weighted miss; each sale equal; lean; share of the mesos priced."""
    print(f"  {'':30s} {names[0]:>34s}   |   {names[1]}")
    for s, name in list(enumerate(D.segs)) + [(None, "all")]:
        m = (np.ones(D.n, bool) if s is None else D.seg == s) & (True if mask is None else mask)
        x, y = D.score(a, m), D.score(b, m)
        print(f"    {name:30s} " + "   |   ".join(f"{v[1]:6.1f}% {v[2]:6.1f}% {v[3]:+6.1f}% {v[0]:5.0%}" for v in (x, y))
              + f"   ratio {y[1] / x[1]:.2f}")


def main(pkl, db_path, cache=None):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    D = cells.load(pkl, db_path)
    days = (D.t.max() - D.t.min()) / (24 * cells.H)
    stats = np.array([r["k"] is not None for r in D.rows])
    print(f"round three: {D.n} equipment sales, {len(set(D.items))} items, {days:.1f} days end to end; {stats.sum()} sales with "
          f"the game server's full stats (the last {(D.t.max() - D.t[stats].min()) / (24 * cells.H):.1f} days)")
    if cache and os.path.exists(cache):
        with contextlib.redirect_stdout(io.StringIO()):
            report.setup(D)
        fin2 = np.load(cache)
        assert len(fin2) == D.n, "the kept round-two prices are another data set's"
    else:
        fin2 = round_two(D, db)
        if cache:
            np.save(cache, fin2)
    loc = location()
    Dn = cells.load(pkl, db_path, loc)
    lf = D.y - Dn.y                                   # each sale's own location factor, log10
    spread = np.array(sorted(loc.values()))
    print(f"location: {len(loc)} channel x room factors, the middle half {spread[len(spread) // 4]:.3f} - {spread[3 * len(spread) // 4]:.3f}, "
          f"extremes {spread[0]:.3f} - {spread[-1]:.3f}; over the equipment sales: middle half x{10 ** np.percentile(lf, 25):.3f} - "
          f"x{10 ** np.percentile(lf, 75):.3f}")
    X, X0 = Prep(Dn), Prep(D)                         # with the location taken out, and without
    print("plain value, the measured share of the clean price by type: "
          + ", ".join(f"{t} {10 ** v:.2f}" for t, v in sorted(X.share.items(), key=lambda kv: kv[1])))
    gap = ~np.isfinite(X.L)
    print(f"the gaps (no identical earlier sale, no identical live ask): {gap.sum()} sales, {D.w[gap].sum() / D.w.sum():.0%} of the mesos")

    # ---- the three numbers --------------------------------------------------------------------------------------
    print("\n== the chosen numbers r, lam, n0 (the final price with all three rules; price-weighted miss, every sale)")
    grid = {}
    for r in GRID_R:
        for lam in GRID_LAM:
            F = X.formula(r, lam)
            for n0 in GRID_N0:
                grid[(r, lam, n0)] = X.price(F, n0)[0] + lf
    for n0 in GRID_N0:
        print(f"  n0 {n0}:   lam " + "".join(f"{lam:7.1f}" for lam in GRID_LAM))
        for r in GRID_R:
            print(f"    r {r}      " + "".join(f"{D.score(grid[(r, lam, n0)])[1]:6.1f}%" for lam in GRID_LAM))
    best = check(D, "r, lam, n0", {f"r {r} lam {lam} n0 {n0}": v for (r, lam, n0), v in grid.items()})
    print(f"  the gaps alone (where the formula decides):")
    for r in GRID_R:
        print(f"    r {r}      " + "".join(f"{D.score(grid[(r, lam, N0)], gap)[1]:6.1f}%" for lam in GRID_LAM))
    check(D, "r, lam, n0, the gaps", {f"r {r} lam {lam} n0 {n0}": v for (r, lam, n0), v in grid.items()}, gap)
    print(f"  -> kept: r {R}, lam {LAM}, n0 {N0} (the check's best on every sale: {best})")
    F = X.formula(R, LAM)
    fin, G = X.price(F, N0)
    fin, G, Fr = fin + lf, G + lf, F + lf

    # ---- a. the table -------------------------------------------------------------------------------------------
    print("\n== a. round two's final against the formulation as written")
    D.table("ROUND TWO FINAL", fin2)
    D.table("ROUND THREE, AS FORMULATED", fin)
    base = baseline(X, Dn) + lf
    D.table("THE BASELINE (owner, 2026-11-17)", base)
    print("  per segment: price-weighted miss, each sale equal, lean, share of the mesos priced; ratio = round three / round two (the bar: 0.90)")
    versus(D, fin2, fin, ("round two", "round three"))
    both = np.isfinite(fin2) & np.isfinite(fin)
    print("  like for like (the sales both price):")
    versus(D, fin2, fin, ("round two", "round three"), both)
    late = D.t >= np.median(D.t)
    print(D.line("the later half of the sales, like for like: round two", fin2, both & late))
    print(D.line("the later half of the sales, like for like: round three", fin, both & late))
    print("  by fifth of the items, like for like: round two " + ", ".join(f"{D.score(fin2, both & (D.fold == f))[1]:.1f}%" for f in range(5))
          + " | round three " + ", ".join(f"{D.score(fin, both & (D.fold == f))[1]:.1f}%" for f in range(5)))

    # ---- b. the pieces ------------------------------------------------------------------------------------------
    print("\n== b. each piece, one at a time off (every sale / the gaps / slots left / clean unusual; price-weighted miss, lean of all)")
    F0 = X0.formula(R, LAM)

    def piece(name, P):
        print(f"  {name:66s} {D.score(P)[1]:6.1f}% {D.score(P, gap)[1]:6.1f}% {D.score(P, D.seg == 3)[1]:6.1f}% {D.score(P, D.seg == 1)[1]:6.1f}%   "
              f"lean {D.score(P)[3]:+5.1f}%   priced {D.score(P)[0]:.0%}")
        return P
    pieces = {"as formulated": piece("as formulated", fin)}
    pieces["lam 1"] = piece("lam = 1 (the full scrolling value)", X.price(X.formula(R, 1.0), N0)[0] + lf)
    pieces["lam 0"] = piece("lam = 0 (the wearer's value alone)", X.price(X.formula(R, 0.0), N0)[0] + lf)
    pieces["top exp"] = piece("the top: compounding without end (ov.py)", X.price(X.formula(R, LAM, "exp"), N0)[0] + lf)
    pieces["top cap"] = piece("the top: flat above the perfect 60% copy (round one's cap)", X.price(X.formula(R, LAM, "cap"), N0)[0] + lf)
    pieces["one kind"] = piece("one scroll kind from here on (ov.py), not the best at each node", X.price(X.formula(R, LAM, mixed=False), N0)[0] + lf)
    pieces["no location"] = piece("location left in", X0.price(F0, N0)[0])
    pieces["no rule 3"] = piece("without rule 3 (better is never cheaper)", X.price(F, N0, clip=False)[0] + lf)
    pieces["r2 lookup"] = piece("rule 1 with round two's weights (sales n : asks 2)", X.price(F, N0, L=lookup(Dn, False))[0] + lf)
    pieces["no move"] = piece("without rule 2's move (the formula as it is in the gaps)", X.price(F, N0, move=False)[0] + lf)
    pieces["formula"] = piece("the formula alone (no real prices at all)", Fr)
    check(D, "the pieces", pieces, np.isfinite(fin))
    mid = np.median(D.t)
    Xe = Prep(cells.load(pkl, db_path, location(mid)))
    fe = Xe.price(Xe.formula(R, LAM), N0)[0] + (D.y - Xe.D.y)
    print("  location, the leak check (the later half of the sales; factors from the non-equipment sales of the earlier half only):")
    for name, P in (("location left in", pieces["no location"]), ("factors from every sale", fin), ("factors from the earlier half only", fe)):
        print(D.line(f"    {name}", P, late & np.isfinite(fin)))
    hit = np.isfinite(fin) & (pieces["no rule 3"] != fin)
    print(f"  rule 3 moves {hit.sum()} prices ({D.w[hit].sum() / D.w.sum():.0%} of the mesos): on those {D.score(pieces['no rule 3'], hit)[1]:.1f}% -> "
          f"{D.score(fin, hit)[1]:.1f}%; of them with an identical sale or ask {(hit & ~gap).sum()}: {D.score(pieces['no rule 3'], hit & ~gap)[1]:.1f}% -> "
          f"{D.score(fin, hit & ~gap)[1]:.1f}%; in the gaps {(hit & gap).sum()}: {D.score(pieces['no rule 3'], hit & gap)[1]:.1f}% -> {D.score(fin, hit & gap)[1]:.1f}%; "
          f"cells whose floor is above their ceiling: {(X.lo > X.hi).sum()}")

    # ---- c. slots left and clean unusual ------------------------------------------------------------------------
    print("\n== c. scrolled copies with slots left, and clean copies with unusual stats")
    for s in (3, 1):
        for label, m in (("overall", D.seg == s), ("in the gaps", (D.seg == s) & gap)):
            m = m & both
            print(f"  {D.segs[s]}, {label} ({m.sum()} sales, {D.w[m].sum() / D.w.sum():.1%} of the mesos): round two "
                  f"{D.score(fin2, m)[1]:.1f}% (each sale equal {D.score(fin2, m)[2]:.1f}%, lean {D.score(fin2, m)[3]:+.1f}%) | round three "
                  f"{D.score(fin, m)[1]:.1f}% ({D.score(fin, m)[2]:.1f}%, {D.score(fin, m)[3]:+.1f}%) | the formula alone {D.score(Fr, m)[1]:.1f}% "
                  f"(lean {D.score(Fr, m)[3]:+.1f}%)")
        lams = {f"lam {lam}": grid[(R, lam, N0)] for lam in GRID_LAM}
        print(f"    by lam (r {R}, n0 {N0}), in the gaps: " + ", ".join(f"{lam}: {D.score(v, (D.seg == s) & gap)[1]:.1f}% (lean {D.score(v, (D.seg == s) & gap)[3]:+.0f}%)"
                                                                         for lam, v in zip(GRID_LAM, lams.values())))
        check(D, f"lam for {D.segs[s]} alone, the gaps", lams, (D.seg == s) & gap)
    print("  the formula alone by lam, no real prices (slots left / clean unusual; miss and lean):")
    for lam in GRID_LAM:
        v = X.formula(R, lam) + lf
        print(f"    lam {lam}: {D.score(v, D.seg == 3)[1]:6.1f}% {D.score(v, D.seg == 3)[3]:+6.1f}%   |   {D.score(v, D.seg == 1)[1]:6.1f}% {D.score(v, D.seg == 1)[3]:+6.1f}%")

    # ---- d. the anchor ------------------------------------------------------------------------------------------
    print("\n== d. the anchor: the ladder set by the fair bet on the clean copy, against what finished copies sell for")
    print("  finished copies with points, the formula alone (lam plays no part there): miss, each sale equal, lean (+: sold above the formula)")
    for r in GRID_R:
        v = X.formula(r, 1.0) + lf
        print(D.line(f"    r {r}", v, D.seg == 2) + f"   in the gaps: lean {D.score(v, (D.seg == 2) & gap)[3]:+.1f}%, miss {D.score(v, (D.seg == 2) & gap)[1]:.1f}%")
    print(D.line(f"    ov.py's formula (round one's start)", D.F0, D.seg == 2))
    v = X.formula(R, 1.0) + lf
    E = np.zeros(D.n)
    f = X.funds[("linear", True, "best")]
    np.maximum.at(E, X.sub[f.ri], f.E0)
    for a, b in ((0.5, 3), (3, 5), (5, 7), (7, 9), (9, 10.5), (10.5, 99)):
        m = (D.seg == 2) & (E >= a) & (E < b) & np.isfinite(v)
        if m.sum() >= 8:
            print(f"    {a}-{b} points: {m.sum():4d} sales, lean {D.score(v, m)[3]:+6.1f}%, middle sale against the formula {pct(np.median((D.y - v)[m])):+6.1f}%")

    # ---- e. post-hoc ---------------------------------------------------------------------------------------------
    print("\n== e. POST-HOC variants: changed after the scores above were seen; NOT the formulation as written")
    print(f"  one scroll kind from here on (ov.py's bet) in the fair bet and the tree, by r and lam (n0 {N0}): every sale   |   the gaps")
    post = {}
    for r in GRID_R:
        for lam in GRID_LAM:
            post[(r, lam)] = X.price(X.formula(r, lam, mixed=False), N0)[0] + lf
        print(f"    r {r}      " + "".join(f"{D.score(post[(r, lam)])[1]:6.1f}%" for lam in GRID_LAM) + "   |   "
              + "".join(f"{D.score(post[(r, lam)], gap)[1]:6.1f}%" for lam in GRID_LAM))
    r1, l1 = (float(x) for x in check(D, "post-hoc, one kind: r and lam", {f"r {r} lam {lam}": v for (r, lam), v in post.items()}).split()[1::2])
    check(D, "post-hoc, one kind: r and lam, the gaps", {f"r {r} lam {lam}": v for (r, lam), v in post.items()}, gap)
    for s in (3, 1):
        print(f"    {D.segs[s]}, in the gaps, by lam (r {r1}): " + ", ".join(
            f"{lam}: {D.score(post[(r1, lam)], (D.seg == s) & gap)[1]:.1f}% (lean {D.score(post[(r1, lam)], (D.seg == s) & gap)[3]:+.0f}%)" for lam in GRID_LAM))
        check(D, f"post-hoc lam for {D.segs[s]} alone, the gaps", {f"lam {lam}": post[(r1, lam)] for lam in GRID_LAM}, (D.seg == s) & gap)
    print(D.line(f"    the anchor with one kind: finished copies, the formula alone (r {r1})", X.formula(r1, 1.0, mixed=False) + lf, D.seg == 2))
    P1 = post[(r1, l1)]
    P2 = X.price(X.formula(r1, l1, mixed=False), N0, L=lookup(Dn, False))[0] + lf
    D.table(f"POST-HOC: one scroll kind, r {r1}, lam {l1}", P1)
    print("  like for like against round two:")
    versus(D, fin2, P1, ("round two", "post-hoc, one kind"), np.isfinite(fin2) & np.isfinite(P1))
    print(D.line("  post-hoc, one kind, and rule 1 with round two's weights", P2) + f"   like for like {D.score(P2, both)[1]:.1f}% against round two {D.score(fin2, both)[1]:.1f}%")
    print(D.line("  the later half, like for like: round two", fin2, both & late))
    print(D.line("  the later half, like for like: post-hoc, one kind", P1, both & late))
    print("  the formulation with the two pieces that lost above changed (round two's weights in rule 1; rule 3 on the gap price only):")
    post2 = {"as formulated": fin, "round two's weights": pieces["r2 lookup"],
             "rule 3 on the gap price only": X.price(F, N0, clip="gap")[0] + lf,
             "both": base}       # (= the baseline)
    for k, v in post2.items():
        print(D.line(f"    {k}", v) + f"   like for like {D.score(v, both)[1]:.1f}% (round two {D.score(fin2, both)[1]:.1f}%), later half {D.score(v, both & late)[1]:.1f}%")
    check(D, "post-hoc: weights and rule 3", post2)
    versus(D, fin2, post2["both"], ("round two", "post-hoc: both"), both)

    # ---- f. post-hoc: the anchor apart from the pricing ------------------------------------------------------------
    print("\n== f. POST-HOC (owner's follow-up, 2026-11-17): the ladder's level from another fair bet, each copy still priced by the best scroll at each node; and the 60% scroll alone everywhere")
    n60 = sum(1 for fl in D.d["fams"].values() for fa in fl if not any(t[0] == "Intermediate" for t in fa["tiers"]))
    print(f"  (60% alone: a family with no priced 60% scroll at the sale uses its most sold kind, ov.Pairs' rule; {n60} of {sum(len(fl) for fl in D.d['fams'].values())} families have no 60% scroll at all)")
    fin_gap = (D.seg == 2) & gap
    ONLY60 = "the 60% scroll alone everywhere (the fair bet and every copy's tree)"
    for anchor in list(ANCHORS) + [OWN, ONLY60]:
        kw = {"tier": "int", "mixed": False} if anchor == ONLY60 else {"anchor": anchor}
        g = {}
        for r in GRID_R:
            for lam in GRID_LAM:
                Fa = X.formula(r, lam, **kw)
                for n0 in GRID_N0:
                    g[(r, lam, n0)] = X.price(Fa, n0)[0] + lf
        print(f"  -- anchor: {anchor}")
        ra, la, na = (float(x) for x in check(D, f"r, lam, n0 ({anchor})", {f"r {r} lam {lam} n0 {n0}": v for (r, lam, n0), v in g.items()}).split()[1::2])
        na = int(na)
        print(f"     by lam (r {ra}, n0 {na}): " + ", ".join(f"{lam}: {D.score(g[(ra, lam, na)])[1]:.1f}%" for lam in GRID_LAM)
              + f"   |   by r (lam {la}): " + ", ".join(f"{r}: {D.score(g[(r, la, na)])[1]:.1f}%" for r in GRID_R))
        P, Fa = g[(ra, la, na)], X.formula(ra, 1.0, **kw) + lf
        D.table(f"POST-HOC anchor: {anchor}; r {ra}, lam {la}, n0 {na}", P)
        versus(D, fin2, P, ("round two", "post-hoc"), both)
        for name, m in (("finished copies", D.seg == 2), ("finished copies, in the gaps", fin_gap), ("slots left", D.seg == 3), ("clean unusual", D.seg == 1), ("all", np.ones(D.n, bool))):
            m = m & both
            print(f"     {name:30s} round two {D.score(fin2, m)[1]:5.1f}% (lean {D.score(fin2, m)[3]:+5.1f}%) | as formulated {D.score(fin, m)[1]:5.1f}% ({D.score(fin, m)[3]:+5.1f}%) | "
                  f"this {D.score(P, m)[1]:5.1f}% ({D.score(P, m)[3]:+5.1f}%)   later half: {D.score(fin2, m & late)[1]:5.1f}% | {D.score(fin, m & late)[1]:5.1f}% | {D.score(P, m & late)[1]:5.1f}%")
        print(D.line("     the anchor check: finished copies against the formula alone", Fa, D.seg == 2) + f"   in the gaps: lean {D.score(Fa, fin_gap)[3]:+.1f}%, miss {D.score(Fa, fin_gap)[1]:.1f}%")
        for s in (3, 1):
            check(D, f"lam for {D.segs[s]} alone, the gaps ({anchor})", {f"lam {lam}": g[(ra, lam, na)] for lam in GRID_LAM}, (D.seg == s) & gap)
    return D, Dn, X, fin2, fin, lf


def self_check():
    """A made-up glove: the anchor, the linear top, lam, the recipe, the move and rule 3."""
    row = lambda i, t, price, a, left: {
        "id": i, "item": 1, "name": "x", "type": "Gloves", "t": t * cells.H, "price": price, "N": 5, "L": left, "k": None,
        "final": {"WATK": a}, "typical": int(a == 0 and left == 5), "B": {}, "scroll": {"60": 100.0, "10": 40.0}, "_b": 1000.0, "_u0": 600.0}
    fam = {"fam": "gloves attack", "stat": "WATK", "unit": 1, "step": 1, "tiers": [("Intermediate", 0.6, 2, "60", False), ("Greater", 0.1, 3, "10", False)]}
    d = {"rows": [], "typ": {1: {"WATK": 0}}, "fams": {"Gloves": [fam]}}
    rows = [row(1, 1, 1, 0, 5), row(2, 1, 1, 6, 2), row(3, 1, 1, 6, 0), row(4, 1, 1, 0, 4), row(5, 1, 1, 11, 0), row(6, 1, 1, 12, 0), row(7, 1, 1, 13, 0)]
    f = Fund(d, rows).solve(1.5)
    assert abs(f.v[0] - 1000) < 1e-3 and abs(f.w0[0] - 600) < 1e-9, "V(clean normal) = B, W(0) = the plain value"
    assert abs((f.w0[6] - f.w0[5]) - (f.w0[5] - f.w0[4])) < 1e-6 * f.w0[5], "the top is not linear above the perfect 60% copy"
    assert abs((f.w0[4] - f.m[0] * (1.5 ** 10 - 1) - 600) - f.m[0] * 1.5 ** 9 * 0.5) < 1e-6 * f.w0[4], "the top's slope: the last point's below"
    assert f.v[1] > f.w0[1] == f.v[2] and f.v[3] <= f.v[0], "slots are worth something; a lost slot never raises the value"
    assert np.allclose(10 ** f.fair(0.0), f.w0) and np.allclose(10 ** f.fair(1.0), f.v) and np.all(f.fair(0.6) >= f.fair(0.5))
    assert Fund(d, rows, mix=False).solve(1.5).m[0] >= f.m[0] * (1 - 1e-6), "the best kind at each node is worth more: its ladder sits no higher"
    assert Fund(d, rows, "exp").solve(1.5).w0[6] / Fund(d, rows, "exp").solve(1.5).w0[4] > f.w0[6] / f.w0[4] > 1 == \
        Fund(d, rows, "cap").solve(1.5).w0[6] / Fund(d, rows, "cap").solve(1.5).w0[4]
    # the rules on a made-up cell history
    import json
    st = lambda a, left: json.dumps({"Weapon Attack": {"value": a}, "Remaining Enhancements": {"value": left}})
    d["rows"] = [row(1, 10, 100, 2, 0), row(2, 20, 400, 2, 0), row(3, 30, 999, 2, 0), row(4, 30, 50, 3, 0), row(5, 40, 999, 4, 0),
                 row(6, 50, 999, 3, 0), row(7, 60, 999, 6, 0)]
    quotes = [(1, st(2, 0), 300, f"q{k}", 29 * cells.H, f"s{k}|1|1", f"s{k}") for k in range(3)] + [(1, st(6, 0), 700, "q9", 59 * cells.H, "z|1|1", "z")]
    D = cells.Data(d, quotes, {i: (f"x{i}", f"c{i}") for i in range(1, 8)}, {})
    L = lookup(D)
    assert np.isnan(L[0]) and abs(L[1] - math.log10(105)) < 1e-9, "an earlier sale and no ask: S x 1.05"
    assert abs(L[2] - (math.log10(200) + math.log10(300)) / 2) < 1e-9, "sales and 3 live asks: half each"
    assert abs(L[6] - math.log10(700)) < 1e-9 and np.isnan(L[4]), "a live ask alone; nothing: a gap"
    lo, hi = bounds(D)
    assert abs(lo[4] - math.log10(400)) < 1e-9 and hi[4] == np.inf, "the dearest worse copy (+2: 100, 400, 999), no better one yet"
    assert abs(lo[3] - math.log10(200)) < 1e-9 and lo[2] == -np.inf and hi[2] == np.inf, "its own cell and the sale of the same scan are not bounds"
    assert abs(hi[5] - math.log10(999)) < 1e-9 and abs(lo[5] - math.log10(400)) < 1e-9 and abs(lo[6] - math.log10(999)) < 1e-9
    nb = neighbours(D, [4])
    F = np.full(7, 2.0)
    assert list(nb[4]) == [0, 1, 2, 3] and abs(moved(D, F, nb, 4)[4] - (2.0 + 0.5 * np.median(D.y[:4] - 2.0))) < 1e-9, "the move: n / (n + n0)"
    print("fundamental self-check ok")


if __name__ == "__main__":
    self_check()
    if len(sys.argv) > 1:
        main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "central", "central.db"),
             sys.argv[3] if len(sys.argv) > 3 else None)
