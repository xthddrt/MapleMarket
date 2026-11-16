"""Candidate fair-price formulations for scrolled equipment, fitted on build.py's rows and scored out of sample.

    python research/equip_scrolled/fit.py sales.jsonl                 # 5-fold by item on the sales
    python research/equip_scrolled/fit.py asks.jsonl                  # the same on listed copies (asks)
    python research/equip_scrolled/fit.py asks.jsonl sales.jsonl      # + fitted on asks, scored on sales, + CV on sales

Score (owner, 2026-11-16: "do price weight ave miss. and no guards"): miss = log10(price / formula); the average
|miss| with each copy weighted by its price, as a percent (10^x - 1); fitted on the same. Also shown: the median
|miss| with every copy equal, and the price-weighted bias (average miss). Every row counts (no outlier guard). Only
scrolled copies (a clean copy is B x its roll in every model).
"""
import json
import math
import sys

import numpy as np
from scipy.optimize import minimize

GROUPS = ["attack", "magic attack", "main stat", "speed/jump", "accuracy/evasion", "crit", "def/hp/mp"]


def group(fam):   # the stat a scroll family raises
    for g, words in (("magic attack", ("magic attack",)), ("attack", ("attack",)), ("main stat", ("str", "dex", "int", "luk")),
                     ("speed/jump", ("speed", "jump")), ("accuracy/evasion", ("accuracy", "evasion")), ("crit", ("crit",))):
        if any(fam.endswith(" " + w) for w in words):
            return g
    return "def/hp/mp"


class Data:
    def __init__(self, path):
        rows = [json.loads(line) for line in open(path)]
        self.rows = rows = [r for r in rows if r["k"] or r["f"]]
        a = lambda key: np.array([r[key] for r in rows], float)
        self.y = np.log10(a("price"))
        self.w = a("price")
        self.k, self.f, self.L, self.N = a("k"), a("f"), a("L"), a("N")
        self.Br = a("B") * 10 ** np.array([r["roll"] or 0.0 for r in rows])
        self.gain = np.array([r["gain_score"] or 0.0 for r in rows])
        self.P1 = np.array([sum(s["fair"] for s in r["scrolls"]) for r in rows])
        self.logp = np.array([sum(math.log10(s["p"]) for s in r["scrolls"]) for r in rows])
        self.items = np.array([r["item_id"] for r in rows])
        risky = self.logp < -1e-9
        self.segs = {"all failed": self.k == 0, "perfect, 100% only": (self.f == 0) & ~risky & (self.k > 0),
                     "perfect, risky": (self.f == 0) & risky, "mixed": (self.k > 0) & (self.f > 0)}
        self.perfect_risky = (self.f == 0) & risky
        self._ca, self._cg = {}, {}

    def CA(self, a):   # sum over the successes of fair / p^a  (a = 1: expected spend per success)
        a = round(float(a), 3)
        if a not in self._ca:
            self._ca[a] = np.array([sum(s["fair"] / s["p"] ** a for s in r["scrolls"]) for r in self.rows])
        return self._ca[a]

    def CG(self, a):   # the same per stat group [rows x groups]
        a = round(float(a), 3)
        if a not in self._cg:
            m = np.zeros((len(self.rows), len(GROUPS)))
            for i, r in enumerate(self.rows):
                for s in r["scrolls"]:
                    m[i, GROUPS.index(group(s["family"]))] += s["fair"] / s["p"] ** a
            self._cg[a] = m
        return self._cg[a]


# name: (formula(params, data, idx) -> log10 price, initial params, the formula in words)
MODELS = {
    "A clean price only": (lambda p, d, i: np.log10(d.Br[i]), [], "B x roll"),
    "B stat points (equip_value factors)": (lambda p, d, i: np.log10(d.Br[i]) + d.gain[i], [],
                                            "B x roll x 10^(scroll points x per-point factor)"),
    "C + scroll price": (lambda p, d, i: np.log10(d.Br[i] + p[0] * d.P1[i]), [1.0], "B x roll + th x sum(fair)"),
    "D + scroll cost fair/p": (lambda p, d, i: np.log10(d.Br[i] + p[0] * d.CA(1)[i]), [1.0], "B x roll + th x sum(fair/p)"),
    "E D + failed-slot discount": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[1] * d.f[i]) + p[0] * d.CA(1)[i]),
                                   [1.0, -0.05], "B x roll x 10^(g f) + th x sum(fair/p)"),
    "F E with odds exponent": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[1] * d.f[i]) + p[0] * d.CA(p[2])[i]),
                               [1.0, -0.05, 0.7], "B x roll x 10^(g f) + th x sum(fair/p^a)"),
    "G F + rarity premium (no failure)": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[1] * d.f[i]) + p[0] * d.CA(p[2])[i])
                                          - p[3] * d.perfect_risky[i] * d.logp[i], [1.0, -0.05, 0.7, 0.0],
                                          "F x (1/P(every scroll took))^b"),
    "H F, discount on every used slot": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[1] * (d.f[i] + d.k[i]))
                                                                  + p[0] * d.CA(p[2])[i]),
                                         [1.0, -0.05, 0.7], "B x roll x 10^(g used) + th x sum(fair/p^a)"),
    "I F, theta by stat": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[0] * d.f[i]) + d.CG(p[1])[i] @ np.abs(p[2:])),
                           [-0.05, 0.7] + [0.8] * 7, "B x roll x 10^(g f) + sum_stat th_stat x sum(fair/p^a)"),
    "J F, convex in scroll value": (lambda p, d, i: np.log10(d.Br[i] * 10 ** (p[1] * d.f[i])
                                                             + p[0] * d.Br[i] * (d.CA(p[2])[i] / d.Br[i]) ** p[3]),
                                    [1.0, -0.05, 0.7, 1.0], "B x roll x [10^(g f) + th x (sum(fair/p^a) / B)^e]"),
}


def fit(model, d, idx):
    fn, p0, _ = model
    if not p0:
        return np.array([])

    def obj(p):
        v = fn(p, d, idx)
        return np.average(np.abs(d.y[idx] - v), weights=d.w[idx]) if np.all(np.isfinite(v)) else 1e9
    best = None
    for start in (p0, [x * 0.5 for x in p0], [x + 0.2 for x in p0]):
        res = minimize(obj, start, method="Nelder-Mead", options={"maxiter": 6000, "xatol": 1e-4, "fatol": 1e-7})
        if best is None or res.fun < best.fun:
            best = res
    return best.x


def pct(x):
    return 100 * (10 ** x - 1)


def report(title, d, preds):
    print(f"\n== {title}: {len(d.rows)} scrolled copies, {len(set(d.items))} items; "
          + ", ".join(f"{s} {int(m.sum())}" for s, m in d.segs.items()))
    print(f"{'model':38s} {'wtd miss':>8s} {'wtd bias':>8s} {'med|miss|':>9s} " + " ".join(f"{s[:14]:>14s}" for s in d.segs)
          + "   params      (segments: price-weighted miss)")
    wm = lambda m, idx: pct(np.average(np.abs(m[idx]), weights=d.w[idx]))
    for name, (pred, params) in preds.items():
        miss = d.y - pred
        seg = " ".join(f"{wm(miss, m):13.0f}%" for m in d.segs.values())
        print(f"{name:38s} {wm(miss, slice(None)):7.0f}% {pct(np.average(miss, weights=d.w)):+7.0f}% "
              f"{pct(np.median(np.abs(miss))):8.0f}% {seg}   "
              + " ".join(f"{x:.3f}" for x in params), flush=True)


def cv(d):
    rng = np.random.default_rng(0)
    uniq = np.unique(d.items)
    fold_of = dict(zip(uniq, rng.integers(0, 5, len(uniq))))
    fold = np.array([fold_of[i] for i in d.items])
    out = {}
    for name, model in MODELS.items():
        pred = np.empty(len(d.rows))
        for fo in range(5):
            tr, te = np.where(fold != fo)[0], np.where(fold == fo)[0]
            pred[te] = model[0](fit(model, d, tr), d, te)
        out[name] = (pred, fit(model, d, np.arange(len(d.rows))))
    return out


if __name__ == "__main__":
    a = Data(sys.argv[1])
    report(f"{sys.argv[1]}: 5-fold by item", a, cv(a))
    if len(sys.argv) > 2:
        b = Data(sys.argv[2])
        allb = np.arange(len(b.rows))
        preds = {}
        for name, model in MODELS.items():
            p = fit(model, a, np.arange(len(a.rows)))
            preds[name] = (model[0](p, b, allb), p)
        report(f"fitted on {sys.argv[1]}, scored on {sys.argv[2]}", b, preds)
        report(f"{sys.argv[2]}: 5-fold by item", b, cv(b))
