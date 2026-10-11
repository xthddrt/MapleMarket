"""Shared loaders for the quotes-vs-fair-price lens (read-only on research.db).

Everything in log10(price_each), price_each = price per bundle / bundle_size.
Times are julianday floats (never text).

Run order (each reads research.db read-only; outputs land in this folder):
  features.py   -> targets.pkl        per-sale predictors (sales + 3 h book), ~1 min
  features2.py  -> books.pkl          per-sale raw book snapshot (8 h), ~20 s, ~190 MB (regenerable; not kept)
  evaluate.py, sweep_quotes.py, by_bucket.py, oracle.py, calib.py, final_eval.py  (error / calibration tables)
  hazard.py     -> hazard_obs.pkl     next-visit outcome of every unsold row, ~3 min (regenerable; not kept)
  hazard2.py    -> hazard_obs2.pkl    + in-room rank, logit fits; hazard_pred.py; arb_grid.py
  fair_price.py                       the recommended f(item, t), reference implementation
"""
import bisect
import sqlite3
from collections import defaultdict

import numpy as np
import pandas as pd

DB = 'file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro'
T_END = 2461324.2639930556
T_TEST = T_END - 0.5
OUT = '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice'


def connect():
    return sqlite3.connect(DB, uri=True)


def load():
    db = connect()
    scans = pd.read_sql("""
        SELECT s.id AS scan_id, julianday(s.scanned_at) AS t, s.channel, s.room, lower(s.seller) AS who,
               s.session_id, s.session_note, s.machine, s.crawl_id, c.channel_confirmed
        FROM scans s LEFT JOIN crawls c ON c.id = s.crawl_id
        WHERE s.excluded IS NULL AND s.complete IS NOT 0 AND s.seller IS NOT NULL AND s.seller != ''
              AND julianday(s.scanned_at) IS NOT NULL""", db)
    lst = pd.read_sql("""
        SELECT l.id AS listing_id, l.scan_id, l.position, l.item_name, l.quantity, l.bundle_size, l.price, l.sold,
               l.stats IS NOT NULL AS has_stats
        FROM listings l JOIN scans s ON s.id = l.scan_id
        WHERE s.excluded IS NULL AND s.complete IS NOT 0 AND l.price > 0 AND l.bundle_size > 0""", db)
    lst = lst.merge(scans[['scan_id', 't', 'who', 'session_id', 'channel', 'room']], on='scan_id')
    lst['pe'] = lst.price / lst.bundle_size
    lst['lp'] = np.log10(lst.pe)
    sales = pd.read_sql("""
        SELECT id AS sale_id, kind, quantity, quantity_assumed, unit_price, bundle_size, item_name, category, is_cash,
               stats IS NOT NULL AS has_stats, julianday(seen_at) AS t, julianday(sold_after) AS t_lo,
               lower(seller) AS who, channel, room, scan_id, prev_scan_id, listing_id, prev_listing_id, session_id
        FROM sales WHERE unit_price > 0 AND bundle_size > 0""", db)
    sales['pe'] = sales.unit_price / sales.bundle_size
    sales['lp'] = np.log10(sales.pe)
    cat = pd.read_sql("SELECT item_name, MIN(category) AS category FROM sales GROUP BY item_name", db)
    return scans, lst, sales, cat


class Book:
    """Order book at time t: for each seller, the latest usable scan strictly before t, if no older than
    max_age days; its unsold rows of the item."""

    def __init__(self, scans, lst):
        scans = scans.sort_values(['t', 'scan_id'])
        self.seller_t = {}
        self.seller_sid = {}
        for who, g in scans.groupby('who'):
            self.seller_t[who] = g.t.values
            self.seller_sid[who] = g.scan_id.values
        unsold = lst[lst.sold == 0]
        # (scan_id, item) -> list of (lp, quantity, listing_id)
        self.rows = defaultdict(list)
        for r in unsold[['scan_id', 'item_name', 'lp', 'quantity', 'listing_id']].itertuples(index=False):
            self.rows[(r.scan_id, r.item_name)].append((r.lp, r.quantity, r.listing_id))
        self.item_sellers = unsold.groupby('item_name').who.unique().to_dict()

    def at(self, item, t, max_age, exclude_who=None):
        """List of (lp, qty, listing_id, who, age_days) for the item's unsold rows in the book at t."""
        out = []
        for who in self.item_sellers.get(item, ()):
            if who == exclude_who:
                continue
            ts = self.seller_t[who]
            k = bisect.bisect_left(ts, t) - 1      # strictly before t
            if k < 0:
                continue
            age = t - ts[k]
            if age > max_age:
                continue
            for lp, q, lid in self.rows.get((self.seller_sid[who][k], item), ()):
                out.append((lp, q, lid, who, age))
        return out


def next_visit_outcomes(scans, lst, sales):
    """For every unsold listing row in a usable scan: what the seller's next usable scan showed.
    outcome: 'sold' (a sale row has prev_listing_id = this row: greyed or quantity down),
             'unsold' (next scan continues the same session and no sale recorded for the row),
             'censored' (next scan is a new session: relisted / moved; or no next scan)."""
    sc = scans.sort_values(['t', 'scan_id']).copy()
    sc['next_scan'] = sc.groupby('who').scan_id.shift(-1)
    sc['next_t'] = sc.groupby('who').t.shift(-1)
    sc['next_session'] = sc.groupby('who').session_id.shift(-1)
    u = lst[lst.sold == 0].merge(sc[['scan_id', 'next_scan', 'next_t', 'next_session']], on='scan_id')
    sold_q = sales[sales.prev_listing_id.notna()].groupby('prev_listing_id').agg(
        sold_qty=('quantity', 'sum'), sold_kind=('kind', 'first'))
    u = u.merge(sold_q, left_on='listing_id', right_index=True, how='left')
    u['outcome'] = np.where(u.sold_qty.notna(), 'sold',
                            np.where(u.next_scan.notna() & (u.next_session == u.session_id), 'unsold', 'censored'))
    u['gap_h'] = (u.next_t - u.t) * 24
    return u
