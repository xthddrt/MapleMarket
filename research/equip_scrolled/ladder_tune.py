"""Tune and check the ladder's settings (ladder.py). One walk per setting, scored as ladder_score.py scores (price-weighted
miss, the guard on) on fixed sets of sales: every sale, the copies never sold before, two halves of the items (by mesos,
alternating: a setting found on one half has to hold on the other) and, for `check`, the sales after a moment (held out).

    python research/equip_scrolled/ladder_tune.py DB scan                     every knob, one at a time
    python research/equip_scrolled/ladder_tune.py DB plain                    each type's used-up share on its own (types don't
                                                                              interact): the best on one half scored on the other
    python research/equip_scrolled/ladder_tune.py DB search A|B|all [procs [generations]]
                                                                              scipy's differential evolution over the knobs (the
                                                                              score is a step function of them: no gradient);
                                                                              every run is appended to ladder_search_<set>.jsonl
    python research/equip_scrolled/ladder_tune.py DB check SINCE 'name={"KNOB": value, ...}' ...
                                                                              settings against the first one, on the sales after
                                                                              SINCE (ISO time) and before: the difference with a
                                                                              90% interval (items resampled 1000 times)
PLAIN in a setting: one used-up share for every type. Result of 2026-11-20: README.md, "The ladder: tuning".
"""
import collections
import datetime
import json
import math
import multiprocessing as mp
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import implied as IM  # noqa: E402
import ladder as LD  # noqa: E402
import model  # noqa: E402

L10 = math.log(10)
# knob: (low, high, searched in logs, the values `scan` tries)
KNOBS = {
    "G0": (1.3, 1.7, False, [1.3, 1.4, 1.6, 1.7]), "KT": (10, 1000, True, [10, 30, 300, 1000]), "TOP": (1.5, 3.5, False, [1.0, 1.5, 3.0, 5.0]),
    "PLAIN": (0.2, 0.8, False, [0.2, 0.35, 0.5, 0.65, 0.8]), "KI": (0.3, 30, True, [0.3, 1, 10, 30]), "KR": (0.3, 30, True, [0.3, 1, 10, 30]),
    "CLEANPAIRS": (0.0, 3.0, False, [0.0, 0.3, 3.0]), "H_NEAR": (0.15, 2.0, True, [0.15, 0.3, 1.0, 2.0]), "H_FAR": (1.0, 15.0, True, [1.0, 2.0, 5.0, 10.0]),
    "N0": (0.06, 2.0, True, [0.1, 0.25, 1.0, 2.0]), "THETA": (0.0, 1.0, False, [0.0, 0.25, 0.75, 1.0]), "DL": (0.25, 4.0, True, [0.3, 0.5, 2.0, 4.0]),
}
ONLY_SCAN = {"WEAPON_PLAIN": [0.2, 0.3, 0.4, 0.6, 0.7], "PREM_FLOOR": [0.2, 0.9], "SP_MIN": [0.05, 0.4], "NCAP": [1, 10]}
DEFAULTS = {k: getattr(LD, k) for k in list(KNOBS) + list(ONLY_SCAN) + ["PLAIN_OF"] if k != "PLAIN"}


def setup(db_path, since=None):
    """Loads the sales and the guard once (the workers are forked from here)."""
    global SALES, CUTS, IDS, Y, W, FO, LO, HI, NID, ITEM, TYPE, SETS
    m = model.run(db_path, offers=False, old=True)      # (the benchmark: the formula before the ladder)
    r3 = np.where(m["lo"] <= m["hi"], np.clip(m["G"], m["lo"], m["hi"]), m["G"])
    F = {r["id"]: (r3[i], m["lo"][i], m["hi"][i]) for i, r in enumerate(m["rows"]) if m["real"][i] and np.isfinite(r3[i])}
    db, sales, _, _ = IM.load(db_path)
    SALES = LD.prepare(db, sales)[0]
    day0, end = min(c["t"] for c in SALES), max(c["t"] for c in SALES)
    CUTS = [day0 + (LD.FIRST + LD.STEP * i) * LD.H for i in range(int((end - day0) / (LD.STEP * LD.H)) + 1) if day0 + (LD.FIRST + LD.STEP * i) * LD.H < end]
    seen = collections.Counter()
    for c in SALES:
        k = (c["item"], json.dumps(c["final"], sort_keys=True), c["L"])
        c["nid"] = seen[k]
        seen[k] += 1
    p0 = walk({})
    rows = [c for c in SALES if c["id"] in F and c["t"] >= CUTS[0] and np.isfinite(p0.get(c["id"], np.nan))]
    IDS = [c["id"] for c in rows]
    Y, W = np.array([math.log10(c["price"]) for c in rows]), np.array([c["price"] for c in rows], float)
    FO, LO, HI = (np.array([F[i][j] for i in IDS]) for j in range(3))
    NID, ITEM, TYPE = np.array([c["nid"] for c in rows]), np.array([c["item"] for c in rows]), np.array([c["type"] for c in rows])
    mesos = collections.Counter()
    for c in rows:
        mesos[c["item"]] += c["price"]
    half = {it: i % 2 for i, (it, _) in enumerate(mesos.most_common())}
    A = np.array([half[i] == 0 for i in ITEM])
    SETS = {"all": np.ones(len(rows), bool), "A": A, "B": ~A}
    if since:
        T = np.array([c["t"] for c in rows])
        SETS["after"] = T > datetime.datetime.fromisoformat(since).timestamp() * 1000
        SETS["before"] = ~SETS["after"]


def walk(P):
    """{id: ln price} at the setting P (the other knobs at the module's values)."""
    P = dict(P)
    if "PLAIN" in P:
        v = round(P.pop("PLAIN"), 2)
        P["PLAIN_OF"] = {ty: v for ty in {c["type"] for c in SALES}}
    assert all(k in DEFAULTS for k in P), [k for k in P if k not in DEFAULTS]
    for k, v in {**DEFAULTS, **P}.items():
        setattr(LD, k, v)
    LD._M.clear()
    for c in SALES:
        c["_s"] = {}
    return LD.walk(SALES, CUTS)[0]


def errs(P):
    """|log10 miss| of every scored sale at the setting P."""
    pred = walk(P)
    p = np.array([pred[i] for i in IDS]) / L10
    return np.abs(Y - np.where(LO > HI, p, np.clip(p, LO, HI)))


def pw(e, m):
    return 10 ** (np.sum(W[m] * e[m]) / W[m].sum()) - 1


def scores(P):
    e = errs(P)
    return {**{n: pw(e, m) for n, m in SETS.items()}, **{n + "_new": pw(e, m & (NID == 0)) for n, m in SETS.items()}}


def fmt(s):
    return "  ".join(f"{n} {s[n]:.2%} / {s[n + '_new']:.2%}" for n in SETS)


def target(s, h):
    return 0.5 * (s[h] + s[h + "_new"])


def scan(pool):
    jobs = [("now", "", {})] + [(k, v, {k: v}) for k, vs in list((k, s[3]) for k, s in KNOBS.items()) + list(ONLY_SCAN.items()) for v in vs]
    res = pool.map(scores, [j[2] for j in jobs], chunksize=1)
    print("every sale / never sold before, per set:", fmt(res[0]))
    for (k, v, _), s in zip(jobs[1:], res[1:]):
        print(f"{k:13s}{v:7}  " + "  ".join(f"{n} {(s[n] - res[0][n]) * 100:+.2f} / {(s[n + '_new'] - res[0][n + '_new']) * 100:+.2f}" for n in SETS))


def _type_sums(s):
    e = errs({} if s is None else {"PLAIN": s})
    return {ty: [float(np.sum((W * e)[(TYPE == ty) & m])) for m in (SETS["A"], SETS["B"])] for ty in set(TYPE)}


def plain(pool):
    grid = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    res = pool.map(_type_sums, [None] + grid, chunksize=1)
    now, R, types = res[0], res[1:], sorted(set(TYPE), key=lambda t: -W[TYPE == t].sum())
    best = [{ty: int(np.argmin([r[ty][h] for r in R])) for ty in types} for h in (0, 1)]
    wt = [W[SETS["A"]].sum(), W[SETS["B"]].sum()]
    tot = lambda pick, h: 10 ** (sum(R[pick[ty]][ty][h] if pick else now[ty][h] for ty in types) / wt[h]) - 1   # noqa: E731
    for ty in types:
        print(f"{ty:24s} {W[TYPE == ty].sum() / W.sum():5.1%} of mesos  best share on A {grid[best[0][ty]]:.1f}, on B {grid[best[1][ty]]:.1f}")
    print(f"now:              A {tot(None, 0):.2%}  B {tot(None, 1):.2%}")
    print(f"the best on A:    A {tot(best[0], 0):.2%}  B {tot(best[0], 1):.2%}")
    print(f"the best on B:    A {tot(best[1], 0):.2%}  B {tot(best[1], 1):.2%}")


def _decode(x):
    return {n: float(10 ** v if KNOBS[n][2] else v) for n, v in zip(KNOBS, x)}


def _objective(x):
    s = scores(_decode(x))
    with open(f"ladder_search_{HALF}.jsonl", "a") as fh:
        fh.write(json.dumps({"setting": _decode(x), "scores": s}) + "\n")
    return target(s, HALF)


def search(pool):
    from scipy.optimize import differential_evolution
    tr = lambda n, v: math.log10(v) if KNOBS[n][2] else v   # noqa: E731
    now = {n: (0.5 if n == "PLAIN" else getattr(LD, n)) for n in KNOBS}
    r = differential_evolution(_objective, [(tr(n, s[0]), tr(n, s[1])) for n, s in KNOBS.items()], x0=[tr(n, v) for n, v in now.items()],
                               maxiter=GENS, popsize=3, tol=0, seed=7, polish=False, updating="deferred", workers=pool.map)
    runs = [json.loads(x) for x in open(f"ladder_search_{HALF}.jsonl")][-r.nfev:]
    start = min(runs, key=lambda q: sum((q["setting"][n] - now[n]) ** 2 for n in KNOBS))["scores"]
    best = min(runs, key=lambda q: target(q["scores"], HALF))
    print(r.nfev, "runs. The best on", HALF, json.dumps({k: round(v, 2) for k, v in best["setting"].items()}))
    print("start:", fmt(start))
    print("best: ", fmt(best["scores"]))


def _boot(e1, e0, m):
    u, inv = np.unique(ITEM[m], return_inverse=True)
    w, s1, s0 = np.bincount(inv, W[m]), np.bincount(inv, (W * e1)[m]), np.bincount(inv, (W * e0)[m])
    i = np.random.default_rng(1).integers(0, len(u), (1000, len(u)))
    d = 10 ** (s1[i].sum(1) / w[i].sum(1)) - 10 ** (s0[i].sum(1) / w[i].sum(1))
    return f"{(10 ** (s1.sum() / w.sum()) - 10 ** (s0.sum() / w.sum())) * 100:+.2f} [{np.quantile(d, 0.05) * 100:+.2f}, {np.quantile(d, 0.95) * 100:+.2f}]"


def check(pool, settings):
    E = [np.abs(Y - FO)] + pool.map(errs, [json.loads(x.split("=", 1)[1]) for x in settings], chunksize=1)
    sets = [(n + ", " + k, SETS[n] & m) for n in ("after", "before") for k, m in (("every sale", SETS["all"]), ("never sold", NID == 0))]
    print(f"{int(SETS['after'].sum())} sales after, {int(SETS['before'].sum())} before; price-weighted miss, then the difference to '{settings[0].split('=')[0]}' in points with its 90% interval")
    for name, e in zip(["formula"] + [x.split("=", 1)[0] for x in settings], E):
        print(f"{name:16s} " + " | ".join(f"{n} {pw(e, m):.2%}" + ("" if e is E[1] else f" {_boot(e, E[1], m)}") for n, m in sets))


if __name__ == "__main__":
    db_path, mode, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    setup(db_path, rest[0] if mode == "check" else None)
    HALF, GENS = (rest[0] if mode == "search" else None), (int(rest[2]) if mode == "search" and len(rest) > 2 else 12)
    with mp.get_context("fork").Pool(int(rest[1]) if mode == "search" and len(rest) > 1 else 8) as pool:
        {"scan": scan, "plain": plain, "search": search, "check": lambda p: check(p, rest[1:])}[mode](pool)
