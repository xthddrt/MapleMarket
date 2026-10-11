"""Example paths for FAIR_V2.md: sale prints, quotes, B2 (current spec, jumpy) and fair_v2 with +-1 sigma.
    $PY plot_examples.py        -> plots/<name>.png"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.dates as mdates  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fair_v2 import FairModel, T_END, T_CUTOFF  # noqa: E402
sys.path.insert(0, os.path.join(HERE, 'harness'))
from baselines import B2SpecBlend  # noqa: E402

ITEMS = [('4010001', 'ore_iron_ore'), ('5680001', 'nx_selective_5slot_coupon'),
         ('2040001', 'scroll_hat_accuracy_intermediate'), ('1082000|0', 'equip_work_gloves_bucket0')]
INK, INK2, MUTED, GRID = '#0b0b0b', '#52514e', '#a3a29c', '#e6e5e0'
BLUE, ORANGE, SURF = '#2a78d6', '#eb6834', '#fcfcfb'
T0 = T_END - 1.25


def jd2dt(t):
    return pd.to_datetime((np.asarray(t) - 2440587.5) * 86400, unit='s')


def main():
    m = FairModel.from_db()
    ev = m.events
    b2 = B2SpecBlend().prepare(ev)
    out = []
    for key, fname in ITEMS:
        name = ev.info(key).item_name + (f'  (stat bucket {key.split("|")[1]})' if '|' in key else '')
        P = m.path(key, t0=T0, t1=T_END)
        grid = np.arange(T0, T_END, 5 / 1440)
        fb, _ = b2.predict(key, grid)
        s = ev.sales_of(key)
        s = s[(s.t_known >= T0) & ~s.fat_finger]
        q = ev.quotes_of(key)
        q = q[q.t >= T0]
        fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)
        fig.patch.set_facecolor(SURF)
        ax.set_facecolor(SURF)
        ax.axvspan(jd2dt(T_CUTOFF), jd2dt(T_END), color='#f1f0ec', zorder=0, lw=0)
        ax.scatter(jd2dt(q.t), 10 ** q.lp, s=4, color=MUTED, alpha=0.35, lw=0, zorder=1, label='quote readings (asks)')
        sofs = s[s.seen == 0]
        seen = s[s.seen == 1]
        ax.scatter(jd2dt(sofs.t_known), 10 ** sofs.lp, s=14, facecolor='none', edgecolor=INK2, lw=0.8, zorder=3,
                   label='sales, sold on first sight')
        ax.scatter(jd2dt(seen.t_known), 10 ** seen.lp, s=14, color=INK, lw=0, zorder=3, label='sales, seen happening')
        ax.step(jd2dt(grid), 10 ** fb, where='post', color=ORANGE, lw=1.3, zorder=4, label='B2 current spec (jumpy)')
        tt = jd2dt(P.t)
        lo, hi = 10 ** (P.fair_log10 - P.sigma_log10), 10 ** (P.fair_log10 + P.sigma_log10)
        ax.fill_between(tt, lo, hi, color=BLUE, alpha=0.14, lw=0, zorder=2, label='fair_v2 +-1 sigma')
        ax.plot(tt, 10 ** P.fair_log10, color=BLUE, lw=2.0, zorder=5, label='fair_v2')
        ax.set_yscale('log')
        ys = np.r_[s.lp.values, P.fair_log10.values]
        if len(ys):
            ax.set_ylim(10 ** (np.nanquantile(ys, 0.01) - 0.35), 10 ** (np.nanquantile(ys, 0.99) + 0.35))
        ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'{v:,.0f}'))
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M'))
        ax.grid(True, color=GRID, lw=0.6, zorder=0)
        for sp in ('top', 'right'):
            ax.spines[sp].set_visible(False)
        for sp in ('left', 'bottom'):
            ax.spines[sp].set_color(MUTED)
        ax.tick_params(colors=INK2, labelsize=8)
        ax.set_ylabel('mesos per item (log scale)', color=INK2, fontsize=9)
        ax.set_xlabel('UTC (shaded: test window, last 12 h)', color=INK2, fontsize=9)
        ax.set_title(f'{name}  [{key}, {ev.info(key).segment}]', loc='left', color=INK, fontsize=11)
        ax.legend(loc='upper left', fontsize=7.5, frameon=False, ncol=3, labelcolor=INK2)
        fig.tight_layout()
        path = os.path.join(HERE, 'plots', f'{fname}.png')
        fig.savefig(path, facecolor=SURF)
        plt.close(fig)
        out.append(path)
        print(path)
    return out


if __name__ == '__main__':
    main()
