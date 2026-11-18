"""The equipment formula the website uses for a copy no identical copy prices (owner, 2026-11-17: "write it up and
commit it ... integrate it in the maple market"; the specification: standalone/FORMULA.md, the research candidate:
standalone/cand_simple.py). model.run calls price(); it replaces the old tree moved to the nearby sales.

Layer 1, three tuned numbers (P, WEAPON_PLAIN, FULL_SHARE):
  g      = P^(1 / 2N)                 a perfect copy (every slot's 60% scroll passed) is worth P x the ladder's unit
  plain  = WEAPON_PLAIN x B (weapons), the type's measured plain share x B (the rest)
  E      = the copy's points in steps of its stat s, other stats' points through their mesos per point
  m      = the lowest over the scroll kinds of (B - plain + N c) / (G^N - 1),  G = (1 - p) + p g^steps
  finished (under 10 slots)  plain + m (g^E - 1)  (E < 0: plain g^E)
  clean, unusual roll        B x (scroller / B)^w,  scroller = B + (g^x - 1) m G^N  (x < 0: B g^x),
                             w = (the scrolled share of the item's copies seen before) / FULL_SHARE, at most 1
  nothing gained             the type's plain value
  slots left, 10 slots       today's tree (fundamental.Fund)
Layer 2: the item's earlier sales of OTHER copies of the same kind (never identical ones), moved by n / (n + N0).
"""
import collections

import numpy as np

STATS = ["WATK", "MATK", "STR", "DEX", "INT", "LUK", "CR", "CD", "ACC", "EVA", "SPD", "JMP", "HP", "MP", "WDEF", "MDEF"]
SI = {s: j for j, s in enumerate(STATS)}
P = 110.0            # a perfect copy is worth P x the ladder's unit (fitted; 80-110 score alike, standalone/README.md)
WEAPON_PLAIN = 0.5   # a weapon's plain value in the ladder, x B (fitted)
FULL_SHARE = 0.15    # the share of an item's copies the market scrolled at which a clean roll gets the scroller's bid (fitted)
N0 = 3.0             # layer 2: the item's number takes over by n / (n + N0)
NB_SHOWN = 20        # the other copies' sales the Equipment deviation page lists for a formula price (the newest)


class Rows:
    """Per row of a cells.Data: what the formula needs (arrays)."""

    def __init__(self, D, b, share, F_tree, fund):
        rows, fams, typ = D.rows, D.d["fams"], D.d["typ"]
        n = D.n
        self.n, self.D, self.b, self.F_tree = n, D, b, F_tree
        self.N = np.array([r["N"] for r in rows], float)
        self.L = np.array([r["L"] for r in rows], float)
        self.type = [r["type"] for r in rows]
        self.weapon = np.array([len(fams[t]) == 1 for t in self.type])
        self.u0_type = b + np.array([share.get(t, share["every type"]) for t in self.type])
        self.final = np.array([[r["final"].get(s, 0) for s in STATS] for r in rows], float)
        items = sorted(set(D.items))
        ix = {it: k for k, it in enumerate(items)}
        self.item_ix = np.array([ix[i] for i in D.items])
        typm = np.array([[typ[it].get(s, 0) for s in STATS] for it in items], float)
        self.x = self.final - typm[self.item_ix]
        self.ppp = np.full((n, len(STATS)), np.nan)     # mesos per point of a stat: the cheapest fair / (rate x points)
        for i, r in enumerate(rows):
            for fm in fams[r["type"]]:
                plain, every = [], []
                for name, p, pts, sid, chaos in fm["tiers"]:
                    c = r["scroll"].get(sid)
                    if c:
                        every.append(c / (p * pts))
                        if not chaos:
                            plain.append(c / (p * pts))
                if every:
                    j = SI[fm["stat"]]
                    pp = min(plain or every)
                    self.ppp[i, j] = pp if np.isnan(self.ppp[i, j]) else min(self.ppp[i, j], pp)
        worth = np.where(np.isfinite(self.ppp), np.abs(self.x) * self.ppp, 0)
        self.dom = np.where(worth.max(1) > 0, worth.argmax(1), -1)      # the stat the copy's points are in (by mesos)
        # the stat of the tree's best scroll family (a scrolled copy's ladder, and its layer-2 group)
        self.tree_stat = np.full(n, np.nan)
        best = np.full(len(fund.rows), -np.inf)
        sub = np.where((D.seg != 0) & np.isfinite(b))[0]
        for k, i in enumerate(fund.ri):
            if fund.v[k] > best[i]:
                best[i] = fund.v[k]
                self.tree_stat[sub[i]] = SI[next(q["stat"] for q in fams[self.type[sub[i]]] if q["fam"] == fund.names[k])]
        self.share, self.mainstat = self.usage()

    def usage(self):
        """(share, main stat) per row from the item's copies seen BEFORE it (sales and listed copies): truly scrolled =
        used slots, points, and the stat its points are in above the item's clean roll range (its 95th percentile + 0.5);
        share = truly scrolled / (seen + 10); main stat = the stat most of them were scrolled in (-1: none)."""
        D, n = self.D, self.n
        clean = self.L == self.N
        p95 = np.full((self.item_ix.max() + 1, len(STATS)), np.inf)
        for k in np.unique(self.item_ix):
            m = clean & (self.item_ix == k)
            if m.any():
                p95[k] = np.percentile(self.final[m], 95, 0)
        d = np.maximum(self.dom, 0)
        scr = np.isin(D.seg, (2, 3)) & (self.dom >= 0) & (self.final[np.arange(n), d] > p95[self.item_ix, d] + 0.5)
        share, mainstat = np.zeros(n), np.full(n, -1)
        o = np.lexsort((D.t, self.item_ix))
        for g in np.split(o, np.flatnonzero(np.diff(self.item_ix[o])) + 1):
            t = D.t[g]
            k = np.searchsorted(t, t)                    # (strictly earlier)
            one = np.zeros((len(g) + 1, len(STATS)))
            s = scr[g]
            one[1:][s, d[g][s]] = 1
            cum = np.cumsum(one, 0)[k]
            share[g] = cum.sum(1) / (k + 10)
            mainstat[g] = np.where(cum.max(1) > 0, cum.argmax(1), -1)
        return share, mainstat

    def ladder(self, stat):
        """For the stat per row (nan: none): g, plain, E, m, M = m G^N (G of the kind that set m)."""
        D, n = self.D, self.n
        B = 10 ** self.b
        g = P ** (1.0 / (2.0 * np.maximum(self.N, 1)))
        plain = np.where(self.weapon, WEAPON_PLAIN * B, 10 ** self.u0_type)
        E, m, M = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
        fams = D.d["fams"]
        for i in np.where(np.isfinite(stat) & np.isfinite(B))[0]:
            s = STATS[int(stat[i])]
            fm = next((f for f in fams[self.type[i]] if f["stat"] == s), None)
            if fm is None:
                continue
            unit, N = fm["unit"], self.N[i]
            up = self.ppp[i, SI[s]] * unit
            other = np.where(np.isfinite(self.ppp[i]) & (np.arange(len(STATS)) != SI[s]), self.ppp[i], 0)
            E[i] = self.x[i, SI[s]] / unit + ((self.x[i] * other).sum() / up if np.isfinite(up) and up > 0 else 0)
            best = np.inf
            for name, p, pts, sid, chaos in fm["tiers"]:
                c = D.rows[i]["scroll"].get(sid)
                if chaos or not c:
                    continue
                G = (1 - p) + p * g[i] ** (pts / unit)
                mk = (B[i] - plain[i] + N * c) / (G ** N - 1)
                if mk < best:
                    best, m[i], M[i] = mk, mk, mk * G ** N
        return g, plain, E, m, M


def layer1(R):
    """(log10 prices, the clean copies' roll in steps x, their scroller's premium, the scrolled copies' ladder)."""
    D, b = R.D, R.b
    B = 10 ** b
    scrolled = np.where(D.seg != 1, R.tree_stat, np.nan)
    g, plain, E, m, _ = R.ladder(scrolled)
    st = np.where((D.seg == 1) & (R.mainstat >= 0), R.mainstat, np.nan)
    gc, _, Ec, _, Mc = R.ladder(st)
    with np.errstate(all="ignore"):
        finished = np.log10(np.where(E >= 0, plain + m * (g ** np.maximum(E, 0) - 1), plain * g ** np.minimum(E, 0)))
        x = np.where(np.isfinite(Ec), Ec, 0.0)
        head = (gc ** x - 1) * np.where(np.isfinite(Mc), Mc, 0.0)
        has = (R.mainstat >= 0) & np.isfinite(Mc)
        w = np.where(has, np.clip(R.share / FULL_SHARE, 0, 1), 0.0)
        scroller = np.where(x >= 0, np.log10(B + head), b + x * np.log10(gc))
        clean = b + w * (scroller - b)
    finished = np.where(R.N >= 10, R.F_tree, finished)
    out = np.where(D.seg == 0, b, np.where(D.seg == 1, clean, np.where(D.seg == 2, finished,
                                                                       np.where(D.seg == 3, R.F_tree, R.u0_type))))
    out = np.where(np.isfinite(out), out, np.where(np.isfinite(R.F_tree), R.F_tree, b))
    return out, x, head, has, (g, plain, E, m)


def layer2(R, F1, x, head, has, lad):
    """(log10 prices, {row: the other copies' sales it used, newest last}): each row moved by the item's earlier SALES of
    other copies of the same kind (never identical ones: another cell), n / (n + N0). The number each sale gives:
    clean roll above normal (x >= 0.1, the item has a main stat): the share of the scroller's premium paid; slots left
    and 10-slot finished: sold / the tree; the rest: sold / layer 1."""
    D, b = R.D, R.b
    B = 10 ** b
    g, plain, E, m = lad
    ok = np.isfinite(b)
    tree = np.where(np.isfinite(R.F_tree), R.F_tree, b)
    kind = np.full(D.n, "", object)
    kind[ok & (D.seg == 2)] = "F"
    kind[ok & ((D.seg == 3) | ((D.seg == 2) & (R.N >= 10)))] = "S"
    kind[ok & (D.seg == 4)] = "Z"
    kind[ok & (D.seg == 1)] = "N"
    kind[ok & (D.seg == 1) & has & (x >= 0.1)] = "U"
    kind[ok & (D.seg == 1) & has & (x <= -0.1)] = "D"
    with np.errstate(all="ignore"):
        v = np.where(kind == "S", D.y - tree, D.y - F1)
        v = np.where(kind == "U", (D.w - B) / head, v)
    v = np.where(D.real & np.isfinite(v), v, np.nan)
    fam = np.where(np.isfinite(R.tree_stat), R.tree_stat, -1).astype(int)
    cell = np.array([r["cell"] for r in D.rows])
    by = collections.defaultdict(list)
    for i in np.where(kind != "")[0]:
        k = kind[i]
        by[(k, D.items[i], fam[i] if k in "FS" else -1)].append(i)
    out, used = np.where(kind == "S", tree, F1).astype(float), {}
    for (k, _, _), rows in by.items():
        rows = np.array(rows)
        src = rows[np.isfinite(v[rows])]
        if not len(src):
            continue
        src = src[np.argsort(D.t[src], kind="stable")]
        ts, vs, cs = D.t[src], v[src], cell[src]
        for i in rows:
            e = np.searchsorted(ts, D.t[i])                  # (strictly earlier)
            keep = cs[:e] != cell[i]
            n = int(keep.sum())
            if not n:
                continue
            med = float(np.median(vs[:e][keep]))
            w = n / (n + N0)
            if k == "S":
                new = tree[i] + w * med
            elif k == "U":
                new = w * np.log10(max(B[i] + med * head[i], 0.2 * B[i])) + (1 - w) * F1[i]
            else:
                new = F1[i] + w * med
            if np.isfinite(new):
                out[i] = new
                used[i] = src[:e][keep][-NB_SHOWN:]
    return out, used


def price(D, b, share, F_tree, fund):
    """(layer 1, layers 1 + 2, {row: the other copies' sales layer 2 used}) in log10 for every row of D."""
    R = Rows(D, b, share, F_tree, fund)
    F1, x, head, has, lad = layer1(R)
    F2, used = layer2(R, F1, x, head, has, lad)
    return F1, F2, used
