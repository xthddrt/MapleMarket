"""THE Factors tab, end to end (owner, 2026-10-16: "a clear code associated with that webpage and that you can easily
re-run everything including updated pi value and all the factors for all the items we want to trade and their factors
smoothed"). One command re-makes everything from the current central/research.db:

    .venv-research/Scripts/python.exe research/optimize/refresh_factors.py            # re-make central/factors_web
    .venv-research/Scripts/python.exe research/optimize/refresh_factors.py --push     # ... and put it on the website

Steps (SIMPLE_LP.md has the model):
  1. bt_prep.py          every sale of a traded item, with the live fair 1 s before it; each item's hourly fair
  2. bt_sightings.py     the deals: listings our scrapers saw at a price (the quotes); the scraper curve
  3. bt_liq.py           selling speed: units per listing-hour by price/fair, 10 fair bands evenly spaced in log fair
  4. pi                  the value of a spare mesos: the full model's cash value (or_lp.py, total profit with held stock
                         at a realistic liquidation value); --pi sets it by hand
  5. or_simple.py        the simple LP: slot-hour value; each item's list factor r and buy factor b
  6. or_smooth.py        the LP's own break-even curve r(fair), b(fair) as 13 anchors per kind, log fair
  7. export              central/factors_web/factors.json: the tables at round fairs, every traded item's factors at
                         its current fair, the settings, the time
The window: the last WINDOW_H hours of the data, never before hour MIN_FROM_H (the launch days: fair lagged a
fast-rising market).
"""
import argparse
import json
import os
import pickle
import subprocess
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
PY = sys.executable
OUT = os.path.join(REPO, 'central', 'factors_web')
WINDOW_H = 168        # the last 7 days
MIN_FROM_H = 48       # never the first 2 days of the data
SETUP = dict(shops=1.0, scrapers=2.0, open=0.90)
NICE = {'nx': [20e3, 25e3, 30e3, 40e3, 50e3, 60e3, 75e3, 100e3, 125e3, 150e3, 200e3, 250e3, 300e3, 400e3, 500e3,
               750e3, 1e6, 1.5e6, 2e6, 2.5e6],
        'scroll': [20e3, 25e3, 30e3, 40e3, 50e3, 60e3, 75e3, 100e3, 125e3, 150e3, 200e3, 250e3, 300e3, 400e3, 500e3,
                   750e3]}


def step(name, args):
    t = time.time()
    print(f'[{name}] ...', flush=True)
    r = subprocess.run([PY, os.path.join(HERE, args[0])] + args[1:], cwd=REPO)
    if r.returncode:
        sys.exit(f'[{name}] failed (exit {r.returncode})')
    print(f'[{name}] done in {time.time() - t:.0f} s', flush=True)


def jd_to_text(jd):
    return datetime.fromtimestamp((jd - 2440587.5) * 86400, tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def derive_pi(h0, h1, liq):
    """The full model's cash value: what one more mesos of cash is worth (as a share) when total profit counts held
    stock at a realistic liquidation value (or_lp.py; 0.08 on 2026-10-16)."""
    sys.path.insert(0, HERE)
    import or_lp as L
    L.OPEN, L.SHOP_MAX = SETUP['open'], SETUP['shops']
    L.MTM, L.MARK_MODE, L.LIQ_SHARED, L.SLOT_UTIL, L.RHO_H, L.SPEED = True, 'liquidation', True, 1.0, 0.0, 'pooled'
    r = L.solve(h0, h1, 5e6, 'quotes', liq, iters=6)
    return float(r['pi_cash'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--push', action='store_true', help='copy central/factors_web to the website')
    ap.add_argument('--pi', type=float, default=None, help='the value of a spare mesos by hand (default: re-derived)')
    ap.add_argument('--skip-inputs', action='store_true', help='reuse steps 1-3 (already made)')
    a = ap.parse_args()
    t0 = time.time()
    if not a.skip_inputs:
        step('1 sales + fair', ['bt_prep.py'])
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    nh = len(D['hours']) - 1
    h0, h1 = max(MIN_FROM_H, nh - WINDOW_H), nh
    liq = f'bt_liq_corrected_from{h0}_l10_bands.json'
    if not a.skip_inputs:
        step('2 deals (sightings)', ['bt_sightings.py', '--from-hour', str(h0)])
        step('3 selling speed', ['bt_liq.py', '--mode', 'corrected', '--from-hour', str(h0), '--bandsl', '10'])
    print('[4 pi] ...', flush=True)
    pi = a.pi if a.pi is not None else derive_pi(h0, h1, liq)
    print(f'[4 pi] {pi:.3f}', flush=True)
    sys.path.insert(0, HERE)
    import or_simple as Sm
    import or_smooth as Ss
    kw = dict(hours=(h0, h1), liq=liq, pi=pi, **SETUP)
    print('[5+6 simple LP + smooth] ...', flush=True)
    table, t = Ss.build(13, **kw)
    res = Sm.solve(**kw)
    P = pd.DataFrame(res['per_item'])
    # every item we trade (sold in the window): its current fair and its smoothed factors there
    names = D['sales'].groupby('key').name.last()
    SG = pickle.load(open(os.path.join(HERE, 'bt_sightings.pkl'), 'rb'))['sightings']
    SG = SG[(SG.h >= h0) & (SG.h < h1)]
    seen = SG.groupby('key')                                # (what our scrapers saw of each item in the window)
    items = []
    for _, z in P.iterrows():
        g = np.asarray(D['fair_grid'][z.key], dtype=float)
        g = g[np.isfinite(g)]
        now = float(g[-1]) if len(g) else float(z.fair)
        lo = table[z.kind]['fair'][0]
        inside = now >= lo
        r = Ss.value(table, z.kind, 'r', now) if inside else None
        b = Ss.value(table, z.kind, 'b', now) if inside else None
        sq = seen.get_group(z.key) if z.key in seen.groups else None
        cheapest = None if sq is None or not len(sq) else round(float(sq.r.min()), 3)
        deals = 0 if sq is None or b is None else int((sq.r <= b).sum())   # (listings at or under b x their hour's fair)
        items.append({'key': z.key, 'name': names.get(z.key, z.key), 'kind': z.kind, 'fair': round(now),
                      'cheapest_seen': cheapest, 'deals_under_b': deals,
                      'r': None if r is None else round(r, 3), 'b': None if b is None else round(b, 3),
                      'list': None if r is None else round(r * now), 'buy_max': None if b is None else round(b * now),
                      'lp_trades': bool(z.sold_h > 1e-6)})
    tables = {}
    for kind, fairs in NICE.items():
        lo, hi = table[kind]['fair'][0], table[kind]['fair'][-1]
        rows = []
        for f in fairs:
            r, b = Ss.value(table, kind, 'r', f), Ss.value(table, kind, 'b', f)
            rows.append({'fair': f, 'r': round(r, 3), 'b': round(b, 3), 'margin': round(r * 0.97 - b, 3),
                         'beyond': f > hi * 1.0001})
        tables[kind] = {'rows': rows, 'from': round(lo), 'to': round(hi)}
    out = {
        'updated': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'data_from': jd_to_text(D['hours'][h0]), 'data_until': jd_to_text(D['hours'][h1]),
        'window_hours': h1 - h0, 'pi': round(pi, 4), 'slot_hour': round(res['slot_hour']),
        'profit_h': round(res['profit_h']), 'setup': {**SETUP, 'slots': Sm.SLOTS, 'fee': Sm.FEE},
        'items_traded': int((P.sold_h > 1e-6).sum()), 'items_total': int(len(P)),
        'tables': tables, 'anchors': {k: table[k] for k in ('nx', 'scroll')}, 'items': items,
    }
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, 'factors.json.tmp')
    json.dump(out, open(tmp, 'w', encoding='utf-8'), indent=1)
    os.replace(tmp, os.path.join(OUT, 'factors.json'))
    print(f"[7 export] {OUT}/factors.json: pi {pi:.3f}, slot-hour {out['slot_hour']:,}, {out['items_traded']} of "
          f"{out['items_total']} items traded; data {out['data_from']} .. {out['data_until']}; {time.time() - t0:.0f} s")
    if a.push:
        r = subprocess.run([PY, os.path.join(REPO, 'deploy', 'push_backtest.py'), 'factors'], cwd=REPO)
        if r.returncode:
            sys.exit('push failed')


if __name__ == '__main__':
    main()
