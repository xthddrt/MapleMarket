"""Implied equipment pricing (owner, 2026-11-19; research, not on the website, not used by buying).

Owner: a copy's price is three parts: the clean base (the item's normal clean copy, or its own odd roll's clean value),
the odd stats, the scrolls that took or failed. Prices of states nobody sold are backed out of the states that sold,
forward and backward along the scrolls:

    V = chain(b_c(t), successes) x (1 - d)^f
    chain(v, [])             = v
    chain(v, [x at level j]) = chain((v + s_x(t)) (1 + m_x,j), rest..)

  b_c(t)  the clean base of the copy's roll c: B(t) x R_c. B(t) is the item's normal clean price then: fair_simple's S
          (each earlier normal clean sale once, an EW median, half-life max(5, 10% of the last 24 h's sales) sales,
          over max(6 half-lives, 20) sales; 3 or more). R_c is 1 for the normal roll; an odd roll (a valued stat off the
          item's typical clean copy) gets its own R_c, fitted from every copy of that roll that sold, clean or
          scrolled (owner: "find odd rolls base clean value"). A roll that never sold: (1 + m)^(r / points) with the
          m of the item's most used scroll of that stat (owner: "estimate based on one scroll point" when nothing sold).
  s_x(t)  the scroll's fair price then (central/fair_web, the exported fair_simple line).
  m_x,j   per item and scroll (Lesser, Intermediate, Greater, Chaos each their own), rising with the level j (the
          successes before it): log(1 + m) = a_x + b j, one slope b per item. (One m per scroll, the owner's first
          form, missed by 52%: a ladder's step is below the scroll's cost at the bottom and x2.4 near the top, Work
          Gloves attack.)
  d       a failed slot is a (1 - d) (owner: "any failed scroll is just a (1-d_item)"), split: one d for a failure
          on a scrolled copy, one on a clean copy of each roll (owner: "with each base, you estimate the m and d").
          (Work Gloves +1 crit clean: 475k, one slot failed 44k; one attack success and one failed 870k, two 650k.)
  No floor (owner: "ignore the floor logic"). Successes in the order 100% -> 60% -> 10% -> Chaos (the chain depends on
  the order; which order players use isn't known).

Which scrolls took isn't recorded: the game server gives the final stats, the success count and the slots left. The
path is the most likely one: each success weighs its scroll's success rate x how much of it sold (more used, more
likely), each stat's clean roll how often clean copies of the type roll that far off their item's typical copy (a
stat whose base is 0 never rolls). Path ties a buyer can't see (Work Gloves +4 attack +1 crit from 2 successes: two
Intermediates and a +1 crit roll, or a Chaos and a crit Lesser) go to the likelier one.

The fit: per item, on its earlier sales other than normal clean copies (those are B), robust least squares in log price
(soft L1, scale 0.35); each number pulled toward the item type's value (the weighted median over the type's items
fitted first), N0 sales' worth; R_c toward its one-scroll-point value; a clean odd roll's own d toward the item's.

Walk-forward, 2026-11-15 16:41 to 11-19 08:57 (fits every 12 h from day 2 on, 34,252 sales; price-weighted / typical
miss): 37.9% / 14.0% (website formula 29.0% / 14.7%). Better on the typical copy, on copies with identical sales hidden
(19.1% vs 22.6%), on clean odd rolls (36.0% vs 47.5%); much worse on scrolled copies without identical ones (82.9% vs
29.9%): long chains of expensive scrolls blow up (Work Gloves +10 crit by two Chaos: 138M, sold 2.5M) or collapse on
items with few scrolled sales (Steel Pow, 4 attack successes: 645k, sold 12.5M); 10 sales are half of that error.
Tried and worse: pairs of sold states one step apart only, priced from the nearest sold states (72.7%: most scrolls
and levels have no such pair, m falls back to 0).

    python research/equip_scrolled/implied.py central/research.db out.pkl     # walk-forward predictions of every sale
"""
import bisect
import collections
import json
import math
import os
import pickle
import sqlite3
import sys
import time

import numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as BL  # noqa: E402

EV = BL.EV
LOW = {"WDEF", "MDEF", "HP", "MP"}   # their rolls don't make an odd base (low value; 12-42% of clean copies roll them)
N0 = 2.0                             # a prior weighs as much as this many sales
SCALE = 0.35                         # soft L1 scale, ln price
MIN_B = 3                            # B needs this many earlier normal clean sales
KEEP = 400                           # path search: the best partial paths kept per success
H = 3600 * 1000


def chain(b, steps, f, logD):
    """V for one copy: b, [(s, M)], f failed, log(1 - d). (The vectorised one is in Item.predict.)"""
    v = b
    for s, M in steps:
        v = (v + s) * M
    return v * math.exp(f * logD)


def ew_median(lp, ts, t):
    """fair_simple's S over the sales (log prices lp at times ts, sorted) strictly before t; None under MIN_B."""
    k = bisect.bisect_left(ts, t)
    if k < MIN_B:
        return None
    h = max(5.0, 0.1 * (k - bisect.bisect_left(ts, t - 24 * H)))
    n = int(min(k, max(6 * h, 20)))
    x, w = np.asarray(lp[k - n:k]), 0.5 ** (np.arange(n)[::-1] / h)
    o = np.argsort(x, kind="stable")
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, 0.5 * c[-1])])


def load(db_path):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    gi = {r["item_id"]: r for r in db.execute("SELECT * FROM game_items WHERE category = 'Equip' AND is_cash = 0 "
                                               "AND upgrade_slots > 0")}
    scrolls = BL.load_scrolls(db)   # [(family, id, tier, p, {stat: gain})]
    ids = {s[1] for s in scrolls}
    used = {str(i): q or 0 for i, q in db.execute("SELECT item_id, SUM(quantity) FROM sales WHERE item_id IS NOT NULL "
                                                  "GROUP BY item_id") if str(i) in ids}
    copies = []
    for r in db.execute("SELECT id, item_id, stats, unit_price, seen_at, upgrades FROM sales WHERE stats_checked = 1 AND "
                        "stats IS NOT NULL AND unit_price > 0 AND item_id IS NOT NULL AND upgrades IS NOT NULL "
                        "ORDER BY seen_at, id"):
        g = gi.get(r["item_id"])
        if g is None:
            continue
        s = json.loads(r["stats"])
        N, L, k = g["upgrade_slots"], EV._value(s, "Remaining Enhancements"), r["upgrades"]
        if L is None or L > N or k > N - L or not s.get("Type"):
            continue
        final = {BL.TIP[key]: v["value"] for key, v in s.items() if key in BL.TIP and isinstance(v, dict)
                 and isinstance(v.get("value"), (int, float))}
        copies.append({"id": r["id"], "item": r["item_id"], "name": g["name"], "type": s["Type"], "t": BL.ms(r["seen_at"]),
                       "price": r["unit_price"], "N": N, "L": L, "k": k, "f": N - L - k, "final": final,
                       "wz": {c: (g[BL.COL[c]] or 0) for c in BL.COL}})
    return db, copies, scrolls, used


def typical(copies):
    """{item: {stat: median over its clean copies}} (clean: every slot left); the game's base where none sold."""
    vals = collections.defaultdict(lambda: collections.defaultdict(list))
    for c in copies:
        if c["k"] == 0 and c["f"] == 0:
            for st in set(c["final"]) | {s for s, v in c["wz"].items() if v}:
                vals[c["item"]][st].append(c["final"].get(st, 0))
    typ = {}
    for c in copies:
        if c["item"] not in typ:
            v = vals.get(c["item"], {})
            typ[c["item"]] = {st: (float(np.median(v[st])) if st in v else c["wz"].get(st, 0))
                              for st in set(v) | {s for s, x in c["wz"].items() if x}}
    return typ


def roll_prior(copies, typ):
    """{(type, stat): {roll: log probability}} from clean copies' stats off their item's typical copy."""
    cnt = collections.defaultdict(collections.Counter)
    for c in copies:
        if c["k"] == 0 and c["f"] == 0:
            for st, v in typ[c["item"]].items():
                if c["wz"].get(st):
                    cnt[(c["type"], st)][round(c["final"].get(st, 0) - v)] += 1
    return {key: {r: math.log((n.get(r, 0) + 0.5) / (sum(n.values()) + 5.5)) for r in range(-5, 6)} for key, n in cnt.items()}


def infer(copy, typ, prior, opts):
    """The most likely scrolls that took: [option index] (sorted), or None. opts [(id, tier, p, {stat: gain}, log w)]."""
    t, k = typ[copy["item"]], copy["k"]
    stats = sorted(set(t) | set(copy["final"]) | {s for o in opts for s in o[3]})
    D = tuple(copy["final"].get(s, 0) - t.get(s, 0) for s in stats)
    zero = tuple(not copy["wz"].get(s) for s in stats)   # base 0: never rolls

    def lp_roll(g):
        tot = 0.0
        for st, d, x, z in zip(stats, D, g, zero):
            r = round(d - x)
            if z:
                if r:
                    return -math.inf
                continue
            tab = prior.get((copy["type"], st))
            tot += (tab.get(r, -25.0) if tab else (0.0 if r == 0 else -6.0 - 2 * abs(r)))
        return tot

    gains = [tuple(o[3].get(s, 0) for s in stats) for o in opts]
    layer = {(tuple(0 for _ in stats), 0): (0.0, ())}
    for _ in range(k):
        nxt = {}
        for (g, last), (w, picks) in layer.items():
            for j in range(last, len(opts)):
                g2 = tuple(a + b for a, b in zip(g, gains[j]))
                if any(z and a > d for a, d, z in zip(g2, D, zero)):   # a stat with base 0 can't overshoot
                    continue
                w2 = w + opts[j][4]
                if (g2, j) not in nxt or w2 > nxt[(g2, j)][0]:
                    nxt[(g2, j)] = (w2, picks + (j,))
        if len(nxt) > KEEP:   # keep the partial paths that are likeliest with the roll they'd leave
            nxt = dict(sorted(nxt.items(), key=lambda kv: -(kv[1][0] + max(lp_roll(kv[0][0]), -60)))[:KEEP])
        layer = nxt
    best = None
    for (g, _), (w, picks) in layer.items():
        tot = w + lp_roll(g)
        if tot > -math.inf and (best is None or tot > best[0]):
            best = (tot, picks, g)
    if best is None:
        return None
    roll = {s: round(d - x) for s, d, x in zip(stats, D, best[2]) if round(d - x)}
    return list(best[1]), roll


ORDER = {"Lesser": 0, "Intermediate": 1, "Greater": 2, "Chaos": 3}


def prepare(db, copies, scrolls, used):
    """Each copy's path, roll class, B then (log), and its successes' scroll fairs then."""
    typ = typical(copies)
    prior = roll_prior(copies, typ)
    fair = BL.Fair(db)
    by_type = {}
    for c in copies:
        if c["type"] not in by_type:
            pre = BL.ARMOR_PREFIX.get(c["type"], c["type"].lower())
            o = [(sid, tier, p, gains, math.log(p * (used.get(sid, 0) + 1)))
                 for fam, sid, tier, p, gains in scrolls if fam.startswith(pre + " ")]
            by_type[c["type"]] = sorted(o, key=lambda x: (ORDER.get(x[1], 9), x[0]))
    # B: each item's normal clean sales
    normal = collections.defaultdict(lambda: ([], []))
    cache, out = {}, []
    for c in copies:
        opts = by_type[c["type"]]
        key = (c["item"], tuple(sorted(c["final"].items())), c["k"])
        if key not in cache:
            cache[key] = infer(c, typ, prior, opts) if c["k"] else ([], {s: round(c["final"].get(s, 0) - v)
                                                                       for s, v in typ[c["item"]].items()
                                                                       if round(c["final"].get(s, 0) - v)})
        got = cache[key]
        if got is None:
            continue
        picks, roll = got
        cls = tuple(sorted((s, r) for s, r in roll.items() if s not in LOW))
        c["path"] = [opts[j][0] for j in picks]
        c["roll"], c["cls"] = roll, cls
        c["s"] = [fair.at(sid, c["t"]) for sid in c["path"]]
        ts, lp = normal[c["item"]]
        c["logB"] = ew_median(lp, ts, c["t"])
        c["normal"] = not cls and c["k"] == 0 and c["f"] == 0
        if c["normal"]:
            ts.append(c["t"]); lp.append(math.log(c["price"]))
        if any(s is None for s in c["s"]):
            continue
        out.append(c)
    # a stat's one-point scroll for the unsold rolls: the type's most used scroll that raises it (its points)
    point = {}
    for typ_, opts in by_type.items():
        for sid, tier, p, gains, lw in opts:
            if tier == "Chaos":
                continue
            for st, x in gains.items():
                if (typ_, st) not in point or lw > point[(typ_, st)][2]:
                    point[(typ_, st)] = (sid, x, lw)
    return out, {k: v[:2] for k, v in point.items()}


class Item:
    """One item's copies (other than normal clean ones) as arrays, for its fit and predictions.

    theta: log(1 + m) per scroll at level 0 (a_x), the slope per level (b: log(1 + m) of a success at level j is a_x +
    b j), log(1 - d) of a failure on a scrolled copy, on a clean copy of the normal roll, and each odd roll's extra on a
    clean copy (its own d), and each odd roll's log R_c."""

    def __init__(self, cs, point):
        self.sids = sorted({s for c in cs for s in c["path"]})
        self.cls = sorted({c["cls"] for c in cs if c["cls"]})
        si, ci = {s: i for i, s in enumerate(self.sids)}, {c: i for i, c in enumerate(self.cls)}
        K = max([len(c["path"]) for c in cs] + [1])
        n = len(cs)
        self.idx, self.S = np.full((n, K), -1), np.zeros((n, K))
        for r, c in enumerate(cs):
            for j, (sid, s) in enumerate(zip(c["path"], c["s"])):
                self.idx[r, j], self.S[r, j] = si[sid], s
        self.B = np.exp([c["logB"] for c in cs])
        self.f = np.array([c["f"] for c in cs], float)
        self.clean = np.array([c["k"] == 0 for c in cs])
        self.ci = np.array([ci.get(c["cls"], -1) for c in cs])
        self.y = np.log([c["price"] for c in cs])
        ty = cs[0]["type"]
        self.pt = [[(si[point[(ty, st)][0]], r / point[(ty, st)][1]) for st, r in cl
                    if (ty, st) in point and point[(ty, st)][0] in si] for cl in self.cls]

    def unpack(self, th):
        nS, nC = len(self.sids), len(self.cls)
        a, b, lDs, lDc = th[:nS], th[nS], th[nS + 1], th[nS + 2]
        dc, rho = th[nS + 3:nS + 3 + nC], th[nS + 3 + nC:nS + 3 + 2 * nC]
        return a, b, lDs, lDc, dc, rho

    def predict(self, th):
        a, b, lDs, lDc, dc, rho = self.unpack(th)
        odd = self.ci >= 0
        oi = np.maximum(self.ci, 0)
        V = self.B * np.exp(np.where(odd, rho[oi], 0.0) if len(rho) else 0.0)
        for j in range(self.idx.shape[1]):
            x = self.idx[:, j]
            V = np.where(x >= 0, (V + self.S[:, j]) * np.exp((a[np.maximum(x, 0)] if len(a) else 0.0) + b * j), V)
        lD = np.where(self.clean, lDc + (np.where(odd, dc[oi], 0.0) if len(dc) else 0.0), lDs)
        return np.log(np.maximum(V, 1.0)) + self.f * lD

    def rho0(self, a):
        return np.array([sum(x * a[i] for i, x in p) for p in self.pt])

    def fit(self, mu_a, mu):
        """mu_a(scroll id) -> prior a_x; mu = (b, lDs, lDc) priors."""
        ma = np.array([mu_a(s) for s in self.sids])
        w = math.sqrt(N0)
        nC = len(self.cls)

        def res(th):
            a, b, lDs, lDc, dc, rho = self.unpack(th)
            return np.concatenate([self.y - self.predict(th), w * (a - ma), w * (np.array([b, lDs, lDc]) - mu),
                                   w * dc, w * (rho - self.rho0(a)) if nC else []])
        th0 = np.concatenate([ma, mu, np.zeros(nC), self.rho0(ma) if nC else []])
        lo = np.concatenate([np.full(len(ma), -8.0), [-1.0, math.log(0.02), math.log(0.02)], np.full(nC, -4.0), np.full(nC, -6.0)])
        hi = np.concatenate([np.full(len(ma), 5.0), [1.0, 0.0, 0.0], np.full(nC, 4.0), np.full(nC, 6.0)])
        return least_squares(res, np.clip(th0, lo + 1e-9, hi - 1e-9), bounds=(lo, hi), loss="soft_l1", f_scale=SCALE).x


START = (0.0, math.log(0.75), math.log(0.75))   # b, log(1 - d) scrolled, clean: before any type values exist


def fit_all(train, point, prior=None):
    """{item: (Item, theta, n copies, type)}; prior (a {(type, sid)|sid|"all": a}, {type|"all": (b, lDs, lDc)})."""
    by = collections.defaultdict(list)
    for c in train:
        if not c["normal"] and c["logB"] is not None:
            by[c["item"]].append(c)
    out = {}
    for item, cs in by.items():
        ty = cs[0]["type"]
        it = Item(cs, point)
        pa, pr = prior or ({}, {})
        mu_a = lambda s: pa.get((ty, s), pa.get(s, pa.get("all", 0.0)))   # noqa: E731
        out[item] = (it, it.fit(mu_a, np.array(pr.get(ty, pr.get("all", START)))), len(cs), ty)
    return out


def priors(fits):
    """The type's values: weighted medians over its fitted items (weight: their copies)."""
    def wmed(v):
        v = sorted(v)
        c = np.cumsum([w for _, w in v])
        return v[int(np.searchsorted(c, 0.5 * c[-1]))][0]
    A, R = collections.defaultdict(list), collections.defaultdict(lambda: ([], [], []))
    for item, (it, th, n, ty) in fits.items():
        a, b, lDs, lDc, dc, rho = it.unpack(th)
        for s, v in zip(it.sids, a):
            for key in ((ty, s), s, "all"):
                A[key].append((v, n))
        for key in (ty, "all"):
            for lst, v in zip(R[key], (b, lDs, lDc)):
                lst.append((v, n))
    return {k: wmed(v) for k, v in A.items()}, {k: tuple(wmed(x) for x in v) for k, v in R.items()}


def price(c, fits, prior, point):
    """log V of one copy from its item's fit (else the type's values); None without B."""
    if c["logB"] is None:
        return None
    if c["normal"]:
        return c["logB"]
    ty, pa, pr = c["type"], prior[0], prior[1]
    f = fits.get(c["item"])
    getA = lambda s: pa.get((ty, s), pa.get(s, pa.get("all", 0.0)))   # noqa: E731
    if f:
        it, th = f[0], f[1]
        a, b, lDs, lDc, dc, rho = it.unpack(th)
        A = dict(zip(it.sids, a))
        getA = lambda s, g=getA: A.get(s, g(s))   # noqa: E731
    else:
        it = None
        b, lDs, lDc = pr.get(ty, pr.get("all", START))
    r, extra = 0.0, 0.0
    if c["cls"]:
        if it is not None and c["cls"] in it.cls:
            i = it.cls.index(c["cls"])
            r, extra = rho[i], dc[i]
        else:
            r = sum(rr / point[(ty, st)][1] * getA(point[(ty, st)][0]) for st, rr in c["cls"] if (ty, st) in point)
    v = math.exp(c["logB"] + r)
    for j, (sid, s) in enumerate(zip(c["path"], c["s"])):
        v = (v + s) * math.exp(getA(sid) + b * j)
    return math.log(max(v, 1.0)) + c["f"] * ((lDc + extra) if c["k"] == 0 else lDs)


def walk(copies, point, cuts):
    """Each copy at or after cuts[0] priced by the fits on everything before its window's start."""
    pred = {}
    for i, T in enumerate(cuts):
        end = cuts[i + 1] if i + 1 < len(cuts) else math.inf
        train = [c for c in copies if c["t"] < T]
        t1 = time.time()
        f1 = fit_all(train, point)
        pri = priors({k: v for k, v in f1.items() if v[2] >= 5})
        f2 = fit_all(train, point, pri)
        for c in copies:
            if T <= c["t"] < end:
                pred[c["id"]] = price(c, f2, pri, point)
        print(f"  window {i}: {len(train)} earlier sales, {len(f2)} items fitted, {time.time() - t1:.0f} s", file=sys.stderr)
    return pred, (f2, pri)


def _check():
    assert abs(chain(10_000, [(5_000, 1.2)], 0, 0.0) - 18_000) < 1e-6
    assert abs(chain(10_000, [(5_000, 1.2), (5_000, 1.2)], 1, math.log(0.5)) - 0.5 * 27_600) < 1e-6
    assert ew_median([1.0, 2.0, 3.0], [1, 2, 3], 4) == 2.0 and ew_median([1.0, 2.0], [1, 2], 3) is None


if __name__ == "__main__":
    _check()
    db_path, out = sys.argv[1], sys.argv[2]
    t0 = time.time()
    db, copies, scrolls, used = load(db_path)
    rows, point = prepare(db, copies, scrolls, used)
    print(f"{len(rows)} sales with a path ({len(copies)} read), {time.time() - t0:.0f} s", file=sys.stderr)
    day0 = min(c["t"] for c in rows)
    cuts = [day0 + (24 + 12 * i) * H for i in range(6) if day0 + (24 + 12 * i) * H < max(c["t"] for c in rows)]
    pred, last = walk(rows, point, cuts)
    pickle.dump({"rows": rows, "pred": pred, "cuts": cuts}, open(out, "wb"))
    print(f"done, {time.time() - t0:.0f} s", file=sys.stderr)
