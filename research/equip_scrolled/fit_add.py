"""Scrolled-equipment formulations in mesos (owner, 2026-11-16: "check the formulation. do you think its reasonable";
"Yes, build it"): a stat point is worth mesos, not a percent of the item (a Work Gloves' +1 Crit Rate adds ~500k on a
3,900-meso glove), and a copy's top end is priced by how rare its result is.

    clean value  Bc = max(B + tr x sum over stats  ppp[stat] x (clean stat - the item's typical clean stat), B / 10)
                 ppp = the scroll market's price of one point at the sale (cheapest fair / (rate x points))
    scrolled     fair = Bc x d^failed + th x sum over successes fair / p^a          (the earlier formula G's core)
    rarity       x (1 / P)^b, two ways:  P(no failure) of the scrolls that took (G); or P(outcome): the chance that
                 scrolling the used slots with the best scrolls reaches at least the copy's scroll points (its main
                 scrolled stat; Chaos: a failure destroys the item half the time)

    python research/equip_scrolled/fit_add.py sales.jsonl
Score: price-weighted average |log10 miss|, 5-fold by item (fitted on the same, Nelder-Mead).
"""
import collections
import functools
import json
import math
import statistics
import sys

import numpy as np
from scipy.optimize import minimize


def pct(x):
    return 100 * (10 ** x - 1)


def p_outcome(tiers, slots, need):
    """The best chance of >= need points in `slots` scrolls: P(n, x) = max over tiers p P(n-1, x-g) + (1-p) s P(n-1, x)
    (s = 0.5 for Chaos: half its failures destroy the item)."""
    @functools.lru_cache(None)
    def P(n, x):
        if x <= 0:
            return 1.0
        if n == 0:
            return 0.0
        return max(p * P(n - 1, x - g) + (1 - p) * (0.5 if chaos else 1.0) * P(n - 1, x) for p, g, chaos in tiers)
    return P(slots, need)


rows = [json.loads(line) for line in open(sys.argv[1])]
clean_by = collections.defaultdict(list)
for r in rows:
    if r["k"] == 0 and r["f"] == 0:
        clean_by[r["item_id"]].append(r["final"])
typ = {i: {s: statistics.median([c.get(s, 0) for c in v]) for s in {s for c in v for s in c}} for i, v in clean_by.items()}
n = len(rows)
y = np.log10([r["price"] for r in rows])
w = np.array([r["price"] for r in rows], float)
B = np.array([r["B"] for r in rows], float)
k = np.array([r["k"] for r in rows], float)
f = np.array([r["f"] for r in rows], float)
items = np.array([r["item_id"] for r in rows])
scrolled = (k + f) > 0
ev_roll = np.array([r["roll"] or 0.0 for r in rows])
roll_mesos = np.array([sum(pp * (r["final"].get(s, 0) - r["gain"].get(s, 0) - typ[r["item_id"]].get(s, 0))
                           for s, pp in r["ppp"].items()) for r in rows])
logp = np.array([sum(math.log10(s["p"]) for s in r["scrolls"]) for r in rows])
rare_perfect = np.where((f == 0) & (logp < -1e-9), -logp, 0.0)


def outcome(r):
    if not r["gain"]:
        return 0.0
    s = max(r["gain"], key=r["gain"].get)
    P = p_outcome(tuple(tuple(t) for t in r["tiers"].get(s, [])), r["k"] + r["f"], r["gain"][s])
    return -math.log10(max(P, 1e-12))


rare_outcome = np.array([outcome(r) for r in rows])
# the scrolled points per stat with that stat's price per point: [(row, ppp, points)]
pts = [(i, r["ppp"].get(st, 0.0), x) for i, r in enumerate(rows) for st, x in r["gain"].items() if x > 0]
pi, pp, px = (np.array(v) for v in zip(*pts))


def geo(beta, idx_mask=None):
    """sum over the scrolled stats of ppp x (1 + q + q^2 + ... ), q = 10^beta: the first point at the scroll market's
    price, each next one 10^beta times the one before"""
    q = 10 ** beta
    g = px if abs(beta) < 1e-9 else (q ** px - 1) / (q - 1)
    return np.bincount(pi, weights=pp * g, minlength=n)
_ca = {}


def CA(a):
    a = round(float(a), 3)
    if a not in _ca:
        _ca[a] = np.array([sum(s["fair"] / s["p"] ** a for s in r["scrolls"]) for r in rows])
    return _ca[a]


# name: (log10 fair(params, idx), start)
MODELS = {
    "G  old: B x EV roll, rarity = no failure": (
        lambda p, i: np.log10(B[i] * 10 ** ev_roll[i] * 10 ** (p[1] * f[i]) + p[0] * CA(p[2])[i]) + p[3] * rare_perfect[i],
        [0.9, -0.04, 0.9, 0.25]),
    "R1 roll in mesos, rarity = no failure": (
        lambda p, i: np.log10(np.maximum(B[i] + p[4] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i]) + p[0] * CA(p[2])[i])
        + p[3] * rare_perfect[i], [0.9, -0.04, 0.9, 0.25, 1.0]),
    "R2 roll in mesos, rarity = P(outcome)": (
        lambda p, i: np.log10(np.maximum(B[i] + p[4] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i]) + p[0] * CA(p[2])[i])
        + p[3] * rare_outcome[i], [0.9, -0.04, 0.9, 0.25, 1.0]),
    "R3 R2, both rarities": (
        lambda p, i: np.log10(np.maximum(B[i] + p[4] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i]) + p[0] * CA(p[2])[i])
        + p[3] * rare_outcome[i] + p[5] * rare_perfect[i], [0.9, -0.04, 0.9, 0.25, 1.0, 0.0]),
    "S1 points, each next worth 10^b more": (
        lambda p, i: np.log10(np.maximum(B[i] + p[3] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i])
                              + p[0] * geo(p[2])[i]), [1.0, -0.1, 0.1, 2.0]),
    "S2 S1 + a used slot's discount on success too": (
        lambda p, i: np.log10(np.maximum(B[i] + p[3] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i] + p[4] * k[i])
                              + p[0] * geo(p[2])[i]), [1.0, -0.1, 0.1, 2.0, -0.05]),
    "S3 S2 + rarity = P(outcome)": (
        lambda p, i: np.log10(np.maximum(B[i] + p[3] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i] + p[4] * k[i])
                              + p[0] * geo(p[2])[i]) + p[5] * rare_outcome[i], [1.0, -0.1, 0.1, 2.0, -0.05, 0.1]),
    "S4 S2 + scroll cost fair/p^a": (
        lambda p, i: np.log10(np.maximum(B[i] + p[3] * roll_mesos[i], B[i] / 10) * 10 ** (p[1] * f[i] + p[4] * k[i])
                              + p[0] * geo(p[2])[i] + p[5] * CA(p[6])[i]), [1.0, -0.1, 0.1, 2.0, -0.05, 0.2, 0.9]),
    "R4 R2 with EV roll (rarity fix alone)": (
        lambda p, i: np.log10(B[i] * 10 ** ev_roll[i] * 10 ** (p[1] * f[i]) + p[0] * CA(p[2])[i]) + p[3] * rare_outcome[i],
        [0.9, -0.04, 0.9, 0.25]),
}


def fit(model, idx):
    fn, p0 = model

    def obj(p):
        v = fn(p, idx)
        return np.average(np.abs(y[idx] - v), weights=w[idx]) if np.all(np.isfinite(v)) else 1e9
    best = None
    for start in (p0, [x * 0.7 for x in p0], [x + 0.1 for x in p0]):
        res = minimize(obj, start, method="Nelder-Mead", options={"maxiter": 8000, "xatol": 1e-4, "fatol": 1e-7})
        if best is None or res.fun < best.fun:
            best = res
    return best.x


segs = {"clean": ~scrolled, "all failed": scrolled & (k == 0), "perfect": scrolled & (f == 0) & (k > 0),
        "mixed": (k > 0) & (f > 0)}


def score(name, pred, params=()):
    miss = y - pred
    wm = lambda m: pct(np.average(np.abs(miss[m]), weights=w[m]))
    print(f"{name:40s} scrolled {wm(scrolled):4.0f}% bias {pct(np.average(miss[scrolled], weights=w[scrolled])):+4.0f}% "
          f"median {pct(np.median(np.abs(miss[scrolled]))):3.0f}% | " + " ".join(f"{s} {wm(m):.0f}%" for s, m in segs.items())
          + ("   " + " ".join(f"{x:.3f}" for x in params) if len(params) else ""), flush=True)


if __name__ == "__main__":
    print(f"{n} copies sold ({int(scrolled.sum())} scrolled), {len(set(items))} items; price-weighted average miss")
    # benchmark: other sales of the same item with the same stats and slots left (where there are any)
    same = collections.defaultdict(list)
    for i, r in enumerate(rows):
        same[(r["item_id"], r["L"], tuple(sorted(r["final"].items())))].append(i)
    comp = np.full(n, np.nan)
    for v in same.values():
        if len(v) >= 2:
            for i in v:
                comp[i] = statistics.median([y[j] for j in v if j != i])
    has = np.isfinite(comp) & scrolled
    m = np.abs(y[has] - comp[has])
    print(f"benchmark, identical copies' other sales: {has.sum()} of {scrolled.sum()} scrolled copies have one; "
          f"wtd miss {pct(np.average(m, weights=w[has])):.0f}%, median {pct(np.median(m)):.0f}%")
    rng = np.random.default_rng(0)
    uniq = np.unique(items)
    fold_of = dict(zip(uniq, rng.integers(0, 5, len(uniq))))
    fold = np.array([fold_of[i] for i in items])
    for name, model in MODELS.items():
        pred = np.empty(n)
        for fo in range(5):
            tr, te = np.where(fold != fo)[0], np.where(fold == fo)[0]
            pred[te] = model[0](fit(model, tr), te)
        score(name, pred, fit(model, np.arange(n)))
        if name.startswith("R2"):
            miss = np.abs(y - pred)
            print(f"   (on the copies with identical-copy sales: wtd miss {pct(np.average(miss[has], weights=w[has])):.0f}%)")
