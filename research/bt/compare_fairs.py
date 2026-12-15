"""The blended fair from two or more per-sale tables (research/bt/fair_rows.py, built with different settings), each
sale against the fair just before it (owner, 2026-12-14: "backtest the blended fair for all items we trade across all
history with current blend vs what i just proposed").

fair = S^w x (Q / premium)^(1 - w), w = Ns / (Ns + Nq / 10) (fair_formula.fair, every kind; the live premiums); one side
only: that one. Items we trade (research/premium/c_grid.traded). Miss = |log(price / fair)| as a %, weighted by the
sale's mesos at the going price (the FIRST table's S, the same weights for every table: premium.load's way).

    .venv/bin/python research/bt/compare_fairs.py <label>=<fm folder> <label>=<fm folder> ...
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "premium"))
import c_grid  # noqa: E402
import premium as P  # noqa: E402

C = 10.0


def table(folder):
    parts = [np.load(os.path.join(folder, f"fair_{n}.npz")) for n in ("items", "equip")]
    d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0].files}
    for k in ("lp", "S", "Q", "Ns", "Nq", "m"):
        d[k] = d[k].astype(np.float64)
    return d


def blend(d):
    s, q = d["S"], d["Q"] - np.log10(np.array(P.LIVE)[d["kind"]])
    w = np.where(np.isnan(s), 0.0, np.where(np.isnan(q), 1.0, d["Ns"] / np.maximum(d["Ns"] + d["Nq"] / C, 1e-12)))
    return w * np.nan_to_num(s) + (1 - w) * np.nan_to_num(q)


def score(e, m):
    a = np.abs(e)
    return (P.pc((a * m).sum() / m.sum()), P.pc(P.wq(a, m, .5)), P.pc(P.wq(a, m, .95)), P.pc((e * m).sum() / m.sum()))


def main(args):
    tabs = [(lab, table(f)) for lab, f in (a.split("=", 1) for a in args)]
    d0 = tabs[0][1]
    for lab, d in tabs[1:]:
        assert np.array_equal(d["g"], d0["g"]) and np.array_equal(d["t"], d0["t"]), f"{lab}: other sales"
    keep = c_grid.traded(d0) & ~(np.isnan(d0["S"]) & np.isnan(d0["Q"]))
    m = np.where(np.isnan(d0["S"]), d0["m"], d0["m"] / 10 ** d0["lp"] * 10 ** np.nan_to_num(d0["S"]))[keep]
    err = {lab: (d["lp"] - blend(d))[keep] for lab, d in tabs}
    kind, ns = d0["kind"][keep], d0["Ns"][keep]
    print(f"sales of traded items with a fair before them: {keep.sum():,}, mesos {m.sum() / 1e9:.1f}B; julian days "
          f"{d0['t'].min():.2f}-{d0['t'].max():.2f}")
    print(f"{'':24} {'sales':>9} {'mesos':>6} | " + " | ".join(f"{lab:^29}" for lab, _ in tabs))
    print(f"{'':24} {'':>9} {'':>6} | " + " | ".join(f"{'mean':>6} {'median':>6} {'p95':>6} {'bias':>7}" for _ in tabs))
    groups = [("all", np.ones(len(m), bool))] + [(n, kind == k) for k, n in enumerate(P.KINDS)]
    groups += [(f"sales N {a:g}-{b:g}", (ns >= a) & (ns < b)) for a, b in ((0, 3), (3, 10), (10, 30), (30, 1e12))]
    for name, sel in groups:
        if sel.sum() < 100:
            continue
        cells = [score(err[lab][sel], m[sel]) for lab, _ in tabs]
        print(f"{name:24} {sel.sum():>9,} {m[sel].sum() / m.sum():>6.1%} | "
              + " | ".join(f"{a:6.2f} {b:6.2f} {c:6.1f} {e:+7.2f}" for a, b, c, e in cells))


if __name__ == "__main__":
    main(sys.argv[1:])
