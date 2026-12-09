"""The quote premium again (owner, 2026-12-09: "check again what the best quote adjustment premium is. based on all data
for all categories. as well as is it different for items with higher vs lower fair?").

On research/four_metrics/fair_table.py's rows (every sale with the four numbers as they stood before it), the live
formula fair = S^w x (Q / p)^(1 - w), w = Ns / (Ns + 0.1 Nq) (fair_formula, c = 0.1), only sales with a quote median
(the premium changes nothing else). Two views, per kind and per price band (the going price before the sale: S, or
Q / 1.1 when no sales yet):
  ratio   the mesos-weighted median of Q over the sale price: the premium as first measured
  best p  the p that makes the fair miss the sale least (mesos-weighted mean |log(price / fair)|, at the going price as
          fair_fit.py weighs it), with the miss at the live premium, at the best p, the 95th pct and the bias
Stability: the best p fitted on the first half of the days, judged on the second half.

    REPO=<a checkout of main> .venv/bin/python research/premium/premium.py <fm folder> [traded]
"""
import os
import sqlite3
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.environ.get("REPO", HERE)   # (the code: main's fair_formula, c = 0.1; this checkout may be older)
sys.path.insert(0, ROOT)
import fair_formula as F  # noqa: E402

KINDS = ("other stackable", "scroll", "NX", "equipment")
LIVE = (F.PREMIUM["stackable"], F.PREMIUM["scroll"], F.PREMIUM["NX"], F.PREMIUM["equipment"])
BANDS = ((0, 10_000, "under 10k"), (10_000, 100_000, "10k-100k"), (100_000, 1_000_000, "100k-1M"), (1_000_000, 1e18, "1M+"))
GRID = np.round(np.arange(0.95, 1.3001, 0.005), 3)


def load(folder, traded):
    parts = [np.load(os.path.join(folder, f"fair_{n}.npz")) for n in ("items", "equip")]
    d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0].files}
    for k in ("lp", "S", "Q", "Ns", "Nq", "m", "t"):
        d[k] = d[k].astype(np.float64)
    d["m"] = np.where(d["ks"] >= 1, d["m"] / 10 ** d["lp"] * 10 ** np.nan_to_num(d["S"]), d["m"])   # (fair_fit.load)
    keep = ~np.isnan(d["Q"])
    if traded:
        import trade_items
        db = sqlite3.connect(f"file:{os.path.join(HERE, 'central', 'central.db')}?mode=ro", uri=True)
        ids = np.array(sorted(trade_items.buy_ids(db)), dtype=np.int64)
        keep &= (d["kind"] == 3) | np.isin(d["item"], ids)
    d = {k: v[keep] for k, v in d.items()}
    level = np.where(np.isnan(d["S"]), d["Q"] - np.log10(1.1), d["S"])
    d["band"] = np.searchsorted([np.log10(b[1]) for b in BANDS[:-1]], level, side="right")
    return d


def wq(x, w, q):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return float(x[o][min(len(x) - 1, np.searchsorted(c, q * c[-1]))])


def fair(d, i, p):
    q = d["Q"][i] - np.log10(p)
    s, ns, nq = d["S"][i], d["Ns"][i], d["Nq"][i]
    w = np.where(np.isnan(s), 0.0, ns / np.maximum(ns + F.Q_SAY * nq, 1e-12))
    return np.where(np.isnan(s), q, w * np.nan_to_num(s) + (1 - w) * q)


def misses(d, i):
    """{p: (mean miss, bias)} over GRID for these rows (log10 units)."""
    m = d["m"][i]
    out = {}
    for p in GRID:
        e = d["lp"][i] - fair(d, i, p)
        out[p] = ((np.abs(e) * m).sum() / m.sum(), (e * m).sum() / m.sum())
    return out


def tail(d, i, p):
    """The 95th percentile miss at premium p (the spikes the mean can hide)."""
    return wq(np.abs(d["lp"][i] - fair(d, i, p)), d["m"][i], .95)


pc = lambda x: 100 * (10 ** x - 1)   # noqa: E731


def cell(d, sel, live, label):
    i = np.flatnonzero(sel)
    if len(i) < 200:
        return
    ratio = 10 ** wq(d["Q"][i] - d["lp"][i], d["m"][i], .5)
    ms = misses(d, i)
    best = min(ms, key=lambda p: ms[p][0])
    lv = min(GRID, key=lambda p: abs(p - live))
    days = np.floor(d["t"][i])
    half = days < np.median(days)
    h1, h2 = i[half], i[~half]
    stab = "-"
    if len(h1) > 100 and len(h2) > 100:
        m1, m2 = misses(d, h1), misses(d, h2)
        b1 = min(m1, key=lambda p: m1[p][0])
        stab = f"x{b1:.3f}: 2nd half {pc(m2[b1][0]):.2f}% vs live {pc(m2[lv][0]):.2f}%"
    share_q = 1 - (d["Ns"][i] / np.maximum(d["Ns"][i] + F.Q_SAY * d["Nq"][i], 1e-12) * ~np.isnan(d["S"][i])).mean()
    print(f"{label:<22} {len(i):>9,} {d['m'][i].sum() / 1e9:>6.1f}B {share_q:>5.0%}  x{ratio:.3f}   x{live:.3f} {pc(ms[lv][0]):6.2f}% "
          f"{pc(tail(d, i, lv)):6.1f}% {pc(ms[lv][1]):+6.2f}%   x{best:.3f} {pc(ms[best][0]):6.2f}% {pc(tail(d, i, best)):6.1f}% "
          f"{pc(ms[best][1]):+6.2f}%   {stab}", flush=True)


def main(folder, traded=False):
    d = load(folder, traded)
    span = (d["t"].min(), d["t"].max())
    print(f"sales with a quote median: {len(d['t']):,} ({'traded items and equipment' if traded else 'every item'}), julian days "
          f"{span[0]:.2f}-{span[1]:.2f}; weight: the sale's mesos at the going price; c = {F.Q_SAY}")
    print(f"{'kind / price band':<22} {'sales':>9} {'mesos':>7} {'quote':>5}  {'Q/sale':>7}   {'live p, miss, 95th, bias':<29}   "
          f"{'best p, miss, 95th, bias':<29}   best p on the 1st half: the 2nd half's miss vs live")
    for k, name in enumerate(KINDS):
        cell(d, d["kind"] == k, LIVE[k], name)
        for b, (_, _, bn) in enumerate(BANDS):
            cell(d, (d["kind"] == k) & (d["band"] == b), LIVE[k], f"  {bn}")
    for b, (_, _, bn) in enumerate(BANDS):
        sel = d["band"] == b
        i = np.flatnonzero(sel)
        print(f"all kinds, {bn}: Q/sale x{10 ** wq(d['Q'][i] - d['lp'][i], d['m'][i], .5):.3f} ({len(i):,} sales)")


if __name__ == "__main__":
    main(sys.argv[1], len(sys.argv) > 2 and sys.argv[2] == "traded")
