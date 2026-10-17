"""Compare fair_simple variants on predicting the next sale of stat scrolls and NX (owner, 2026-10-16: "i think fair
pricing runs high across all nx and scroll items ... S^0.75 x A^0.25 OR A as 15th percentile of quotes with
S^0.65 x A^0.35 ... check leads to more accurate predictions of the next 1 sale price"). For each variant, fair at
every sale (causal, t - 1 s, trend smoothing as live) against the sale, log10 error e = log10(sale) - log10(fair)
(negative = fair ABOVE the sale): bias (median, mean), mean and median absolute error, by group and by time half; the
paired difference in absolute error vs the live variant with a 90% interval from an item-level bootstrap. Fat-finger
sales and items with under MIN_BEFORE earlier sales not scored. Read-only on central/research.db (harness events).

    .venv-research/Scripts/python.exe research/scrolls/wf_fairvariants.py [--grid | --ext]
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import wf_fairbias as B  # noqa: E402  (its imports set up the paths)
FS, fair_v3, load_events = B.FS, B.fair_v3, B.load_events

VARIANTS = {   # name: (ASK_W, ASK_Q)
    'old live: S^0.6 A^0.4, A p20': (0.40, 0.20),
    'S^0.75 A^0.25, A p20': (0.25, 0.20),
    'S^0.65 A^0.35, A p15': (0.35, 0.15),
}
if '--grid' in sys.argv:   # (owner, 2026-10-16: "more combinations of each S vs A ratio and 20th, 15th, 10th percentile")
    VARIANTS = {'old live: S^0.6 A^0.4, A p20': (0.40, 0.20)}
    for _q in (0.20, 0.15, 0.10):
        for _w in (0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55):
            VARIANTS.setdefault(f'S^{1 - _w:.2f} A^{_w:.2f}, A p{round(_q * 100)}', (_w, _q))
if '--ext' in sys.argv:    # (the grid's best was at its edge, ask weight 0.55 at p10: past it)
    VARIANTS = {'old live: S^0.6 A^0.4, A p20': (0.40, 0.20)}
    for _w, _q in ((0.55, 0.10), (0.60, 0.10), (0.65, 0.10), (0.70, 0.10), (0.80, 0.10),
                   (0.40, 0.05), (0.50, 0.05), (0.60, 0.05)):
        VARIANTS[f'S^{1 - _w:.2f} A^{_w:.2f}, A p{round(_q * 100)}'] = (_w, _q)
MIN_BEFORE = 10
BOOT = 500


def fairs(ev, groups):
    FS.BETA_ORIG = None   # (wf_fairbias.table computes S/A only when beta == BETA_ORIG: not needed here)
    w0, q0 = FS.ASK_W, FS.ASK_Q
    cols = {}
    base = None
    try:
        for name, (w, q) in VARIANTS.items():
            FS.ASK_W, FS.ASK_Q = w, q
            d = B.table(ev, groups, FS.BETA)
            if base is None:
                base = d[['key', 'grp', 'name', 't', 'lp', 'mesos', 'ff', 'n_before']].copy()
            cols[name] = d.fair.values
    finally:
        FS.ASK_W, FS.ASK_Q = w0, q0
    for name, v in cols.items():
        base[name] = v
    return base


def stats(e, mesos):
    return {'n': len(e), 'bias_med%': B.pct(np.median(e)), 'bias_mean%': B.pct(e.mean()),
            'MAE%': B.pct(np.abs(e).mean()), 'medAE%': B.pct(np.median(np.abs(e))),
            'MAE_mesos_w%': B.pct(np.sum(np.abs(e) * mesos) / np.sum(mesos)),
            'fair_above_sale': float(np.mean(e < 0))}


def boot_diff(x, live, name, rng):
    """90% interval of mean |e_variant| - mean |e_live| (log10 points as %), resampling items."""
    d = (np.abs(x.lp - x[name]) - np.abs(x.lp - x[live])).values
    keys = x.key.values
    uk, inv = np.unique(keys, return_inverse=True)
    s = np.bincount(inv, weights=d)
    c = np.bincount(inv)
    out = []
    for _ in range(BOOT):
        pick = rng.integers(0, len(uk), len(uk))
        out.append(s[pick].sum() / c[pick].sum())
    return B.pct(d.mean()), B.pct(np.quantile(out, 0.05)), B.pct(np.quantile(out, 0.95))


def run():
    ev = fair_v3.item_events(load_events(index=False))
    groups = FS.traded_groups()
    d = fairs(ev, groups)
    names = list(VARIANTS)
    live = names[0]
    ok = (d.n_before >= MIN_BEFORE) & ~d.ff.astype(bool)
    for n in names:
        ok &= np.isfinite(d[n])
    d = d[ok].copy()
    mid = d.t.median()
    rng = np.random.default_rng(0)
    rows, diffs = [], []
    for g in (FS.SCROLLS, FS.NX):
        x = d[d.grp == g]
        for half, h in (('all', x), ('1st half', x[x.t < mid]), ('2nd half', x[x.t >= mid])):
            for n in names:
                rows.append({'group': g, 'period': half, 'variant': n, **stats((h.lp - h[n]).values, h.mesos.values)})
        for n in names[1:]:
            m, lo, hi = boot_diff(x, live, n, rng)
            diffs.append({'group': g, 'variant': n, 'MAE change vs live %': m, '90% lo': lo, '90% hi': hi,
                          'items': x.key.nunique()})
    first, last = d.t.min(), d.t.max()
    return pd.DataFrame(rows), pd.DataFrame(diffs), (first, last)


if __name__ == '__main__':
    pd.set_option('display.width', 250)
    pd.set_option('display.max_columns', 30)
    rows, diffs, (a, b) = run()
    print(f'sales scored from jd {a:.3f} to {b:.3f} ({b - a:.1f} days)')
    print(rows.round(3).to_string(index=False))
    print()
    print(diffs.round(3).to_string(index=False))
