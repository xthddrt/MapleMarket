"""Backtest inputs (owner, 2026-10-16: the buy factor by exact fair and mesos, the sell factor, and the scraper/shop
split): every recorded sale of a traded stat scroll or NX item (sold, partial and sold on first sight alike) with the
live fair (fair_simple, causal: 1 s before the sale), and each item's fair on an hourly grid. Read-only on
central/research.db (harness events). Writes research/optimize/bt_inputs.pkl.

    .venv-research/Scripts/python.exe research/optimize/bt_prep.py
"""
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.path.join(HERE, '..', 'fairprice')
for p in (os.path.join(FP, 'harness'), FP):
    sys.path.insert(0, p)
import fair_simple as FS  # noqa: E402
import fair_v3  # noqa: E402
from data import load_events, ONE_SECOND  # noqa: E402

OUT = os.path.join(HERE, 'bt_inputs.pkl')


def main():
    ev = fair_v3.item_events(load_events(index=False))
    groups = FS.traded_groups()
    m = FS.FairModel(groups, None).prepare(ev)
    names = ev.keys.set_index('key').item_name.to_dict()
    rows, hours = [], None
    sts = {}
    for key, g in groups.items():
        st = m._state(key)
        if st is None:
            continue
        sts[key] = st
        a = ev.sales_arrays(key)
        t = st['ts'] - ONE_SECOND
        rows.append(pd.DataFrame({'key': key, 'kind': 'scroll' if g == FS.SCROLLS else 'nx', 'name': names.get(key),
                                  't': st['ts'], 'price': 10 ** st['lp'], 'units': st['u'], 'ff': a['fat_finger'],
                                  'skind': a['kind'], 't_after': a['t_after'].astype(float),
                                  'fair': 10 ** m._smoothed(st, t)}))
    s = pd.concat(rows, ignore_index=True)
    s = s[~s.ff.astype(bool) & np.isfinite(s.fair) & (s.units > 0)].drop(columns='ff')
    t0, t1 = np.floor(s.t.min() * 24) / 24, np.ceil(s.t.max() * 24) / 24
    hours = np.arange(t0, t1 + 1e-9, 1 / 24)
    grid = {}
    for key, st in sts.items():
        f = 10 ** m._smoothed(st, hours)
        grid[key] = f.astype(float)
    s['h'] = np.floor((s.t - t0) * 24).astype(int)
    with open(OUT, 'wb') as fh:
        pickle.dump({'sales': s.reset_index(drop=True), 'hours': hours, 'fair_grid': grid,
                     'kind': {k: ('scroll' if g == FS.SCROLLS else 'nx') for k, g in groups.items()}}, fh)
    print(f'{len(s):,} sales, {s.key.nunique()} items, {len(hours)} hours ({(t1 - t0):.1f} days) -> {OUT}')
    print(s.groupby('kind').agg(sales=('units', 'size'), units=('units', 'sum'),
                                med_ratio=('price', lambda x: np.median(x / s.loc[x.index, 'fair']))))


if __name__ == '__main__':
    main()
