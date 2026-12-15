"""The quotes' say C and the premiums together (owner, 2026-12-14: "what is the most optimal C for fair price accuracy
meso weighted across all items we trade since the beginning of the database ... check if [the premium] fluctuate with
the C value").

Live's fair (fair_formula.fair): log fair = w log S + (1 - w) log(Q / p), w = Ns / (Ns + Nq / C) (live C = 10, Q_SAY 0.1).
On premium.py's rows (every sale of a traded item or equipment with a quote median before it), for each C the premium
of each kind that misses the sale least is exact: the miss sum m |lp - A - (1 - w)(-log p)| is a weighted |x - z| sum in
x = log p, so its best x is the weighted median of z = (A - lp) / (1 - w), weights m (1 - w).
Miss = mesos-weighted mean |log(price / fair)| as a % (m at the going price). Holdout: C and p fitted on the first half
of the days, scored on the second half against live.

What we trade: the buyer's own list (trade_items.buy_ids, as buyer.traded: on the pulled game_items) and every regular
equipment piece not on equip_excluded.json (equip_feed.excluded), the lists as they are now, over all the days.

    .venv/bin/python tools/market_tape.py pull                       # the sales and quotes (central/tape)
    .venv/bin/python research/bt/fair_rows.py <fm folder>            # a row per sale, the four numbers before it
    .venv/bin/python research/premium/c_grid.py <fm folder> [<until julian day>]
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import premium as P  # noqa: E402

sys.path.insert(0, os.path.join(P.ROOT, "tools"))
import market_tape as T  # noqa: E402

CS = (1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 100, 1e9)


def parts(d, i, c):
    s, ns, nq = d["S"][i], d["Ns"][i], d["Nq"][i]
    w = np.where(np.isnan(s), 0.0, ns / np.maximum(ns + nq / c, 1e-12))
    a = w * np.nan_to_num(s) + (1 - w) * d["Q"][i]        # log fair at p = 1
    return a, 1 - w


def best_p(d, i, c):
    a, b = parts(d, i, c)
    k = b > 1e-9
    x = P.wq((a - d["lp"][i])[k] / b[k], (d["m"][i] * b)[k], .5)
    return 10 ** x


def miss(d, i, c, p):
    a, b = parts(d, i, c)
    e = d["lp"][i] - a + b * np.log10(p)
    m = d["m"][i]
    return (np.abs(e) * m).sum() / m.sum(), (e * m).sum() / m.sum(), P.wq(np.abs(e), m, .95)


def fit(d, rows):
    """{c: ([p per kind], total miss, per-kind misses)} on these rows."""
    out = {}
    for c in CS:
        ps, tot, per = [], 0.0, []
        for k in range(4):
            i = rows[d["kind"][rows] == k]
            p = best_p(d, i, c)
            mk = miss(d, i, c, p)
            ps.append(p), per.append(mk)
            tot += mk[0] * d["m"][i].sum()
        out[c] = (ps, tot / d["m"][rows].sum(), per)
    return out


def total(d, rows, c, ps):
    t = 0.0
    for k in range(4):
        i = rows[d["kind"][rows] == k]
        t += miss(d, i, c, ps[k])[0] * d["m"][i].sum()
    return t / d["m"][rows].sum()


def traded(d):
    """Rows of the items we trade: the buyer's list, and regular equipment not excluded."""
    import equip_feed
    import trade_items
    with T.meta() as db:
        ids = np.array(sorted(trade_items.buy_ids(db)), np.int64)
    out = np.array(sorted(equip_feed.excluded()), np.int64)
    return np.where(d["kind"] == 3, ~np.isin(d["item"], out), np.isin(d["item"], ids))


def main(folder, until=None):
    d = P.load(folder, False)
    keep = traded(d) & (d["t"] <= until if until else True)
    d = {k: v[keep] for k, v in d.items()}
    print(f"days {d['t'].min():.2f}-{d['t'].max():.2f} (julian)")
    rows = np.arange(len(d["t"]))
    pc = P.pc
    print(f"sales with a quote median, traded items + equipment: {len(rows):,}; mesos {d['m'].sum() / 1e9:.1f}B")
    print(f"kind mesos share: " + ", ".join(f"{P.KINDS[k]} {d['m'][d['kind'] == k].sum() / d['m'].sum():.0%}" for k in range(4)))
    r = fit(d, rows)
    print(f"\n{'C':>6} {'miss':>7}  " + "  ".join(f"{n[:10]:>18}" for n in P.KINDS) + "   (each kind: best p, its miss)")
    for c, (ps, tot, per) in r.items():
        lab = "sales" if c > 1e8 else f"{c:g}"
        print(f"{lab:>6} {pc(tot):6.2f}%  " + "  ".join(f"x{p:.3f} {pc(m[0]):6.2f}%   " for p, m in zip(ps, per)))
    live = total(d, rows, 10, P.LIVE)
    print(f"\nlive (C 10, p {', '.join(f'{x:.3f}' for x in P.LIVE)}): miss {pc(live):.2f}%")
    for k in range(4):
        i = rows[d["kind"] == k]
        best = min(CS, key=lambda c: miss(d, i, c, best_p(d, i, c))[0])
        print(f"  {P.KINDS[k]} alone: best C {best:g}")
    # holdout: fit on the first half of the days, score the second half
    days = np.floor(d["t"])
    h1, h2 = rows[days < np.median(days)], rows[days >= np.median(days)]
    r1 = fit(d, h1)
    c1 = min(r1, key=lambda c: r1[c][1])
    print(f"\nholdout: first half's best C {c1:g}, p {', '.join(f'{x:.3f}' for x in r1[c1][0])}; second half miss "
          f"{pc(total(d, h2, c1, r1[c1][0])):.2f}% vs live {pc(total(d, h2, 10, P.LIVE)):.2f}%")
    for c in (5, 10, 20):
        print(f"  C {c}: first half's p, second half miss {pc(total(d, h2, c, r1[c][0])):.2f}%")


def self_check():
    """The closed-form premium beats its neighbours on a toy set."""
    rng = np.random.default_rng(1)
    n = 5000
    d = {"S": rng.normal(5, .1, n), "Ns": rng.uniform(1, 20, n), "Nq": rng.uniform(1, 200, n),
         "Q": rng.normal(5.05, .1, n), "lp": rng.normal(5, .1, n), "m": rng.uniform(1, 10, n)}
    d["S"][:500] = np.nan
    i = np.arange(n)
    p = best_p(d, i, 10)
    assert all(miss(d, i, 10, p)[0] <= miss(d, i, 10, p * f)[0] + 1e-12 for f in (0.99, 0.999, 1.001, 1.01)), p
    print("self check ok, p", round(p, 4))


if __name__ == "__main__":
    self_check() if sys.argv[1] == "--check" else main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else None)
