"""The final-stats formulation (owner, 2026-11-16: "Yes, build it"): a copy's price from what it ends up with, not from
what its scrolls cost.

    log10 fair = log10 B + sum over stats  v[type, stat] x (copy's stat - the item's typical clean stat)
                         + gf x failed + gk x successes  (+ variants' extra terms)

  B          the item's clean price (median of its clean sales); typical clean stat = median over those copies
  v          value per point, log10 (10^v - 1 = % per point), one per equipment type and stat (weapons share one per
             stat); a type x stat seen moving on fewer than MIN_ROWS training copies shares the stat's pooled value
  gf, gk     a used slot: failed (nothing gained), or spent on a success (its gain is in the stats)
Fitted on clean and scrolled copies together (a point is a point, rolled or scrolled), minimizing the price-weighted
average |log10 miss| (IRLS, a small ridge toward 0). Scored 5-fold by item: price-weighted average miss.

    python research/equip_scrolled/fit_stats.py sales.jsonl
"""
import collections
import json
import math
import statistics
import sys

import numpy as np

MIN_ROWS = 30
WEAPONS = {"Wand", "Bow", "Spear", "Claw", "Dagger", "Polearm", "One-handed Blunt Weapon", "Staff", "Two-handed Sword",
           "One-handed Sword", "Crossbow", "One-handed Axe", "Two-handed Axe", "Two-handed Blunt Weapon", "Knuckle", "Gun"}


def pct(x):
    return 100 * (10 ** x - 1)


rows = [json.loads(line) for line in open(sys.argv[1])]
clean_by = collections.defaultdict(list)
for r in rows:
    if r["k"] == 0 and r["f"] == 0:
        clean_by[r["item_id"]].append(r["final"])
rows = [r for r in rows if r["item_id"] in clean_by]
typ = {i: {s: statistics.median([c.get(s, 0) for c in v]) for s in {s for c in v for s in c}} for i, v in clean_by.items()}
n = len(rows)
y = np.log10([r["price"] for r in rows]) - np.log10([r["B"] for r in rows])     # the miss of B alone
w = np.array([r["price"] for r in rows], float)
w = w / w.mean()
items = np.array([r["item_id"] for r in rows])
k = np.array([r["k"] for r in rows], float)
f = np.array([r["f"] for r in rows], float)
scrolled = (k + f) > 0
group = ["weapon" if r["type"] in WEAPONS else r["type"] for r in rows]
delta = [{s: r["final"].get(s, 0) - typ[r["item_id"]].get(s, 0) for s in set(r["final"]) | set(typ[r["item_id"]])}
         for r in rows]
cost = np.array([sum(s["fair"] / s["p"] ** 0.9 for s in r["scrolls"]) for r in rows])
B = np.array([r["B"] for r in rows], float)
logp = np.array([sum(math.log10(s["p"]) for s in r["scrolls"]) for r in rows])
rare = np.where((f == 0) & (logp < -1e-9), -logp, 0.0)
segs = {"clean": ~scrolled, "all failed": scrolled & (k == 0), "perfect": scrolled & (f == 0) & (k > 0),
        "mixed": (k > 0) & (f > 0)}


def design(idx, variant, relative=False):
    """The columns (fixed on the training rows idx) and a function making the matrix for any rows."""
    seen = collections.Counter()
    for i in idx:
        for s, d in delta[i].items():
            if d:
                seen[(group[i], s)] += 1
    cols = sorted({key if c >= MIN_ROWS else ("*", key[1]) for key, c in seen.items()})
    pos = {c: j for j, c in enumerate(cols)}
    extra = ["failed", "successes"] + {"H1": [], "H2": ["scroll cost"], "H3": ["rarity"], "H4": [], "H5": ["scroll cost", "rarity"]}[variant]

    def X(rws):
        m = np.zeros((len(rws), len(cols) + len(extra)))
        for a, i in enumerate(rws):
            for s, d in delta[i].items():
                c = (group[i], s) if (group[i], s) in pos else ("*", s)
                if c in pos and d:
                    t = typ[items[i]].get(s, 0)
                    m[a, pos[c]] += d / max(t, 1) * 10 if relative else d   # relative: per 10% of the typical stat
            b = len(cols)
            m[a, b], m[a, b + 1] = f[i], k[i]
            for e, name in enumerate(extra[2:]):
                m[a, b + 2 + e] = math.log10(1 + cost[i] / B[i]) if name == "scroll cost" else rare[i]
        return m
    return cols + extra, X


def irls(X, yy, ww, lam):
    beta = np.zeros(X.shape[1])
    for _ in range(40):
        r = yy - X @ beta
        W = ww / np.maximum(np.abs(r), 0.01)
        A = X.T @ (X * W[:, None]) + lam * np.eye(X.shape[1])
        beta_new = np.linalg.solve(A, X.T @ (W * yy))
        if np.max(np.abs(beta_new - beta)) < 1e-6:
            return beta_new
        beta = beta_new
    return beta


def run(variant, lam, relative=False):
    rng = np.random.default_rng(0)
    uniq = np.unique(items)
    fold_of = dict(zip(uniq, rng.integers(0, 5, len(uniq))))
    fold = np.array([fold_of[i] for i in items])
    pred = np.empty(n)
    for fo in range(5):
        tr, te = np.where(fold != fo)[0], np.where(fold == fo)[0]
        _, X = design(tr, variant, relative)
        beta = irls(X(tr), y[tr], w[tr], lam)
        pred[te] = X(te) @ beta
    return pred


def score(name, pred):
    miss = y - pred
    wm = lambda m: pct(np.average(np.abs(miss[m]), weights=w[m]))
    print(f"{name:44s} scrolled {wm(scrolled):5.0f}%  bias {pct(np.average(miss[scrolled], weights=w[scrolled])):+4.0f}%  "
          f"median {pct(np.median(np.abs(miss[scrolled]))):4.0f}% | " + "  ".join(f"{s} {wm(m):.0f}%" for s, m in segs.items()))


if __name__ == "__main__":
    print(f"{n} copies sold ({int(scrolled.sum())} scrolled), {len(set(items))} items; price-weighted average miss, 5-fold by item")
    # the earlier formula G (scroll cost), for comparison
    Br = B * 10 ** np.array([r["roll"] or 0.0 for r in rows])
    g = np.log10(Br * 0.92 ** f + 0.9 * cost) + 0.25 * rare
    score("old G: B x roll x 0.92^f + 0.9 sum(fair/p^0.9)", g - np.log10(B))
    for lam in (1, 10, 100):
        score(f"H1 stats + slots (ridge {lam})", run("H1", lam))
    score("H1 relative points (per 10% of typical)", run("H1", 10, relative=True))
    score("H2 H1 + log(1 + scroll cost / B)", run("H2", 10))
    score("H3 H1 + rarity", run("H3", 10))
    score("H5 H1 + scroll cost + rarity", run("H5", 10))
