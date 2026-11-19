"""The option-value formulation of an equipment copy's fair price (owner, 2026-11-16: "i do want you to do a first
principles way to formulate the value"): a copy is worth what it can still become.

  State of a copy: its points E (stats above the item's typical clean copy, in units of the scroll family's Lesser
  gain) and its slots left L. Nothing else: not which scrolls took, not how many failed.

  Finished value (no slots left):    U(E) = u0 + m x (q^E - 1)       (E < 0: u0 x q^E)
      u0 = kappa x B   the plain copy's use value (B = the item's clean typical price at the time)
      q                each further point is worth q times the one before (one number for every item)
      m                the level of the item's ladder for that scroll family: NOT fitted, solved from the market:
  A fair bet:   V(0, N) = B.  A clean typical copy costs B; scrolling it with the best kind of scroll at its fair
      price at the time is worth exactly B. That gives m for each family from the scrolls' prices and odds.
  Value with slots left:  V(E, L) = max( U(E),  max over the family's scroll kinds of  W(E, L) ),
      W(E, L) = max( U(E),  d x [p W(E + gain, L-1) + (1-p) s W(E, L-1)] - the scroll's fair price )
      (d: what the scroller keeps of the expected outcome: 1 = an exactly fair bet; under 1, a margin per scroll for
       the risk and the capital, which matters most for long chains of expensive scrolls)
      (one kind of scroll from here on, stopping when it likes; s = 1; Chaos 0.5: half its failures destroy the
       item. Mixing kinds freely, mix=True, fits worse: at real prices a mix with the cheap 10% scrolls would be
       very profitable, so that "fair bet" puts the ladder too low)
  Points of other stats (a rolled Crit Rate on attack gloves) count through their price per point relative to the
  family's:  + X x log_q(1 + (q-1) x ppp_stat / ppp_family),  ppp = cheapest fair / (rate x points) over the tiers.
  The copy is valued in the family its points are in (by mesos: points x ppp); with no points, the best family.
  (Tried and worse, 44.8% against 28.5%: the highest value over every family, which lets one mispriced family
   inflate a copy. Also worse: a margin per scroll, d = 0.97 and under; anchoring on the Intermediate or the most
   sold scroll alone, 41-45%.)

    python research/equip_scrolled/ov.py data.pkl            # grid over q and kappa, scores, examples
"""
import collections
import gc
import math
import multiprocessing
import os
import pickle
import statistics
import sys

import numpy as np

T = 4
ITERS = 26
WORKERS = 8   # the DP's rows split over this many forked processes (owner, 2026-11-19: the refresh as fast as possible)


def _split(f, idx):
    """f(idx) by WORKERS forked processes, each on a part of idx, the results concatenated (Windows, or few rows: in this
    one). Each row's numbers are its own: the same as in one call."""
    if not hasattr(os, "fork") or WORKERS <= 1 or len(idx) < 2000:
        return f(idx)
    global _F
    _F = f
    gc.freeze()   # (this process's objects left out of the workers' garbage collection: their memory stays shared)
    try:
        with multiprocessing.get_context("fork").Pool(WORKERS) as pool:
            return np.concatenate(pool.map(_run, np.array_split(idx, WORKERS)))
    finally:
        gc.unfreeze()


def _run(part):
    return _F(part)


def base_price(r):
    """The clean typical price at the sale: the median of the item's last 50 clean typical sales (>= 3), else the
    25th percentile of its live clean typical asks (>= 3), else none."""
    b = r["B"]
    if b["n_prior"] >= 3:
        return b["S50"]
    if b["nA"] >= 3:
        return b["A25"]
    return math.nan


class Pairs:
    """(row, family) pairs as arrays, for the rows given."""
    def __init__(self, d, rows, bfun=base_price, mix=False, tier="best"):
        """tier: which scroll kinds anchor a family's ladder and continue a copy: "best" every priced kind (the most
        favourable one binds); "int" the Intermediate (60%) alone when priced, else the most sold; "vol" the most
        sold alone; "li" Lesser and Intermediate when either is priced, else every kind; "traded" the kinds with 10
        or more sales."""
        self.rows, self.mix = rows, mix
        vol = d.get("vol", {})
        typ, fams = d["typ"], d["fams"]
        ri, N, L, B, own, delta = [], [], [], [], [], []
        P_, G_, C_, S_, ok = [], [], [], [], []
        ppu, cross_i, cross_x, cross_r, names = [], [], [], [], []
        self.B = np.array([bfun(r) for r in rows], float)
        for i, r in enumerate(rows):
            if not np.isfinite(self.B[i]) or self.B[i] <= 0:
                continue
            fl, t0 = [], typ[r["item"]]
            for f in fams[r["type"]]:
                full = [(name, p, pts, r["scroll"].get(sid), ch, vol.get(str(sid), 0)) for name, p, pts, sid, ch in f["tiers"]
                        if r["scroll"].get(sid)]
                if not full:
                    continue
                if tier == "int":
                    full = [x for x in full if x[0] == "Intermediate"] or [max(full, key=lambda x: x[5])]
                elif tier == "vol":
                    full = [max(full, key=lambda x: x[5])]
                elif tier == "traded":      # (kinds with 10 or more sales, buy_rule's MIN_SALES; none: the most sold)
                    full = [x for x in full if x[5] >= 10] or [max(full, key=lambda x: x[5])]
                elif tier == "li":
                    full = [x for x in full if x[0] in ("Lesser", "Intermediate")] or full
                tiers = [x[1:5] for x in full]
                plain = [c / (p * pts) for p, pts, c, ch in tiers if not ch] or [c / (p * pts) for p, pts, c, ch in tiers]
                fl.append((f, tiers, min(plain), r["final"].get(f["stat"], 0) - t0.get(f["stat"], 0)))
            if not fl:
                continue
            point = {}                                     # price of one raw point of each stat
            for f, _, pp, _ in fl:
                point[f["stat"]] = min(pp, point.get(f["stat"], math.inf))
            pts = {f["stat"]: x for f, _, _, x in fl}
            worth = {f["fam"]: abs(x) * pp for f, _, pp, x in fl}
            dom = max(worth, key=worth.get) if max(worth.values()) > 0 else None
            for f, tiers, pp, x in fl:
                unit_price = pp * f["unit"]
                if dom is not None and f["fam"] != dom:
                    continue        # (valued in the family its points are in: by mesos, points x price per point)
                k = len(ri)
                ri.append(i), N.append(r["N"]), L.append(r["L"]), B.append(self.B[i]), own.append(x / f["unit"])
                delta.append(f["step"] / f["unit"]), ppu.append(unit_price), names.append(f["fam"])
                row = [(p, int(round(g / f["step"])), c, 0.5 if ch else 1.0, True) for p, g, c, ch in tiers][:T]
                row += [(0.0, 0, 0.0, 1.0, False)] * (T - len(row))
                for arr, col in zip((P_, G_, C_, S_, ok), zip(*row)):
                    arr.append(col)
                for s, xs in pts.items():
                    if s != f["stat"] and xs:
                        cross_i.append(k), cross_x.append(xs), cross_r.append(point[s] / unit_price)
        a = lambda v, t=float: np.array(v, t)
        self.ri, self.N, self.L, self.Bp, self.own, self.delta = a(ri, int), a(N, int), a(L, int), a(B), a(own), a(delta)
        self.P, self.G, self.C, self.S, self.ok = a(P_).reshape(-1, T), a(G_, int).reshape(-1, T), a(C_).reshape(-1, T), \
            a(S_).reshape(-1, T), a(ok, bool).reshape(-1, T)
        self.cross_i, self.cross_x, self.cross_r, self.names = a(cross_i, int), a(cross_x), a(cross_r), names

    def _U(self, sel, E, m, u0, q):
        """What a finished copy is worth over the grid of points E [n, J] (fundamental.py has another ladder)."""
        return np.where(E >= 0, u0[:, None] + m[:, None] * (q ** E - 1), u0[:, None] * q ** np.minimum(E, 0))

    def _dp(self, sel, m, E0, u0, q):
        """V with 0..N slots left at state E0, for the pairs sel (all of one N): [n, N + 1]. self.mix: the scroller
        may change scroll kind from slot to slot; else (default) the best single kind, stopping when it likes."""
        N = int(self.N[sel][0])
        G, P, C, S, ok = self.G[sel], self.P[sel], self.C[sel], self.S[sel], self.ok[sel]
        J = N * int(G.max()) + 1
        j = np.arange(J)
        E = E0[:, None] + j[None, :] * self.delta[sel][:, None]
        U = self._U(sel, E, m, u0, q)
        idx = np.minimum(j[None, None, :] + G[:, :, None], J - 1)

        def step(V, t):
            cont = self.disc * (P[:, t, None] * np.take_along_axis(V, idx[:, t, :], 1)
                                + (1 - P[:, t, None]) * S[:, t, None] * V) - C[:, t, None]
            return np.where(ok[:, t, None], cont, -np.inf)
        if self.mix:
            V, out = U, [U[:, 0]]
            for _ in range(N):
                V = np.maximum(U, np.max([step(V, t) for t in range(T)], 0))
                out.append(V[:, 0])
            return np.stack(out, 1)
        best = np.repeat(U[:, :1], N + 1, 1)
        for t in range(T):
            V, out = U, [U[:, 0]]
            for _ in range(N):
                V = np.maximum(U, step(V, t))
                out.append(V[:, 0])
            best = np.maximum(best, np.stack(out, 1))
        return best

    def value(self, q, kappa, disc=1.0, level=None):
        """log10 fair of every row (nan: no base price or no scroll family), and each pair's ladder level m.
        disc: what a scroller keeps of a scroll's expected outcome (1: a fair bet exactly; 0.95: each scroll must
        return 5% on the value at risk, for the risk and the capital). level: each pair's m given (another Pairs'
        fair bet on the same rows, fundamental.py), not solved here."""
        n, self.disc = len(self.ri), disc
        u0 = kappa * self.Bp
        E0 = self.own.copy()
        if len(self.cross_i):
            E0 += np.bincount(self.cross_i, self.cross_x * np.log1p((q - 1) * self.cross_r) / math.log(q), minlength=n)
        m, v, w0 = np.zeros(n), np.zeros(n), np.zeros(n)
        for N in np.unique(self.N):
            sel = np.where(self.N == N)[0]
            # (the fair bet doesn't depend on the copy, only on its scroll kinds and prices and its clean price: solved
            #  once per distinct one, the same numbers; owner, 2026-11-19: the refresh as fast as possible)
            _, one, back = np.unique(np.column_stack([self.G[sel], self.P[sel], self.C[sel], self.S[sel], self.ok[sel],
                                                      self.delta[sel], u0[sel], self.Bp[sel]]),
                                     axis=0, return_index=True, return_inverse=True)

            def bet(us):
                scale = self.Bp[us] + self.C[us].max(1)
                lo, hi = np.log(scale * 1e-9), np.log(scale * 1e3)
                zero = np.zeros(len(us))
                for _ in range(ITERS):      # the fair bet: V(0, N) = B, increasing in m
                    mid = (lo + hi) / 2
                    high = self._dp(us, np.exp(mid), zero, u0[us], q)[:, N] > self.Bp[us]
                    hi, lo = np.where(high, mid, hi), np.where(high, lo, mid)
                return np.exp((lo + hi) / 2)
            m[sel] = _split(bet, sel[one])[back.reshape(-1)] if level is None else level[sel]
            dp = _split(lambda part: self._dp(part, m[part], E0[part], u0[part], q), sel)
            v[sel], w0[sel] = dp[np.arange(len(sel)), self.L[sel]], dp[:, 0]
        best = np.full(len(self.rows), -np.inf)
        np.maximum.at(best, self.ri, v)
        self.m, self.v, self.E0, self.w0 = m, v, E0, w0      # (w0: the same copy with no slot left)
        return np.where(best > 0, np.log10(np.maximum(best, 1e-9)), np.nan)


def pct(x):
    return 100 * (10 ** x - 1)


def wmiss(y, pred, w, mask):
    m = mask & np.isfinite(pred)
    return pct(np.average(np.abs(y[m] - pred[m]), weights=w[m])) if m.any() else math.nan


Q, KAPPA = 1.5, 0.6     # fitted on the sales of 2026-11-10..16 (price-weighted miss; q 1.45-1.55 and kappa 0.4-0.8 within 1 point)
EV = {"weapon": 1.148, "main": 1.389, "wdef": 1.038}   # equip_value's per-point factors, for comparison
WEAPONS = {"Wand", "Bow", "Spear", "Claw", "Dagger", "Polearm", "One-handed Blunt Weapon", "Staff", "Two-handed Sword",
           "One-handed Sword", "Crossbow", "One-handed Axe", "Two-handed Axe", "Two-handed Blunt Weapon", "Knuckle", "Gun"}


def ev_roll(r, typ):
    """log10 of equip_value's stat factor for the copy against the item's typical clean copy."""
    dif = lambda s: r["final"].get(s, 0) - typ.get(s, 0)
    if r["type"] in WEAPONS:
        return dif("MATK" if r["type"] in ("Wand", "Staff") else "WATK") * math.log10(EV["weapon"])
    return sum(dif(s) for s in ("STR", "DEX", "INT", "LUK")) * math.log10(EV["main"]) + dif("WDEF") * math.log10(EV["wdef"])


def report(title, rows, pred, extra=()):
    y = np.log10([r["price"] for r in rows])
    w = np.array([r["price"] for r in rows], float)
    ok = np.isfinite(pred)
    print(f"{title}: {ok.sum()} of {len(rows)} priced; price-weighted miss {wmiss(y, pred, w, ok):.1f}%, bias "
          f"{pct(np.average((y - pred)[ok], weights=w[ok])):+.1f}%, median miss {pct(np.median(np.abs(y - pred)[ok])):.1f}%")
    for name, alt in extra:
        print(f"      {name}: {wmiss(y, alt, w, ok & np.isfinite(alt)):.1f}% (median {pct(np.median(np.abs(y - alt)[ok & np.isfinite(alt)])):.1f}%)")
    return y, w, ok


if __name__ == "__main__":
    d = pickle.load(open(sys.argv[1], "rb"))
    typ = d["typ"]
    used = [r for r in d["rows"] if r["L"] < r["N"]]
    rolled = [r for r in d["rows"] if r["L"] == r["N"] and not r["typical"]]
    # self-check: a clean typical copy is worth its base price; more points or more slots never lower the value
    t = [dict(r, final=dict(typ[r["item"]]), L=r["N"]) for r in used[:300]]
    pt = Pairs(d, t)
    v = pt.value(Q, KAPPA)
    assert np.nanmax(np.abs(v - np.log10(pt.B))) < 1e-3, "V(0, N) != B"
    one = [r for r in used if len(d["fams"][r["type"]]) == 1][:300]      # (one scroll family: weapons)
    stat = lambda r: d["fams"][r["type"]][0]
    up = [dict(r, final=dict(r["final"], **{stat(r)["stat"]: r["final"].get(stat(r)["stat"], 0) + stat(r)["unit"]})) for r in one]
    a, b = Pairs(d, one).value(Q, KAPPA), Pairs(d, up).value(Q, KAPPA)
    assert np.nanmin(b - a) > -1e-6, "a point lowered the value"
    a = Pairs(d, used[:300]).value(Q, KAPPA)
    less = Pairs(d, [dict(r, L=max(r["L"] - 1, 0)) for r in used[:300]]).value(Q, KAPPA)
    assert np.nanmax(less - a) < 1e-6, "a lost slot raised the value"

    pu = Pairs(d, used)
    p = pu.value(Q, KAPPA)
    base = np.log10(pu.B)
    y, w, ok = report("copies with used slots", used, p,
                      [("the base price alone", base), ("base x equip_value's stat factors", base + np.array([ev_roll(r, typ[r["item"]]) for r in used]))])
    pts = np.array([any(r["final"].get(f["stat"], 0) != typ[r["item"]].get(f["stat"], 0) for f in d["fams"][r["type"]]) for r in used])
    L = np.array([r["L"] for r in used])
    for name, m in (("no points, slots left", ~pts & (L > 0)), ("no points, no slots", ~pts & (L == 0)),
                    ("points, slots left", pts & (L > 0)), ("points, finished", pts & (L == 0))):
        m = m & ok
        print(f"      {name:22s} n {m.sum():4d}  {w[m].sum() / w[ok].sum():4.0%} of mesos  miss {wmiss(y, p, w, m):5.1f}%  "
              f"median {pct(np.median(np.abs(y - p)[m])):5.1f}%")
    same = collections.defaultdict(list)
    for i, r in enumerate(used):
        same[(r["item"], r["L"], tuple(sorted(r["final"].items())))].append(i)
    comp = np.full(len(used), np.nan)
    for g in same.values():
        if len(g) >= 2:
            for i in g:
                comp[i] = statistics.median([y[j] for j in g if j != i])
    hb = np.isfinite(comp) & ok
    print(f"      identical copies' other sales ({hb.sum()} copies have one): {wmiss(y, comp, w, hb):.1f}%; the model on those: "
          f"{wmiss(y, p, w, hb):.1f}%")
    pc = Pairs(d, rolled)
    report("clean copies with an unusual roll", rolled, pc.value(Q, KAPPA),
           [("the base price alone", np.log10(pc.B)), ("base x equip_value's stat factors", np.log10(pc.B) + np.array([ev_roll(r, typ[r["item"]]) for r in rolled]))])
    if "--grid" in sys.argv:
        for q in (1.4, 1.45, 1.5, 1.55, 1.6):
            print(f"  q {q}: " + "  ".join(f"kappa {ka} {wmiss(y, pu.value(q, ka), w, ok):.1f}%" for ka in (0.4, 0.6, 0.8)), flush=True)
