"""Deal supply from the quotes (owner, 2026-10-16: "nail down this sales data thing"): a deal is a listing our scrapers
SAW at a price, whether or not anyone bought it later. Each listing lineage's first sighting at each price (a
relisted / repriced listing at a new price is a new chance; the same price seen again is not), with the units it had
(qty), the fair of that hour (causal) and the machine that saw it; and how many new cheap sightings an hour come with
1, 2 or 3 machines scraping (the scraper curve). Writes research/optimize/bt_sightings.pkl.

    .venv-research/Scripts/python.exe research/optimize/bt_sightings.py
"""
import os
import pickle
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FP = os.path.join(HERE, '..', 'fairprice')
for p in (os.path.join(FP, 'harness'), FP):
    sys.path.insert(0, p)
from data import load_events  # noqa: E402

CHEAP = 0.80
SCRAPING_MIN = 30   # scans in an hour for a machine to count as scraping it (a shop's few reads don't)
FROM_H = 48       # the steady market: from day 2 (days 0-1: fair lagged a fast-rising market, few scans)
OURS = ('AMWF', 'Thrift', 'Thrifty', 'Brahma', 'Counterfeits', 'Illusionists')   # our own shops: their listings are no deals for us


def main():
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    G, hours, kind = D['fair_grid'], D['hours'], D['kind']
    q = load_events(index=False).quotes
    q = q[q.key.isin(G.keys())].copy()
    c = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    lm = pd.read_sql('SELECT l.id AS obs_id, s.machine, s.seller FROM listings l JOIN scans s ON s.id = l.scan_id', c)
    sc = pd.read_sql("SELECT julianday(scanned_at) jd, machine FROM scans WHERE scanned_at >= '2026-10-07'", c)
    c.close()
    q = q.merge(lm, on='obs_id', how='left')
    q = q[~q.seller.isin(OURS)]
    q['h'] = np.floor((q.t - hours[0]) * 24).astype(int)
    q = q[(q.h >= 0) & (q.h < len(hours) - 1)]
    q['fair'] = [G[k][h] for k, h in zip(q.key.values, q.h.values)]
    q = q[np.isfinite(q.fair) & (q.fair > 0)]
    q['r'] = q.price_each / q.fair
    q = q.sort_values('t').drop_duplicates(['lineage_id', 'price_each'])
    q['kind'] = q.key.map(kind)
    out = q[['key', 'kind', 't', 'h', 'price_each', 'qty', 'fair', 'r', 'machine']].reset_index(drop=True)
    # the scraper curve: new cheap sightings per hour by machines scraping, per scan (scan rates differ by hour)
    sc['h'] = np.floor((sc.jd - hours[0]) * 24).astype(int)
    nh = sc.groupby('h').machine.nunique()
    scans = sc.groupby('h').size()
    cheap = out[out.r <= CHEAP].groupby('h').size()
    H = pd.DataFrame({'n': nh, 'scans': scans, 'cheap': cheap}).fillna(0)
    H = H[(H.index >= FROM_H) & (H.index < len(hours) - 1) & (H.n > 0)]
    per_scan = H.groupby('n').apply(lambda g: g.cheap.sum() / g.scans.sum())
    scans_per_machine_h = float(H[H.n >= 2].scans.sum() / (H[H.n >= 2].n * 1).sum())   # (n = 1 hours ran slow)
    curve = {int(n): float(n * scans_per_machine_h * per_scan[n]) for n in per_scan.index}   # cheap sightings / h
    nbar = float(H.n.mean())
    # (owner, 2026-10-17: model the setup we run, 2 scrapers: each hour's machines that really scraped, so the LP can take
    #  the deals of exactly-2-scraper hours as they were seen, with no scaling)
    per_m = sc.groupby(['h', 'machine']).size()
    scrapers_by_h = (per_m[per_m >= SCRAPING_MIN].groupby(level=0).size()).astype(int).to_dict()
    pickle.dump({'sightings': out, 'curve': curve, 'nbar': nbar, 'hours_by_n': H.n.value_counts().to_dict(),
                 'scrapers_by_h': scrapers_by_h},
                open(os.path.join(HERE, 'bt_sightings.pkl'), 'wb'))
    print('hours by machines scraping (from FROM_H):', H.n.value_counts().sort_index().to_dict())
    print(f'{len(out):,} sightings ({(out.r <= CHEAP).sum():,} at <= {CHEAP} x fair); machines per hour {nbar:.2f} on average')
    print('cheap sightings per scan by machines scraping:', {int(k): round(v, 4) for k, v in per_scan.items()})
    print(f'scans per machine-hour {scans_per_machine_h:.0f}; cheap sightings an hour with n scrapers:',
          {k: round(v, 1) for k, v in curve.items()})


if __name__ == '__main__':
    if '--from-hour' in sys.argv:   # (the steady window's first hour; refresh_factors.py passes it)
        FROM_H = int(sys.argv[sys.argv.index('--from-hour') + 1])
    main()
