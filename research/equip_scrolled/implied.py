"""Implied equipment pricing (owner, 2026-11-19; research, not on the website, not used by buying).

Owner: a copy's price is three parts: the clean base (the item's normal clean copy, or its own odd roll's clean value),
the odd stats, the scrolls that took or failed. Prices of states nobody sold are backed out of the states that sold,
forward and backward along the scrolls:

    V = the lowest over the copy's possible paths of  chain(b_c(t), successes) x failures x open slots x e^u
    chain(v, [])             = v
    chain(v, [x at level j]) = chain((v + s_x(t)) (1 + m_x,j), rest..)

  paths   which scrolls took isn't recorded (the game server gives the final stats, the success count and the slots
          left). Every path that can make the copy counts (owner: "cheaper of all the paths possible"): k scrolls of
          the type's families whose gains leave clean rolls seen on clean copies of the type (a stat whose base is 0
          never rolls); at most MAXALT, the likeliest (success rate x how much of the scroll sold, and how often clean
          copies roll that far). Each path has its own roll c, so its own clean base.
  b_c(t)  B(t) x R_c. B(t) the item's normal clean price then, fair_simple's S (owner: "the same way all other
          nonstackable items are estimated"): each earlier normal clean sale once, an EW median, half-life max(5, 10% of
          the last 24 h's sales) sales, over max(6 half-lives, 20) sales (3 or more). No asks (owner, 2026-11-19: "drop
          all features incorporating asks"). R_c is 1 for the normal roll; an odd roll (a valued stat off the item's
          typical clean copy) gets its own R_c per item (owner: "find odd rolls base clean value"), also under the
          chain of a scrolled copy (tried: the roll as a value per point on top of a scrolled copy, ROLL 1: worse,
          29.2% vs 26.4%); a roll that never sold: (1 + m)^(r / points), the m of the type's most used scroll of that
          stat (owner: "based on one scroll point").
  s_x(t)  the scroll's fair price then (central/fair_web, the exported fair_simple line).
  m_x,j   per equipment type and scroll (Lesser, Intermediate, Greater, Chaos each their own), rising with the level j
          (the successes before it): log(1 + m) = a_x + b_family j, a slope per scroll family (owner: "m and d is
          different per situation"; one m per scroll missed by 52%: a ladder's step is below the scroll's cost at the
          bottom and x2.4 near the top, Work Gloves attack).
  failures  a failed slot is a (1 - d) (owner: "any failed scroll is just a (1-d_item)"), by situation: the first
          failure and each later one apart, on a scrolled copy and on a clean one, and the first on a clean copy per
          odd roll (owner: "with each base, you estimate the m and d"). A copy's first failure wipes the shot at a
          perfect copy: Work Gloves +1 crit clean 475k, one slot failed 44k, two 50k; scrolled copies with slots left
          and no failure yet were priced 82% too low with one d.
  open slots  x e^lam per slot still open on a scrolled copy (one number per type).
  u       each item's level per scroll family (its scrolled copies of that family x e^u); 0 for an item or family the
          type's fit hasn't seen.
  No floor (owner: "ignore the floor logic"). Successes in the order 100% -> 60% -> 10% -> Chaos (the chain depends
  on the order; which order players use isn't known).

The fit, per equipment type, all its items together (robust least squares in log price, soft L1, scale 0.35, on the
earlier sales other than normal clean copies, which are B): the type's ladders (a_x, b_family), its d's and lam are the
type's; an item's level u, its odd rolls' R_c and clean first-failure d are pulled toward the type (u, d toward 0,
R_c toward its one-scroll-point value) with N0 sales' worth. (Fitted per item, the shapes of thin items were
nonsense: 1-9 scrolled sales, 100-205% misses; one slope per item across its families priced Work Gloves +20 magic
attack at 27.7M, sold 4M.)

    python research/equip_scrolled/implied.py central/research.db out.pkl [NAME=value ...]   # walk-forward predictions
                                                                                            # (NAME: a constant below)
Scores: README.md, "Implied pricing".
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
from scipy.sparse import lil_matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as BL  # noqa: E402

EV = BL.EV
LOW = {"WDEF", "MDEF", "HP", "MP"}   # their rolls don't make an odd base (low value; 12-42% of clean copies roll them)
N0 = 0.5                             # an item level, own clean d and odd base weigh as much as this many sales against the type (tuned 2026-11-19: 0.5 25.9%, 1 26.4%, 2 26.8%, 4 27.9%, 8 29.2%)
SCALE = 0.35                         # soft L1 scale, ln price
MIN_B = 3                            # S needs this many earlier normal clean sales
KEEP = 400                           # path search: the best partial paths kept per success
MAXALT = 30                          # shortcut: at most this many paths per copy, the likeliest; raise if copies hit it
H = 3600 * 1000
LOCAL = 0                            # a step's level: 1 = steps of its own family before it, 0 = every step (0 scored better)
ROLL = 0                             # a scrolled copy's odd roll: 1 = a value per roll point on top, 0 = its odd base's clean value under the chain
MODE = 0                             # 0: a step per success (its scroll's m and fair); 1: a step per point of the family's stat
FIRST, STEP = 24, 12                 # hours: the first fit this long after the first sale, then a refit every STEP


def chain(b, steps, f, logD):
    """V for one path: b, [(s, M)], f failed, log(1 - d). (The vectorised one is in Item.predict.)"""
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


def _copy(g, s, **kw):
    """A copy's fields from its game item row and stats, or None when its slots don't add up."""
    N, L, k = g["upgrade_slots"], EV._value(s, "Remaining Enhancements"), kw["k"]
    if L is None or k is None or L > N or k > N - L or not s.get("Type"):
        return None
    final = {BL.TIP[key]: v["value"] for key, v in s.items() if key in BL.TIP and isinstance(v, dict)
             and isinstance(v.get("value"), (int, float))}
    return dict(kw, item=g["item_id"], name=g["name"], type=s["Type"], N=N, L=L, f=N - L - k, final=final,
                wz={c: (g[BL.COL[c]] or 0) for c in BL.COL})


def load(db_path):
    """(db, sales, scrolls, used): every equipment sale with the game server's stats."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    gi = {r["item_id"]: r for r in db.execute("SELECT * FROM game_items WHERE category = 'Equip' AND is_cash = 0 "
                                               "AND upgrade_slots > 0")}
    scrolls = BL.load_scrolls(db)   # [(family, id, tier, p, {stat: gain})]
    ids = {s[1] for s in scrolls}
    used = {str(i): q or 0 for i, q in db.execute("SELECT item_id, SUM(quantity) FROM sales WHERE item_id IS NOT NULL "
                                                  "GROUP BY item_id") if str(i) in ids}
    sales = []
    for r in db.execute("SELECT id, item_id, stats, unit_price, seen_at, upgrades FROM sales WHERE stats_checked = 1 "
                        "AND stats IS NOT NULL AND unit_price > 0 AND item_id IS NOT NULL AND upgrades IS NOT NULL "
                        "ORDER BY seen_at, id"):
        if r["item_id"] in gi:
            c = _copy(gi[r["item_id"]], json.loads(r["stats"]), id=r["id"], t=BL.ms(r["seen_at"]), price=r["unit_price"],
                      k=r["upgrades"])
            if c:
                sales.append(c)
    return db, sales, scrolls, used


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
    """{(type, stat): ({roll: log probability}, {rolls seen})} from clean copies' stats off their item's typical copy."""
    cnt = collections.defaultdict(collections.Counter)
    for c in copies:
        if c["k"] == 0 and c["f"] == 0 and c["item"] in typ:
            for st, v in typ[c["item"]].items():
                if c["wz"].get(st):
                    cnt[(c["type"], st)][round(c["final"].get(st, 0) - v)] += 1
    return {key: ({r: math.log((n.get(r, 0) + 0.5) / (sum(n.values()) + 5.5)) for r in range(-5, 6)},
                  {r for r, x in n.items() if x}) for key, n in cnt.items()}


def paths(copy, typ, prior, opts):
    """Every path that can make this copy, likeliest first (at most MAXALT): [(option indices, {stat: clean roll})].
    opts [(id, tier, p, {stat: gain}, log weight)]."""
    t, k = typ[copy["item"]], copy["k"]
    stats = sorted(set(t) | set(copy["final"]) | {s for o in opts for s in o[3]})
    D = tuple(copy["final"].get(s, 0) - t.get(s, 0) for s in stats)
    zero = tuple(not copy["wz"].get(s) for s in stats)   # base 0: never rolls

    def lp_roll(g, strict):
        tot = 0.0
        for st, d, x, z in zip(stats, D, g, zero):
            r = round(d - x)
            if z:
                if r:
                    return -math.inf
                continue
            tab = prior.get((copy["type"], st))
            if strict and r and (tab is None or r not in tab[1]):
                return -math.inf
            tot += tab[0].get(r, -25.0) if tab else (0.0 if r == 0 else -6.0 - 2 * abs(r))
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
            nxt = dict(sorted(nxt.items(), key=lambda kv: -(kv[1][0] + max(lp_roll(kv[0][0], False), -60)))[:KEEP])
        layer = nxt
    out = []
    for (g, _), (w, picks) in layer.items():
        lp = lp_roll(g, True)
        if lp > -math.inf:
            out.append((w + lp, list(picks), {s: round(d - x) for s, d, x in zip(stats, D, g) if round(d - x)}))
    out.sort(key=lambda x: -x[0])
    return [(p, r) for _, p, r in out[:MAXALT]]


ORDER = {"Lesser": 0, "Intermediate": 1, "Greater": 2, "Chaos": 3}


def prepare(db, sales, scrolls, used):
    """Each copy's possible paths [(scroll ids, roll class)] and their scroll fairs then, B then (log), normal or not.
    Returns (sales, point) with the copies that have a path."""
    typ = typical(sales)
    prior = roll_prior(sales, typ)
    fair = BL.Fair(db)
    by_type = {}
    for c in sales:
        if c["type"] not in by_type:
            pre = BL.ARMOR_PREFIX.get(c["type"], c["type"].lower())
            o = [(sid, tier, p, gains, math.log(p * (used.get(sid, 0) + 1)))
                 for fam, sid, tier, p, gains in scrolls if fam.startswith(pre + " ")]
            by_type[c["type"]] = sorted(o, key=lambda x: (ORDER.get(x[1], 9), x[0]))
    cache = {}

    def path_of(c):
        if c["item"] not in typ:
            return False
        opts = by_type[c["type"]]
        key = (c["item"], tuple(sorted(c["final"].items())), c["k"])
        if key not in cache:
            if c["k"]:
                cache[key] = [([opts[j][0] for j in p], r) for p, r in paths(c, typ, prior, opts)]
            else:
                cache[key] = [([], {s: round(c["final"].get(s, 0) - v) for s, v in typ[c["item"]].items()
                                    if round(c["final"].get(s, 0) - v)})]
        alts, S = [], []
        for p, roll in cache[key]:
            s = [fair.at(sid, c["t"]) for sid in p]
            if all(x is not None for x in s):
                alts.append((p, tuple(sorted((st, r) for st, r in roll.items() if st not in LOW))))
                S.append(s)
        if not alts:
            return False
        c["alts"], c["S"] = alts, S
        c["su"] = {}
        for f in {FAM[sid] for p, _ in alts for sid in p}:
            stat, unit = UNIT[f]
            cost = [x / (pr * pts) * unit for sid, pr, pts in TIERS[f] if (x := fair.at(sid, c["t"])) is not None]
            c["su"][f] = min(cost) if cost else max(fair.at(sid, c["t"]) or 0 for sid, _, _ in TIERS[f] or [(None, 1, 1)])
        c["path"], c["cls"] = alts[0]
        c["normal"] = not c["cls"] and c["k"] == 0 and c["f"] == 0
        return True

    sales = [c for c in sales if path_of(c)]
    # B: S from the normal clean sales before t
    S_hist = collections.defaultdict(lambda: ([], []))
    for c in sales:
        ts, lp = S_hist[c["item"]]
        c["logB"] = ew_median(lp, ts, c["t"])
        if c["normal"]:
            ts.append(c["t"])
            lp.append(math.log(c["price"]))
    # a stat's one-point scroll for the unsold rolls: the type's most used scroll that raises it (its points)
    point = {}
    for ty, opts in by_type.items():
        for sid, tier, p, gains, lw in opts:
            if tier == "Chaos":
                continue
            for st, x in gains.items():
                if (ty, st) not in point or lw > point[(ty, st)][2]:
                    point[(ty, st)] = (sid, x, lw)
    POINT.update({k: v[:2] for k, v in point.items()})
    return sales, {k: v[:2] for k, v in point.items()}


class TypeFit:
    """One equipment type's copies (other than normal clean ones), one row per (copy, path), fitted together.

    theta: the type's ladders: log(1 + m) per step key at level 0 (a: a scroll, or a scroll family in MODE 1), a slope
    per scroll family (log(1 + m) at level j is a + b_family j), log(1 - d) of a failure on a scrolled copy and on a
    clean copy; per item: its level u (its scrolled copies x e^u); per (item, odd roll): its own clean d (an extra on the
    type's) and log R_c."""

    def __init__(self, cs, point):
        st = {(r, k): steps(c, k) for r, c in enumerate(cs) for k in range(len(c["alts"]))}
        self.keys = sorted({x[0] for v in st.values() for x in v})
        self.fams = sorted({fam_of(x) for x in self.keys})
        self.items = sorted({(c["item"], main_fam(st[(r, k)])) for r, c in enumerate(cs) for k in range(len(c["alts"])) if c["k"]})
        self.cls = sorted({(c["item"], cl) for c in cs for _, cl in c["alts"] if cl and (c["k"] == 0 or not ROLL)})
        self.rst = sorted({st for c in cs if c["k"] and ROLL for _, cl in c["alts"] for st, _ in cl})
        si, fi = {s: i for i, s in enumerate(self.keys)}, {f: i for i, f in enumerate(self.fams)}
        ii, ci = {it: i for i, it in enumerate(self.items)}, {c: i for i, c in enumerate(self.cls)}
        nS, nF, nI, nC = len(self.keys), len(self.fams), len(self.items), len(self.cls)
        self.o = {"a": 0, "b": nS, "d": nS + nF, "u": nS + nF + 5, "dc": nS + nF + 5 + nI, "rho": nS + nF + 5 + nI + nC}
        self.o["rs"] = nS + nF + 5 + nI + 2 * nC
        self.np = self.o["rs"] + len(self.rst)
        ri = {st: i for i, st in enumerate(self.rst)}
        rows = [(r, c, k, c["alts"][k][1]) for r, c in enumerate(cs) for k in range(len(c["alts"]))]
        self.start = np.array([i for i, x in enumerate(rows) if i == 0 or x[0] != rows[i - 1][0]])
        K = max([len(st[(r, k)]) for r, _, k, _ in rows] + [1])
        self.idx, self.fx = np.full((len(rows), K), -1), np.zeros((len(rows), K), int)
        self.S, self.lv = np.zeros((len(rows), K)), np.zeros((len(rows), K))
        for i, (r, _, k, _) in enumerate(rows):
            for j, (key, s, lv) in enumerate(st[(r, k)]):
                self.idx[i, j], self.fx[i, j], self.S[i, j], self.lv[i, j] = si[key], fi[fam_of(key)], s, lv
        self.ci = np.array([ci.get((c["item"], cl), -1) if cl else -1 for _, c, _, cl in rows])
        self.R = np.zeros((len(rows), max(len(self.rst), 1)))     # a scrolled row's roll points by stat (ROLL)
        for i, (_, c, _, cl) in enumerate(rows):
            if c["k"] and ROLL:
                for stat, pts in cl:
                    self.R[i, ri[stat]] = pts
        self.ui = np.array([ii.get((c["item"], main_fam(st[(r, k)])), 0) for r, c, k, _ in rows])
        self.open = np.array([c["L"] if c["k"] else 0 for _, c, _, _ in rows], float)
        self.B = np.exp([c["logB"] for _, c, _, _ in rows])
        self.f = np.array([c["f"] for _, c, _, _ in rows], float)
        self.clean = np.array([c["k"] == 0 for _, c, _, _ in rows])
        self.y = np.log([c["price"] for c in cs])
        ty = cs[0]["type"]
        self.pt = [[(si[point_key(ty, s)[0]], r / point_key(ty, s)[1]) for s, r in cl
                    if point_key(ty, s) and point_key(ty, s)[0] in si] for _, cl in self.cls]
        # which parameters each residual touches (the copies', then the pulls')
        J = lil_matrix((len(cs) + self.np, self.np), dtype=int)
        for i, (r, c, k, _) in enumerate(rows):
            for key, _, _ in st[(r, k)]:
                J[r, si[key]] = J[r, nS + fi[fam_of(key)]] = 1
            J[r, self.o["d"] + (1 if c["k"] == 0 else 0)] = J[r, self.o["d"] + (4 if c["k"] == 0 else 3)] = 1
            if c["k"]:
                J[r, self.o["u"] + ii[(c["item"], main_fam(st[(r, k)]))]] = 1
                if c["L"]:
                    J[r, self.o["d"] + 2] = 1
            if self.ci[i] >= 0:
                J[r, self.o["dc"] + self.ci[i]] = J[r, self.o["rho"] + self.ci[i]] = 1
            for q in np.flatnonzero(self.R[i]) if self.rst else ():
                J[r, self.o["rs"] + q] = 1
        for q in range(self.np):
            J[len(cs) + q, q] = 1     # (the pulls' residuals come in theta's order: see fit)
        for k, p in enumerate(self.pt):
            for a, _ in p:
                J[len(cs) + self.o["rho"] + k, a] = 1
        self.J = J.tocsr()

    def unpack(self, th):
        o = self.o
        return (th[:o["b"]], th[o["b"]:o["d"]], th[o["d"]:o["d"] + 5], th[o["u"]:o["dc"]], th[o["dc"]:o["rho"]],
                th[o["rho"]:o["rs"]], th[o["rs"]:])

    def predict(self, th):
        """log V per copy: the lowest over its paths."""
        a, bf, dd, u, dc, rho, rs = self.unpack(th)
        lDs, lDc, lam, lD1s, lD1c = dd
        odd = self.ci >= 0
        oi = np.maximum(self.ci, 0)
        V = self.B * np.exp(np.where(odd, rho[oi], 0.0) if len(rho) else 0.0)
        for j in range(self.idx.shape[1]):
            x = self.idx[:, j]
            on = x >= 0
            if on.any():
                V = np.where(on, (V + self.S[:, j]) * np.exp(a[np.maximum(x, 0)] + bf[self.fx[:, j]] * self.lv[:, j]), V)
        first = np.where(self.clean, lD1c + (np.where(odd, dc[oi], 0.0) if len(dc) else 0.0), lD1s)
        fail = (self.f > 0) * first + np.maximum(self.f - 1, 0) * np.where(self.clean, lDc, lDs)
        out = np.log(np.maximum(V, 1.0)) + fail + (self.R @ rs if len(rs) else 0.0) + self.open * lam + (np.where(self.clean, 0.0, u[self.ui]) if len(u) else 0.0)
        return np.minimum.reduceat(out, self.start)

    def rho0(self, a):
        return np.array([sum(x * a[i] for i, x in p) for p in self.pt])

    def fit(self):
        w, w0 = math.sqrt(N0), math.sqrt(0.1)
        nS, nF, nI, nC = len(self.keys), len(self.fams), len(self.items), len(self.cls)
        mu_d = math.log(0.75)

        def res(th):
            a, bf, dd, u, dc, rho, rs = self.unpack(th)
            return np.concatenate([self.y - self.predict(th), w0 * a, w0 * bf, w0 * (dd - [mu_d, mu_d, 0.0, mu_d, mu_d]),
                                   w * u, w * dc, w * (rho - self.rho0(a)) if nC else [], w0 * rs])
        nR = len(self.rst)
        th0 = np.concatenate([np.zeros(nS + nF), [mu_d, mu_d, 0.0, mu_d, mu_d], np.zeros(nI + nC), np.zeros(nC), np.zeros(nR)])
        L2 = math.log(0.02)
        lo = np.concatenate([np.full(nS, -8.0), np.full(nF, -1.0), [L2, L2, -3.0, L2, L2], np.full(nI, -4.0), np.full(nC, -4.0), np.full(nC, -6.0), np.full(nR, -2.0)])
        hi = np.concatenate([np.full(nS, 5.0), np.full(nF, 1.0), [0.0, 0.0, 3.0, 0.0, 0.0], np.full(nI, 4.0), np.full(nC, 4.0), np.full(nC, 6.0), np.full(nR, 2.0)])
        r = least_squares(res, np.clip(th0, lo + 1e-9, hi - 1e-9), bounds=(lo, hi), loss="soft_l1", f_scale=SCALE,
                          jac_sparsity=self.J, x_scale=1.0)
        self.th = r.x
        return self


def fit_all(train, point):
    """{type: TypeFit} on the copies of train other than normal clean ones."""
    by = collections.defaultdict(list)
    for c in train:
        if not c["normal"] and c["logB"] is not None:
            by[c["type"]].append(c)
    return {ty: TypeFit(cs, point).fit() for ty, cs in by.items()}


def price(c, fits, point):
    """log V of one copy from its type's fit (an item or roll it hasn't seen: u 0, R_c by one scroll point): the lowest
    over its paths; None without B."""
    if c["logB"] is None:
        return None
    if c["normal"]:
        return c["logB"]
    ty = c["type"]
    F = fits.get(ty)
    if F is None:
        return None
    a, bf, dd, u, dc, rho, rs = F.unpack(F.th)
    lDs, lDc, lam, lD1s, lD1c = dd
    RS = dict(zip(F.rst, rs))
    A, Bf, U = dict(zip(F.keys, a)), dict(zip(F.fams, bf)), dict(zip(F.items, u))
    best = math.inf
    for k, (path, cl) in enumerate(c["alts"]):
        r, extra, top = 0.0, 0.0, 0.0
        if cl and c["k"] and ROLL:      # a value per roll point on top (a stat it hasn't seen: one scroll point's m)
            top = sum(rr * RS.get(st, A.get(point_key(ty, st)[0], 0.0) / point_key(ty, st)[1] if point_key(ty, st) else 0.0)
                      for st, rr in cl)
        elif cl:
            if (c["item"], cl) in F.cls:
                i = F.cls.index((c["item"], cl))
                r, extra = rho[i], dc[i]
            else:
                r = sum(rr / point_key(ty, st)[1] * A.get(point_key(ty, st)[0], 0.0) for st, rr in cl if point_key(ty, st))
        v = math.exp(c["logB"] + r)
        uu = (U.get((c["item"], main_fam(steps(c, k))), 0.0) + c["L"] * lam) if c["k"] else 0.0
        for key, s, lv in steps(c, k):
            v = (v + s) * math.exp(A.get(key, 0.0) + Bf.get(fam_of(key), 0.0) * lv)
        f = c["f"]
        fail = (f > 0) * ((lD1c + extra) if c["k"] == 0 else lD1s) + max(f - 1, 0) * (lDc if c["k"] == 0 else lDs)
        best = min(best, math.log(max(v, 1.0)) + fail + uu + top)
    return best


FAM, GAIN, UNIT, POINT, TIERS = {}, {}, {}, {}, {}   # scroll id -> family / gains; family -> (stat, unit); (type, stat)
# -> (sid, pts); family -> [(sid, rate, points of its stat)] without Chaos


def families(scrolls):
    """FAM, GAIN, UNIT, TIERS from the scroll list (data.families' rule: a family's stat is what its Lesser raises most,
    its unit the Lesser's points, else half the Intermediate's)."""
    by = collections.defaultdict(dict)
    for f, sid, tier, p, gains in scrolls:
        FAM[sid], GAIN[sid] = f, gains
        by[f][tier] = (p, gains, sid)
    for f, t in by.items():
        ref = t.get("Lesser") or t.get("Intermediate") or next(iter(t.values()))
        stat = max(ref[1], key=ref[1].get) if ref[1] else None
        unit = (t["Lesser"][1].get(stat, 1) if "Lesser" in t else max(t.get("Intermediate", ref)[1].get(stat, 2) / 2, 1)) if stat else 1
        UNIT[f] = (stat, unit)
        TIERS[f] = [(sid, p, g.get(stat, 0)) for tier, (p, g, sid) in t.items() if tier != "Chaos" and g.get(stat)]


def main_fam(st):
    """The family most of a path's steps are in."""
    return collections.Counter(fam_of(x[0]) for x in st).most_common(1)[0][0] if st else None


def fam_of(key):
    return FAM.get(key, key)


def point_key(ty, stat):
    """(step key, points per step) of a stat's one-point scroll on this type, or None."""
    p = POINT.get((ty, stat))
    if p is None:
        return None
    return (p[0], p[1]) if MODE == 0 else (FAM[p[0]], UNIT[FAM[p[0]]][1])


def steps(c, k):
    """[(step key, s, level)] of the copy's k-th path. MODE 0: one step per success: the scroll, its fair price then.
    MODE 1: one step per point of its family's stat (the Lesser's gain): the family, the cheapest cost of a point then
    (fair / (success rate x points) x unit, no Chaos). Level: the steps before it (of its own family when LOCAL)."""
    path, S = c["alts"][k][0], c["S"][k]
    out, seen = [], collections.Counter()
    for sid, s in zip(path, S):
        f = FAM.get(sid)
        if MODE == 0:
            out.append((sid, s, seen[f] if LOCAL else len(out)))
            seen[f] += 1
        else:
            stat, unit = UNIT[f]
            for _ in range(max(1, round(GAIN[sid].get(stat, 0) / unit))):
                out.append((f, c["su"][f], seen[f] if LOCAL else len(out)))
                seen[f] += 1
    return out


def walk(sales, point, cuts):
    """Each sale at or after cuts[0] priced by the fits on the sales before its window's start."""
    pred = {}
    for i, T in enumerate(cuts):
        end = cuts[i + 1] if i + 1 < len(cuts) else math.inf
        train = [c for c in sales if c["t"] < T]
        t1 = time.time()
        fits = fit_all(train, point)
        for c in sales:
            if T <= c["t"] < end:
                pred[c["id"]] = price(c, fits, point)
        print(f"  window {i}: {len(train)} earlier sales, {len(fits)} types fitted, {time.time() - t1:.0f} s", file=sys.stderr)
    return pred, fits


def _check():
    assert abs(chain(10_000, [(5_000, 1.2)], 0, 0.0) - 18_000) < 1e-6
    assert abs(chain(10_000, [(5_000, 1.2), (5_000, 1.2)], 1, math.log(0.5)) - 0.5 * 27_600) < 1e-6
    assert ew_median([1.0, 2.0, 3.0], [1, 2, 3], 4) == 2.0 and ew_median([1.0, 2.0], [1, 2], 3) is None
    # a copy's price is the lowest over its paths
    assert np.minimum.reduceat(np.array([3.0, 1.0, 5.0, 4.0]), np.array([0, 2])).tolist() == [1.0, 4.0]


if __name__ == "__main__":
    _check()
    db_path, out = sys.argv[1], sys.argv[2]
    for a in sys.argv[3:]:   # research knobs: NAME=value
        k, v = a.split("=")
        globals()[k] = type(globals()[k])(float(v))
    t0 = time.time()
    db, sales, scrolls, used = load(db_path)
    families(scrolls)
    sales, point = prepare(db, sales, scrolls, used)
    print(f"{len(sales)} sales with a path, {time.time() - t0:.0f} s; "
          f"{sum(len(c['alts']) >= MAXALT for c in sales)} sales at MAXALT paths", file=sys.stderr)
    day0 = min(c["t"] for c in sales)
    end = max(c["t"] for c in sales)
    cuts = [day0 + (FIRST + STEP * i) * H for i in range(int((end - day0) / (STEP * H)) + 1) if day0 + (FIRST + STEP * i) * H < end]
    pred, last = walk(sales, point, cuts)
    pickle.dump({"rows": sales, "pred": pred, "cuts": cuts}, open(out, "wb"))
    print(f"done, {time.time() - t0:.0f} s", file=sys.stderr)
