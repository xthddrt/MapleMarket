"""Do the traded items hold or gain value? Price, supply and demand trends per scroll stat group and NX type over the
central snapshot (central/research.db, read-only). Analysis only; changes nothing.

    .venv-research/Scripts/python.exe research/scrolls/wf_appreciation.py

Price, per item (log10), three ways, then a trend per item (OLS slope of log price on time, in days) and per group
(item-equal mean and median of the item slopes, 95% bootstrap over items; also turnover-weighted):
    seen   the sales watched happen (kind sold / partial, fat fingers out), at seen_at
    ask20  the 20th percentile of the live book on an hourly grid (each listing's latest reading, read < 6 h before and
           not seen gone; >= 3 asks): fair_simple's A
    ask50  the median of that book
    fair   fair_simple's fair (with its trend) on the same hourly grid
plus a 12-hour time-dummy index per group (log p[item, bin] = a[item] + d[bin], cells = item-bin medians).
Supply: units listed per complete room crawl (each crawl sees every shop of one room once). Demand: units sold
(sold / partial / sold-on-first-sight with an earlier scan of the seller; first-visit SOFS left out: they can be
days old) per room-hour watched, and per day in the same clock window (00:00-10:27 local) on 10-10 / 10-11 / 10-12.
Times are local (-06:00). The main window is 10-10 00:00 -> 10-12 10:27 (18 channels scraped throughout).
"""
import os
import re
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, 'research', 'fairprice'), os.path.join(REPO, 'research', 'fairprice', 'harness'),
                os.path.join(REPO, 'research'), os.path.join(REPO, 'research', 'scrolls'), REPO]
import fair_simple as FS  # noqa: E402
import fair_v3  # noqa: E402
import trade_items  # noqa: E402
from data import load_events, T_END  # noqa: E402
from scroll_demand import group_of  # noqa: E402

pd.set_option('display.width', 220)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 300)

DB = os.path.join(REPO, 'central', 'research.db')
JD0 = pd.Timestamp('2026-10-10 06:00', tz='UTC').to_julian_date()      # local 2026-10-10 00:00 (-06:00)
X_END = T_END - JD0                                                     # ~2.435 days (10-12 10:27 local)
W0 = 0.0                                                                # main window start (10-10 00:00 local)
X_BUY = (pd.Timestamp('2026-10-12 03:17', tz='UTC').to_julian_date() - JD0)   # our first buy order (10-11 21:17 local)
GRID = np.arange(-0.5, X_END, 1 / 24)                                   # hourly, from 10-09 12:00 local
RNG = np.random.default_rng(12345)
B = 2000

NX_TYPE = {'Cap': 'NX hat', 'Coat': 'NX top', 'Pants': 'NX bottom', 'Longcoat': 'NX overall', 'Shoes': 'NX shoes',
           'Weapon': 'NX weapon', 'Ring': 'NX ring', 'Cape': 'NX cape', 'Glove': 'NX glove',
           'Accessory': 'NX accessory', 'PetEquip': 'NX pet equip'}
SLOTS = ['Pet Equip', 'Overall Armor', 'Hat', 'Earring', 'Topwear', 'Bottomwear', 'Shoes', 'Gloves', 'Shield', 'Cape']
TIERS = {'Lesser': '100%', 'Intermediate': '60%', 'Greater': '10%', 'Chaos': 'chaos 10%'}


def pct(x):
    return 100 * (10 ** np.asarray(x, float) - 1)


def slot_of(name):
    for s in SLOTS:
        if name.startswith(s):
            return s
    return 'weapon'


def classify(db, keys):
    """key -> (family, group): family 'scroll' / 'NX' / 'control'; group = stat group, NX type or segment."""
    traded = trade_items.tradeable_ids(db)
    gi = pd.read_sql('SELECT item_id, name, category, sub_category FROM game_items', db).drop_duplicates('item_id')
    gi = gi.set_index('item_id')
    out = {}
    for k, iid, seg in zip(keys.key, keys.item_id, keys.segment):
        iid = int(iid)
        name = gi.name.get(iid) or ''
        t = traded.get(iid)
        if t == 'stat scroll':
            out[k] = ('scroll', group_of(name), name)
        elif t == 'NX':
            if gi.category.get(iid) == 'Equip':
                g = NX_TYPE.get(gi.sub_category.get(iid), 'NX other equip')
            elif name == 'Selective 5-slot Coupon':
                g = 'NX 5-slot coupon'
            else:
                g = 'NX use/coupons'
            out[k] = ('NX', g, name)
        elif seg in ('Etc', 'Use', 'Equip'):
            out[k] = ('control', seg, name)
    return out


def book_stats(q, grid_jd):
    """Per grid time: 20th / 50th percentile ask (log10), live listings, live units; book as fair_simple's A."""
    qt, qlp, qlin, qty = q['t'], q['lp'], q['lin'], q['qty']
    qvu = np.where(np.isnan(q['vu']), np.inf, q['vu'])
    a20 = np.full(len(grid_jd), np.nan)
    a50 = np.full(len(grid_jd), np.nan)
    for i, t in enumerate(grid_jd):
        lo, hi = np.searchsorted(qt, t - FS.AGE_CAP, side='right'), np.searchsorted(qt, t, side='left')
        if hi - lo < FS.MIN_ASKS:
            continue
        lin = qlin[lo:hi][::-1]
        _, first = np.unique(lin, return_index=True)
        idx = lo + (hi - lo - 1 - first)
        idx = idx[qvu[idx] > t]
        x = np.sort(qlp[idx])
        if len(x) >= FS.MIN_ASKS:
            a20[i] = x[min(int(FS.ASK_Q * len(x)), len(x) - 1)]
            a50[i] = np.median(x)
    return a20, a50


def ols_slope(x, y):
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 3:
        return np.nan, 0, 0.0
    xm = x.mean()
    sxx = ((x - xm) ** 2).sum()
    if sxx <= 0:
        return np.nan, len(x), 0.0
    return float(((x - xm) * (y - y.mean())).sum() / sxx), len(x), float(x.max() - x.min())


def boot(vals, w=None, stat='mean'):
    """95% CI over items (resampled with replacement)."""
    vals = np.asarray(vals, float)
    n = len(vals)
    if n < 2:
        return np.nan, np.nan
    idx = RNG.integers(0, n, size=(B, n))
    v = vals[idx]
    if stat == 'median':
        r = np.median(v, axis=1)
    elif w is not None:
        ww = np.asarray(w, float)[idx]
        r = (v * ww).sum(1) / ww.sum(1)
    else:
        r = v.mean(1)
    return tuple(np.percentile(r, [2.5, 97.5]))


def fe_index(cells, ref_bin):
    """Time-dummy index: y = a_item + d_bin (alternating means); d relative to ref_bin."""
    c = cells.copy()
    d = pd.Series(0.0, index=sorted(c.bin.unique()))
    for _ in range(100):
        a = (c.y - c.bin.map(d)).groupby(c.item).mean()
        d_new = (c.y - c.item.map(a)).groupby(c.bin).mean()
        if np.allclose(d_new.values, d.reindex(d_new.index).values, atol=1e-7):
            d = d_new
            break
        d = d_new
    return d - d.get(ref_bin, 0.0)


def main():
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    ev = fair_v3.item_events(load_events(index=False))
    cls = classify(db, ev.keys)
    traded_groups = {k: (FS.SCROLLS if f == 'scroll' else FS.NX) for k, (f, _, _) in cls.items() if f != 'control'}
    fm = FS.FairModel(traded_groups, None).prepare(ev)      # (sigma not needed; fair doesn't depend on it)
    grid_jd = JD0 + GRID

    S = ev.sales[ev.sales.key.isin(cls)].copy()
    S['x'] = S.t_known - JD0
    Q = ev.quotes[ev.quotes.key.isin(cls)]
    qg = {k: g for k, g in Q.groupby('key')}

    # ------------------------------------------------------------------ per-item series and slopes
    rows, hourly, cells = [], [], []
    for key, (fam, grp, name) in cls.items():
        rows_key = {'key': key, 'family': fam, 'group': grp, 'name': name}
        hourly_key = None
        q = qg.get(key)
        if q is not None and len(q) >= 3:
            q = q.sort_values('t')
            a20, a50 = book_stats({'t': q.t.values.astype(float), 'lp': q.lp.values.astype(float),
                                   'lin': pd.factorize(q.lineage_id)[0], 'qty': q.qty.values,
                                   'vu': q.valid_until.values.astype(float)}, grid_jd)
            hourly_key = pd.DataFrame({'key': key, 'x': GRID, 'ask20': a20, 'ask50': a50})
        if fam != 'control':
            st = fm._state(key)
            if st is not None:
                f = fm._smoothed(st, grid_jd)
                if hourly_key is None:
                    hourly_key = pd.DataFrame({'key': key, 'x': GRID, 'ask20': np.nan, 'ask50': np.nan})
                hourly_key['fair'] = f
        if hourly_key is not None:
            hourly.append(hourly_key)
        rows.append(rows_key)
    items = pd.DataFrame(rows).set_index('key')
    H = pd.concat(hourly, ignore_index=True)
    if 'fair' not in H:
        H['fair'] = np.nan

    seen = S[S.kind.isin(['sold', 'partial']) & ~S.fat_finger]
    Sg = {k: g for k, g in S.groupby('key')}
    seen_g = {k: g for k, g in seen.groupby('key')}
    Hg = {k: g for k, g in H.groupby('key')}

    def item_slopes(w0, w1):
        out = []
        for key in items.index:
            r = {'key': key}
            sk = seen_g.get(key)
            if sk is not None:
                m = (sk.x >= w0) & (sk.x <= w1)
                b, n, span = ols_slope(sk.x.values[m], sk.lp.values[m])
                r.update(seen=b if (n >= 8 and span >= 1.0) else np.nan, n_seen=n)
            ak = Sg.get(key)
            if ak is not None:
                m = (ak.x >= w0) & (ak.x <= w1)
                r['turnover'] = float((ak.price_each.values[m] * ak.quantity.values[m]).sum())
                r['n_sales'] = int(m.sum())
                r['med_price'] = float(np.median(ak.price_each.values[m])) if m.any() else np.nan
            hk = Hg.get(key)
            if hk is not None:
                m = (hk.x >= w0) & (hk.x <= w1)
                for col in ('ask20', 'ask50', 'fair'):
                    b, n, span = ols_slope(hk.x.values[m], hk[col].values[m])
                    r[col] = b if (n >= 24 and span >= 1.5) else np.nan
                r['ask_level'] = float(np.nanmedian(hk.ask50.values[m])) if np.isfinite(hk.ask50.values[m]).any() else np.nan
            out.append(r)
        return items.join(pd.DataFrame(out).set_index('key'))

    def group_table(it, metric, by='group', fams=('scroll', 'NX', 'control')):
        rows = []
        sub = it[it.family.isin(fams) & np.isfinite(it[metric])]
        order = list(sub.groupby(by)[metric].size().sort_values(ascending=False).index)
        allsets = [(f'ALL {f}', sub[sub.family == f]) for f in fams if (sub.family == f).any()]
        for lab, x in [(g, sub[sub[by] == g]) for g in order] + allsets:
            v = x[metric].values
            w = x.turnover.fillna(0).values + 1.0
            lo, hi = boot(v)
            mlo, mhi = boot(v, stat='median')
            wlo, whi = boot(v, w=w)
            rows.append({'group': lab, 'items': len(v), 'mean%/d': pct(v.mean()), 'CI': f'[{pct(lo):+.0f},{pct(hi):+.0f}]',
                         'median%/d': pct(np.median(v)), 'medCI': f'[{pct(mlo):+.0f},{pct(mhi):+.0f}]',
                         'turnover_w%/d': pct((v * w).sum() / w.sum()), 'twCI': f'[{pct(wlo):+.0f},{pct(whi):+.0f}]',
                         'share_up%': 100 * (v > 0).mean()})
        return pd.DataFrame(rows).round(1)

    it = item_slopes(W0, X_END)
    print(f'window 10-10 00:00 -> 10-12 10:27 local ({X_END:.2f} days); items with any data: {len(it)}')
    print('item counts by family:', it.family.value_counts().to_dict())
    for metric, lab in (('seen', 'watched sales (sold/partial)'), ('ask20', '20th pct live ask (fair_simple A)'),
                        ('ask50', 'median live ask'), ('fair', 'fair_simple fair')):
        fams = ('scroll', 'NX') if metric == 'fair' else ('scroll', 'NX', 'control')
        print(f'\n=== trend %/day, per-item OLS slope of log price on time; {lab}')
        print(group_table(it, metric, fams=fams).to_string(index=False))

    # robustness: end before our buying began; and include 10-09 PM
    print('\n=== robustness (item-equal mean %/day [95% CI]): main | ending 10-11 21:17 (before our first buy) | '
          'from 10-09 12:00')
    it_pre = item_slopes(W0, X_BUY)
    it_long = item_slopes(-0.5, X_END)
    mid = 1.25                                                          # 10-11 06:00 local
    print('\n=== is it fading? item-equal mean %/day [95% CI], first half (10-10 00:00 -> 10-11 06:00) vs second '
          '(10-11 06:00 -> 10-12 10:27); ask20 and fair need >= 24 hourly points over >= 1.5 d per half: relaxed '
          'here to >= 12 over >= 0.9 d')
    def half_slopes(w0, w1, metric):
        out = {}
        for key in items.index:
            hk = Hg.get(key) if metric != 'seen' else None
            if metric == 'seen':
                sk = seen_g.get(key)
                if sk is None:
                    continue
                m = (sk.x >= w0) & (sk.x <= w1)
                b, n, span = ols_slope(sk.x.values[m], sk.lp.values[m])
                if n >= 6 and span >= 0.6:
                    out[key] = b
            elif hk is not None:
                m = (hk.x >= w0) & (hk.x <= w1)
                b, n, span = ols_slope(hk.x.values[m], hk[metric].values[m])
                if n >= 12 and span >= 0.9:
                    out[key] = b
        return pd.Series(out, dtype=float)
    fr = []
    for metric in ('seen', 'ask20', 'fair'):
        a1, a2 = half_slopes(W0, mid, metric), half_slopes(mid, X_END, metric)
        for f in ('scroll', 'NX', 'control'):
            if metric == 'fair' and f == 'control':
                continue
            for g in sorted(items[items.family == f].group.unique()) + [f'ALL {f}']:
                ks = items.index[(items.family == f) & ((items.group == g) | g.startswith('ALL'))]
                both = [k for k in ks if k in a1.index and k in a2.index]
                if len(both) < 3:
                    continue
                v1, v2 = a1[both].values, a2[both].values
                l1, u1 = boot(v1)
                l2, u2 = boot(v2)
                j = RNG.integers(0, len(both), (B, len(both)))
                dd = pct(v2[j].mean(1)) - pct(v1[j].mean(1))
                fr.append({'metric': metric, 'group': g, 'items': len(both),
                           'first': f'{pct(v1.mean()):+.0f} [{pct(l1):+.0f},{pct(u1):+.0f}]',
                           'second': f'{pct(v2.mean()):+.0f} [{pct(l2):+.0f},{pct(u2):+.0f}]',
                           'second-first pts': f'{pct(v2.mean()) - pct(v1.mean()):+.0f} [{np.percentile(dd, 2.5):+.0f},{np.percentile(dd, 97.5):+.0f}]'})
    print(pd.DataFrame(fr).to_string(index=False))
    rb = []
    for metric in ('seen', 'ask20'):
        for f in ('scroll', 'NX', 'control'):
            for g in sorted(it[it.family == f].group.unique()) + [f'ALL {f}']:
                cells_ = []
                for x in (it, it_pre, it_long):
                    xx = x[(x.family == f) & ((x.group == g) | g.startswith('ALL')) & np.isfinite(x[metric])][metric].values
                    if len(xx) >= 3:
                        lo, hi = boot(xx)
                        cells_.append(f'{pct(xx.mean()):+5.0f} [{pct(lo):+.0f},{pct(hi):+.0f}] n={len(xx)}')
                    else:
                        cells_.append('-')
                if any(c != '-' for c in cells_):
                    rb.append({'metric': metric, 'family': f, 'group': g, 'main': cells_[0], 'pre-buy': cells_[1],
                               'from 10-09 PM': cells_[2]})
    print(pd.DataFrame(rb).to_string(index=False))

    # offensive vs defensive scrolls; the owner's idea: the most wanted stat of each slot
    sc = it[it.family == 'scroll'].copy()
    sc['slot'] = [slot_of(n) for n in sc.name]
    sc['tier'] = [TIERS.get(n.split(': ')[-1], '?') for n in sc.name]
    off = {'attack', 'main stat'}
    dfn = {'defence', 'hp/mp'}
    print('\n=== offensive (attack + main stat) minus defensive (defence + hp/mp) scrolls, %/day points, '
          'item-equal mean, 95% bootstrap CI')
    for metric in ('seen', 'ask20', 'ask50', 'fair'):
        a = sc[sc.group.isin(off) & np.isfinite(sc[metric])][metric].values
        b_ = sc[sc.group.isin(dfn) & np.isfinite(sc[metric])][metric].values
        if len(a) >= 3 and len(b_) >= 3:
            ia, ib = RNG.integers(0, len(a), (B, len(a))), RNG.integers(0, len(b_), (B, len(b_)))
            d = pct(a[ia].mean(1)) - pct(b_[ib].mean(1))
            print(f'  {metric:6} offensive {pct(a.mean()):+.1f}%/d (n={len(a)})  defensive {pct(b_.mean()):+.1f}%/d '
                  f'(n={len(b_)})  difference {pct(a.mean()) - pct(b_.mean()):+.1f} pts [{np.percentile(d, 2.5):+.1f}, '
                  f'{np.percentile(d, 97.5):+.1f}]')
    # premium within slot x tier (how wanted the stat is) vs trend
    sc['lvl'] = sc.ask_level.astype(float)                  # (log10 of the median live ask)
    sc['prem'] = sc.lvl - sc.groupby(['slot', 'tier']).lvl.transform('mean')
    print('\n=== the most wanted stat per slot: price premium within slot x tier (log10 median ask vs the slot-tier '
          'mean) vs trend; Spearman rho, 95% bootstrap')
    from scipy.stats import spearmanr
    for metric in ('seen', 'ask20', 'ask50'):
        x = sc[np.isfinite(sc[metric]) & np.isfinite(sc.prem) & (sc.groupby(['slot', 'tier']).lvl.transform('size') > 1)]
        if len(x) < 8:
            continue
        rho = spearmanr(x.prem, x[metric]).correlation
        bs = []
        for _ in range(500):
            j = RNG.integers(0, len(x), len(x))
            bs.append(spearmanr(x.prem.values[j], x[metric].values[j]).correlation)
        top = x[x.prem >= x.groupby(['slot', 'tier']).prem.transform('max') - 1e-12]
        rest = x.drop(top.index)
        print(f'  {metric:6} n={len(x)} rho={rho:+.2f} [{np.nanpercentile(bs, 2.5):+.2f},{np.nanpercentile(bs, 97.5):+.2f}]'
              f'; top-priced stat of its slot-tier {pct(top[metric].mean()):+.1f}%/d (n={len(top)}) vs the rest '
              f'{pct(rest[metric].mean()):+.1f}%/d (n={len(rest)})')
    print('  price level (log10 median ask, across all scrolls) vs trend:')
    for metric in ('seen', 'ask20', 'ask50'):
        x = sc[np.isfinite(sc[metric]) & np.isfinite(sc.lvl)]
        rho = spearmanr(x.lvl, x[metric]).correlation
        bs = [spearmanr(x.lvl.values[j], x[metric].values[j]).correlation
              for j in (RNG.integers(0, len(x), len(x)) for _ in range(500))]
        print(f'  {metric:6} n={len(x)} rho={rho:+.2f} [{np.nanpercentile(bs, 2.5):+.2f},{np.nanpercentile(bs, 97.5):+.2f}]')
    print('\n=== scrolls by slot and by success tier (ask20 / seen, item-equal mean %/day, items)')
    for by in ('slot', 'tier'):
        t = sc.groupby(by).agg(items_ask=('ask20', lambda v: int(np.isfinite(v).sum())),
                               ask20=('ask20', lambda v: pct(np.nanmean(v))),
                               items_seen=('seen', lambda v: int(np.isfinite(v).sum())),
                               seen=('seen', lambda v: pct(np.nanmean(v))),
                               med_ask=('ask_level', 'median'))
        print(t.round(1).to_string())
    print('\n=== scrolls by price level (median ask in the window): item-equal mean %/day')
    sc['tierp'] = pd.cut(10 ** sc.ask_level, [0, 3e3, 1e4, 3e4, 1e5, 1e9], labels=['<3k', '3-10k', '10-30k', '30-100k', '>100k'])
    print(sc.groupby('tierp', observed=True).agg(items=('ask20', lambda v: int(np.isfinite(v).sum())),
                                                 ask20=('ask20', lambda v: pct(np.nanmean(v))),
                                                 n_seen=('seen', lambda v: int(np.isfinite(v).sum())),
                                                 seen=('seen', lambda v: pct(np.nanmean(v)))).round(1).to_string())

    # ------------------------------------------------------------------ 12-hour time-dummy indexes
    print('\n=== 12-hour index (time dummies, % vs 10-10 00-12h): bins are local half-days')
    binlab = {b: (pd.Timestamp('2026-10-10') + pd.Timedelta(days=b)).strftime('%m-%d ') + ('AM' if b % 1 == 0 else 'PM')
              for b in np.arange(-1.0, 3.0, 0.5)}
    seen2 = seen.assign(bin=np.floor(seen.x * 2) / 2)
    seen2 = seen2[seen2.bin >= -0.5]
    Hb = H.assign(bin=np.floor(H.x * 2) / 2)
    out = []
    for metric in ('seen', 'ask20', 'fair'):
        if metric == 'seen':
            c = seen2.groupby(['key', 'bin']).lp.agg(['median', 'size']).reset_index()
            c = c[c['size'] >= 2].rename(columns={'median': 'y', 'key': 'item'})
        else:
            c = Hb.groupby(['key', 'bin'])[metric].mean().dropna().reset_index().rename(columns={metric: 'y', 'key': 'item'})
        c['fam'] = c.item.map(lambda k: cls[k][0])
        c['grp'] = c.item.map(lambda k: cls[k][1])
        for lab, sel in ([('ALL scroll', c.fam == 'scroll'), ('ALL NX', c.fam == 'NX'), ('ALL control', c.fam == 'control')]
                         + [(g, (c.grp == g)) for g in ('attack', 'main stat', 'accuracy', 'defence', 'hp/mp', 'pet',
                                                        'speed/jump', 'evasion', 'crit', 'NX hat', 'NX top',
                                                        'NX bottom', 'NX overall', 'NX shoes', 'NX weapon', 'NX ring',
                                                        'NX 5-slot coupon', 'Etc', 'Use', 'Equip')]):
            cc = c[sel]
            if cc.item.nunique() < 2 or (cc.bin == 0.0).sum() == 0:
                continue
            d = fe_index(cc, 0.0)
            row = {'metric': metric, 'group': lab, 'items': cc.item.nunique()}
            row.update({binlab[b]: round(float(pct(v)), 0) for b, v in d.items() if b in binlab})
            out.append(row)
    print(pd.DataFrame(out).to_string(index=False))

    # ------------------------------------------------------------------ supply: units listed per complete crawl
    cr = pd.read_sql("SELECT id, started_at, channel, room, finished_all, shops_logged FROM crawls", db)
    cr['x'] = (pd.to_datetime(cr.started_at, utc=True).map(lambda t: t.to_julian_date()) - JD0)
    cr = cr.sort_values('x')
    cr['gap_h'] = cr.groupby(['channel', 'room']).x.diff() * 24
    lst = pd.read_sql(
        "SELECT l.item_id, l.quantity, l.price, l.bundle_size, s.crawl_id, s.seller FROM listings l "
        "JOIN scans s ON s.id = l.scan_id WHERE l.sold = 0 AND l.item_id IS NOT NULL AND s.excluded IS NULL "
        "AND s.crawl_id IS NOT NULL", db)
    k2 = {int(k): v for k, v in cls.items()}
    lst = lst[lst.item_id.isin(k2.keys())]
    lst = lst[(lst.price / lst.bundle_size.clip(lower=1)) < 1e7]
    lst['fam'] = lst.item_id.map(lambda i: k2[i][0])
    lst['grp'] = lst.item_id.map(lambda i: k2[i][1])
    full = cr[(cr.finished_all == 1) & (cr.x >= -0.5)].copy()
    full['bin'] = np.floor(full.x * 2) / 2
    lst = lst[lst.crawl_id.isin(full.id)]

    def per_crawl(col, val):
        u = lst[lst[col] == val].groupby('crawl_id').quantity.sum()
        return full.id.map(u).fillna(0).values

    print(f'\n=== supply: units listed per complete room crawl (mean per 12h bin), {len(full)} complete crawls; '
          'trend = OLS slope of log(units) per crawl-bin mean on time, 10-10 AM .. 10-12 AM; CI = bootstrap over crawls')
    sup_rows = []
    targets = [('fam', 'scroll'), ('fam', 'NX'), ('fam', 'control')] + \
              [('grp', g) for g in ('attack', 'main stat', 'accuracy', 'defence', 'hp/mp', 'pet', 'speed/jump',
                                    'evasion', 'crit', 'NX hat', 'NX top', 'NX bottom', 'NX overall', 'NX shoes',
                                    'NX weapon', 'NX ring', 'NX cape', 'NX glove', 'NX accessory', 'NX 5-slot coupon',
                                    'NX use/coupons', 'Etc', 'Use', 'Equip')]
    fb = full.bin.values
    use = fb >= 0.0
    bins_ = np.array(sorted(set(fb[use])))
    xmid = bins_ + 0.25
    xmid[-1] = bins_[-1] + (X_END - bins_[-1]) / 2
    for col, val in targets + [('shops', 'shops logged')]:
        u = full.shops_logged.fillna(0).values if col == 'shops' else per_crawl(col, val)
        means = np.array([u[use & (fb == b)].mean() for b in bins_])
        if not np.all(means > 0):
            continue
        sl = np.polyfit(xmid, np.log10(means), 1)[0]
        bs = []
        groups_idx = [np.where(use & (fb == b))[0] for b in bins_]
        for _ in range(500):
            mm = np.array([u[RNG.choice(gi, len(gi))].mean() for gi in groups_idx])
            if np.all(mm > 0):
                bs.append(np.polyfit(xmid, np.log10(mm), 1)[0])
        same = [u[(fb >= d) & (fb < d + 1) & (full.x.values - d <= X_END - 2)].mean() for d in (0.0, 1.0, 2.0)]
        row = {'what': val, **{binlab[b]: round(m, 1) for b, m in zip(bins_, means)},
               'trend%/d': round(float(pct(sl)), 1),
               'CI': f'[{pct(np.percentile(bs, 2.5)):+.0f},{pct(np.percentile(bs, 97.5)):+.0f}]',
               '00-10:27 10-10/11/12': '/'.join(f'{v:.1f}' for v in same)}
        sup_rows.append(row)
    print(pd.DataFrame(sup_rows).to_string(index=False))

    # ------------------------------------------------------------------ demand: units sold
    sa = pd.read_sql("SELECT item_id, kind, COALESCE(quantity, 1) q, unit_price, bundle_size, seen_at, sold_after, "
                     "crawl_id FROM sales WHERE item_id IS NOT NULL", db)
    sa = sa[sa.item_id.isin(k2.keys())]
    sa['fam'] = sa.item_id.map(lambda i: k2[i][0])
    sa['grp'] = sa.item_id.map(lambda i: k2[i][1])
    sa['x'] = pd.to_datetime(sa.seen_at, utc=True).map(lambda t: t.to_julian_date()) - JD0
    sa['fresh'] = sa.kind.isin(['sold', 'partial']) | sa.sold_after.notna()
    sa['bin'] = np.floor(sa.x * 2) / 2
    cra = cr[cr.x >= -0.5].copy()
    cra['bin'] = np.floor(cra.x * 2) / 2
    room_h = cra.groupby('bin').gap_h.apply(lambda g: g.clip(upper=12).sum())     # room-hours watched per bin
    print('\n=== demand: fresh units sold (watched + SOFS with an earlier scan of the seller) per 100 room-hours '
          'watched (crawl gaps capped at 12 h), per 12h bin; same clock window 00:00-10:27 units on 10-10 / 10-11 / '
          '10-12 (all fresh kinds; watched only in brackets)')
    print('room-hours per bin:', {binlab[b]: int(v) for b, v in room_h.items() if b in binlab})
    dem = []
    for col, val in targets:
        x = sa[(sa[col] == val) & sa.fresh]
        per = x.groupby('bin').q.sum()
        rate = {binlab[b]: round(100 * per.get(b, 0) / room_h[b], 2) for b in room_h.index if b in binlab and b >= 0}
        b_use = [b for b in room_h.index if b >= 0]
        rr = np.array([per.get(b, 0) / room_h[b] for b in b_use])
        xm = np.array(b_use) + 0.25
        xm[-1] = b_use[-1] + (X_END - b_use[-1]) / 2
        sl = np.polyfit(xm, np.log10(np.maximum(rr, 1e-9)), 1)[0] if np.all(rr > 0) else np.nan
        same = []
        for d in (0.0, 1.0, 2.0):
            m = (x.x >= d) & (x.x <= d + X_END - 2)
            mw = m & x.kind.isin(['sold', 'partial'])
            same.append(f'{int(x.q[m].sum())} ({int(x.q[mw].sum())})')
        full_days = [int(x.q[(x.x >= d) & (x.x < d + 1)].sum()) for d in (0.0, 1.0)]
        ctl = sa[(sa.fam == 'control') & sa.fresh]
        rel = []
        for d in (0.0, 1.0, 2.0):
            m, mc = (x.x >= d) & (x.x <= d + X_END - 2), (ctl.x >= d) & (ctl.x <= d + X_END - 2)
            rel.append(1000 * x.q[m].sum() / mc.sum())
        mes = [x[(x.x >= d) & (x.x < d + 1)].pipe(lambda z: (z.q / z.bundle_size.clip(lower=1) * z.unit_price).sum() / 1e6)
               for d in (0.0, 1.0)]
        dem.append({'what': val, **rate, 'trend%/d': round(float(pct(sl)), 1) if np.isfinite(sl) else None,
                    '00-10:27 10-10/11/12': ' / '.join(same), 'full 10-10/10-11': '/'.join(map(str, full_days)),
                    'per 1000 ctl sales 10-10/11/12 (00-10:27)': '/'.join(f'{v:.2f}' for v in rel),
                    'Mmesos 10-10/10-11': '/'.join(f'{v:.1f}' for v in mes)})
    print(pd.DataFrame(dem).to_string(index=False))

    # share of the family's fresh units, per day (composition: coverage cancels)
    print('\n=== share of each family\'s fresh units sold, by day (00:00-24:00 local; 10-12 to 10:27)')
    sa_f = sa[sa.fresh & (sa.x >= 0)].assign(day=np.floor(sa.x))
    for f in ('scroll', 'NX'):
        t = sa_f[sa_f.fam == f].pivot_table(index='grp', columns='day', values='q', aggfunc='sum').fillna(0)
        print((100 * t / t.sum()).round(1).rename(columns=lambda d: f'10-{10 + int(d)}').to_string())

    # days of supply: units listed market-wide (units per crawl x 198 rooms) / fresh units sold per day
    print('\n=== rough days of supply (10-10..10-11): units listed per complete crawl x 198 rooms / fresh units sold per day')
    for col, val in targets:
        u = per_crawl(col, val)
        m = (full.x.values >= 0) & (full.x.values < 2)
        listed = u[m].mean() * 198
        sold = sa[(sa[col] == val) & sa.fresh & (sa.x >= 0) & (sa.x < 2)].q.sum() / 2
        if sold > 0:
            print(f'  {val:18} listed ~{listed:8.0f}  sold ~{sold:7.0f}/day  ->  {listed / sold:5.1f} days')
    return it


if __name__ == '__main__':
    main()
