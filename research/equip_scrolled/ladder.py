"""Implied equipment pricing, second formulation: the ladder (owner, 2026-11-20: "brainstorm ... with first principles
... see if we can improve this pricing methodology"; research, not on the website, not used by buying).

A copy's price is two things multiplied:

    price = structure(its state) x the item's own level near that state

STRUCTURE (first principles; nothing fitted):
  a wearer pays for the final stats, whichever scrolls made them, so the state is the points, not the path:
      E      the copy's gain in a scroll family's stat over the item's typical clean copy (its roll included), in units
             of the family's 100% scroll
      W(E)   = plain + m (g^E - 1)          a finished copy (every slot used). Above 2 points a slot: linear.
      V(E,L) = max( W(E),  the best scroll kind of  p V(E + its points, L - 1) + (1 - p) V(E, L - 1) - its price )
                                            L slots open: the fair bet on W
  plain  what a used-up copy with nothing gained is worth: 0.5 B for a weapon, else the type's measured share of B
  m      the ladder's level: such that the clean normal copy's own bet is worth its clean price, V(0, N) = B
         (break-even for whoever scrolls it: the scrolls' prices and B set the level, no scrolled sale needed)
  g      the growth per point: 1.5 for every equipment type (learned per type from pairs of one item's copies it was no
         better: README, the ablation of 2026-11-20)
  B      the item's normal clean price: the median of its earlier normal clean sales (3 or more), each weighing
         0.5 ^ (its age / 24 hours): prices move. A copy read before the scroll count was recorded and with every slot
         left is a clean copy (implied.CLEAN_K0); one with slots used is a scrolled copy when its stats show a scroll
         passed (implied.UNKNOWN_K, prepare), else it is left out
  by kind of copy:
      clean, normal roll          B
      clean, odd roll             B x the product over its rolled stats of rho^(the roll in points). rho, the growth
                                  per roll point, is the item's own: the weighted median of the slopes between its
                                  clean copies that differ in that stat alone, with the type's (the same over all its
                                  items) weighing KI pairs; the type's: with g weighing KR (a stat no scroll of the
                                  type raises: with 1, no value)
      clean, slots failed         its roll's clean price (the odd-roll rule) x V(0, L) / B of the best family (every slot
                                  failed: plain / B): the roll as clean copies sell it, the slots as the ladder values them
                                  (owner, 2026-11-20: "the pricing logic should be consistent for all cases"; the roll as
                                  points priced a Cutlus +5 with 6 of 7 slots 190k, a clean +5 sold for 11,111)
      scrolled, finished          W(E) of its main family + the other families' m (g^E - 1) + its other rolls' clean premium
      scrolled, slots left        V(E, L) + the same

LEVEL (the implied part: states nobody sold are backed out of the states that sold):
  the item's earlier sales of the same kind, each one's miss against its own structure. The nearest states count
  fully, farther ones exp(-(d - d_nearest) / H_NEAR) as much; their weighted median is trusted by T / (T + N0),
  T = (the weights' sum) x exp(-d_nearest / H_FAR). Distance d: points apart + slots-left apart (scrolled copies),
  roll points apart (clean odd rolls), slots-left apart (clean copies with failed slots, same roll). The earlier sales'
  structures are taken at the copy's own g and used-up share: one yardstick for the misses and the copy.
  A SCROLLED copy with R_FROM points or more starts from its structure x (1 + delta)^r, not from the structure: r its
  points from the R_FROM-th on, delta its group's rate a point: the median of ln(sold / structure) / r over the group's
  earlier scrolled sales with that many points, once there are POOL_MIN of them (groups: armour; weapons; weapons LOW_GAP
  levels or more below their type's top traded tier). Armour's premium stops growing after ARM_RMAX points of it: flat
  from 10 points (owner, 2026-11-20: "exponential discount is what makes the most sense"; the structure grows by the
  point, so its correction does: at the end of the data weapons x0.985 a point, low-tier weapons x0.84, armour x1.13 to
  10 points). Under R_FROM points: the structure itself (the groups' sold / structure there: 1.02, 0.97, 1.01). The level
  shrinks to that start. An odd-roll base is in it: its roll in the scrolled stat in the points, its other rolls in the
  premium.

No path search, no least squares (implied.py's first formulation had both). Every number is from sales strictly
before the copy (but the typical clean copy and which stats' rolls count, as before); the types' roll growth and plain's
share are refreshed every STEP hours.

    python research/equip_scrolled/ladder.py central/research.db out.pkl [NAME=value ...]
Scores: README.md, "The ladder". The settings below were scanned and searched (ladder_tune.py, 2026-11-20): no tuned
setting held on the other half of the items or on the next 9.5 hours' sales, so they stay as they were.
"""
import bisect
import collections
import json
import math
import os
import pickle
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as BL  # noqa: E402
import data as DT  # noqa: E402
import implied as IM  # noqa: E402

H = 3600 * 1000
LOW = {"WDEF", "MDEF", "HP", "MP"}   # their rolls don't make an odd roll, except in a type whose clean copies' prices move with them:
LOWSLOPE = 0.08      # by this much (ln price) a point or more (0: never). On every sale given, as the typical copy is; 2026-11-20:
                     # Shield WDEF 0.16 a point (-4: x0.64 ... +4: x2.3), every other type and stat 0.00-0.03
G0 = 1.5             # g, the growth per point, every type's
TOP = 2.0            # W is linear above this many points a slot
WEAPON_PLAIN = 0.5   # as the website formula
PLAIN_OF = {}        # {type: its used-up value as a share of B} given outright (unset: WEAPON_PLAIN for a weapon, else measured); ladder_tune.py
DL = 1.0             # a slot left apart is this many points apart (the level's distance)
NCAP = 3             # a state counts at most NCAP sales in a pair
B_HL = 24.0          # B: the earlier normal clean sales, each weighing 0.5 ^ (age / this many hours) (0: the plain median; 24-48 alike)
KI, KR = 3.0, 3.0    # a clean roll's growth per point: the type's weighs KI pairs against the item's own, the prior KR against the type's (10: 21.0%, 3: 20.7%)
H_NEAR, H_FAR, N0 = 0.5, 3.0, 0.5
POOL_MIN, R_FROM, LOW_GAP = 8, 8.0, 15   # a scrolled copy's start (see the top): its group's rate a point from POOL_MIN sales, counted from the
                     # R_FROM-th point; a weapon is low-tier LOW_GAP levels below its type's top traded tier (POOL_MIN huge: the structure itself)
ARM_RMAX = 3.0       # armour's premium stops growing after this many points of it (its sold / structure by points: 1.18 at 8-10, 1.35, 1.29, 1.25 above)
UNK_MARGIN = 2.0     # (prepare: a copy without a scroll count is a scrolled one from this many 100% scrolls above the best clean roll; 1: the same fit)
MIN_B = 3
THIN_B = 0           # 1: where an item has fewer than MIN_B earlier clean sales, B as the website's formula had it (the median of
                     # 1-2, else the 25th percentile of MIN_B or more clean copies listed in the LIVE_H hours before); the website's
LIVE_H = 6           # run (prices) sets it, so every copy the formula priced gets a ladder price (owner, 2026-11-20)
FIRST, STEP = 6, 6   # hours


def wmedian(x, w):
    o = np.argsort(x, kind="stable")
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, 0.5 * c[-1])])


def level(R, d):
    """The nearest-first weighted median of the misses R at distances d, shrunk (see the top)."""
    dm = d.min()
    w = np.exp(-(d - dm) / H_NEAR)
    T = w.sum() * math.exp(-dm / H_FAR)
    return wmedian(R, w) * T / (T + N0)


# ---- structure -------------------------------------------------------------------------------------------------------

def _a(E, g, cap):
    """(W - plain) / m at E points."""
    if E < 0:
        return 0.0
    return g ** E - 1 if E <= cap else g ** cap - 1 + (E - cap) * g ** (cap - 1) * (g - 1)


def _W(E, m, g, plain, cap):
    return plain * g ** E if E < 0 else plain + m * _a(E, g, cap)


def tree(E, L, m, g, plain, cap, kinds):
    """(V, dV/dm) of a copy with E points and L open slots."""
    memo, done = {}, {}   # (done: the finished states, on their exact E as before; memo: the open ones on E to a quarter point)

    def V(E, L):
        if L == 0:
            r = done.get(E)
            if r is None:
                a = _a(E, g, cap)
                r = done[E] = (plain * g ** E if E < 0 else plain + m * a, a)   # (_W, _a)
            return r
        k = (round(E * 4), L)
        best = memo.get(k)
        if best is None:
            a = _a(E, g, cap)
            best = (plain * g ** E if E < 0 else plain + m * a, a)
            d = None
            for p, steps, cst in kinds:
                u = V(E + steps, L - 1)
                if d is None:   # (after the first kind's u, as before: the memo keeps the first E to reach a key)
                    d = V(E, L - 1)
                v = p * u[0] + (1 - p) * d[0] - cst
                if v > best[0]:
                    best = (v, p * u[1] + (1 - p) * d[1])
            memo[k] = best
        return best
    return V(E, L)


_M = {}


def cal_m(B, plain, N, kinds, g):
    """m with V(0, N) = B (Newton on V(m): convex, piecewise linear). Cached on the rounded inputs."""
    key = (N, round(math.log(B), 2), round(plain / B, 2), tuple((p, s, round(math.log(c), 2)) for p, s, c in kinds), g)
    if key not in _M:
        cap = TOP * N
        m = min((B - plain + N * c) / (((1 - p) + p * g ** s) ** N - 1) for p, s, c in kinds)   # one kind on every slot: an upper bound
        for _ in range(30):
            v, s = tree(0.0, N, m, g, plain, cap, kinds)
            if abs(v - B) < 1e-4 * B or s <= 0:
                break
            m = max(m - (v - B) / s, 0.0)
        _M[key] = m
    return _M[key]


def fam_value(c, stat, E, L, g):
    """V(E, L) of one family for copy c (mesos) and its m."""
    unit, kinds = c["fams"][stat]
    m = cal_m(c["B"], c["plain"], c["N"], kinds, g)
    return tree(E, L, m, g, c["plain"], TOP * c["N"], kinds)[0], m


def structure(c, g, k):
    """ln of the structure of a scrolled copy or a clean one with failed slots at growth g and used-up share k (cached per pair)."""
    if (g, k) not in c["_s"]:
        c["plain"] = k * c["B"]
        B, plain, N = c["B"], c["plain"], c["N"]
        if c["kind"] == "fail":
            v = max([fam_value(c, s, 0.0, c["L"], g)[0] for s, _ in c["pts"]] or [plain])
            v = math.log(max(v, 1.0)) + c["rollprem"]
        else:   # scrolled
            (s0, E0), rest = c["pts"][0], c["pts"][1:]
            v0, _ = fam_value(c, s0, E0, c["L"], g)
            for s, E in rest:
                v0 += fam_value(c, s, 0.0, 0, g)[1] * _a(E, g, TOP * N)
            v = math.log(max(v0 + c["prem"], 1.0))
        c["_s"][(g, k)] = v
    return c["_s"][(g, k)]


# ---- data ------------------------------------------------------------------------------------------------------------

def prepare(db, sales, thin=None):
    """Each copy's gains, kind, B (thin: THIN_B's), scroll kinds then; returns (the copies with B, {type: families})."""
    typ = IM.typical([c for c in sales if not c.get("ask")])   # (a listed copy, c["ask"], is priced and teaches nothing)
    sales = [c for c in sales if c["item"] in typ]
    fam_all = DT.families(db)
    fair = BL.Fair(db)
    FAMS = {}
    for c in sales:
        ty = c["type"]
        if ty not in FAMS:
            pre = BL.ARMOR_PREFIX.get(ty, ty.lower())
            FAMS[ty] = [f for name, f in fam_all.items() if name.startswith(pre + " ")]
        t0 = typ[c["item"]]
        c["x"] = {s: c["final"].get(s, 0) - t0.get(s, 0) for s in set(c["final"]) | set(t0) if round(c["final"].get(s, 0) - t0.get(s, 0))}
    # a copy read before the scroll count was recorded, with slots used (implied.UNKNOWN_K; 758 sales of 11-11 .. 11-17): a scroll
    # passed if a scroll family's stat is UNK_MARGIN of its 100% scroll or more above the best roll of the item's clean copies
    # (it is then a scrolled copy; how many passed does not matter here). Else it could be a clean copy with failed slots: left out
    roll_top = collections.defaultdict(float)
    for c in sales:
        if c["k"] == 0 and c["f"] == 0 and not c.get("ask"):
            for s, v in c["x"].items():
                roll_top[(c["item"], s)] = max(roll_top[(c["item"], s)], v)
    for c in sales:
        if c["k"] is None and any(c["x"].get(f["stat"], 0) >= roll_top[(c["item"], f["stat"])] + UNK_MARGIN * f["unit"] for f in FAMS[c["type"]]):
            c["k"], c["f"] = 1, c["N"] - c["L"] - 1
    sales = [c for c in sales if c["k"] is not None]
    low_ok = collections.defaultdict(set)   # {type: the LOW stats that count as a roll there}

    def classify():
        """roll, normal and B (the median of the item's last 50 earlier normal clean sales) of every copy."""
        hist = collections.defaultdict(lambda: ([], []))
        arrs = {}   # item -> (n, ts, lp as arrays)
        clean_asks = collections.defaultdict(list)   # item -> its clean normal listed copies seen so far
        for c in sales:   # (in time order)
            c["roll"] = tuple(sorted((s, v) for s, v in c["x"].items() if s not in LOW or s in low_ok[c["type"]])) if c["k"] == 0 else ()
            c["normal"] = c["k"] == 0 and c["f"] == 0 and not c["roll"]
            ts, lp = hist[c["item"]]
            j = bisect.bisect_left(ts, c["t"])
            c["logB"] = None
            if j >= MIN_B:
                a = arrs.get(c["item"])
                if a is None or a[0] != len(ts):
                    a = arrs[c["item"]] = (len(ts), np.array(ts), np.array(lp))
                x = a[2][:j]
                c["logB"] = wmedian(x, 0.5 ** ((c["t"] - a[1][:j]) / (B_HL * H))) if B_HL else float(np.median(x))
            if c["logB"] is None and (THIN_B if thin is None else thin):   # the website's own clean price (fundamental.clean_price): 1-2 sales, else live clean asks
                live = [x for x in clean_asks[c["item"]] if x["last"] >= c["t"] - LIVE_H * H] if not j else []
                c["logB"] = (float(np.median(lp[:j])) if j else
                             float(np.percentile([math.log(x["price"]) for x in live], 25)) if len(live) >= MIN_B else None)
            if c["normal"] and c.get("ask"):
                clean_asks[c["item"]].append(c)
            if c["normal"] and not c.get("ask"):
                ts.append(c["t"])
                lp.append(math.log(c["price"]))

    classify()
    if LOWSLOPE > 0:   # where the clean copies' prices move with a LOW stat's roll, it is a roll
        by = collections.defaultdict(lambda: collections.defaultdict(list))
        for c in sales:
            if c["normal"] and c["logB"] is not None and not c.get("ask"):
                for f in FAMS[c["type"]]:
                    if f["stat"] in LOW:
                        by[(c["type"], f["stat"])][round(c["x"].get(f["stat"], 0))].append(math.log(c["price"]) - c["logB"])
        for (ty, st), d in by.items():
            pts = [(r, float(np.median(v)), len(v)) for r, v in d.items() if len(v) >= 5]
            if len(pts) >= 3 and sum(p[2] for p in pts) >= 100:
                slope = np.polyfit([p[0] for p in pts], [p[1] for p in pts], 1, w=np.sqrt([p[2] for p in pts]))[0]
                if slope >= LOWSLOPE:
                    low_ok[ty].add(st)
        if low_ok:
            classify()
    out, shared = [], {}   # (equal scroll kinds and prices: one object, read only; ~1 GB less)
    for c in sales:
        ty = c["type"]
        if c["logB"] is None:
            continue
        c["B"] = math.exp(c["logB"])
        fams = {}
        for f in FAMS[ty]:
            kinds = [(p, pts / f["unit"], cst) for tier, p, pts, sid, chaos in f["tiers"] if not chaos
                     for cst in [fair.at(sid, c["t"] - 1)] if cst]
            if kinds:
                kinds = shared.setdefault(tuple(kinds), kinds)
                fams[f["stat"]] = (f["unit"], kinds)
        c["fams"] = shared.setdefault(tuple((s, u, id(k)) for s, (u, k) in fams.items()), fams)   # (read only)
        c["weapon"], c["lowok"] = len(FAMS[ty]) == 1, low_ok[ty]
        c["kind"] = ("normal" if c["normal"] else "odd" if c["k"] == 0 and c["f"] == 0 else "fail" if c["k"] == 0 else "scrolled")
        c["_s"] = {}
        out.append(c)
    return out, FAMS, {t: sorted(v) for t, v in low_ok.items() if v}


def points(c):
    """c['pts']: [(family stat, points)] the copy's structure uses; False when a scrolled copy gained in no family."""
    f = c["fams"]
    if c["kind"] == "scrolled":
        cand = sorted(((c["x"].get(s, 0) / u, s) for s, (u, _) in f.items() if c["x"].get(s, 0) > 0), reverse=True)
        if not cand:
            return False
        # the main family: the most added value at the prior growth
        val = lambda E, s: fam_value(c, s, 0.0, 0, G0)[1] * _a(E, G0, TOP * c["N"])   # noqa: E731
        cand.sort(key=lambda x: -val(*x))
        c["pts"] = [(s, E) for E, s in cand]
    elif c["kind"] == "fail":
        c["pts"] = [(s, dict(c["roll"]).get(s, 0) / u) for s, (u, _) in f.items()]
    return True


def dist_roll(a, b):
    a, b = dict(a), dict(b)
    return float(sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)))


# ---- the walk --------------------------------------------------------------------------------------------------------

def pair_slopes(pts):
    """[(slope, weight)] between the distinct-roll medians of one item's clean copies [(roll in units, ln price)]."""
    by = collections.defaultdict(list)
    for E, y in pts:
        by[E].append(y)
    ue = sorted(by)
    ym, n = [float(np.median(by[e])) for e in ue], [min(len(by[e]), NCAP) for e in ue]
    return [((ym[b] - ym[a]) / (ue[b] - ue[a]), (ue[b] - ue[a]) * min(n[a], n[b])) for a in range(len(ue)) for b in range(a + 1, len(ue))]


def walk(sales, cuts, every=False):
    """({id: ln price} for the copies at or after cuts[0] (every: all copies), each from the sales before it, {id: (ln structure,
    [ids of the earlier sales its level leaned on], a scrolled copy's also: ln of the factor it started from)})."""
    pred, note = {}, {}
    share = {}                                        # per type, refreshed at each cut
    cl_pts = collections.defaultdict(lambda: collections.defaultdict(list))    # type -> (item, stat) -> [(roll in units, ln price)] of clean copies with that one stat rolled
    norm_lp = collections.defaultdict(list)           # item -> ln prices of its normal clean copies (roll 0 of every stat)
    rho_T, rho_c = {}, {}                             # (type, stat) -> ln rho; (item, stat) -> (points then, ln rho)
    fam_stats = collections.defaultdict(set)          # type -> the stats its scroll families raise
    used_up = collections.defaultdict(list)           # type -> [sold / B] of clean normal-roll copies with every slot failed
    toplvl = collections.defaultdict(int)             # type -> the highest required level seen in it
    rate = collections.defaultdict(list)              # group -> [ln (sold / structure) / r] of its scrolled sales with R_FROM points or more
    odd_h = collections.defaultdict(list)             # item -> [(roll, copy)]
    fail_h = collections.defaultdict(list)            # (item, roll) -> [copy]
    scr_h = collections.defaultdict(list)             # (item, main stat) -> [copy]
    ci = 0
    # Caches of what the loops below computed for the earlier copies, extended as their lists grow (the same numbers, each
    # computed once instead of for every later copy; 2026-11-22: the walk 150 s):
    n_ref = [0]                                       # refreshes so far (they change every rho)
    cl_n = collections.defaultdict(int)               # item -> clean one-stat points added (they change its rho)
    odd_R = {}                                        # item -> ((refreshes, its normal sales, cl_n): rho unchanged since, [miss of each odd_h copy])
    odd_d = {}                                        # (item, roll) -> [dist_roll of roll to each odd_h copy]
    hist_R = {}                                       # id(a fail_h / scr_h list) -> (k, [ln price - structure at G0, k], [L], [main points])

    def refresh():
        every = [v for vs in used_up.values() for v in vs]
        for ty in {c["type"] for c in sales}:
            per = collections.defaultdict(lambda: ([], []))        # stat -> the clean pairs' slopes, weights
            for (it, st), pts in cl_pts[ty].items():
                for s, w in pair_slopes(pts + zero(it)):
                    per[st][0].append(s)
                    per[st][1].append(w)
            for st, (a, b) in per.items():
                rho_T[(ty, st)] = wmedian(np.array(a + [math.log(G0) if st in fam_stats[ty] else 0.0]), np.array(b + [KR]))
            v = used_up[ty] if len(used_up[ty]) >= 5 else every
            share[ty] = min(float(np.median(v)), 1.0) if len(v) >= 5 else 0.3
        rho_c.clear()
        n_ref[0] += 1

    def zero(item):
        """The item's normal clean copies as the roll-0 point of any stat's pairs."""
        v = norm_lp[item]
        return [(0.0, float(np.median(v)))] * min(len(v), NCAP)

    def rho(c, st):
        """ln growth per roll point (in units) of stat st for c's item."""
        ty, key = c["type"], (c["item"], st)
        pts = cl_pts[ty].get(key, [])
        n = len(pts) + len(norm_lp[c["item"]])
        if key not in rho_c or rho_c[key][0] != n:
            ps = pair_slopes(pts + zero(c["item"])) if pts else []
            prior = rho_T.get((ty, st), math.log(G0) if st in fam_stats[ty] else 0.0)
            rho_c[key] = (n, wmedian(np.array([x[0] for x in ps] + [prior]), np.array([x[1] for x in ps] + [KI])))
        return rho_c[key][1]

    def odd_struct(c, roll):
        return c["logB"] + sum(rho(c, st) * v / (c["fams"][st][0] if st in c["fams"] else 1.0) for st, v in roll)

    def moved(s, lim, R=None, d=None):
        """The structure s moved by the level of the misses R at distances d; as far as they are not trusted, towards lim
        (a scrolled copy: its structure x its group's rate ^ its points from the R_FROM-th on)."""
        if R is None:
            return lim
        dm = d.min()
        w = np.exp(-(d - dm) / H_NEAR)
        T = w.sum() * math.exp(-dm / H_FAR)
        return s + (T * wmedian(R, w) + N0 * (lim - s)) / (T + N0)

    def near(hh, d):
        """The earlier sales a level leaned on: the nearest states' (weighing 0.1 or more)."""
        dm = d.min()
        return [x["id"] for x, v in zip(hh, d) if v - dm <= -H_NEAR * math.log(0.1)]

    def hist(hh, k):
        """(misses ln price - structure at (g, k), slots left, main points) of the copies in hh, as arrays."""
        e = hist_R.get(id(hh))
        if e is None or e[0] != k:
            e = hist_R[id(hh)] = (k, [], [], [])
        for x in hh[len(e[1]):]:
            e[1].append(math.log(x["price"]) - structure(x, G0, k))
            e[2].append(x["L"])
            e[3].append(x["pts"][0][1] if "pts" in x else 0.0)
        return np.array(e[1]), np.array(e[2], float), np.array(e[3], float)

    def odd_price(c, roll, top=False):
        """ln price of a clean copy of c's item with this roll (c's own B), by the odd-roll rule (top: c itself, noted)."""
        p = s = odd_struct(c, roll)
        it = c["item"]
        hh = odd_h[it]
        if hh:
            dl = odd_d.setdefault((it, roll), [])
            dl.extend(dist_roll(roll, r) for r, _ in hh[len(dl):])
            d = np.array(dl)
            # (rho moves only at a refresh or when the item's clean points grow: until then the earlier misses stand)
            ver = (n_ref[0], len(norm_lp[it]), cl_n[it])
            e = odd_R.get(it)
            if e is None or e[0] != ver:
                e = odd_R[it] = (ver, [])
            e[1].extend(math.log(x["price"]) - odd_struct(x, r) for r, x in hh[len(e[1]):])
            p += level(np.array(e[1]), d)
        if top:
            note[c["id"]] = (s, near([x for _, x in hh], d) if hh else [])
        return p

    refresh()
    for c in sales:
        while ci < len(cuts) and cuts[ci] <= c["t"]:
            refresh()
            ci += 1
        ty, g = c["type"], G0
        toplvl[ty] = max(toplvl[ty], c["lvl"])
        k = round(PLAIN_OF.get(ty, WEAPON_PLAIN if c["weapon"] else share[ty]), 2)   # the used-up share now: the copy's and, for its level, the earlier copies'
        c["plain"] = k * c["B"]
        live, ask = every or c["t"] >= cuts[0], c.get("ask")
        if not ask:
            fam_stats[ty].update(c["fams"])
        if c["kind"] == "normal":
            if live:
                pred[c["id"]] = c["logB"]
            if not ask:
                norm_lp[c["item"]].append(math.log(c["price"]))
            continue
        if c["kind"] == "odd":
            if live:
                pred[c["id"]] = odd_price(c, c["roll"], True)
            if ask:
                continue
            odd_h[c["item"]].append((c["roll"], c))
            if len(c["roll"]) == 1:   # one stat rolled: a point of that stat's growth
                st, v = c["roll"][0]
                cl_pts[ty][(c["item"], st)].append((v / (c["fams"][st][0] if st in c["fams"] else 1.0), math.log(c["price"])))
                cl_n[c["item"]] += 1
            continue
        nogain = not points(c)   # a scrolled copy that gained in no family: (every) its best family at 0 points, teaching nothing
        if nogain and not (every and c["fams"]):
            continue
        if nogain:
            c["pts"] = [max(((st, 0.0) for st in c["fams"]), key=lambda x: fam_value(c, x[0], 0.0, c["L"], g)[0])]
        if c["kind"] == "fail":
            c["rollprem"] = odd_price(c, c["roll"]) - c["logB"] if c["roll"] else 0.0
            hh = fail_h[(c["item"], c["roll"])]
            if live:
                p = s = structure(c, g, k)
                if hh:
                    R, Ls, _ = hist(hh, k)
                    d = DL * np.abs(Ls - c["L"])
                    p += level(R, d)
                pred[c["id"]], note[c["id"]] = p, (s, near(hh, d) if hh else [])
            if ask:
                continue
            hh.append(c)
            if c["L"] == 0 and not c["roll"]:
                used_up[ty].append(c["price"] / c["B"])
        else:
            s0, E0 = c["pts"][0]
            # the other rolls: gains outside the scroll families' own stats, and gains the item's clean copies roll
            gained = {s for s, _ in c["pts"]}
            seen = {r for r, _ in odd_h[c["item"]]}
            off = tuple(sorted((s, v) for s, v in c["x"].items() if (s not in LOW or s in c["lowok"]) and s != s0
                               and (s not in gained or ((s, v),) in seen)))
            c["pts"] = [c["pts"][0]] + [(s, E) for s, E in c["pts"][1:] if s not in dict(off)]
            c["prem"] = math.exp(odd_price(c, off)) - c["B"] if off else 0.0
            hh = scr_h[(c["item"], s0)]
            gk = "low" if c["weapon"] and toplvl[ty] - c["lvl"] >= LOW_GAP else "weapon" if c["weapon"] else "armour"
            r = E0 - R_FROM + 1      # its points from the R_FROM-th on
            if live:
                s = structure(c, g, k)
                lim = s + float(np.median(rate[gk])) * (min(r, ARM_RMAX) if gk == "armour" else r) if r >= 1 and len(rate[gk]) >= POOL_MIN else s
                p = moved(s, lim)
                if hh:
                    R, Ls, Es = hist(hh, k)
                    d = np.abs(Es - E0) + DL * np.abs(Ls - c["L"])
                    p = moved(s, lim, R, d)
                pred[c["id"]], note[c["id"]] = p, (s, near(hh, d) if hh else [], lim - s)
            if ask or nogain:
                continue
            hh.append(c)
            if r >= 1:
                rate[gk].append((math.log(c["price"]) - structure(c, g, k)) / r)
    return pred, note


def cuts_of(copies):
    """The refresh moments: FIRST hours after the first sale with a B, then every STEP hours."""
    ts = [c["t"] for c in copies if not c.get("ask")]
    day0, end = min(ts), max(ts)
    return [day0 + (FIRST + STEP * i) * H for i in range(int((end - day0) / (STEP * H)) + 1) if day0 + (FIRST + STEP * i) * H < end]


def prices(db_path, asks=(), last=None):
    """For the website (model.py): {id: (ln price, ln structure, [ids of the earlier sales its level leaned on], ln of the
    group's factor a scrolled copy started from, else 0)} of every sale
    and of every listed copy in asks [(id, item, stats json, its ask, t ms, upgrades, ...)] (model.listed(); last: {id: its latest
    reading ms}), each from the sales before it; every copy, the first hours' too, with the website's thin B. A listed copy
    teaches nothing: its ask and its stats enter no price."""
    db, sales, _, _ = IM.load(db_path)
    gi = {r["item_id"]: r for r in db.execute("SELECT * FROM game_items WHERE category = 'Equip' AND is_cash = 0 AND upgrade_slots > 0")}
    for i, item, stats, ask, t, up, *_ in asks:
        c = IM._copy(gi[item], json.loads(stats), id=i, t=t, price=ask, k=up, ask=True, last=(last or {}).get(i, t)) if item in gi else None
        if c:
            sales.append(c)
    sales.sort(key=lambda c: (c["t"], not c.get("ask")))   # (stable; a listed copy before a sale of the same moment)
    copies = prepare(db, sales, thin=1)[0]
    pred, note = walk(copies, cuts_of(copies), every=True)
    return {i: (p, *n[:2], n[2] if len(n) > 2 else 0.0) for i, p in pred.items() for n in [note.get(i, (p, []))]}


def _check():
    assert wmedian(np.array([1.0, 2.0, 9.0]), np.array([1.0, 1.0, 1.0])) == 2.0
    # the nearest states count fully whatever their distance; the trust falls with it
    assert abs(level(np.array([0.4, 0.4]), np.array([0.0, 0.0])) - 0.4 * 2 / 2.5) < 1e-9
    assert level(np.array([0.4]), np.array([3.0])) < level(np.array([0.4]), np.array([0.0]))
    # the tree: a clean copy's bet is worth B at the calibrated m; one 100% kind: W(N) = B + N c
    kinds = [(1.0, 1.0, 50_000.0)]
    m = cal_m(100_000.0, 50_000.0, 7, kinds, 1.4)
    assert abs(tree(0.0, 7, m, 1.4, 50_000.0, 14.0, kinds)[0] - 100_000.0) < 20
    assert abs(_W(7.0, m, 1.4, 50_000.0, 14.0) - (100_000.0 + 7 * 50_000.0)) < 100
    assert pair_slopes([(2.0, 1.0), (4.0, 2.0)]) == [(0.5, 2.0)]


if __name__ == "__main__":
    _check()
    db_path, out = sys.argv[1], sys.argv[2]
    for a in sys.argv[3:]:   # research knobs: NAME=value
        k, v = a.split("=")
        globals()[k] = type(globals()[k])(float(v))
    t0 = time.time()
    db, sales, _, _ = IM.load(db_path)
    sales, FAMS, low_ok = prepare(db, sales)
    cuts = cuts_of(sales)
    pred, _ = walk(sales, cuts)
    print(f"{len(sales)} sales with B, {len(pred)} priced, {time.time() - t0:.0f} s; rolls that count beside the usual: {low_ok}", file=sys.stderr)
    keep = ("id", "t", "price", "item", "name", "type", "N", "L", "k", "f", "final", "normal", "kind", "roll", "logB")
    pickle.dump({"rows": [{k: c[k] for k in keep} for c in sales], "pred": pred, "cuts": cuts}, open(out, "wb"))
