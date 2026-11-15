"""Adversarial re-check of wf_scrollecon.py's claims on central/research.db (read-only).

    .venv-research/Scripts/python.exe research/scrolls/wf_reviewecon.py
"""
import json
import os
import re
import sqlite3
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trade_items  # noqa: E402
from scroll_demand import group_of  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 300)
db = sqlite3.connect(f"file:{os.path.join(ROOT, 'central', 'research.db')}?mode=ro", uri=True)


def q(sql, *a):
    return pd.read_sql_query(sql, db, params=a)


gi = q("SELECT item_id, name, info FROM game_items WHERE item_id BETWEEN 2040000 AND 2049999")
gi['base'] = gi.name.str.split(' Scroll: ').str[0]
gi['tier'] = gi.name.str.split(' Scroll: ').str[1]
gi['grp'] = gi.name.map(group_of)
gi['inc'] = [next((v for k, v in json.loads(i).items() if k.startswith('inc')), np.nan) for i in gi['info']]
gi['succ'] = [json.loads(i).get('success') for i in gi['info']]
cat = gi.set_index('item_id')
tid = trade_items.tradeable_ids(db)
nx_ids = {i for i, k in tid.items() if k == 'NX'}

# ---------------- 0. Chaos / unsold kinds: never listed, or listed and unsold?
lst_cnt = q("SELECT l.item_id, COUNT(*) n_rows, COUNT(DISTINCT s.session_id || '-' || l.position) n_offers, "
            "COUNT(DISTINCT s.seller) n_sellers FROM listings l JOIN scans s ON s.id = l.scan_id "
            "WHERE l.item_id BETWEEN 2040000 AND 2049999 GROUP BY l.item_id").set_index('item_id')
sal_cnt = q("SELECT item_id, COUNT(*) n_sales FROM sales WHERE item_id BETWEEN 2040000 AND 2049999 GROUP BY item_id"
            ).set_index('item_id')
c0 = cat[['name', 'tier', 'grp']].join(lst_cnt).join(sal_cnt).fillna(0)
print('=== 0. scroll kinds: listed? sold? by tier ===')
print(c0.assign(listed=c0.n_offers > 0, sold=c0.n_sales > 0).groupby(['tier', 'listed', 'sold']).size().unstack(fill_value=0))
print('unsold but listed (top by offers):')
print(c0[(c0.n_sales == 0) & (c0.n_offers > 0)].sort_values('n_offers', ascending=False).head(15).to_string())

# ---------------- sales frame
s = q("SELECT kind, COALESCE(quantity, 1) qty, unit_price * 1.0 / bundle_size price, mesos, item_id, category, "
      "req_level, seen_at, julianday(seen_at) jd, channel, room, seller FROM sales")
s['day'] = s.seen_at.str[:10]
s['seen'] = ~s.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))
s['lp'] = np.log10(s.price)
s['seg'] = np.select([s.item_id.between(2040000, 2049999), s.item_id.isin(nx_ids), s.category.eq('Equip'),
                      s.category.eq('Etc')], ['scroll', 'NX', 'Equip', 'Etc'], 'other')
sc = s[s.seg == 'scroll'].join(cat[['base', 'tier', 'grp', 'inc', 'succ']], on='item_id')
DENSE = ('2026-10-10', '2026-10-11')

# ---------------- 1. turnover
d = sc[sc.day.isin(DENSE)]
t = d.groupby('grp').agg(sales=('kind', 'size'), mesos=('mesos', 'sum'))
t['M/day'] = t.mesos / 2e6
t['share'] = t.mesos / t.mesos.sum()
print('\n=== 1. dense-day turnover by group; total M/day', round(t.mesos.sum() / 2e6, 1))
print(t.sort_values('M/day', ascending=False).round(3))
print('by tier share:', (d.groupby('tier').mesos.sum() / d.mesos.sum()).round(3).to_dict(),
      'M/day', (d.groupby('tier').mesos.sum() / 2e6).round(1).to_dict())
# turnover share excluding SOFS (seen only) to check robustness
ds = d[d.seen]
print('seen-only group share:', (ds.groupby('grp').mesos.sum() / ds.mesos.sum()).round(3).to_dict())

# ---------------- 2. Independent price index: chained day-over-day within-item median, three price series
def dod(df, val='lp', key='item_id', min_n=3, days=('2026-10-10', '2026-10-11', '2026-10-12')):
    out = {}
    m = df[df.day.isin(days)].groupby([key, 'day'])[val].agg(['median', 'size']).reset_index()
    m = m[m['size'] >= min_n].pivot(index=key, columns='day', values='median')
    for a, b in zip(days[:-1], days[1:]):
        if a in m and b in m:
            x = (m[b] - m[a]).dropna()
            out[f'{a[5:]}->{b[5:]}'] = (len(x), round(100 * (10 ** x.median() - 1), 1) if len(x) else np.nan,
                                         round((x > 0).mean(), 2) if len(x) else np.nan)
    return out


# new offers: each (session, slot)'s first-seen asking price, dated by first sight
L = q("SELECT l.item_id, l.position, l.price * 1.0 / l.bundle_size price, l.sold, s.session_id, s.seller, s.channel, "
      "s.room, substr(s.scanned_at, 1, 10) day, julianday(s.scanned_at) jd FROM listings l JOIN scans s ON s.id = l.scan_id "
      "WHERE s.excluded IS NULL AND (l.item_id BETWEEN 2040000 AND 2049999 OR l.item_id IN (%s))"
      % ','.join(str(i) for i in nx_ids))
L = L[L.price < 1e7]
L = L.sort_values('jd')
first = L[L.sold == 0].drop_duplicates(['session_id', 'position'])  # first unsold sighting of each offer
first = first.assign(lp=np.log10(first.price), seg=np.where(first.item_id.between(2040000, 2049999), 'scroll', 'NX'))
first = first.join(cat[['base', 'tier', 'grp']], on='item_id')

print('\n=== 2. chained within-item day-over-day change of the median (n items, median %, share up) ===')
segs = {'scroll': (sc, first[first.seg == 'scroll']), 'NX': (s[s.seg == 'NX'], first[first.seg == 'NX'])}
for g in ('attack', 'main stat', 'accuracy', 'pet', 'defence', 'speed/jump'):
    segs[f'scroll {g}'] = (sc[sc.grp == g], first[first.grp == g])
for tr in ('Lesser', 'Intermediate', 'Greater'):
    segs[f'tier {tr}'] = (sc[sc.tier == tr], first[first.tier == tr])
segs['Equip'] = (s[s.seg == 'Equip'], None)
segs['Etc'] = (s[s.seg == 'Etc'], None)
rows = []
for name, (sl, fo) in segs.items():
    r = {'segment': name}
    for lab, df in (('seen', sl[sl.seen]), ('SOFS', sl[~sl.seen]), ('newask', fo)):
        if df is None:
            continue
        for k, v in dod(df).items():
            r[f'{lab} {k}'] = f'{v[1]:+.0f}% ({v[0]}, {v[2]:.0%})' if v[0] else ''
    rows.append(r)
print(pd.DataFrame(rows).set_index('segment').to_string())

# ---------------- 3. tier vs base confound: within base, Intermediate minus Lesser (and Greater minus Lesser) trend
print('\n=== 3. same base, change 10-10 -> 10-12 (seen sales + new offers) by tier ===')
for lab, df in (('seen', sc[sc.seen]), ('newask', first[first.seg == 'scroll'])):
    m = df[df.day.isin(('2026-10-10', '2026-10-12'))].groupby(['base', 'tier', 'day']).lp.agg(['median', 'size'])
    m = m[m['size'] >= 3]['median'].unstack('day').dropna()
    ch = (m['2026-10-12'] - m['2026-10-10']).unstack('tier')
    print(lab, 'per base log10 change (2 days):')
    print((100 * (10 ** ch - 1)).round(0).to_string())

# ---------------- 4. price per expected point on the SAME bases (last 36 h, seen sales, n >= 3)
last = sc[(sc.jd >= sc.jd.max() - 1.5) & sc.seen]
med = last.groupby(['base', 'tier']).price.median().where(last.groupby(['base', 'tier']).size() >= 3).unstack()
ep = cat.assign(ep=cat.inc * cat.succ / 100).groupby(['base', 'tier']).ep.first().unstack()
ppp = med / ep[med.columns]
print('\n=== 4. price per expected point ===')
for a, b in (('Lesser', 'Intermediate'), ('Lesser', 'Greater'), ('Intermediate', 'Greater')):
    both = ppp[[a, b]].dropna()
    print(f'{a} vs {b}: {len(both)} bases {list(both.index)}; median ppp {both[a].median():.0f} vs {both[b].median():.0f};'
          f' per-base ratio {b}/{a} median {(both[b] / both[a]).median():.2f}; price ratio median '
          f'{(med.loc[both.index, b] / med.loc[both.index, a]).median():.2f}')
print('each column on its own bases:', {c: (round(ppp[c].median()), int(ppp[c].notna().sum())) for c in ppp.columns})

# ---------------- 5. buy orders
bo = q("SELECT item_id, item_name, price, result FROM buy_orders WHERE result LIKE 'bought%'")
bo = bo[bo.item_id.between(2040000, 2049999)]
bo['grp'] = bo.item_name.map(group_of)
print('\n=== 5. our scroll buys:', len(bo), bo.grp.value_counts().to_dict())
print('defence buy prices:', sorted(bo[bo.grp == 'defence'].price.tolist()))

# ---------------- 6. equipment level
eq = s[(s.category == 'Equip') & ~s.item_id.isin(nx_ids) & s.req_level.notna()]
print('\n=== 6. equipment req_level: n>=50:', int((eq.req_level >= 50).sum()), 'of', len(eq),
      'max', eq.req_level.max(), 'median by day', eq.groupby('day').req_level.median().to_dict())

# ---------------- 7. gloves attack sellers
gl = first[first.item_id == 2040801]
print('\n=== 7. Gloves Attack Int: offers', len(gl), 'distinct sellers', gl.seller.nunique(),
      'sales', int((sc.item_id == 2040801).sum()), 'kinds', sc[sc.item_id == 2040801].kind.value_counts().to_dict())

# ---------------- 8. pet: same tier as others? Intermediate-only comparison by group (seen sales, chained dod)
print('\n=== 8. Intermediate only, by group, seen-sale dod ===')
for g in ('attack', 'main stat', 'accuracy', 'pet', 'defence'):
    x = sc[(sc.grp == g) & (sc.tier == 'Intermediate') & sc.seen]
    print(g, dod(x), ' newask', dod(first[(first.grp == g) & (first.tier == 'Intermediate')]))
print('Lesser only:')
for g in ('attack', 'accuracy', 'pet'):
    x = sc[(sc.grp == g) & (sc.tier == 'Lesser') & sc.seen]
    print(g, dod(x), ' newask', dod(first[(first.grp == g) & (first.tier == 'Lesser')]))

# ---------------- 9. channel/room/seller-fixed check for scrolls: same seller, same item, consecutive offers
print('\n=== 9. same seller + same item: next new offer price vs previous (repricing), by day of the later offer ===')
f2 = first[first.seg == 'scroll'].sort_values('jd').copy()
f2['prev_lp'] = f2.groupby(['seller', 'item_id']).lp.shift()
f2['prev_jd'] = f2.groupby(['seller', 'item_id']).jd.shift()
f2 = f2.dropna(subset=['prev_lp'])
f2['dlp'] = f2.lp - f2.prev_lp
f2['dt'] = f2.jd - f2.prev_jd
f2 = f2[f2.dt > 1 / 24]
print(f2.groupby('day').apply(lambda g: pd.Series({'n': len(g), 'median %': 100 * (10 ** g.dlp.median() - 1),
                                                   'median gap h': 24 * g.dt.median(),
                                                   'share up': (g.dlp > 0).mean(), 'share down': (g.dlp < 0).mean()}),
                              include_groups=False).round(2).to_string())
print('by group (all days):')
print(f2.groupby('grp').apply(lambda g: pd.Series({'n': len(g), 'median %/day': 100 * (10 ** np.median(g.dlp / g.dt) - 1),
                                                   'median %': 100 * (10 ** g.dlp.median() - 1),
                                                   'share up': (g.dlp > 0).mean()}),
                              include_groups=False).round(2).to_string())
