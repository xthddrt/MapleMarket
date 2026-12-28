"""Raw order-book snapshot per target (sale row), for sweeping quote predictors without re-querying.

For each sale: the book at t = seen_at (strictly earlier scans), max age 8 h, as arrays:
lp, q, age (h), same_room (same channel+room as the sale), own (the target's own shop), lifted (this row is
the lifted quote itself, prev_listing_id), ch (channel). Saved to books.pkl {sale_id: dict of arrays}.
"""
import bisect
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, Book, OUT  # noqa: E402

MAX_AGE_H = 8.0


def main():
    t0 = time.time()
    scans, lst, sales, cat = load()
    book = Book(scans, lst)
    loc = scans.set_index('scan_id')[['channel', 'room']]
    sid_loc = dict(zip(loc.index, zip(loc.channel, loc.room)))
    out = {}
    for s in sales.itertuples(index=False):
        rows = []
        for who in book.item_sellers.get(s.item_name, ()):
            ts = book.seller_t[who]
            k = bisect.bisect_left(ts, s.t) - 1
            if k < 0 or s.t - ts[k] > MAX_AGE_H / 24:
                continue
            sid = book.seller_sid[who][k]
            ch, rm = sid_loc[sid]
            for lp, q, lid in book.rows.get((sid, s.item_name), ()):
                rows.append((lp, q, (s.t - ts[k]) * 24, ch == s.channel and rm == s.room, who == s.who,
                             lid == s.prev_listing_id, ch))
        a = np.array(rows, dtype=float).reshape(-1, 7)
        out[s.sale_id] = {'lp': a[:, 0], 'q': a[:, 1], 'age': a[:, 2], 'same_room': a[:, 3].astype(bool),
                          'own': a[:, 4].astype(bool), 'lifted': a[:, 5].astype(bool), 'ch': a[:, 6]}
    pd.to_pickle(out, f'{OUT}/books.pkl')
    print(len(out), 'books', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
