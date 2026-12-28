"""Does our price sell? Sale probability of traded listings (stat scrolls by stat group, NX) by price / fair, from
the quote book (research/deepdive/quotes/quote_events.store.pkl: every unsold listing row at a usable scan and what the
shop's next look showed for it). Read-only on central/research.db and its caches; analysis only, changes nothing.

    .venv-research/Scripts/python.exe research/scrolls/wf_sellprob.py          (~15 s)

A "listing" here = one seller's row of one item at one price: a quote lineage (session:slot, carried across relists
by quote_book) split wherever its price changes. fair = fair_simple's causal fair (log10, data strictly before the
time asked), as the store's price uses it.

  A  fixed price, from first sight: listings binned by price / fair at first sight; Kaplan-Meier for "a sale"
     (sold / partial / relisted_then_sold), every other ending censored; plus the cumulative incidence of each ending
     (sale, repriced, withdrawn, shop closed) and an upper bound counting withdrawn + shop closed as sales.
     Left-truncated: a listing first seen in a first-visit shop may have been up for hours, and the cheap ones that
     sold before anyone looked are never seen unsold at all (they are the sold_on_first_sight sales).
  B  fresh listings (no left truncation): listings that appeared in a relisted shop session whose previous look was
     <= 6 h before, clocked from that previous look, including the rows already greyed at first sight (those sold
     inside the gap). Measured from the previous look, so "within 24 h" here is within 18-24 h of being listed.
  C  per-hour sale rate by CURRENT price / fair (each look-to-look interval at the price / fair of its start), the
     store's case (it reprices to the current fair about hourly): P(sold within T) = 1 - exp(-rate x T).
Our own buys (buy_orders 'bought ...') are censored at the look before, not counted as market sales.
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, 'research', 'fairprice'), os.path.join(REPO, 'research', 'fairprice', 'harness'),
                os.path.join(REPO, 'research'), os.path.join(REPO, 'research', 'scrolls'), REPO]
import mm_paths  # noqa: E402
import fair_simple as FS  # noqa: E402
import fair_v3  # noqa: E402
from data import load_events, T_END  # noqa: E402
from scroll_demand import group_of  # noqa: E402

pd.set_option('display.width', 220)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 200)

QE = os.path.join(REPO, 'research', 'deepdive', 'quotes', 'quote_events.store.pkl')   # (quote_book.store_path())
SALE = ('sold', 'partial', 'relisted_then_sold')
BINS = [0, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5, np.inf]
LABELS = ['<0.5', '0.5-0.6', '0.6-0.7', '0.7-0.8', '0.8-0.9', '0.9-1.0', '1.0-1.1', '1.1-1.25', '1.25-1.5', '>1.5']
GAP_MAX_H = 6.0
N_BOOT = 200
RNG = np.random.default_rng(7)


# ------------------------------------------------------------------ survival helpers
def km(dur, ev, at=(12.0, 24.0)):
    """Kaplan-Meier for one event type (ev True) with everything else censored: (P(event by t) for t in at, median)."""
    dur, ev = np.asarray(dur, float), np.asarray(ev, bool)
    if not len(dur):
        return [np.nan] * len(at), np.nan
    o = np.lexsort((~ev, dur))                 # events before censorings at the same time
    d, e = dur[o], ev[o]
    n = len(d) - np.arange(len(d))
    s = np.cumprod(np.where(e, 1 - 1 / n, 1.0))
    out = []
    for t in at:
        k = np.searchsorted(d, t, side='right')
        out.append(1 - (s[k - 1] if k else 1.0))
    below = np.flatnonzero(s <= 0.5)
    med = d[below[0]] if len(below) else np.inf
    return out, med


def cif(dur, kind, kinds, t):
    """Aalen-Johansen cumulative incidence by t of each competing ending in kinds ('censored' = censoring)."""
    dur, kind = np.asarray(dur, float), np.asarray(kind)
    o = np.argsort(dur, kind='stable')
    d, k = dur[o], kind[o]
    n = len(d) - np.arange(len(d))
    anyev = k != 'censored'
    s_before = np.r_[1.0, np.cumprod(np.where(anyev, 1 - 1 / n, 1.0))[:-1]]
    m = d <= t
    return {kk: float(np.sum((s_before / n)[m & (k == kk)])) for kk in kinds}


def boot_km(df, at=(24.0,), n=N_BOOT):
    """Item-cluster bootstrap 90% interval of the KM P(sale by at[0])."""
    if df.key.nunique() < 3:
        return np.nan, np.nan
    by = {k: (g.dur.values, g.sale.values) for k, g in df.groupby('key')}
    keys = np.array(list(by))
    vals = []
    for _ in range(n):
        pick = RNG.choice(keys, len(keys))
        d = np.concatenate([by[k][0] for k in pick])
        e = np.concatenate([by[k][1] for k in pick])
        vals.append(km(d, e, at)[0][0])
    return np.nanpercentile(vals, 5), np.nanpercentile(vals, 95)


def pbin(r):
    return pd.cut(r, BINS, labels=LABELS, right=False)


# ------------------------------------------------------------------ data
def load():
    fp = mm_paths.fingerprint(mm_paths.DB)
    if not mm_paths.check_stamp(QE, fp):
        raise SystemExit(f'{QE} is not stamped for {mm_paths.DB}')
    groups = FS.traded_groups()
    sys.path.insert(0, os.path.join(REPO, 'research', 'deepdive', 'quotes'))
    import quote_book
    q = quote_book.read_events()
    # the shop chain (all items): scan -> its previous look, from every row's next look across a session break
    br = q[(q.next_same_session == 0) & q.next_scan_id.notna()]
    pred = dict(zip(br.next_scan_id.astype(int), br.scan_id.astype(int)))
    scan_t = dict(zip(q.scan_id, q.t))
    rtsold_next = set(q.loc[q.outcome == 'relisted_then_sold', 'next_listing_id'].dropna().astype(int))
    cols = ['listing_id', 'scan_id', 't', 'who', 'channel', 'room', 'session_id', 'position', 'item_id', 'price_bundle',
            'price_each', 'bundle_size', 'qty_items', 'liftable', 'next_t', 'valid_until', 'outcome', 'next_listing_id',
            'quote_id', 'obs_n', 'lineage_id']
    q = q.loc[q.item_id.notna(), cols]
    q['key'] = q.item_id.astype(int).astype(str)
    q['grp'] = q.key.map(groups)
    q = q[q.grp.notna() & (q.price_bundle < 10_000_000) & (q.liftable == 1)].copy()

    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    names = dict(db.execute('SELECT item_id, name FROM game_items'))
    notes = pd.read_sql("SELECT id AS scan_id, session_id, session_note FROM scans", db)
    sofs = pd.read_sql("SELECT id AS sale_id, item_id, unit_price, bundle_size, quantity, listing_id, scan_id, "
                       "julianday(sold_after) AS t_after, julianday(seen_at) AS t_seen, seller, channel, room "
                       "FROM sales WHERE kind IN ('sold_on_first_sight', 'partial_on_first_sight') AND sold_after IS NOT NULL", db)
    bo = pd.read_sql("SELECT seen_at, lower(seller) AS who, slot, item_id, price, result "
                     "FROM buy_orders WHERE result LIKE 'bought%'", db)
    db.close()
    q['name'] = q.item_id.astype(int).map(names)
    q['sgrp'] = [group_of(n) if g == FS.SCROLLS and isinstance(n, str) else g for n, g in zip(q.name, q.grp)]

    # our own buys: the last look at that seller's row of that item at that price, up to 10 min before the order's
    # seen_at (seen_at is written with and without the colon in its UTC offset; julianday() misses the latter)
    q['ours'] = False
    bo['t'] = pd.to_datetime(bo.seen_at, utc=True, format='ISO8601').astype('int64') / 1e9 / 86400 + 2440587.5
    hit = 0
    for r in bo.itertuples():
        m = ((q.who == r.who) & (q.item_id == r.item_id) & (q.price_bundle == r.price)
             & (q.t <= r.t + 2 / 1440) & (q.t >= r.t - 10 / 1440))
        if m.any():
            q.loc[q.index[m.values][np.argmax(q.t.values[m.values])], 'ours'] = True
            hit += 1
    print(f'our bought orders: {len(bo)}, matched to a traded listing row: {hit}')

    sofs['key'] = sofs.item_id.astype('Int64').astype(str)
    sofs['grp'] = sofs.key.map(groups)
    sofs = sofs[sofs.grp.notna()].copy()
    sofs['name'] = sofs.item_id.astype(int).map(names)
    sofs['sgrp'] = [group_of(n) if g == FS.SCROLLS and isinstance(n, str) else g for n, g in zip(sofs.name, sofs.grp)]
    sofs['price_each'] = sofs.unit_price / sofs.bundle_size.fillna(1).clip(lower=1)
    sofs['cont'] = sofs.listing_id.isin(rtsold_next)     # a carried-over listing (relisted at the same price), not fresh
    return q, sofs, notes, pred, scan_t, groups


def fair_at(model, key, times):
    st = model._state(key)
    if st is None:
        return np.full(len(times), np.nan)
    return model._smoothed(st, np.asarray(times, float))


def add_fair(model, df, tcol, out):
    df[out] = np.nan
    for key, idx in df.groupby('key').groups.items():
        df.loc[idx, out] = fair_at(model, key, df.loc[idx, tcol].values)
    return df


# ------------------------------------------------------------------ listings at a price
def segments(q):
    """One row per listing at one price (lineage split at price changes), with its first-sale / ending time."""
    q = q.sort_values(['lineage_id', 't']).reset_index(drop=True)
    newseg = (q.lineage_id != q.lineage_id.shift()) | (q.price_each != q.price_each.shift())
    q['seg'] = newseg.cumsum()
    # the end of each look's interval: the next look, or the crawl that found the shop gone
    q['t_next'] = np.where(q.next_t.notna(), q.next_t, np.where(q.outcome.isin(['shop_gone', 'shop_not_opened']),
                                                                q.valid_until, np.nan))
    q['is_sale'] = q.outcome.isin(SALE) & ~q.ours
    # keep each segment's looks up to its first sale
    first_sale = q[q.is_sale].groupby('seg').t.min()
    q = q[~(q.t > q.seg.map(first_sale).fillna(np.inf))].copy()
    g = q.groupby('seg')
    seg = g.agg(key=('key', 'first'), grp=('grp', 'first'), sgrp=('sgrp', 'first'), name=('name', 'first'),
                price_each=('price_each', 'first'), qty=('qty_items', 'first'), t0=('t', 'first'),
                scan0=('scan_id', 'first'), obs0=('obs_n', 'first'), quote0=('quote_id', 'first'),
                lineage=('lineage_id', 'first'), n_looks=('t', 'size'))
    last = q.loc[g.t.idxmax()].set_index('seg')
    end = pd.Series('censored', index=last.index)
    end[last.outcome.isin(['repriced_down', 'repriced_up'])] = 'repriced'
    end[last.outcome == 'withdrawn'] = 'withdrawn'
    end[last.outcome.isin(['shop_gone', 'shop_not_opened'])] = 'closed'
    end[last.is_sale] = 'sale'
    end[last.ours] = 'censored'                          # bought by us: not a market sale
    interval = end.isin(['sale', 'repriced', 'withdrawn', 'closed']) & last.t_next.notna()
    t_end = np.where(interval, (last.t + last.t_next) / 2, last.t)
    seg['end'] = end
    seg['t_end'] = t_end
    seg['t_end_late'] = np.where(interval, last.t_next, last.t)
    seg['t_end_early'] = last.t.values
    seg['sale'] = seg.end == 'sale'
    seg['dur'] = (seg.t_end - seg.t0) * 24
    return seg.reset_index(), q


def table_km(seg, by, ratio_col='ratio', dur_col='dur', boot=True):
    rows = []
    for (gname, b), d in seg.groupby([by, pbin(seg[ratio_col])], observed=True):
        if len(d) < 15:
            continue
        (p6, p12, p24), med = km(d[dur_col].values, d.sale.values, (6.0, 12.0, 24.0))
        c = cif(d[dur_col].values, d.end.values, ['sale', 'repriced', 'withdrawn', 'closed'], 24.0)
        lo, hi = boot_km(d.assign(dur=d[dur_col])) if boot else (np.nan, np.nan)
        rows.append({'group': gname, 'bin': b, 'listings': len(d), 'items': d.key.nunique(),
                     'sales': int(d.sale.sum()), 'risk12': int((d[dur_col] >= 12).sum()),
                     'P6_km': p6, 'P12_km': p12, 'P24_km': p24, 'P24_lo90': lo, 'P24_hi90': hi,
                     'med_h': med, 'cif24_sale': c['sale'], 'cif24_reprice': c['repriced'],
                     'cif24_withdrawn': c['withdrawn'], 'cif24_closed': c['closed'],
                     'P24_upper': c['sale'] + c['withdrawn'] + c['closed']})
    return pd.DataFrame(rows)


def fmt(df):
    out = df.copy()
    for c in out.columns:
        if c.startswith(('P', 'cif')) or c in ('share_listings', 'share_sales'):
            out[c] = (100 * out[c]).round(1)
        elif c in ('med_h', 'rate_per_day', 'exposure_h'):
            out[c] = out[c].round(1)
    return out.to_string(index=False)


def main():
    q, sofs, notes, pred, scan_t, groups = load()
    print('building fair_simple (causal) ...', file=sys.stderr)
    model = FS.FairModel(groups, None).prepare(fair_v3.item_events(load_events(index=False)))

    seg, looks = segments(q)
    seg = add_fair(model, seg, 't0', 'f0')
    seg['ratio'] = seg.price_each / 10 ** seg.f0
    n0 = len(seg)
    seg = seg[np.isfinite(seg.ratio)].copy()
    span = (T_END - q.t.min())
    print(f'\nsnapshot span {span:.2f} d; listings at a price: {n0:,} ({n0 - len(seg):,} with no fair yet dropped)')
    for g in (FS.SCROLLS, FS.NX):
        s = seg[seg.grp == g]
        print(f'  {g}: {len(s):,} listings, {s.key.nunique()} items; endings {s.end.value_counts().to_dict()}; '
              f'median ratio {s.ratio.median():.3f}; median looks {s.n_looks.median():.0f}')

    # ---------------- A: fixed price from first sight
    seg['all'] = np.where(seg.grp == FS.SCROLLS, 'scrolls (all)', 'NX')
    print('\n=== A. FIXED PRICE, FROM FIRST SIGHT (KM: other endings censored; cif = cumulative incidence by 24 h;'
          ' P24_upper = sale + withdrawn + closed)')
    A = pd.concat([table_km(seg, 'all'), table_km(seg[seg.grp == FS.SCROLLS], 'sgrp')])
    print(fmt(A))
    # timing sensitivity: sale at the later look instead of the midpoint
    seg['dur_late'] = (seg.t_end_late - seg.t0) * 24
    Al = table_km(seg, 'all', dur_col='dur_late', boot=False)[['group', 'bin', 'P12_km', 'P24_km', 'med_h']]
    print('\nA, sale timed at the look that saw it (upper bound on time):')
    print(fmt(Al))
    # first sight in a first-visit shop vs in a relisted session vs mid-session
    nt = notes.set_index('scan_id').session_note
    seg['how_seen'] = np.where(seg.scan0.map(nt).fillna('').str.contains('first visit'), 'first-visit shop',
                               np.where(seg.scan0.map(nt).fillna('').str.startswith('new session'), 'relisted session',
                                        'mid-session'))
    print('\nA by how the listing was first seen (scrolls / NX, bins 0.7-0.8 and 0.9-1.0):')
    rows = []
    for (a, h), d in seg.groupby(['all', 'how_seen']):
        t = table_km(d.assign(x=a + ' | ' + h), 'x', boot=False)
        if len(t):
            rows.append(t[t.bin.isin(['0.7-0.8', '0.9-1.0', '1.0-1.1'])])
    print(fmt(pd.concat(rows)[['group', 'bin', 'listings', 'sales', 'P12_km', 'P24_km', 'med_h']]))

    # ---------------- B: fresh listings in relisted sessions (previous look <= 6 h before)
    nn = notes.set_index('scan_id')
    first_scans = nn[(nn.session_note.fillna('').str.startswith('new session:'))
                     & ~nn.session_note.fillna('').str.contains('first visit')].index
    fs = pd.DataFrame({'scan_id': first_scans})
    fs['pred'] = fs.scan_id.map(pred)
    fs['t_first'] = fs.scan_id.map(scan_t)
    fs['t_pred'] = fs.pred.map(scan_t)
    fs = fs.dropna()
    fs['gap_h'] = (fs.t_first - fs.t_pred) * 24
    fresh_scans = fs[fs.gap_h <= GAP_MAX_H].set_index('scan_id')
    print(f'\n=== B. FRESH LISTINGS (relisted sessions, previous look <= {GAP_MAX_H:.0f} h before; clock from that look)')
    print(f'relisted-session first scans with a known previous look: {len(fs):,}; gap <= {GAP_MAX_H:.0f} h: '
          f'{len(fresh_scans):,} (median gap {fresh_scans.gap_h.median():.1f} h)')
    fu = seg[seg.scan0.isin(fresh_scans.index) & (seg.obs0 == 0)].copy()      # new at this price in that session
    fu['t_pred'] = fu.scan0.map(fresh_scans.t_pred)
    fu['tm'] = (fu.t_pred + fu.t0) / 2
    fu = add_fair(model, fu, 'tm', 'fm')
    fu['ratio'] = fu.price_each / 10 ** fu.fm
    fu['dur'] = (fu.t_end - fu.t_pred) * 24
    fu['sold_before_seen'] = False
    sf = sofs[sofs.scan_id.isin(fresh_scans.index) & ~sofs.cont].copy()
    sf['t_pred'] = sf.scan_id.map(fresh_scans.t_pred)
    sf['tm'] = (sf.t_pred + sf.t_seen) / 2
    sf = add_fair(model, sf, 'tm', 'fm')
    sf['ratio'] = sf.price_each / 10 ** sf.fm
    sf['dur'] = (sf.t_seen - sf.t_pred) * 24        # sold inside the gap (<= 6 h): placement doesn't move P12/P24
    sf['sale'] = True
    sf['end'] = 'sale'
    sf['sold_before_seen'] = True
    sf['all'] = np.where(sf.grp == FS.SCROLLS, 'scrolls (all)', 'NX')
    keep = ['key', 'grp', 'sgrp', 'all', 'price_each', 'ratio', 'dur', 'sale', 'end', 'sold_before_seen']
    B = pd.concat([fu[keep], sf[keep]], ignore_index=True)
    B = B[np.isfinite(B.ratio)]
    print(f'fresh listings: {len(B):,} ({int(B.sold_before_seen.sum()):,} already sold at first sight, '
          f'{(~B.sold_before_seen).sum():,} seen unsold)')
    TB = pd.concat([table_km(B, 'all'), table_km(B[B.grp == FS.SCROLLS], 'sgrp')])
    sbs = B.groupby(['all', pbin(B.ratio)], observed=True).sold_before_seen.mean().rename('share_sold_before_seen')
    print(fmt(TB.drop(columns=['cif24_reprice'])))
    print('\nshare of fresh listings already sold at first sight, by bin:')
    print((100 * sbs).round(1).unstack(0).to_string())

    # where the fresh sales come from: share of listings vs share of 24 h sales by bin
    rows = []
    for a, d in B.groupby('all'):
        d = d.assign(b=pbin(d.ratio), s24=d.sale & (d.dur <= 24))
        t = d.groupby('b', observed=True).agg(listings=('sale', 'size'), sales24=('s24', 'sum'))
        t['share_listings'] = t.listings / t.listings.sum()
        t['share_sales'] = t.sales24 / t.sales24.sum()
        rows.append(t.reset_index().assign(group=a))
        print(f'{a}: median price/fair of fresh listings {d.ratio.median():.3f}; of those sold within 24 h '
              f'{d.ratio[d.s24].median():.3f}; of those sold before first sight {d.ratio[d.sold_before_seen].median():.3f}')
    print(fmt(pd.concat(rows)[['group', 'b', 'listings', 'sales24', 'share_listings', 'share_sales']]))

    # ---------------- C: per-hour sale rate by current price / fair (each look-to-look interval)
    L = looks[looks.seg.isin(seg.seg)].copy()
    L = add_fair(model, L, 't', 'fnow')
    L['ratio'] = L.price_each / 10 ** L.fnow
    L = L[np.isfinite(L.ratio)]
    gap = (L.t_next - L.t) * 24
    full = L.outcome.isin(['still_listed', 'relisted_same_price']) & ~L.ours
    half = (L.outcome.isin(['sold', 'partial', 'relisted_then_sold', 'withdrawn', 'repriced_down', 'repriced_up',
                            'shop_gone', 'shop_not_opened']) | L.ours)
    L['exposure_h'] = np.where(full, gap, np.where(half, gap / 2, 0.0))
    L['exposure_h'] = L.exposure_h.fillna(0)
    L['all'] = np.where(L.grp == FS.SCROLLS, 'scrolls (all)', 'NX')
    rows = []
    for by, d0 in (('all', L), ('sgrp', L[L.grp == FS.SCROLLS])):
        for (gname, b), d in d0.groupby([by, pbin(d0.ratio)], observed=True):
            ex, n = d.exposure_h.sum(), int(d.is_sale.sum())
            if ex < 50:
                continue
            r = n / ex
            rows.append({'group': gname, 'bin': b, 'intervals': len(d), 'exposure_h': ex, 'sales': n,
                         'rate_per_day': 24 * r, 'P6_const': 1 - np.exp(-6 * r), 'P12_const': 1 - np.exp(-12 * r),
                         'P24_const': 1 - np.exp(-24 * r)})
    C = pd.DataFrame(rows)
    print('\n=== C. PER-HOUR SALE RATE BY CURRENT PRICE / FAIR (constant-rate P within 6 / 12 / 24 h)')
    print(fmt(C))

    # the store's band: 0.90-0.96 (sell_price rounds fair x 0.94 down to ...99: ~0.92-0.94)
    print('\nstore band 0.90-0.96 of fair (A: fixed price from first sight; B: fresh; C: current ratio):')
    rows = []
    for name, df, kind in (('A', seg, 'km'), ('B', B, 'km'), ('C', L, 'rate')):
        for gname, d in df.groupby('all'):
            for lo, hi in ((0.90, 0.96), (0.70, 0.80)):
                x = d[(d.ratio >= lo) & (d.ratio < hi)]
                if kind == 'km':
                    (p6, p12, p24), med = km(x.dur.values, x.sale.values, (6.0, 12.0, 24.0))
                    lo90, hi90 = boot_km(x)
                    rows.append({'way': name, 'group': gname, 'band': f'{lo:.2f}-{hi:.2f}', 'n': len(x),
                                 'risk12': int((x.dur >= 12).sum()), 'P6': p6, 'P12': p12, 'P24': p24,
                                 'P24_lo90': lo90, 'P24_hi90': hi90, 'med_h': med})
                else:
                    r = x.is_sale.sum() / x.exposure_h.sum()
                    rows.append({'way': name, 'group': gname, 'band': f'{lo:.2f}-{hi:.2f}', 'n': len(x),
                                 'P6': 1 - np.exp(-6 * r), 'P12': 1 - np.exp(-12 * r), 'P24': 1 - np.exp(-24 * r),
                                 'med_h': np.log(2) / r})
    print(fmt(pd.DataFrame(rows)))

    # ---------------- D: why the median sale sits below fair
    print('\n=== D. SALE PRICE / FAIR: at the listing, at the sale, and at the moment the sale was seen')
    s = seg[seg.sale].copy()
    s = add_fair(model, s, 't_end', 'f_sale')
    s['r_sale'] = s.price_each / 10 ** s.f_sale
    for a, d in s.groupby('all'):
        print(f'A (sales of listings seen unsold) {a}: n {len(d):,}; median price/fair at first sight {d.ratio.median():.3f}, '
              f'at the sale {d.r_sale.median():.3f}; median {d.dur.median():.1f} h first sight -> sale')
    bs = B[B.sale & (B.dur <= 24)]
    for (a, sb), d in bs.groupby(['all', 'sold_before_seen']):
        print(f'B fresh sales within 24 h {a}, {"sold before first sight" if sb else "seen unsold first"}: '
              f'n {len(d):,}; median price/fair at listing {d.ratio.median():.3f}')
    # every traded sale (sales table): fair at the moment we saw it (as the bias numbers use) vs at its window's middle
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    sa = pd.read_sql("SELECT kind, item_id, unit_price, bundle_size, julianday(sold_after) AS t_after, "
                     "julianday(seen_at) AS t_seen FROM sales WHERE item_id IS NOT NULL", db)
    db.close()
    sa['key'] = sa.item_id.astype(int).astype(str)
    sa['grp'] = sa.key.map(groups)
    sa = sa[sa.grp.notna()].copy()
    sa['pe'] = sa.unit_price / sa.bundle_size.fillna(1).clip(lower=1)
    sa['t_mid'] = np.where(sa.t_after.notna(), (sa.t_after + sa.t_seen) / 2, np.nan)
    sa = add_fair(model, sa, 't_seen', 'f_seen')
    sa['f_mid'] = np.nan
    m = sa.t_mid.notna()
    sa.loc[m, :] = add_fair(model, sa[m].copy(), 't_mid', 'f_mid')
    sa['r_seen'] = sa.pe / 10 ** sa.f_seen
    sa['r_mid'] = sa.pe / 10 ** sa.f_mid
    sa['cls'] = np.where(~sa.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')), 'seen happening',
                         np.where(sa.t_after.notna(), 'first sight, shop seen before', 'first sight, first visit'))
    sa['window_h'] = (sa.t_seen - sa.t_after) * 24
    rows = []
    for (g, c), d in sa[np.isfinite(sa.r_seen)].groupby(['grp', 'cls']):
        rows.append({'group': g, 'sales': c, 'n': len(d), 'med_window_h': d.window_h.median(),
                     'med_ratio_at_seen': d.r_seen.median(), 'med_ratio_at_window_mid': d.r_mid.median()})
    for g, d in sa[np.isfinite(sa.r_seen)].groupby('grp'):
        rows.append({'group': g, 'sales': 'ALL', 'n': len(d), 'med_window_h': d.window_h.median(),
                     'med_ratio_at_seen': d.r_seen.median(),
                     'med_ratio_at_window_mid': np.nanmedian(np.where(np.isfinite(d.r_mid), d.r_mid, d.r_seen))})
    print(pd.DataFrame(rows).round(3).to_string(index=False))


if __name__ == '__main__':
    main()
