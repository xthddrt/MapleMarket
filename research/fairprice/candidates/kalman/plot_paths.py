"""SVG of filtered fair +- 1 sigma (10-min grid over the test window) against sale prints, for a few keys,
from a saved harness predictions file. No matplotlib in the venv, so the SVG is written by hand.

    $PY plot_paths.py <forecaster_name> [<baseline_name>] key1 key2 ...
Output: candidates/kalman/paths_<name>.svg
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, T_START  # noqa: E402

OUT = '/Users/sallyliu/MapleMarket/research/fairprice/harness/outputs'
HERE = os.path.dirname(os.path.abspath(__file__))


def main(name, base, keys):
    ev = load_events()
    P = pd.read_pickle(os.path.join(OUT, name, 'predictions.pkl'))
    Pb = pd.read_pickle(os.path.join(OUT, base, 'predictions.pkl')) if base else None
    grid = T_START + np.arange(73) / 144
    W, Hh, padl, padt = 760, 230, 60, 30
    parts = []
    y0 = 0
    for key in keys:
        g = P[P.key == key].set_index('t').reindex(grid)
        s = ev.sales_of(key)
        s = s[(s.t_known >= T_START) & (s.t_known <= grid[-1])]
        lo = np.nanmin([np.nanmin(g.fair_log10 - 2 * g.sigma_log10), s.lp.min() if len(s) else np.inf])
        hi = np.nanmax([np.nanmax(g.fair_log10 + 2 * g.sigma_log10), s.lp.max() if len(s) else -np.inf])
        lo, hi = max(lo, np.nanmin(g.fair_log10) - 0.6), min(hi, np.nanmax(g.fair_log10) + 0.6)

        def X(t):
            return padl + (t - T_START) / 0.5 * (W - padl - 20)

        def Y(v):
            return y0 + padt + (hi - np.clip(v, lo, hi)) / (hi - lo) * (Hh - padt - 25)

        name_ = str(ev.info(key).item_name)
        parts.append(f'<text x="{padl}" y="{y0 + 18}" font-size="13" font-weight="bold">{key} {name_}'
                     f' ({ev.info(key).segment})</text>')
        ok = np.isfinite(g.fair_log10.values)
        tt = grid[ok]
        f, sg = g.fair_log10.values[ok], g.sigma_log10.values[ok]
        band = ' '.join(f'{X(a):.1f},{Y(b):.1f}' for a, b in zip(tt, f + sg)) + ' ' + \
               ' '.join(f'{X(a):.1f},{Y(b):.1f}' for a, b in zip(tt[::-1], (f - sg)[::-1]))
        parts.append(f'<polygon points="{band}" fill="#3b82f6" fill-opacity="0.15" stroke="none"/>')
        for _, r in s.iterrows():
            col = '#16a34a' if r.seen == 1 else '#9ca3af'
            parts.append(f'<circle cx="{X(r.t_known):.1f}" cy="{Y(r.lp):.1f}" r="2.2" fill="{col}"/>')
        if Pb is not None:
            gb = Pb[Pb.key == key].set_index('t').reindex(grid)
            okb = np.isfinite(gb.fair_log10.values)
            parts.append('<polyline fill="none" stroke="#f97316" stroke-width="1.2" points="' + ' '.join(
                f'{X(a):.1f},{Y(b):.1f}' for a, b in zip(grid[okb], gb.fair_log10.values[okb])) + '"/>')
        parts.append('<polyline fill="none" stroke="#1d4ed8" stroke-width="2" points="' + ' '.join(
            f'{X(a):.1f},{Y(b):.1f}' for a, b in zip(tt, f)) + '"/>')
        for v in np.linspace(lo, hi, 4):
            parts.append(f'<text x="5" y="{Y(v) + 4:.1f}" font-size="10">{10 ** v:,.3g}</text>')
        for h in range(0, 13, 3):
            parts.append(f'<text x="{X(T_START + h / 24) - 8:.1f}" y="{y0 + Hh - 8}" font-size="10">+{h}h</text>')
        y0 += Hh
    legend = (f'<text x="{padl}" y="{y0 + 15}" font-size="11">blue: {name} fair (band +-1 sigma); orange: '
              f'{base or "-"}; green dots: seen sales; grey dots: sold_on_first_sight</text>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y0 + 25}" font-family="sans-serif">'
           f'<rect width="100%" height="100%" fill="white"/>' + ''.join(parts) + legend + '</svg>')
    path = os.path.join(HERE, f'paths_{name}.svg')
    open(path, 'w').write(svg)
    print(path)


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[0], a[1] if a[1].startswith('B') else None, a[2:] if a[1].startswith('B') else a[1:])
