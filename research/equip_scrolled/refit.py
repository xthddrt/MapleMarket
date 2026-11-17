"""Refit the website model's three numbers (r, lam, n0) on all the data there is (owner, 2026-11-17: "remodel pricing
formula with all the data"): model.run's exact rules on every equipment sale, the same grid as fundamental.py, each
choice checked on held-out items (5-fold) and on the later half (report.check). Prints the segment table at the
kept numbers and at the best.

    python research/equip_scrolled/refit.py [central/central.db]
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cells  # noqa: E402
import data  # noqa: E402
import fundamental as fu  # noqa: E402
import model  # noqa: E402
from build import ROOT  # noqa: E402
from report import check, mix  # noqa: E402


def main(db_path):
    D = cells.load(data.build(db_path, []), db_path)
    items = np.unique(D.items)   # the folds by item, as report.setup (without its slow ov.py formula)
    fold = dict(zip(items, np.random.default_rng(0).permutation(len(items)) % 5))
    D.fold = np.array([fold[i] for i in D.items])
    stats = np.array([r["k"] is not None for r in D.rows])
    print(f"{D.n} equipment sales, {len(set(D.items))} items, {(D.t.max() - D.t.min()) / (24 * cells.H):.1f} days end to end; "
          f"{stats.sum()} with full stats (the last {(D.t.max() - D.t[stats].min()) / (24 * cells.H):.1f} days)")
    (S, ns), (A, na) = D.sales_comp(seller=False, serial=False), D.ask_comp(10, seller=False)
    A = np.where(na >= model.MIN_ASKS, A, np.nan)
    L = mix(D, [(S, ns), (A, 2.0)])
    X = fu.Prep(D, L=L, min_floor=model.MIN_FLOOR_SALES)
    grid = {}
    for r in fu.GRID_R:
        for lam in fu.GRID_LAM:
            F = X.formula(r, lam)
            for n0 in fu.GRID_N0:
                grid[(r, lam, n0)] = X.price(F, n0, clip="gap", L=L)[0]
    for n0 in fu.GRID_N0:
        print(f"  n0 {n0}:   lam " + "".join(f"{lam:7.1f}" for lam in fu.GRID_LAM))
        for r in fu.GRID_R:
            print(f"    r {r}      " + "".join(f"{D.score(grid[(r, lam, n0)])[1]:6.1f}%" for lam in fu.GRID_LAM))
    best = check(D, "r, lam, n0", {k: v for k, v in grid.items()})
    gap = ~np.isfinite(L)
    check(D, "r, lam, n0, the gaps", {k: v for k, v in grid.items()}, gap)
    kept = (fu.R, fu.LAM, fu.N0)
    D.table(f"KEPT r {kept[0]} lam {kept[1]} n0 {kept[2]}", grid[kept])
    if best != kept:
        D.table(f"BEST r {best[0]} lam {best[1]} n0 {best[2]}", grid[best])
    late = D.t >= np.median(D.t)
    for name, k in (("kept", kept), ("best", best)):
        print(D.line(f"the later half, {name}", grid[k], late))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "central", "central.db"))
