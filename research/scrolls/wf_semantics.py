"""Data semantics check on the frozen central snapshot (central/research.db, read-only): time coverage per day, sales
by kind for stat scrolls and NX, how 'sold on first sight' (SOFS) sales differ from sales seen happening.

    .venv-research/Scripts/python.exe research/scrolls/wf_semantics.py
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import trade_items  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 50)
db = sqlite3.connect(f"file:{os.path.join(ROOT, 'central', 'research.db')}?mode=ro", uri=True)


def q(sql, *a):
    return pd.read_sql_query(sql, db, params=a)


tid = trade_items.tradeable_ids(db)
print(q("SELECT MIN(scanned_at) first, MAX(scanned_at) last, COUNT(*) scans FROM scans"))
print(q("SELECT substr(scanned_at, 1, 10) day, COUNT(*) scans, SUM(excluded IS NOT NULL) excluded, SUM(complete = 0) incomplete, "
        "COUNT(DISTINCT crawl_id) crawls FROM scans GROUP BY 1"))

s = q("SELECT id, kind, quantity, quantity_assumed, unit_price, bundle_size, item_id, prev_scan_id, seen_at, "
      "julianday(seen_at) se, julianday(sold_after) sa FROM sales")
s['day'] = s.seen_at.str[:10]
s['grp'] = s.item_id.map(tid).fillna('other')
print(pd.crosstab([s.grp, s.day], s.kind, margins=True))
x = s[s.grp != 'other'].copy()
x['lp'] = np.log10(x.unit_price / x.bundle_size)
x['seen'] = ~x.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))
print('SOFS share:', x.groupby('grp').seen.apply(lambda v: round(1 - v.mean(), 3)).to_dict())
print('SOFS with no earlier visit of the seller:',
      x[~x.seen].groupby('grp').prev_scan_id.apply(lambda v: round(v.isna().mean(), 3)).to_dict())
print('hours sold_after -> seen_at:', ((x.se - x.sa) * 24).groupby([x.grp, x.kind]).median().round(2).to_dict())
rows = []
for (g, iid, day), gg in x.groupby(['grp', 'item_id', 'day']):
    a, b = gg[gg.seen], gg[~gg.seen]
    if len(a) >= 3 and len(b) >= 3:
        rows.append((g, b.lp.median() - a.lp.median()))
r = pd.DataFrame(rows, columns=['grp', 'd'])
print('SOFS vs seen, same item and day, median log10 gap:', r.groupby('grp').d.agg(['count', 'median']).round(4).to_dict())
