"""ov.py's option-value formula with two switches, for the gaps the identical-copy lookup (cells.py) leaves
(owner, 2026-11-16: "say an item has one failed slot already. why would anyone keep scrolling that when the best they
can do is never a perfect item"; the runaway top on long items). ov.py itself is unchanged; Pairs2() with the defaults
gives exactly its values (self-check below).

  cap    the ladder stops climbing at cap x the item's perfect Intermediate (60%) copy, 2 points a slot:
         U(E) = U(min(E, cap x 2 x N)).  None: no cap (ov.py).  1.0: nothing is worth more than the perfect 60% copy;
         1.5: than the perfect Greater (10%) copy.  "obs": the most points any sold copy of that scroll family has
         (over every sale given: a bound, not causal; cap_from limits it to some rows, for a held-out check).
  rule   what a copy with a failed slot can still become:
         "tree"  as ov.py: the same scroll kind goes on after a failure whenever the maths says so
         "safe"  after a failure only the 100% (Lesser) scroll, while it pays; the scroller's own bet counts that too
         "stop"  after a failure nothing more: the copy is worth what it is, U(E)
         A sold copy counts as failed when the game's success count says so (N - L - k >= 1), or, with no count, when
         it has fewer points than used slots (every success gives at least one).
  bet    the rule inside the fair bet that sets the ladder's level, V(0, N) = B (default: the same as rule). "tree"
         with another rule: the ladder stays where ov.py puts it and only copies that have a failed slot are priced by
         the rule (2026-11-16: with the rule in the bet too, a failure costs the scroller more, the level rises to keep
         the bet fair, and finished copies come out overpriced: 22.6% -> 28-30%).

    python research/equip_scrolled/ov2.py data.pkl      # self-checks only; cells.py runs the comparisons
"""
import math
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402

T = ov.T


def failed_slots(d, r):
    """Failed slots of a copy: N - L - k when the game's success count is known; else 1 when it surely has one (fewer
    points than used slots), else 0 (not known to have failed)."""
    used = r["N"] - r["L"]
    if r.get("k") is not None:
        return max(used - r["k"], 0)
    t0 = d["typ"][r["item"]]
    pts = sum(max(r["final"].get(f["stat"], 0) - t0.get(f["stat"], 0), 0) / f["unit"] for f in d["fams"][r["type"]])
    return int(pts < used - 1e-9)


class Pairs2(ov.Pairs):
    def __init__(self, d, rows, cap=None, rule="tree", bet=None, cap_from=None, **kw):
        super().__init__(d, rows, **kw)
        self.rule, self.bet = "tree", "tree"
        self.cap = np.full(len(self.ri), np.inf)
        self.failed = np.zeros(len(self.ri), bool)
        if cap == "obs":      # the most points a sold copy has, per scroll family (over the whole data: a bound, not a fit)
            top = {}
            self.value()
            for name, e, i in zip(self.names, self.E0, self.ri):
                if cap_from is None or cap_from[i]:       # (cap_from: only these rows' copies count, for a held-out check)
                    top[name] = max(top.get(name, 0.0), e)
            self.top = top
            self.cap = np.array([top.get(n, np.inf) for n in self.names])
        elif isinstance(cap, dict):      # (the tops of another Pairs2: other copies priced under the same cap)
            self.cap = np.array([cap.get(n, np.inf) for n in self.names])
        elif cap is not None:
            self.cap = cap * 2.0 * self.N
        self.rule, self.bet = rule, bet or rule
        self.failed = np.array([failed_slots(d, rows[i]) > 0 for i in self.ri], bool)

    def _dp(self, sel, m, E0, u0, q, rule=None):
        """ov.Pairs._dp with the cap on U and the rule after a failure: (V of a copy with no failed slot, V of one
        with a failed slot), each [n, N + 1] over the slots left."""
        rule = rule or self.rule
        N = int(self.N[sel][0])
        G, P, C, S, ok = self.G[sel], self.P[sel], self.C[sel], self.S[sel], self.ok[sel]
        J = N * int(G.max()) + 1
        j = np.arange(J)
        E = np.minimum(E0[:, None] + j[None, :] * self.delta[sel][:, None], self.cap[sel][:, None])
        U = np.where(E >= 0, u0[:, None] + m[:, None] * (q ** E - 1), u0[:, None] * q ** np.minimum(E, 0))
        idx = np.minimum(j[None, None, :] + G[:, :, None], J - 1)
        fail = [U]                                    # a failed copy with 0, 1, ... slots left, over the E grid
        for _ in range(N):
            nxt = U
            if rule == "safe":
                for t in range(T):
                    sure = (ok[:, t] & (P[:, t] == 1.0))[:, None]
                    nxt = np.maximum(nxt, np.where(sure, np.take_along_axis(fail[-1], idx[:, t, :], 1) - C[:, t, None], -np.inf))
            fail.append(nxt)
        best = np.repeat(U[:, :1], N + 1, 1)
        for t in range(T):
            V, out = U, [U[:, 0]]
            for n in range(N):
                after = V if rule == "tree" else fail[n]
                cont = self.disc * (P[:, t, None] * np.take_along_axis(V, idx[:, t, :], 1)
                                    + (1 - P[:, t, None]) * S[:, t, None] * after) - C[:, t, None]
                V = np.maximum(U, np.where(ok[:, t, None], cont, -np.inf))
                out.append(V[:, 0])
            best = np.maximum(best, np.stack(out, 1))
        return best, (best if rule == "tree" else np.stack([f[:, 0] for f in fail], 1))

    def value(self, q=ov.Q, kappa=ov.KAPPA, disc=1.0):
        """As ov.Pairs.value: log10 fair of every row. The fair bet V(0, N) = B is the unfailed copy's."""
        n, self.disc = len(self.ri), disc
        u0 = kappa * self.Bp
        E0 = self.own.copy()
        if len(self.cross_i):
            E0 += np.bincount(self.cross_i, self.cross_x * np.log1p((q - 1) * self.cross_r) / math.log(q), minlength=n)
        m, v = np.zeros(n), np.zeros(n)
        for N in np.unique(self.N):
            sel = np.where(self.N == N)[0]
            scale = self.Bp[sel] + self.C[sel].max(1)
            lo, hi = np.log(scale * 1e-9), np.log(scale * 1e3)
            zero = np.zeros(len(sel))
            for _ in range(ov.ITERS):
                mid = (lo + hi) / 2
                high = self._dp(sel, np.exp(mid), zero, u0[sel], q, self.bet)[0][:, N] > self.Bp[sel]
                hi, lo = np.where(high, mid, hi), np.where(high, lo, mid)
            m[sel] = np.exp((lo + hi) / 2)
            whole = self._dp(sel, m[sel], E0[sel], u0[sel], q, self.bet)[0]      # (a copy with no failed slot: the bet's own tree)
            fail = self._dp(sel, m[sel], E0[sel], u0[sel], q, self.rule)[1]
            at = (np.arange(len(sel)), self.L[sel])
            v[sel] = np.where(self.failed[sel], fail[at], whole[at])
        best = np.full(len(self.rows), -np.inf)
        np.maximum.at(best, self.ri, v)
        self.m, self.v, self.E0 = m, v, E0
        return np.where(best > 0, np.log10(np.maximum(best, 1e-9)), np.nan)


if __name__ == "__main__":
    d = pickle.load(open(sys.argv[1], "rb"))
    rows = [r for r in d["rows"] if r["L"] < r["N"]][:600]
    a, b = ov.Pairs(d, rows).value(ov.Q, ov.KAPPA), Pairs2(d, rows).value()
    assert np.nanmax(np.abs(a - b)) < 1e-9, "the defaults differ from ov.py"
    stop = Pairs2(d, rows, cap=1.0, rule="stop")
    vx = stop.value()
    f = np.zeros(len(rows), bool)
    f[stop.ri] = stop.failed
    # "stop": a failed copy is worth what it is, the same copy with no slots left (the ladder's level doesn't move)
    done = Pairs2(d, [dict(r, L=0, k=None) for r in rows], cap=1.0, rule="stop").value()
    assert f.any() and np.nanmax(np.abs(vx - done)[f]) < 1e-9, "'stop': a failed copy isn't worth its finished value"
    # under one rule a failure never raises the value: the same copies counted as all successes are worth as much or more
    for rule in ("safe", "stop"):
        v = vx if rule == "stop" else Pairs2(d, rows, cap=1.0, rule=rule).value()
        whole = Pairs2(d, [dict(r, k=r["N"] - r["L"]) for r in rows], cap=1.0, rule=rule).value()
        assert np.nanmin(whole - v) > -1e-9, f"'{rule}': a failure raised the value"
    # bet="tree": the ladder as ov.py's, so a copy with no failed slot keeps ov.py's value whatever the rule
    kept = Pairs2(d, rows, rule="stop", bet="tree").value()
    assert np.nanmax(np.abs(kept - a)[~f]) < 1e-9 and np.nanmax((kept - a)[f]) < 1e-9, "bet='tree' moved an unfailed copy"
    assert np.isfinite(Pairs2(d, rows, cap="obs").value()).sum() == np.isfinite(a).sum()
    capped, free = Pairs2(d, rows, cap=1.0).value(), Pairs2(d, rows).value()
    assert np.isfinite(capped).sum() == np.isfinite(free).sum(), "the cap changed which copies get a price"
    print(f"ok: defaults = ov.py on {len(rows)} copies; {f.sum()} failed copies; rules and cap checked")
