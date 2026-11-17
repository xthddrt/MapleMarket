"""A tree fitted to real prices (owner, 2026-11-16 evening), head to head with ov.py's exponential ladder.

The same lattice as ov.py: a copy's state is its points E (the roll included; other stats' points through their scroll
price per point, as ov.py) and its slots left L; at a node where scrolling goes on,
    value + the scroll's price = d x (p x value(success) + (1 - p) x value(failure)),
the best single scroll kind of the family, stopping wherever going on is worth less than the scroll (Chaos destroys
half its failures); d: one margin number on the bet (1: exactly fair).

The difference: what a finished copy is worth, U(E), is NOT the assumed u0 + m (q^E - 1). It is read from the sales:
    U_item(E) = the item's plain value (kappa x its clean price, as ov.py) + the scroll family's curve g(E)
    g at each whole number of points = the median of (sold price - plain value) over the finished copies sold with that
    many points (price-weighted or each sale equal), made non-decreasing in E, log-straight between those points;
    under the fewest points sold: a straight line from nothing (low="line") or ov.py's own shape (low="exp")
"per item": the item's own finished sales where it has them, the family's curve moved to the item's level elsewhere.
Above the most points ever sold finished (the top), `top`:
    "flat"    worth no more than the best copy sold;  "linear"  the last step's mesos per point goes on;
    "exp"     x 1.5 a point, as ov.py;  "fair"  x r a point, r set so that the 10% (Greater) scroll is as good a bet on
              the family's most scrolled item as its other scrolls (both kinds are bought, so neither is the better bet)
The root isn't forced: a clean normal copy keeps its clean price (the formula never prices it). `root_cap`: where the
family's curve would make scrolling a clean copy worth more than its clean price, the curve is lowered for that item
until it isn't (clean price >= going on: an inequality, binding only where people scroll).

Simplification, said plainly: the curve is fitted on FINISHED copies only; copies with slots left and clean copies with
a roll are outputs, used to choose `top`, d and root_cap, not to fit the curve.

    python research/equip_scrolled/tree.py data.pkl     # self-check and the Work Gloves hand check
"""
import collections
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ov  # noqa: E402

T = ov.T


def wmedian(v, w):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][np.searchsorted(c, c[-1] / 2)]


def pava(v, w):
    """v made non-decreasing (weighted least squares: pool adjacent violators)."""
    out = []                                  # [value, weight, count]
    for x, y in zip(v, w):
        out.append([x, y, 1])
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            a, b = out.pop(), out.pop()
            out.append([(a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]])
    return np.concatenate([[x] * n for x, _, n in out])


def curve(E, es, vs, top="exp", r=1.0, low="line"):
    """g(E) in mesos from knots es (whole points, ascending) and vs (log10 mesos): from 0 up to the first knot a
    straight line (low="line") or ov.py's shape, (q^E - 1) / (q^first - 1) (low="exp"); log-straight between knots;
    `top` above the last."""
    x = np.clip(E, 0, None)
    under = x / es[0] if low == "line" else (ov.Q ** x - 1) / (ov.Q ** es[0] - 1)
    g = np.where(E <= es[0], 10 ** vs[0] * under, 10 ** np.interp(E, es, vs))
    x, last = np.clip(E - es[-1], 0, None), 10 ** vs[-1]
    if top == "linear":
        step = (last - 10 ** vs[-2]) / (es[-1] - es[-2]) if len(es) > 1 else last / es[-1]
        g = g + step * x
    elif top in ("exp", "fair"):
        g = g * (ov.Q if top == "exp" else r) ** x
    return g


class Tree(ov.Pairs):
    def __init__(self, d, rows, kappa=ov.KAPPA, **kw):
        super().__init__(d, rows, **kw)
        n, q = len(self.ri), ov.Q
        self.E = self.own.copy()               # the copy's points, other stats' through ov.py's conversion
        if len(self.cross_i):
            self.E += np.bincount(self.cross_i, self.cross_x * np.log1p((q - 1) * self.cross_r) / np.log(q), minlength=n)
        self.u0 = kappa * self.Bp
        self.fam = np.array(self.names)
        self.item = np.array([rows[i]["item"] for i in self.ri])
        self.y = np.log10([r["price"] for r in rows])

    def fit(self, train, weights=None, per_item=False):
        """The curves from the finished copies among the rows train (bool per row): {family: (es, vs)} and, per_item,
        {(item, family): (es, vs)} too. weights per row (default: its price)."""
        w = 10 ** self.y if weights is None else weights
        k = np.where(train[self.ri] & (self.L == 0) & (self.E >= 0.5))[0]
        v = 10 ** self.y[self.ri[k]] - self.u0[k]
        k, v = k[v > 0], np.log10(v[v > 0])
        e, wk = np.maximum(np.rint(self.E[k]), 1).astype(int), w[self.ri[k]]

        def knots(m):
            es = np.unique(e[m])
            vs = np.array([wmedian(v[m & (e == x)], wk[m & (e == x)]) for x in es])
            return es, vs, np.array([wk[m & (e == x)].sum() for x in es])
        out = {}
        for f in np.unique(self.fam[k]):
            es, vs, ws = knots(self.fam[k] == f)
            out[f] = (es, pava(vs, ws))
        if per_item:
            for it, f in set(zip(self.item[k], self.fam[k])):
                m = (self.item[k] == it) & (self.fam[k] == f)
                es, vs, ws = knots(m)
                fe, fv = out[f]
                shift = np.average(vs - np.interp(es, fe, fv), weights=ws)      # the item's level against the family's
                rest = ~np.isin(fe, es)
                ae, av = np.concatenate([es, fe[rest]]), np.concatenate([vs, fv[rest] + shift])
                aw = np.concatenate([ws, np.full(rest.sum(), ws.min() / 100)])  # (the family's shape yields to the item's own sales)
                o = np.argsort(ae)
                out[(it, f)] = (ae[o], pava(av[o], aw[o]))
        return out

    def _dp(self, sel, U, d):
        """ov.Pairs._dp's recursion on given end values U [n, J]: (V [n, N + 1] at the copy's own points, the scroll
        kind that goes on there per slots left, -1: none, the copy is worth what it is)."""
        N = U.shape[1] and int(self.N[sel][0])
        G, P, C, S, ok = self.G[sel], self.P[sel], self.C[sel], self.S[sel], self.ok[sel]
        J = U.shape[1]
        idx = np.minimum(np.arange(J)[None, None, :] + G[:, :, None], J - 1)
        best, kind = np.repeat(U[:, :1], N + 1, 1), np.full((len(sel), N + 1), -1)
        for t in range(T):
            V, out = U, [U[:, 0]]
            for _ in range(N):
                cont = d * (P[:, t, None] * np.take_along_axis(V, idx[:, t, :], 1) + (1 - P[:, t, None]) * S[:, t, None] * V) - C[:, t, None]
                V = np.maximum(U, np.where(ok[:, t, None], cont, -np.inf))
                out.append(V[:, 0])
            out = np.stack(out, 1)
            kind = np.where(out > best * (1 + 1e-12), t, kind)
            best = np.maximum(best, out)
        return best, kind

    def _ends(self, sel, curves, top, r, E0, scale, low="line"):
        N = int(self.N[sel][0])
        J = N * int(self.G[sel].max()) + 1
        E = E0[:, None] + np.arange(J)[None, :] * self.delta[sel][:, None]
        g = np.full(E.shape, np.nan)
        keys = [(self.item[k], self.fam[k]) if (self.item[k], self.fam[k]) in curves else self.fam[k] for k in sel]
        for key in set(keys):
            if key in curves:
                m = np.array([x == key for x in keys])
                g[m] = curve(E[m], *curves[key], top=top, r=r.get(key if isinstance(key, str) else key[1], 1.0), low=low)
        return np.where(E >= 0, self.u0[sel][:, None] + scale[:, None] * g, self.u0[sel][:, None] * ov.Q ** np.minimum(E, 0))

    def value(self, curves, top="exp", d=1.0, root_cap=False, r=None, low="line"):
        """log10 fair of every row (nan: no base price, no scroll family, or no curve for its family); self.stop:
        per pair, whether the tree ends at the copy's node, and self.kind the scroll kind that goes on (-1 none)."""
        n, r = len(self.ri), r or {}
        v, self.kind, self.scale = np.full(n, np.nan), np.full(n, -1), np.ones(n)
        self.root = np.full(n, np.nan)
        for N in np.unique(self.N):
            sel = np.where(self.N == N)[0]
            zero, one = np.zeros(len(sel)), np.ones(len(sel))
            root = self._dp(sel, self._ends(sel, curves, top, r, zero, one, low), d)[0][:, N]
            self.root[sel] = root
            scale = one.copy()
            if root_cap:          # the item's curve lowered until scrolling a clean copy isn't worth more than its clean price
                over = root > self.Bp[sel] * (1 + 1e-9)
                lo, hi = np.full(len(sel), 1e-6), one.copy()
                for _ in range(22):
                    mid = np.sqrt(lo * hi)
                    high = self._dp(sel, self._ends(sel, curves, top, r, zero, mid, low), d)[0][:, N] > self.Bp[sel]
                    hi, lo = np.where(high, mid, hi), np.where(high, lo, mid)
                scale = np.where(over, lo, 1.0)
            V, kind = self._dp(sel, self._ends(sel, curves, top, r, self.E[sel], scale, low), d)
            at = (np.arange(len(sel)), self.L[sel])
            v[sel], self.kind[sel], self.scale[sel] = V[at], kind[at], scale
        best = np.full(len(self.rows), -np.inf)
        ok = np.isfinite(v)
        np.maximum.at(best, self.ri[ok], v[ok])
        self.v = v
        return np.where(best > 0, np.log10(np.maximum(best, 1e-9)), np.nan)

    def fair_r(self, curves, train, d=1.0):
        """Per family, the growth above its top that makes the Greater (10%) scroll as good a bet as the family's other
        scrolls on a clean copy of its most scrolled item (the latest such sale in train); 1..3."""
        out = {}
        k = np.where(train[self.ri] & (self.L == 0) & (self.E >= 0.5))[0]
        for f in [f for f in curves if isinstance(f, str)]:
            kf = k[self.fam[k] == f]
            if not len(kf):
                continue
            it = collections.Counter(self.item[kf]).most_common(1)[0][0]
            sel = kf[self.item[kf] == it][-1:]
            risky = self.ok[sel[0]] & (self.P[sel[0]] < 0.5) & (self.S[sel[0]] == 1.0)
            if not risky.any() or not (self.ok[sel[0]] & ~risky).any():
                continue
            N, keep = int(self.N[sel][0]), self.ok[sel].copy()

            def gap(r):
                U = self._ends(sel, curves, "fair", {f: r}, np.zeros(1), np.ones(1))
                self.ok[sel] = keep & risky
                a = self._dp(sel, U, d)[0][0, N]
                self.ok[sel] = keep & ~risky
                b = self._dp(sel, U, d)[0][0, N]
                self.ok[sel] = keep
                return a - b
            lo, hi = 1.0, 3.0
            if gap(lo) >= 0:
                out[f] = 1.0
                continue
            for _ in range(24):
                mid = (lo + hi) / 2
                lo, hi = (lo, mid) if gap(mid) >= 0 else (mid, hi)
            out[f] = hi
        return out


if __name__ == "__main__":
    assert list(pava([1, 3, 2, 4], [1, 1, 1, 1])) == [1, 2.5, 2.5, 4]
    es, vs = np.array([2, 4]), np.array([6.0, 7.0])
    assert abs(curve(np.array([1.0]), es, vs)[0] - 5e5) < 1 and abs(curve(np.array([3.0]), es, vs)[0] - 10 ** 6.5) < 1
    assert abs(curve(np.array([5.0]), es, vs, "flat")[0] - 1e7) < 1 and abs(curve(np.array([5.0]), es, vs, "linear")[0] - 1.45e7) < 1
    d = pickle.load(open(sys.argv[1], "rb"))
    rows = [r for r in d["rows"] if r["name"] == "Work Gloves" and not r["typical"]]
    P = Tree(d, rows)
    allr = np.ones(len(rows), bool)
    c = P.fit(allr)
    v = P.value(c)
    # a finished copy is worth its plain value + its family's curve at its points: no tree involved
    k = np.where((P.L == 0) & (P.E >= 0.5) & np.isfinite(P.v))[0]
    assert len(k) and all(abs(P.v[i] - P.u0[i] - curve(P.E[i:i + 1], *c[P.fam[i]])[0]) < 1e-6 * P.v[i] for i in k)
    # more slots never lower the value; a margin never raises it; the cap never raises it
    more = Tree(d, [dict(r, L=min(r["L"] + 1, r["N"])) for r in rows]).value(c)
    assert np.nanmin(more - v) > -1e-9, "a slot more lowered the value"
    assert np.nanmax(P.value(c, d=0.9) - v) < 1e-9 and np.nanmax(P.value(c, root_cap=True) - v) < 1e-9
    es, vs = c["gloves attack"]
    print("Work Gloves, attack scrolls, finished copies' curve (points: mesos):", {int(e): f"{10 ** x:,.0f}" for e, x in zip(es, vs)})
    show = [dict(rows[0], final=dict(d["typ"][rows[0]["item"]], WATK=a), L=left, k=None) for a, left in ((6, 2), (0, 4), (0, 5), (2, 3))]
    S = Tree(d, show)
    val = S.value(c)
    print("  +6 attack, 2 slots left:", f"{10 ** val[0]:,.0f}", "| a clean copy after a first failure (4 left):", f"{10 ** val[1]:,.0f}",
          "| the root (clean, 5 left):", f"{10 ** val[2]:,.0f}", "against its clean price", f"{S.B[2]:,.0f}",
          "| +2 attack, 3 left:", f"{10 ** val[3]:,.0f}", "| goes on at those nodes:", [int(x) for x in np.bincount(S.ri, S.kind + 1, minlength=4)])
    print("self-check ok")
