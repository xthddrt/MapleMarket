"""Recommended item key for the fair-price function and the market-making backtest (importable).

    import sys; sys.path.insert(0, '<repo>/research/deepdive/item_identity')
    import item_key
    sales, quotes = item_key.keyed()          # pandas DataFrames, read-only on research.db

Columns added to both:
    key             "<item_id>" or, for regular (non-NX) equipment, "<item_id>|-", "|0", "|+" (stat bucket)
    main_delta      the stat delta the bucket is the sign of (regular equipment only):
                      weapons -> weapon attack delta (magic attack for wands/staffs)
                      shields -> total stat delta (in practice weapon def.)
                      other equipment -> primary stats delta (STR+DEX+INT+LUK + attack)
    unit_price_key  mesos per unit: price / bundle_size, except rechargeable projectiles (throwing
                    stars 207xxxx, bullets 233xxxx): price per listing (one set)
    recharge, scrolled (slots used or upgrades > 0), equip_nostats, fat_finger (sales only: 10x off the running
    median of the key's earlier sales, no look-ahead), in_test, exact_qty (sales: sold/partial)
Eligibility for a quote seen at time t: not Pet, not equip_nostats, not scrolled, and the key has
>= K sales with t_seen < t (K = 10 recommended; see eligibility_counts.csv). Do NOT select items by
their test-window sale counts: that is look-ahead.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import load          # noqa: E402
import eligibility   # noqa: E402


def keyed(db=None, lean=False, since=None, flags=True):
    """lean: quotes with only listing_id, price_raw and the key columns (for harness/data.py and the backtest
    engine under MM_LEAN; the same rows and keys). since (julian day): only the sales and the scans from then on;
    flags=False: without the sales' fat_finger (it reads the key's earlier sales: the caller adds it over them all,
    eligibility.running_median_flags)."""
    db = db or load.connect()
    s = load.sales_df(db, since=since).rename(columns={'unit_price': 'price_raw'})
    q = load.quotes_df(db, quality=True, lean=lean, since=since).rename(columns={'price': 'price_raw'})
    gt = pd.read_sql_query("SELECT item_id, item_type FROM game_items", db)
    gt['item_id'] = pd.to_numeric(gt.item_id)
    q['item_type'] = q.item_id.map(gt.drop_duplicates('item_id').set_index('item_id').item_type)
    s, q = eligibility.add_key(s), eligibility.add_key(q)
    if flags:
        s = eligibility.running_median_flags(s)
    s['exact_qty'] = s.kind.isin(['sold', 'partial'])
    return s, q


def eligible_quotes(s, q, K=10):
    """Quote observations whose key had >= K usable sales known (t_seen) strictly before the quote's scan."""
    import numpy as np
    ok_s = s[(s.category != 'Pet') & ~s.equip_nostats & ~s.scrolled & ~s.fat_finger].sort_values('t_seen')
    times = ok_s.groupby('key').t_seen.apply(np.array).to_dict()
    qq = q[(q.category != 'Pet') & ~q.equip_nostats & ~q.scrolled]
    prior = np.array([np.searchsorted(times.get(k, np.array([])), t, side='left') for k, t in zip(qq.key, qq.t)])
    return qq.assign(prior_sales=prior)[prior >= K]


if __name__ == '__main__':
    s, q = keyed()
    out = os.path.dirname(os.path.abspath(__file__))
    cols = ['listing_id', 'scan_id', 'quote_key', 'key', 'item_name', 'item_id', 'category', 'is_cash', 't',
            'quantity', 'bundle_size', 'price_raw', 'unit_price_key', 'main_delta', 'recharge', 'scrolled',
            'equip_nostats', 'in_test', 'seller', 'channel', 'room']
    q[cols].to_csv(os.path.join(out, 'quotes_keyed.csv.gz'), index=False)
    print(len(s), 'sales;', len(q), 'quote observations;', q.quote_key.nunique(), 'distinct quotes')
    e = eligible_quotes(s, q, 10)
    print('eligible test-window quote observations (K=10):', int(e.in_test.sum()))
