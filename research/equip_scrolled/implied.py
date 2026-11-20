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
  b_c(t)  B(t) x R_c. B(t) the item's normal clean price then: the median of its last 50 earlier normal clean sales
          (3 or more; BMODE 1, the website formula's base: 25.0% overall against 25.4% with fair_simple's EW median,
          BMODE 0, the typical copy 13.9% against 14.3%). No asks (owner, 2026-11-19: "drop all features incorporating
          asks"). R_c is 1 for the normal roll; an odd roll (a valued stat off the item's
          typical clean copy) gets its own R_c per item (owner: "find odd rolls base clean value"), also under the
          chain of a scrolled copy (tried: the roll as a value per point on top of a scrolled copy, ROLL 1: worse,
          29.2% vs 26.4%); a roll the item never sold: its nearest roll that sold (fewest roll points away, the normal
          one included), then (1 + m)^(r / points) for the rest, the m of the type's most used scroll of that stat
          (owner: "based on one scroll point"; "back out ... closest copies sold").
  s_x(t)  the scroll's fair price then (central/fair_web, the exported fair_simple line).
  m_x,j   per equipment type and scroll (Lesser, Intermediate, Greater, Chaos each their own), rising with the level j
          (the successes before it, counted up to JCAP 5: above it the same m each step; long ladders overshot, Cromi
          31M sold 9.4M): log(1 + m) = a_x + b_family j, a slope per scroll family. A success on a copy that has
          failed nothing yet and still has open slots ("on track") adds its own number per tier (per type) (owner: "m and d is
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
earlier sales other than normal clean copies, which are B), at three levels (owner: "whole scroll ladder, whole
equipment group ladder, item ladder etc and different pulls between them"):
  market  a per (tier, stat, weapon or armor) and b per (stat, weapon or armor): the weighted medians of a first fit
          of every type (one ladder for gloves' attack and a spear's had priced thin weapon types 30-50% low)
  type    a_x, b_family pulled toward the market's with N_TYPE (2) sales' worth; its d's and lam
  item    a level u per scroll family, its odd rolls' R_c and clean first-failure d, pulled toward the type with N0
          (0.5); its own ladder (da, db) only with N_ITEM > 0: worse at every pull tried (1: 30.4%, 16: 26.2%, off 25.9%) (Fitted per item, the shapes of thin items were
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
N_ITEM = 0.0                         # an item's own ladder (da, db) weighs as much as this many sales against its type's; 0: none
N_TYPE = 2.0                         # a type's ladder (a, b) weighs this many sales against the market's; 0: none (weak pull to 0)
HL_DAYS = 0.0                        # older sales count less in the fit: half weight at this many days old; 0: all equal
JCAP = 5                             # a success's level counts up to this (above it: the same m each step)
BMODE = 1                            # B: 0 fair_simple's S (an EW median), 1 the median of the last 50 (the formula's)
CLSNEAR = 1                          # a roll the item never sold starts from its nearest sold roll (0: from the normal one)
ONTRACK = 1                          # a success on a copy with no failure yet and open slots gets an extra m per tier, per type
N_ARB = 0.0                          # no free money from scrolling (owner's relation): each violation weighs this many sales; 0: off
ARBMODE = 0                          # 0: every state with open slots, one-sided; 1: clean copies only, one-sided;
                                     # 2: clean copies only, the best kind breaks even (the owner's equality), the rest one-sided
FB = 0                               # 1: a scrolled copy's open slots also by one step of stop-or-scroll (its family's best kind)
REL = 0                              # 1: an item's default level on a family moves by one number (per type) when no class
                                     #    that can wear it uses the family's stat (attack on a magician's glove)
AUD = 0                              # 1: ... by one number x (log of the classes that can wear it - the type's mean)
LVL = 0                              # 1: ... by one number x (its level - the type's median level) / 10
GROUP = 1                            # the market ladder apart for weapons and for armor (0: one per tier and stat)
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
        c["path"], c["cls"] = alts[0]
        c["normal"] = not c["cls"] and c["k"] == 0 and c["f"] == 0
        return True

    sales = [c for c in sales if path_of(c)]
    # B: S from the normal clean sales before t
    S_hist = collections.defaultdict(lambda: ([], []))
    for c in sales:
        ts, lp = S_hist[c["item"]]
        k = bisect.bisect_left(ts, c["t"])
        c["logB"] = ew_median(lp, ts, c["t"]) if BMODE == 0 else (float(np.median(lp[max(0, k - 50):k])) if k >= MIN_B else None)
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

    theta, in this order:
      a     log(1 + m) of a success at level 0, per scroll (the type's ladder)
      b     its rise per level, per scroll family: log(1 + m) at level j = a + b j
      dd    log(1 - d) of a later failure on a scrolled / a clean copy, log value of an open slot on a scrolled copy,
            log(1 - d) of the first failure on a scrolled / a clean copy
      u     per (item, scroll family): the item's level on that family's scrolled copies
      dc    per (item, odd roll): its own first failure on a clean copy (on top of the type's)
      rho   per (item, odd roll): log R_c, its clean base against B
      da    per (item, scroll): the item's own ladder: its a = the type's + da (N_ITEM; none when 0)
      db    per (item, scroll family): its slope = the type's + db
    Pulls: a and b toward the market's (prior; N_TYPE), u, dc, rho toward 0 / one scroll point (N0), da, db toward 0
    (N_ITEM); the d's and a without a market value weakly (0.1) toward 0.75 / 0."""

    def __init__(self, cs, point, prior=None, T=None):
        st = {(r, k): steps(c, k) for r, c in enumerate(cs) for k in range(len(c["alts"]))}
        rows = [(r, c, k, c["alts"][k][1]) for r, c in enumerate(cs) for k in range(len(c["alts"]))]
        mf = {(r, k): main_fam(st[(r, k)]) for r, _, k, _ in rows}
        self.keys = sorted({x[0] for v in st.values() for x in v})
        self.fams = sorted({slope_key(x) for x in self.keys})
        self.items = sorted({(c["item"], mf[(r, k)]) for r, c, k, _ in rows if c["k"]})
        self.cls = sorted({(c["item"], cl) for _, c, _, cl in rows if cl})
        own = N_ITEM > 0
        self.dak = sorted({(c["item"], x[0]) for r, c, k, _ in rows for x in st[(r, k)]}) if own else []
        self.dbk = sorted({(c["item"], FAM[x[0]]) for r, c, k, _ in rows for x in st[(r, k)]}) if own else []
        ix = lambda lst: {v: i for i, v in enumerate(lst)}   # noqa: E731
        si, fi, ii, ci, ai, bi = ix(self.keys), ix(self.fams), ix(self.items), ix(self.cls), ix(self.dak), ix(self.dbk)
        n = [len(self.keys), len(self.fams), 9, len(self.items), len(self.cls), len(self.cls), len(self.dak), len(self.dbk), 3]
        off = np.concatenate([[0], np.cumsum(n)])
        self.o = dict(zip(("a", "b", "d", "u", "dc", "rho", "da", "db", "gam", "end"), off))
        # each (item, family)'s features for its default level (REL, AUD, LVL), centred on the type's items
        its = sorted({c["item"] for c in cs})
        self.lvl_med = float(np.median([ITEMINFO.get(i, (0, 0))[0] for i in its]))
        self.aud_mean = float(np.mean([math.log(n_classes(i)) for i in its]))
        self.X = np.array([features(it, fam, self.lvl_med, self.aud_mean) for it, fam in self.items]).reshape(-1, 3)
        self.np = int(off[-1])
        self.start = np.array([i for i, x in enumerate(rows) if i == 0 or x[0] != rows[i - 1][0]])
        K = max([len(st[(r, k)]) for r, _, k, _ in rows] + [1])
        self.idx, self.fx = np.full((len(rows), K), -1), np.zeros((len(rows), K), int)
        self.dai, self.dbi = np.full((len(rows), K), -1), np.full((len(rows), K), -1)
        self.S, self.lv = np.zeros((len(rows), K)), np.zeros((len(rows), K))
        for i, (r, c, k, _) in enumerate(rows):
            for j, (key, s, lv) in enumerate(st[(r, k)]):
                self.idx[i, j], self.fx[i, j], self.S[i, j], self.lv[i, j] = si[key], fi[slope_key(key)], s, lv
                if own:
                    self.dai[i, j], self.dbi[i, j] = ai[(c["item"], key)], bi[(c["item"], FAM[key])]
        self.ci = np.array([ci[(c["item"], cl)] if cl else -1 for _, c, _, cl in rows])
        self.ui = np.array([ii.get((c["item"], mf[(r, k)]), -1) for r, c, k, _ in rows])
        self.open = np.array([c["L"] if c["k"] else 0 for _, c, _, _ in rows], float)
        self.track = np.array([bool(ONTRACK and c["k"] and c["L"] and not c["f"]) for _, c, _, _ in rows])
        self.tier = np.zeros((len(rows), K), int)
        for i, (r, c, k, _) in enumerate(rows):
            for j, (key, _, _) in enumerate(st[(r, k)]):
                self.tier[i, j] = TIERS.index(TIER.get(key, "Lesser")) if TIER.get(key) in TIERS else 0
        self.B = np.exp([c["logB"] for _, c, _, _ in rows])
        self.f = np.array([c["f"] for _, c, _, _ in rows], float)
        self.clean = np.array([c["k"] == 0 for _, c, _, _ in rows])
        self.y = np.log([c["price"] for c in cs])
        self.w = (np.sqrt(0.5 ** ((T - np.array([c["t"] for c in cs])) / (HL_DAYS * 24 * H)))
                  if HL_DAYS > 0 and T is not None else np.ones(len(cs)))
        ty = cs[0]["type"]
        self.pt = [[(si[point_key(ty, s)[0]], r / point_key(ty, s)[1]) for s, r in cl
                    if point_key(ty, s) and point_key(ty, s)[0] in si] for _, cl in self.cls]
        # the pulls' centres: the market's a per (tier, stat) and b per stat where there is one
        ga, gb = prior or ({}, {})
        self.ga = np.array([ga.get(gkey(x), np.nan) for x in self.keys])
        self.gb = np.array([gb.get(bkey(f), np.nan) for f in self.fams])
        # which parameters each residual touches (the copies', then the pulls', in theta's order)
        J = lil_matrix((len(cs) + self.np, self.np), dtype=int)
        o = self.o
        for i, (r, c, k, cl) in enumerate(rows):
            for key, _, _ in st[(r, k)]:
                J[r, si[key]] = J[r, o["b"] + fi[slope_key(key)]] = 1
                if own:
                    J[r, o["da"] + ai[(c["item"], key)]] = J[r, o["db"] + bi[(c["item"], FAM[key])]] = 1
            for q in ((1, 4) if c["k"] == 0 else (0, 3) + ((2,) if c["L"] else ()) + ((5, 6, 7, 8) if self.track[i] else ())):
                J[r, o["d"] + q] = 1
            if self.ui[i] >= 0:
                J[r, o["u"] + self.ui[i]] = 1
            if self.ci[i] >= 0:
                J[r, o["dc"] + self.ci[i]] = J[r, o["rho"] + self.ci[i]] = 1
        for q in range(self.np):
            J[len(cs) + q, q] = 1
        for q in range(len(self.items)):          # an item's level is pulled toward its features' default
            for g in range(3):
                J[len(cs) + o["u"] + q, o["gam"] + g] = 1
        for k, p in enumerate(self.pt):
            for a, _ in p:
                J[len(cs) + o["rho"] + k, a] = 1
        self.arb = self._arb_terms(cs, rows, mf, si, fi, ii, T) if N_ARB > 0 else None
        if self.arb is not None:      # each term touches its copy's parameters, the scroll's, the d's and the item's level
            A = self.arb
            Ja = lil_matrix((len(A["x"]), self.np), dtype=int)
            Jc = J.tocsr()
            for q in range(len(A["x"])):
                if A["copy"][q] >= 0:
                    for col in Jc[A["copy"][q]].indices:
                        Ja[q, col] = 1
                Ja[q, A["x"][q]] = Ja[q, o["b"] + A["fx"][q]] = 1
                for d in range(9):
                    Ja[q, o["d"] + d] = 1
                if A["u"][q] >= 0:
                    Ja[q, o["u"] + A["u"][q]] = 1
            from scipy.sparse import vstack
            J = vstack([Jc, Ja]).tolil()
        self.J = J.tocsr()

    def _arb_terms(self, cs, rows, mf, si, fi, ii, T):
        """The states the no-free-money pull checks: every copy with open slots (its likeliest path) and every item's
        clean copy (B), each with every 100% / 60% / 10% kind of its family (a clean copy: of every family)."""
        A = {k: [] for k in ("row", "copy", "x", "fx", "s", "p", "lv", "L", "f", "clean", "u", "B", "tier", "state")}
        nstate = [0]
        first = {}
        for i, (r, c, k, _) in enumerate(rows):
            first.setdefault(r, i)
        fams_all = sorted({FAM[x] for x in self.keys})

        def add(row, copy, c_item, k, L, f, clean, fams, t, B, u_row):
            for fam in fams:
                for sid, p in KINDS.get(fam, ()):
                    if sid not in si:
                        continue
                    s = FAIR.at(sid, t)
                    if not s:
                        continue
                    for key, v in (("row", row), ("copy", copy), ("x", si[sid]), ("fx", fi[slope_key(sid)]), ("s", s), ("p", p),
                                   ("lv", min(k, JCAP)), ("L", L), ("f", f), ("clean", clean), ("B", B),
                                   ("u", u_row if not clean else ii.get((c_item, fam), -1)),
                                   ("tier", TIERS.index(TIER[sid]) if TIER.get(sid) in TIERS else 0), ("state", nstate[0])):
                        A[key].append(v)
            nstate[0] += 1
        last = {}
        for r, c in enumerate(cs):
            i = first[r]
            if c["L"] > 0 and ARBMODE == 0:
                add(i, r, c["item"], c["k"], c["L"], c["f"], c["k"] == 0, [mf[(r, 0)]] if c["k"] else fams_all, c["t"],
                    0.0, self.ui[i])
            if c["t"] >= last.get(c["item"], (-1, 0))[0]:
                last[c["item"]] = (c["t"], c["logB"], c["N"])
        for item, (t, lb, N) in last.items():          # the item's clean copy at its latest B
            add(-1, -1, item, 0, N, 0, True, fams_all, T if T is not None else t, math.exp(lb), -1)
        if not A["x"]:
            return None
        return {k: np.array(v) for k, v in A.items()}

    def _chain(self, th):
        """Per row: the chain's value (base, roll and successes), and its failure, open-slot and item-level terms."""
        a, bf, dd, u, dc, rho, da, db = self.unpack(th)
        lDs, lDc, lam, lD1s, lD1c = dd[:5]
        on_t = dd[5:9]
        odd, oi = self.ci >= 0, np.maximum(self.ci, 0)
        V = self.B * np.exp(np.where(odd, rho[oi], 0.0) if len(rho) else 0.0)
        for j in range(self.idx.shape[1]):
            x = self.idx[:, j]
            on = x >= 0
            if on.any():
                g = a[np.maximum(x, 0)] + bf[self.fx[:, j]] * self.lv[:, j]
                if len(da):
                    g = g + np.where(self.dai[:, j] >= 0, da[np.maximum(self.dai[:, j], 0)] + db[np.maximum(self.dbi[:, j], 0)] * self.lv[:, j], 0.0)
                if ONTRACK:
                    g = g + np.where(self.track, on_t[self.tier[:, j]], 0.0)
                V = np.where(on, (V + self.S[:, j]) * np.exp(g), V)
        first = np.where(self.clean, lD1c + (np.where(odd, dc[oi], 0.0) if len(dc) else 0.0), lD1s)
        fail = (self.f > 0) * first + np.maximum(self.f - 1, 0) * np.where(self.clean, lDc, lDs)
        lev = np.where(self.ui >= 0, u[np.maximum(self.ui, 0)], 0.0) if len(u) else 0.0
        return V, fail, self.open * lam, lev

    def arb_res(self, th, V):
        """log(expected value after scrolling) - log(value now + the scroll), where above 0 (free money)."""
        A = self.arb
        a, bf, dd, u, dc, rho, da, db = self.unpack(th)
        lDs, lDc, lam, lD1s, lD1c = dd[:5]
        on_t = dd[5:9]
        fs = lambda n: (n > 0) * lD1s + np.maximum(n - 1, 0) * lDs   # noqa: E731
        odd = np.where(A["row"] >= 0, self.ci[np.maximum(A["row"], 0)], -1)
        extra = np.where(odd >= 0, dc[np.maximum(odd, 0)], 0.0) if len(dc) else 0.0
        fc = lambda n: (n > 0) * (lD1c + extra) + np.maximum(n - 1, 0) * lDc   # noqa: E731
        Vc = np.where(A["row"] >= 0, V[np.maximum(A["row"], 0)], A["B"])
        uu = np.where(A["u"] >= 0, u[np.maximum(A["u"], 0)], 0.0) if len(u) else 0.0
        track = ONTRACK and True
        g = a[A["x"]] + bf[A["fx"]] * A["lv"] + (np.where((A["f"] == 0) & (A["L"] > 1) & ~A["clean"], on_t[A["tier"]], 0.0) if track else 0.0)
        Vs = (Vc + A["s"]) * np.exp(g + fs(A["f"]) + lam * (A["L"] - 1) + uu)
        now = np.where(A["clean"], Vc * np.exp(fc(A["f"])), Vc * np.exp(fs(A["f"]) + lam * A["L"] + uu))
        Vf = np.where(A["clean"], Vc * np.exp(fc(A["f"] + 1)), Vc * np.exp(fs(A["f"] + 1) + lam * (A["L"] - 1) + uu))
        gap = np.log(A["p"] * Vs + (1 - A["p"]) * Vf) - np.log(now + A["s"])
        if ARBMODE == 2:     # per state: the best kind breaks even (both ways), the others only where they'd pay
            st = A["state"]
            starts = np.flatnonzero(np.r_[True, st[1:] != st[:-1]])
            best = np.maximum.reduceat(gap, starts)
            is_best = gap == np.repeat(best, np.diff(np.r_[starts, len(gap)]))
            return np.where(is_best, gap, np.maximum(gap, 0.0))
        return np.maximum(gap, 0.0)

    def unpack(self, th):
        o = self.o
        return [th[o[x]:o[y]] for x, y in (("a", "b"), ("b", "d"), ("d", "u"), ("u", "dc"), ("dc", "rho"), ("rho", "da"),
                                           ("da", "db"), ("db", "gam"))]

    def gam(self, th):
        return th[self.o["gam"]:self.o["end"]]

    def predict(self, th, V=None):
        """log V per copy: the lowest over its paths."""
        V, fail, op, lev = self._chain(th)
        return np.minimum.reduceat(np.log(np.maximum(V, 1.0)) + fail + op + lev, self.start)

    def rho0(self, a):
        return np.array([sum(x * a[i] for i, x in p) for p in self.pt])

    def fit(self):
        w, w0, wt, wi = math.sqrt(N0), math.sqrt(0.1), math.sqrt(N_TYPE), math.sqrt(max(N_ITEM, 1e-9))
        nC = len(self.cls)
        mu = np.concatenate([np.log([0.75, 0.75, 1.0, 0.75, 0.75]), [0.0, 0.0, 0.0, 0.0]])
        has_a, has_b = np.isfinite(self.ga), np.isfinite(self.gb)
        ga, gb = np.where(has_a, self.ga, 0.0), np.where(has_b, self.gb, 0.0)

        wa = math.sqrt(max(N_ARB, 0.0))

        def res(th):
            a, bf, dd, u, dc, rho, da, db = self.unpack(th)
            V, fail, op, lev = self._chain(th)
            pred = np.minimum.reduceat(np.log(np.maximum(V, 1.0)) + fail + op + lev, self.start)
            gm = self.gam(th)
            return np.concatenate([self.w * (self.y - pred),
                                   np.where(has_a, wt, w0) * (a - ga), np.where(has_b, wt, w0) * (bf - gb), w0 * (dd - mu),
                                   w * (u - (self.X @ gm if len(u) else 0.0)), w * dc, w * (rho - self.rho0(a)) if nC else [], wi * da, wi * db,
                                   wa * self.arb_res(th, V) if self.arb is not None else [], w0 * gm])
        n = np.diff([self.o[x] for x in ("a", "b", "d", "u", "dc", "rho", "da", "db", "gam", "end")])
        th0 = np.concatenate([ga, gb, mu, np.zeros(n[3] + n[4]), np.zeros(n[5]), np.zeros(n[6] + n[7]), np.zeros(3)])
        th0[self.o["rho"]:self.o["da"]] = self.rho0(ga) if nC else []
        L2 = math.log(0.02)
        lo = np.concatenate([np.full(n[0], -8.0), np.full(n[1], -1.0), [L2, L2, -3.0, L2, L2] + [-3.0 if ONTRACK else -1e-6] * 4, np.full(n[3], -4.0),
                             np.full(n[4], -4.0), np.full(n[5], -6.0), np.full(n[6], -4.0), np.full(n[7], -1.0),
                             [-4.0 if on else -1e-6 for on in (REL, AUD, LVL)]])
        hi = np.concatenate([np.full(n[0], 5.0), np.full(n[1], 1.0), [0.0, 0.0, 3.0, 0.0, 0.0] + [3.0 if ONTRACK else 1e-6] * 4, np.full(n[3], 4.0),
                             np.full(n[4], 4.0), np.full(n[5], 6.0), np.full(n[6], 4.0), np.full(n[7], 1.0),
                             [4.0 if on else 1e-6 for on in (REL, AUD, LVL)]])
        r = least_squares(res, np.clip(th0, lo + 1e-9, hi - 1e-9), bounds=(lo, hi), loss="soft_l1", f_scale=SCALE,
                          jac_sparsity=self.J, x_scale=1.0)
        self.th = r.x
        return self


def fit_all(train, point, prior=None, T=None):
    """{type: TypeFit} on the copies of train other than normal clean ones."""
    by = collections.defaultdict(list)
    for c in train:
        if not c["normal"] and c["logB"] is not None:
            by[c["type"]].append(c)
    return {ty: TypeFit(cs, point, prior, T).fit() for ty, cs in by.items()}


ARMOR = tuple(v + " " for v in BL.ARMOR_PREFIX.values())


def gkey(sid):
    f = FAM.get(sid, "")
    return (TIER.get(sid), UNITSTAT.get(f)) + (("armor" if f.startswith(ARMOR) else "weapon",) if GROUP else ())


def slope_key(sid):
    return FAM[sid]


def bkey(f):
    """The market's key of a family's slope: its stat, and with GROUP weapon or armor."""
    return (UNITSTAT.get(f),) + (("armor" if f.startswith(ARMOR) else "weapon",) if GROUP else ())


def market(fits):
    """The market's ladder: a per (tier, stat) and b per stat, weighted medians over the types' fits (weight: rows)."""
    A, Bv = collections.defaultdict(list), collections.defaultdict(list)
    for F in fits.values():
        a, bf = F.unpack(F.th)[:2]
        used = np.bincount(F.idx[F.idx >= 0], minlength=len(F.keys))
        fused = np.bincount(F.fx[F.idx >= 0], minlength=len(F.fams))
        for s, v, n in zip(F.keys, a, used):
            if n:
                A[gkey(s)].append((v, n))
        for f, v, n in zip(F.fams, bf, fused):
            if n:
                Bv[bkey(f)].append((v, n))
    return {k: wmed(v) for k, v in A.items()}, {k: wmed(v) for k, v in Bv.items()}


def wmed(v):
    v = sorted(v)
    c = np.cumsum([w for _, w in v])
    return v[int(np.searchsorted(c, 0.5 * c[-1]))][0]


def price(c, fits, point):
    """log V of one copy from its type's fit (an item, roll or scroll it hasn't seen: u 0, R_c by one scroll point,
    the market's a): the lowest over its paths; None without B."""
    if c["logB"] is None:
        return None
    if c["normal"]:
        return c["logB"]
    ty = c["type"]
    F = fits.get(ty)
    if F is None:
        return None
    a, bf, dd, u, dc, rho, da, db = F.unpack(F.th)
    lDs, lDc, lam, lD1s, lD1c = dd[:5]
    on_t = dd[5:9]
    A = {k: v for k, v in zip(F.keys, a)}
    Bf, U, DA, DB = dict(zip(F.fams, bf)), dict(zip(F.items, u)), dict(zip(F.dak, da)), dict(zip(F.dbk, db))
    getA = lambda s: A.get(s, MARKET[0].get(gkey(s), 0.0))   # noqa: E731
    it = c["item"]
    best = math.inf
    for k, (path, cl) in enumerate(c["alts"]):
        r, extra = 0.0, 0.0
        if cl:
            if (it, cl) in F.cls:
                i = F.cls.index((it, cl))
                r, extra = rho[i], dc[i]
            else:
                near, r0 = (), 0.0
                if CLSNEAR:      # the item's nearest sold roll (fewest roll points away; the normal one is 0 away from ())
                    mine = dict(cl)
                    cands = [((), 0.0)] + [(c2, rho[i]) for i, (it2, c2) in enumerate(F.cls) if it2 == it]
                    near, r0 = min(cands, key=lambda x: sum(abs(mine.get(q, 0) - dict(x[0]).get(q, 0))
                                                            for q in set(mine) | set(dict(x[0]))))
                diff = collections.Counter(dict(cl))
                diff.subtract(dict(near))
                r = r0 + sum(rr / point_key(ty, q)[1] * getA(point_key(ty, q)[0]) for q, rr in diff.items() if rr and point_key(ty, q))
        st = steps(c, k)
        g = lambda key, lv: (getA(key) + DA.get((it, key), 0.0) + (Bf.get(slope_key(key), MARKET[1].get(bkey(slope_key(key)), 0.0))   # noqa: E731
                                                                     + DB.get((it, FAM[key]), 0.0)) * min(lv, JCAP))
        v = math.exp(c["logB"] + r)
        track = ONTRACK and c["k"] and c["L"] and not c["f"]
        for key, s, lv in st:
            v = (v + s) * math.exp(g(key, lv) + (on_t[TIERS.index(TIER[key])] if track and TIER.get(key) in TIERS else 0.0))
        nf = c["f"]
        if c["k"] == 0:
            fail = (nf > 0) * (lD1c + extra) + max(nf - 1, 0) * lDc
            best = min(best, math.log(max(v, 1.0)) + fail)
            continue
        fam0 = main_fam(st)
        uu = U.get((it, fam0)) if (it, fam0) in U else float(np.dot(features(it, fam0, F.lvl_med, F.aud_mean), F.gam(F.th)))
        failf = lambda n: min(n, 1.0) * lD1s + max(n - 1.0, 0.0) * lDs   # noqa: E731
        out = math.log(max(v, 1.0)) + failf(nf) + uu + c["L"] * lam
        if FB and c["L"]:
            for sid, p in KINDS.get(main_fam(st), ()):
                s = FAIR.at(sid, c["t"])
                if not s:
                    continue
                vs = (v + s) * math.exp(g(sid, len(st)) + (on_t[TIERS.index(TIER[sid])] if ONTRACK and nf == 0 and c["L"] > 1 else 0.0)
                                        + failf(nf) + uu + (c["L"] - 1) * lam)
                vf = v * math.exp(failf(nf + 1) + uu + (c["L"] - 1) * lam)
                out = max(out, math.log(max(p * vs + (1 - p) * vf - s, 1.0)))
        best = min(best, out)
    return best


TIERS = ["Lesser", "Intermediate", "Greater", "Chaos"]
ITEMINFO = {}                                  # item -> (required level, class mask: 0 every class, 1 warrior, 2 magician, 4 bowman, 8 thief)
CLASSES = (1, 2, 4, 8, 16)
STAT_CLASS = {"WATK": {1, 4, 8, 16}, "MATK": {2}, "STR": {1, 16}, "DEX": {4, 16}, "INT": {2}, "LUK": {8}}   # whose main stat


def n_classes(item):
    job = ITEMINFO.get(item, (0, 0))[1] or 0
    return sum(1 for b in CLASSES if job & b) or len(ALL_CLASSES)


def features(item, fam, lvl_med, aud_mean):
    """(no class that can wear it uses the family's stat, log classes - the type's mean, (level - the type's median) / 10)."""
    lvl, job = ITEMINFO.get(item, (lvl_med, 0))
    stat = UNITSTAT.get(fam)
    useless = float(bool(job) and stat in STAT_CLASS and not any(job & b for b in STAT_CLASS[stat]))
    return [useless, math.log(n_classes(item)) - aud_mean, ((lvl or 0) - lvl_med) / 10.0]


ALL_CLASSES = []                               # the classes that exist on this server (main)
KINDS, FAIR = {}, None                         # family -> [(scroll id, rate)] without Chaos; the scroll fair lines (main)
FAM, TIER, UNITSTAT, POINT = {}, {}, {}, {}   # scroll id -> family / tier; family -> its stat; (type, stat) -> (sid, pts)
MARKET = ({}, {})                              # the market's a and b of the last fit (price() falls back on them)



def families(scrolls):
    """FAM, TIER, UNITSTAT from the scroll list (a family's stat: what its Lesser raises most, else its Intermediate)."""
    by = collections.defaultdict(dict)
    for f, sid, tier, p, gains in scrolls:
        FAM[sid], TIER[sid] = f, tier
        by[f][tier] = gains
        if tier != "Chaos":
            KINDS.setdefault(f, []).append((sid, p))
    for f, t in by.items():
        ref = t.get("Lesser") or t.get("Intermediate") or next(iter(t.values()))
        UNITSTAT[f] = max(ref, key=ref.get) if ref else None


def main_fam(st):
    """The family most of a path's steps are in."""
    return collections.Counter(FAM[x[0]] for x in st).most_common(1)[0][0] if st else None


def point_key(ty, stat):
    """(scroll id, its points) of a stat's one-point scroll on this type, or None."""
    return POINT.get((ty, stat))


def steps(c, k):
    """[(scroll id, its fair price then, level)] of the copy's k-th path: one step per success, the level the
    successes before it."""
    return [(sid, s, min(j, JCAP)) for j, (sid, s) in enumerate(zip(c["alts"][k][0], c["S"][k]))]


def walk(sales, point, cuts):
    """Each sale at or after cuts[0] priced by the fits on the sales before its window's start (with N_TYPE: a first fit
    for the market's ladder, then the types pulled toward it)."""
    pred = {}
    for i, T in enumerate(cuts):
        end = cuts[i + 1] if i + 1 < len(cuts) else math.inf
        train = [c for c in sales if c["t"] < T]
        t1 = time.time()
        fits = fit_all(train, point, None, T)
        if N_TYPE > 0:
            MARKET[0].clear(), MARKET[1].clear()
            m = market(fits)
            MARKET[0].update(m[0]), MARKET[1].update(m[1])
            fits = fit_all(train, point, m, T)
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
    FAIR = BL.Fair(db)
    ITEMINFO.update({i: (lv, job) for i, lv, job in db.execute("SELECT item_id, req_level, req_job FROM game_items WHERE category = 'Equip'")})
    ALL_CLASSES.extend(b for b in CLASSES if any((job or 0) & b for _, job in ITEMINFO.values()))
    sales, point = prepare(db, sales, scrolls, used)
    print(f"{len(sales)} sales with a path, {time.time() - t0:.0f} s; "
          f"{sum(len(c['alts']) >= MAXALT for c in sales)} sales at MAXALT paths", file=sys.stderr)
    day0 = min(c["t"] for c in sales)
    end = max(c["t"] for c in sales)
    cuts = [day0 + (FIRST + STEP * i) * H for i in range(int((end - day0) / (STEP * H)) + 1) if day0 + (FIRST + STEP * i) * H < end]
    pred, last = walk(sales, point, cuts)
    pickle.dump({"rows": sales, "pred": pred, "cuts": cuts}, open(out, "wb"))
    print(f"done, {time.time() - t0:.0f} s", file=sys.stderr)
