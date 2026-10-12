"""Fit fair_simple's ask weight (ASK_W) on stat scrolls and NX only (owner, 2026-10-12: "our fair is too high ... fit
it to those data ... weigh more to sales than ask"). For each ASK_W, fair at every sale (causal, t - 1 s, as the
harness scores, trend smoothing as live) against the sale: bias (median and mean of log10(sale/fair), as %; negative =
fair ABOVE the sale) for all sales (each counted once) and by kind (watched = sold/partial; already-sold rows: shop seen
before / first visit), and the median absolute error. Read-only on central/research.db (harness events).

    .venv-research/Scripts/python.exe research/scrolls/wf_askweight.py
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import wf_fairbias as B  # noqa: E402  (its imports set up the paths)
FS, fair_v3, load_events = B.FS, B.fair_v3, B.load_events

WEIGHTS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6)


def run():
    ev = fair_v3.item_events(load_events(index=False))
    groups = FS.traded_groups()
    FS.BETA_ORIG = None   # (wf_fairbias.table computes S/A only when beta == BETA_ORIG: not needed here)
    w0 = FS.ASK_W
    out = []
    for w in WEIGHTS:
        FS.ASK_W = w
        d = B.table(ev, groups, FS.BETA)
        d = d[(d.n_before >= 10) & np.isfinite(d.fair)]
        d['cls'] = np.where(d.kind.isin(['sold', 'partial']), 'watched',
                            np.where(np.isfinite(d.t_after), 'already sold, seen before', 'already sold, first visit'))
        for g in (FS.SCROLLS, FS.NX):
            x = d[d.grp == g]
            e = (x.lp - x.fair).values
            row = {'group': g, 'ask_w': w, 'n': len(x), 'all_median%': B.pct(np.median(e)), 'all_mean%': B.pct(e.mean()),
                   'medAE%': B.pct(np.median(np.abs(e)))}
            for c, s in x.groupby('cls'):
                row[f'{c}%'] = B.pct(np.median((s.lp - s.fair).values))
            row['at_or_above_0.94'] = float(np.mean(e >= np.log10(0.94)))
            out.append(row)
    FS.ASK_W = w0
    return pd.DataFrame(out)


if __name__ == '__main__':
    pd.set_option('display.width', 220)
    print(run().round(3).to_string(index=False))
