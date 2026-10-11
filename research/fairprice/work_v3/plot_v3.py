"""Plots for FAIR_V3.md: sale prints, fair_v2 and fair_v3 (both on item-keyed events) with their 10-90 %
sale bands (empirical z quantiles), last 30 h, test window shaded.   $PY work_v3/plot_v3.py -> plots_v3/*.png"""
import os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt, matplotlib.dates as mdates, matplotlib.ticker as mt
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import common
from data import T_CUTOFF, T_END
ITEMS = [('5680001', 'nx_selective_5slot_coupon'), ('2040001', 'scroll_hat_accuracy_intermediate'),
         ('1082000', 'equip_work_gloves_all_stats')]
INK, INK2, MUTED, GRID, SURF = '#0b0b0b', '#52514e', '#a3a29c', '#e6e5e0', '#fcfcfb'
BLUE, ORANGE = '#2a78d6', '#eb6834'
T0 = T_END - 1.25
jd = lambda t: pd.to_datetime((np.asarray(t) - 2440587.5) * 86400, unit='s')

def main():
    ev = common.item_ev()
    ms = {}
    for nm in ('fair_v2', 'fair_v3'):
        m = common.make(nm); m.fit(ev.truncate(T_CUTOFF), T_CUTOFF); m.prepare(ev); ms[nm] = m
    out = os.path.join(common.FP, 'plots_v3'); os.makedirs(out, exist_ok=True)
    grid = np.arange(T0, T_END, 5 / 1440)
    for key, fname in ITEMS:
        info = ev.info(key)
        s = ev.sales_of(key); s = s[(s.t_known >= T0) & ~s.fat_finger]
        fig, ax = plt.subplots(figsize=(10, 4.8), dpi=150)
        fig.patch.set_facecolor(SURF); ax.set_facecolor(SURF)
        ax.axvspan(jd(T_CUTOFF), jd(T_END), color='#f1f0ec', zorder=0, lw=0)
        ax.scatter(jd(s[s.seen == 0].t_known), 10 ** s[s.seen == 0].lp, s=13, facecolor='none', edgecolor=INK2, lw=0.7,
                   zorder=3, label='sale, sold on first sight')
        ax.scatter(jd(s[s.seen == 1].t_known), 10 ** s[s.seen == 1].lp, s=13, color=INK, lw=0, zorder=3,
                   label='sale, seen happening')
        for nm, col, ls in (('fair_v2', ORANGE, '--'), ('fair_v3', BLUE, '-')):
            m = ms[nm]
            f, _ = m.predict(key, grid)
            lo, hi = m.band(key, grid, 0.10), m.band(key, grid, 0.90)
            ax.fill_between(jd(grid), 10 ** lo, 10 ** hi, color=col, alpha=0.10, lw=0, zorder=1)
            ax.plot(jd(grid), 10 ** f, color=col, lw=2.0, ls=ls, zorder=5, label=f'{nm} (band: 10-90 % of sales)')
        ax.set_yscale('log')
        ys = s.lp.values
        if len(ys):
            ax.set_ylim(10 ** (np.quantile(ys, 0.01) - 0.3), 10 ** (np.quantile(ys, 0.99) + 0.3))
        ax.yaxis.set_major_locator(mt.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_minor_locator(mt.NullLocator())
        ax.yaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f'{v:,.0f}'))
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M'))
        ax.grid(True, color=GRID, lw=0.6, zorder=0)
        for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
        for sp in ('left', 'bottom'): ax.spines[sp].set_color(MUTED)
        ax.tick_params(colors=INK2, labelsize=8)
        ax.set_ylabel('mesos per item (log scale)', color=INK2, fontsize=9)
        ax.set_xlabel('UTC (shaded: test window, last 12 h)', color=INK2, fontsize=9)
        sl = ms['fair_v3'].slope(key, np.array([T_END]))[0]
        ax.set_title(f'{info.item_name}  [item {key}, {info.segment}]   fair_v3 trend at the end: {100*(10**sl-1):+.0f} %/day',
                     loc='left', color=INK, fontsize=10.5)
        ax.legend(loc='upper left', fontsize=7.5, frameon=False, ncol=2, labelcolor=INK2)
        fig.tight_layout(); p = os.path.join(out, fname + '.png'); fig.savefig(p, facecolor=SURF); plt.close(fig); print(p)

if __name__ == '__main__':
    main()
