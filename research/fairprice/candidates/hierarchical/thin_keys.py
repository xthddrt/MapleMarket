"""Supplementary check (reporting only, nothing is tuned here): test-window sales of THIN keys, i.e. keys
with 1-9 non-fat-finger sales known before the sale (the harness scores only keys with >= 10). Compares the
pooled model (hier2 defaults) with the same model without item pooling / hedonic term, without quotes,
and with a simple median of all the key's known sales (B1-like, no pooling).

    $PY thin_keys.py      -> prints a table and writes outputs/thin_keys.csv
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, T_START, T_END, T_CUTOFF, ONE_SECOND  # noqa: E402
from hier2 import Hier2Forecaster  # noqa: E402


def main():
    ev = load_events()
    s = ev.sales[(ev.sales.t_known >= T_START) & (ev.sales.t_known <= T_END) & ~ev.sales.fat_finger].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    thin = s[(s.n_known >= 0) & (s.n_known < 10)].copy()
    models = {'pooled (main)': Hier2Forecaster(),
              'no pooling / hedonic': Hier2Forecaster(pool_items=False, hedonic=False),
              'no quotes': Hier2Forecaster(use_quotes=False)}
    for name, f in models.items():
        f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
        f.prepare(ev)
        col = np.full(len(thin), np.nan)
        for k, idx in thin.groupby('key').indices.items():
            g = thin.iloc[idx]
            col[idx] = f.predict(k, g.t.values)[0]
        thin[name] = col
    # simple median of all known sales of the key (no pooling, no quotes)
    med = np.full(len(thin), np.nan)
    for k, idx in thin.groupby('key').indices.items():
        g = thin.iloc[idx]
        a = ev.sales_arrays(k)
        keep = ~a['fat_finger']
        tk, lp = a['t_known'][keep], a['lp'][keep]
        n = np.searchsorted(tk, g.t.values, side='left')
        med[idx] = [np.median(lp[:m]) if m else np.nan for m in n]
    thin['median of known sales'] = med
    cols = list(models) + ['median of known sales']
    rows = []
    thin['nb'] = pd.cut(thin.n_known, [-1, 0, 4, 9], labels=['0', '1-4', '5-9'])
    for (seg, nb), g in thin.groupby(['segment', 'nb'], observed=True):
        r = {'segment': seg, 'n_known': nb, 'n_sales': len(g)}
        both = g[cols].notna().all(axis=1)
        r['n_all_models'] = int(both.sum())
        for c in cols:
            e = (g.lp - g[c])[both]
            r[f'medAE% {c}'] = round(100 * (10 ** e.abs().median() - 1), 1) if both.any() else np.nan
            r[f'coverage% {c}'] = round(100 * g[c].notna().mean(), 1)
            own = (g.lp - g[c]).dropna()        # on the model's own coverage (keys with no sales yet)
            r[f'medAE_own% {c}'] = round(100 * (10 ** own.abs().median() - 1), 1) if len(own) else np.nan
        rows.append(r)
    for nb, g in thin.groupby('nb', observed=True):
        r = {'segment': 'ALL', 'n_known': nb, 'n_sales': len(g)}
        both = g[cols].notna().all(axis=1)
        r['n_all_models'] = int(both.sum())
        for c in cols:
            e = (g.lp - g[c])[both]
            r[f'medAE% {c}'] = round(100 * (10 ** e.abs().median() - 1), 1) if both.any() else np.nan
            r[f'coverage% {c}'] = round(100 * g[c].notna().mean(), 1)
            own = (g.lp - g[c]).dropna()
            r[f'medAE_own% {c}'] = round(100 * (10 ** own.abs().median() - 1), 1) if len(own) else np.nan
        rows.append(r)
    R = pd.DataFrame(rows)
    os.makedirs(os.path.join(HERE, 'outputs'), exist_ok=True)
    R.to_csv(os.path.join(HERE, 'outputs', 'thin_keys.csv'), index=False)
    pd.set_option('display.width', 250)
    print(R.to_string(index=False))


if __name__ == '__main__':
    main()
