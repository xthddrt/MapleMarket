"""Scroll economics check on the frozen central snapshot (central/research.db, read-only): which stat-scroll groups,
tiers and slots turn over, how fast their prices rose (a within-item 6-hour price index), how much supply comes in
against what sells, the tier price ladder (Lesser / Intermediate / Greater / Chaos), how far players have levelled
(req_level of equipment traded), and NX for comparison.

    .venv-research/Scripts/python.exe research/scrolls/wf_scrollecon.py
"""
import json
import os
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
pd.set_option('display.max_rows', 200)
db = sqlite3.connect(f"file:{os.path.join(ROOT, 'central', 'research.db')}?mode=ro", uri=True)


def q(sql, *a):
    return pd.read_sql_query(sql, db, params=a)


# ---------------------------------------------------------------- scroll catalogue
gi = q("SELECT item_id, name, info FROM game_items WHERE item_id BETWEEN 2040000 AND 2049999")
WEAPONS = ("Sword", "Axe", "Blunt", "Dagger", "Spear", "Polearm", "Bow", "Crossbow", "Claw", "Wand", "Staff")


def parse(r):
    base, tier = r['name'].split(' Scroll: ')
    info = json.loads(r['info']) if r['info'] else {}
    inc = [v for k, v in info.items() if k.startswith('inc')]
    g = group_of(r['name'])
    if base.startswith('Pet Equip'):
        slot = 'Pet Equip'
    elif any(w in base for w in WEAPONS):
        slot = 'Weapon'
    else:
        slot = base.split()[0]
    sub = g
    if g == 'attack':
        sub = {'Gloves': 'gloves ' + ('MATT' if 'Magic' in base else 'ATT'),
               'Weapon': 'weapon ' + ('MATT' if 'Magic' in base else 'ATT')}.get(slot, g)
    if g == 'main stat':
        sub = 'main stat ' + slot.lower()
    return pd.Series({'base': base, 'tier': tier, 'slot': slot, 'grp': g, 'sub': sub,
                      'inc': inc[0] if inc else np.nan, 'success': info.get('success', np.nan)})


cat = pd.concat([gi, gi.apply(parse, axis=1)], axis=1).set_index('item_id')
tid = trade_items.tradeable_ids(db)

# ---------------------------------------------------------------- sales
s = q("SELECT kind, COALESCE(quantity, 1) qty, unit_price * 1.0 / bundle_size price, mesos, item_id, category, "
      "req_level, is_cash, seen_at, julianday(seen_at) jd, channel FROM sales")
s['day'] = s.seen_at.str[:10]
s['seen'] = ~s.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))
s['lp'] = np.log10(s.price)


def segment(r):
    if r.item_id in cat.index:
        return 'scroll'
    if tid.get(r.item_id) == 'NX':
        return 'NX'
    return {'Equip': 'Equip (non-NX)', 'Etc': 'Etc', 'Use': 'Use (non-scroll)'}.get(r.category, 'other')


s['seg'] = [segment(r) for r in s[['item_id', 'category']].itertuples()]
sc = s[s.seg == 'scroll'].join(cat[['base', 'tier', 'slot', 'grp', 'sub', 'inc', 'success']], on='item_id')

DENSE = ('2026-10-10', '2026-10-11')
print('=== 1. Scroll turnover per day on the dense days (10-10, 10-11), by stat group ===')
d = sc[sc.day.isin(DENSE)]
tot_m = d.mesos.sum()
t = d.groupby('grp').agg(items=('item_id', 'nunique'), sales=('kind', 'size'), seen_sales=('seen', 'sum'),
                         units=('qty', 'sum'), mesos=('mesos', 'sum'), med_price=('price', 'median'))
t['sales/day'] = t.sales / 2
t['units/day'] = t.units / 2
t['Mmesos/day'] = t.mesos / 2e6
t['mesos share'] = (t.mesos / tot_m).round(3)
t['sofs share'] = (1 - t.seen_sales / t.sales).round(2)
print(t.drop(columns=['mesos', 'units', 'sales']).sort_values('Mmesos/day', ascending=False).round(1))
print('\n--- by sub-group (attack split by slot, main stat by slot) ---')
t2 = d.groupby('sub').agg(items=('item_id', 'nunique'), sales=('kind', 'size'), mesos=('mesos', 'sum'),
                          med_price=('price', 'median'))
t2['sales/day'] = t2.sales / 2
t2['Mmesos/day'] = t2.mesos / 2e6
t2['mesos share'] = (t2.mesos / tot_m).round(3)
print(t2.drop(columns=['mesos', 'sales']).sort_values('Mmesos/day', ascending=False).round(1))
print('\n--- by tier ---')
t3 = d.groupby('tier').agg(items=('item_id', 'nunique'), sales=('kind', 'size'), mesos=('mesos', 'sum'),
                           med_price=('price', 'median'))
t3['sales/day'] = t3.sales / 2
t3['Mmesos/day'] = t3.mesos / 2e6
t3['mesos share'] = (t3.mesos / tot_m).round(3)
print(t3.drop(columns=['mesos', 'sales']).round(1))
print('\n--- main stat by stat (STR/DEX/INT/LUK) ---')
ms = d[d.grp == 'main stat'].copy()
ms['stat'] = ms.base.str.split().str[-1]
t4 = ms.groupby('stat').agg(items=('item_id', 'nunique'), sales=('kind', 'size'), mesos=('mesos', 'sum'),
                            med_price=('price', 'median'))
t4['sales/day'] = t4.sales / 2
t4['Mmesos/day'] = t4.mesos / 2e6
print(t4.drop(columns=['mesos', 'sales']).round(1))
print('\n--- top 20 scrolls by mesos/day (dense days) ---')
t5 = d.groupby('item_id').agg(sales=('kind', 'size'), mesos=('mesos', 'sum'), med_price=('price', 'median'))
t5 = t5.join(cat[['name', 'grp']])
t5['sales/day'] = t5.sales / 2
t5['Mmesos/day'] = t5.mesos / 2e6
t5 = t5.sort_values('Mmesos/day', ascending=False)
print(t5[['name', 'grp', 'sales/day', 'med_price', 'Mmesos/day']].head(20).round(1).to_string())
print('scroll kinds with no sale at all in the snapshot:', int((~cat.index.isin(sc.item_id.unique())).sum()),
      'of', len(cat), '; by tier:', cat[~cat.index.isin(sc.item_id.unique())].tier.value_counts().to_dict())

# ---------------------------------------------------------------- tier ladder
print('\n=== 2. Tier ladder: median seen-sale price over the last 36 h, per base, relative to Lesser ===')
last = sc[(sc.jd >= sc.jd.max() - 1.5) & sc.seen]
med = last.groupby(['base', 'tier']).price.median().unstack()
n = last.groupby(['base', 'tier']).size().unstack()
med = med.where(n >= 3)
cols = [c for c in ('Lesser', 'Intermediate', 'Greater', 'Chaos') if c in med.columns]
med = med[cols]
rel = med.div(med['Lesser'], axis=0)
print('median ratio to Lesser (bases with >= 3 seen sales of both):',
      {c: (round(float(rel[c].median()), 2), int(rel[c].notna().sum())) for c in cols})
# price per expected stat point per upgrade slot: Lesser 1.0 x inc, Intermediate 0.6 x 2 inc ...
exp_pts = cat.groupby(['base', 'tier']).apply(lambda g: float(g.inc.iloc[0] * g.success.iloc[0] / 100)).unstack()[cols]
ppp = (med / exp_pts)
print('median price per expected stat point (same bases):', {c: round(float(ppp[c].median())) for c in cols
                                                               if ppp[c].notna().any()})
show = med.join(cat.drop_duplicates('base').set_index('base')[['grp']]).sort_values('Intermediate', ascending=False)
print(show.round(0).head(25).to_string())

# ---------------------------------------------------------------- 6-hour price index with item fixed effects
J0 = float(db.execute("SELECT julianday('2026-10-09T18:00:00-06:00')").fetchone()[0])


def index(df, min_n=5):
    """log10 price ~ item + 6-h bucket, fitted on item-bucket medians weighted by sqrt(n); returns {bucket: %}."""
    df = df[(df.jd >= J0)].copy()
    df['b'] = ((df.jd - J0) * 4).astype(int)
    cell = df.groupby(['item_id', 'b']).lp.agg(['median', 'size']).reset_index()
    keep = cell.groupby('item_id').b.transform('nunique') >= 2
    cell = cell[keep & (cell.groupby('item_id')['size'].transform('sum') >= min_n)]
    if cell.empty:
        return pd.Series(dtype=float), 0, pd.Series(dtype=float)
    items = sorted(cell.item_id.unique())
    bs = sorted(cell.b.unique())
    X = np.zeros((len(cell), len(items) + len(bs) - 1))
    ii = {v: k for k, v in enumerate(items)}
    bb = {v: k for k, v in enumerate(bs)}
    for r, (it, b) in enumerate(zip(cell.item_id, cell.b)):
        X[r, ii[it]] = 1
        if bb[b] > 0:
            X[r, len(items) + bb[b] - 1] = 1
    w = np.sqrt(cell['size'].values)
    coef, *_ = np.linalg.lstsq(X * w[:, None], cell['median'].values * w, rcond=None)
    eff = np.r_[0.0, coef[len(items):]]
    nb = cell.groupby('b')['size'].sum()
    return pd.Series(eff, index=bs), len(items), nb


def label(b):
    h = 18 + 6 * b
    return f"10-{9 + h // 24:02d} {h % 24:02d}h"


def slope(ser, b_from, b_to):
    """%/day from a least-squares line through the index buckets in [b_from, b_to]."""
    x = ser[(ser.index >= b_from) & (ser.index <= b_to)]
    if len(x) < 3:
        return np.nan
    k = np.polyfit(x.index / 4.0, x.values, 1)[0]
    return 100 * (10 ** k - 1)


print('\n=== 3. Within-item price index, seen sales (sold / partial), 6-h buckets from 10-09 18h local ===')
print('    (index in % vs the first bucket; slope = %/day by a line through 10-09 18h..10-11 06h and 10-11 06h..10-12 12h)')
seen = s[s.seen]
segs = {'scroll (all)': seen.seg == 'scroll', 'NX': seen.seg == 'NX', 'Equip (non-NX)': seen.seg == 'Equip (non-NX)',
        'Etc': seen.seg == 'Etc', 'Use (non-scroll)': seen.seg == 'Use (non-scroll)'}
scs = seen[seen.seg == 'scroll'].join(cat[['grp', 'sub', 'tier']], on='item_id')
for g in ('attack', 'main stat', 'pet', 'accuracy', 'defence', 'speed/jump'):
    segs[f'scroll {g}'] = pd.Series(seen.index.isin(scs[scs.grp == g].index), index=seen.index)
for sg in ('weapon ATT', 'weapon MATT', 'main stat earring', 'main stat overall', 'main stat cape'):
    segs[f'scroll {sg}'] = pd.Series(seen.index.isin(scs[scs['sub'] == sg].index), index=seen.index)
for tr in ('Lesser', 'Intermediate', 'Greater', 'Chaos'):
    segs[f'scroll tier {tr}'] = pd.Series(seen.index.isin(scs[scs.tier == tr].index), index=seen.index)
rows = []
allb = None
for name, m in segs.items():
    ser, nitems, nb = index(seen[m])
    if ser.empty:
        continue
    pct = 100 * (10 ** ser - 1)
    rows.append({'segment': name, 'items': nitems, 'sales': int(nb.sum()),
                 '%/day first half': round(slope(ser, 0, 5), 1), '%/day second half': round(slope(ser, 5, 10), 1),
                 **{label(b): round(v) for b, v in pct.items() if nb.get(b, 0) >= 15}})
idx = pd.DataFrame(rows).set_index('segment')
print(idx.to_string())

# ---------------------------------------------------------------- supply vs sales
print('\n=== 4. Supply: new scroll offers per day vs units sold per day (dense days), by group ===')
L = q("SELECT l.item_id, l.position, l.quantity, l.price * 1.0 / l.bundle_size price, l.sold, s.session_id, s.seller, "
      "substr(s.scanned_at, 1, 10) day, julianday(s.scanned_at) jd FROM listings l JOIN scans s ON s.id = l.scan_id "
      "WHERE s.excluded IS NULL AND (l.item_id BETWEEN 2040000 AND 2049999 OR l.item_id IN (%s))"
      % ','.join(str(i) for i, k in tid.items() if k == 'NX'))
L = L[L.price < 1e7]
L['seg'] = np.where(L.item_id.between(2040000, 2049999), 'scroll', 'NX')
off = L.groupby(['session_id', 'position', 'item_id', 'seg']).agg(first_day=('day', 'min'), units=('quantity', 'max'),
                                                                 first_jd=('jd', 'min'), last_jd=('jd', 'max'),
                                                                 ever_sold=('sold', 'max'), price=('price', 'median')
                                                                 ).reset_index()
off['units'] = off.units.clip(lower=1)
off = off.join(cat[['grp', 'tier']], on='item_id')
off.loc[off.seg == 'NX', 'grp'] = 'NX'
o = off[off.first_day.isin(DENSE)].groupby('grp').agg(new_offers=('units', 'size'), new_units=('units', 'sum'))
sold_all = pd.concat([sc[sc.day.isin(DENSE)].assign(g=lambda x: x.grp),
                      s[(s.seg == 'NX') & s.day.isin(DENSE)].assign(g='NX')])
u = sold_all.groupby('g').agg(units_sold=('qty', 'sum'))
sup = o.join(u)
sup['new units/day'] = sup.new_units / 2
sup['units sold/day'] = sup.units_sold / 2
sup['sold / new'] = (sup.units_sold / sup.new_units).round(2)
# live overhang: offers seen in the last 12 h of the snapshot and never seen sold, in units, vs units sold per day
end = L.jd.max()
live = off[(off.last_jd >= end - 0.5) & (off.ever_sold == 0)].groupby('grp').units.sum()
sup['live units (last 12 h)'] = live
sup['days of supply'] = (sup['live units (last 12 h)'] / sup['units sold/day']).round(1)
sup = sup.round({'new units/day': 0, 'units sold/day': 0})
print(sup[['new units/day', 'units sold/day', 'sold / new', 'live units (last 12 h)', 'days of supply']]
      .sort_values('units sold/day', ascending=False).to_string())
print('   sold / new by tier (scrolls):',
      (sc[sc.day.isin(DENSE)].groupby('tier').qty.sum() /
       off[off.first_day.isin(DENSE) & (off.seg == 'scroll')].groupby('tier').units.sum()).round(2).to_dict())

# ---------------------------------------------------------------- player progression
print('\n=== 5. How far players have levelled: req_level of non-NX equipment sold (all kinds), by day ===')
eq = s[(s.seg == 'Equip (non-NX)') & s.req_level.notna()]
pr = eq.groupby('day').req_level.agg(['size', 'median', lambda v: v.quantile(.9), 'max',
                                      lambda v: (v >= 50).mean(), lambda v: (v >= 70).mean()])
pr.columns = ['sales', 'median lvl', 'p90 lvl', 'max lvl', 'share >= 50', 'share >= 70']
print(pr.round(3).to_string())
eqm = eq[eq.day.isin(DENSE)].copy()
eqm['band'] = pd.cut(eqm.req_level, [-1, 19, 29, 39, 49, 59, 69, 200],
                     labels=['0-19', '20-29', '30-39', '40-49', '50-59', '60-69', '70+'])
print('dense-day equipment mesos by req_level band:',
      (eqm.groupby('band', observed=True).mesos.sum() / eqm.mesos.sum()).round(3).to_dict())
print('equipment req_level index of listings (median lvl of new equipment offers by day):')
le = q("SELECT substr(s.scanned_at, 1, 10) day, g.req_level lvl FROM listings l JOIN scans s ON s.id = l.scan_id "
       "JOIN game_items g ON g.item_id = l.item_id WHERE g.category = 'Equip' AND g.is_cash = 0 AND l.position = 0 "
       "AND g.req_level IS NOT NULL")
print(le.groupby('day').lvl.agg(['size', 'median', lambda v: v.quantile(.9)]).to_string())

# ---------------------------------------------------------------- fraction of items rising, last day
print('\n=== 6. Breadth: share of items whose median seen price rose 10-11 -> 10-12, by segment / group ===')
b = seen[seen.day.isin(('2026-10-11', '2026-10-12'))].copy()
b = b.join(cat[['grp']], on='item_id')
b['g'] = np.where(b.seg == 'scroll', 'scroll ' + b.grp.fillna(''), b.seg)
mm = b.groupby(['g', 'item_id', 'day']).lp.agg(['median', 'size']).reset_index()
mm = mm[mm['size'] >= 3].pivot_table(index=['g', 'item_id'], columns='day', values='median').dropna()
ch = (mm['2026-10-12'] - mm['2026-10-11'])
print(ch.groupby(level=0).agg(['size', lambda v: (v > 0).mean(), lambda v: 100 * (10 ** v.median() - 1)])
      .rename(columns={'size': 'items', '<lambda_0>': 'share up', '<lambda_1>': 'median %'}).round(2).to_string())

# ---------------------------------------------------------------- asks rise too (not only sales)
print(chr(10) + '=== 7. Ask-side check: within-item index of the 20th-percentile ask per item and 6-h bucket ===')
L['b'] = ((L.jd - J0) * 4).astype(int)
la = L[(L.jd >= J0) & (L.sold == 0)].drop_duplicates(['session_id', 'position', 'b'])
a20 = la.groupby(['seg', 'item_id', 'b']).price.agg(lambda v: np.quantile(v, .2)).rename('p').reset_index()
a20['lp'] = np.log10(a20.p)
for sg in ('scroll', 'NX'):
    x = a20[a20.seg == sg].rename(columns={'b': 'bb'})
    x['jd'] = J0 + (x.bb + 0.5) / 4
    ser, nitems, nb = index(x, min_n=3)
    print(sg, 'items', nitems, ' %/day first half', round(slope(ser, 0, 5), 1), ' second half', round(slope(ser, 5, 10), 1),
          {label(b): round(float(100 * (10 ** v - 1))) for b, v in ser.items()})

# ---------------------------------------------------------------- weapon types: class popularity vs scroll demand
print(chr(10) + '=== 8. Weapon types: equipment sales vs attack-scroll sales (dense days, per day) ===')
wq = q("SELECT g.sub_category wt, COUNT(*) n FROM sales x JOIN game_items g ON g.item_id = x.item_id "
       "WHERE g.category = 'Equip' AND g.sub_category = 'Weapon' AND g.is_cash = 0 AND substr(x.seen_at, 1, 10) IN (?, ?) "
       "GROUP BY 1", *DENSE)
wname = q("SELECT x.item_type wt, COUNT(*) n FROM sales x JOIN game_items g ON g.item_id = x.item_id "
          "WHERE g.category = 'Equip' AND g.sub_category = 'Weapon' AND g.is_cash = 0 AND substr(x.seen_at, 1, 10) IN (?, ?) "
          "GROUP BY 1 ORDER BY 2 DESC", *DENSE)
wname['equip sales/day'] = wname.n / 2
ws = d[d['sub'].isin(('weapon ATT', 'weapon MATT'))].copy()
ws['wt'] = ws.base.str.replace(' Magic Attack', '').str.replace(' Attack', '')
wsg = ws.groupby('wt').agg(scroll_sales=('kind', 'size'), mesos=('mesos', 'sum'))
wsg['scroll sales/day'] = wsg.scroll_sales / 2
wsg['scroll Mmesos/day'] = (wsg.mesos / 2e6).round(1)
print(wname[['wt', 'equip sales/day']].to_string(index=False))
print(wsg[['scroll sales/day', 'scroll Mmesos/day']].sort_values('scroll Mmesos/day', ascending=False).to_string())

# ---------------------------------------------------------------- gloves attack: the classic top scroll, how thin
print(chr(10) + '=== 9. Gloves Attack / Magic Attack scrolls: offers and sales over the whole snapshot ===')
gl = cat[cat.base.str.startswith('Gloves') & cat.grp.eq('attack')].index
og = off[off.item_id.isin(gl)].groupby('item_id').agg(offers=('units', 'size'), units=('units', 'sum'),
                                                      med_ask=('price', 'median'))
sg_ = sc[sc.item_id.isin(gl)].groupby('item_id').agg(sales=('kind', 'size'), med_sale=('price', 'median'))
print(og.join(sg_, how='outer').join(cat[['name']]).to_string())
