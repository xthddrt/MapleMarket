"""Demand depth and holding capacity per stat scroll at OUR store price, on the frozen central snapshot
(central/research.db, read-only; harness events + quote_events.pkl). Analysis only; changes nothing.

    .venv-research/Scripts/python.exe research/scrolls/wf_depth.py [--csv out.csv]

Our price at time t = buy_rule.store_price(fair(t), 0.94) (fair - 6%, rounded down to ...99), fair(t) = fair_simple's
smoothed fair at t (data strictly before t). Window W = the two dense days 2026-10-10 00:00 to 10-12 00:00 (-06:00);
validation: rules from 10-10 (E), outcomes on 10-11 00:00 -> snapshot end (V).

Per scroll (all 109 seen listed):
  D_all      units/day sold at >= our price, every kind (SOFS = 1 bundle, a lower bound), sale time = middle of
             [sold_after, seen_at] (first-visit SOFS: seen_at - the median half-window of bounded SOFS)
  D_watched  the same, sold / partial only (the sales seen happening)
  C          time-average units live at <= our price (book every 30 min: each lineage's latest liftable reading in
             the last 6 h not yet superseded), other sellers' (our store opened 10-12, after W)
  k          time-average LISTINGS live strictly below our price (3 h book: the fill table's k)
  sellers    distinct sellers listing it in W; time-average live sellers; live sellers at <= our price
  sell-through  of the listings (lineages) seen unsold in W, share with a recorded sale (sold / partial /
             relisted_then_sold); and units sold / units offered (max units per lineage)
Days for OUR listing of n units (n = 1, 3, 10) to sell out, three ways:
  simple     (the requested model) buyers paying >= our price arrive at D_all/day and pick among the units at or
             below our price in proportion: our rate with j units left = D x j / (C + j)  ->  T_n = (n + C H_n) / D
  fill       the repo's calibrated fill table (research/optimize/fill_table_T-12h.json, Etc/Use/Setup row: p(k) of
             each watched sale's units at or above our ask, k = cheaper listings): rate = p(k) x U_watched/day
             (the table is fitted on watched sales, so it is paired with them); T_n = n / rate
  empirical  real listings priced 0.86-1.00 x fair (around our ~0.92-0.94) in W: sales / listing-days on intervals
             with a known next look (sold, partial, relisted_then_sold vs still listed / relisted / repriced);
             T_1 = 1 / hazard (a listing is ~1.3 units)
Also: holding capacity (units sellable out within 1 / 3 days), a slot's margin per day (fill rate x margin at the
0.75 x fair buy cap), per stat group and tier: demand at our price, fair drift over the window; our real scroll buys
(logs/buys.jsonl, this PC) by speed class; and the rule test (a minimum demand at our price vs the stat-group whitelist
attack / main stat / pet), rules from 10-10, outcomes 10-11 -> end. Runs in ~12 s.
"""
import argparse
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, 'research', 'fairprice'), os.path.join(REPO, 'research', 'fairprice', 'harness'),
                os.path.join(REPO, 'research'), os.path.join(REPO, 'research', 'scrolls'), REPO]
import fair_simple as FS  # noqa: E402
import fair_v3  # noqa: E402
from data import load_events, T_END, QUOTE_EVENTS  # noqa: E402
from scroll_demand import group_of  # noqa: E402
from buy_rule import store_price  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 200)

LOC = 0.94
LO, HI = 2040000, 2049999
BOOK_AGE = 6.0 / 24       # fair_simple's AGE_CAP: an ask reading older than this is not live
K_AGE = 3.0 / 24          # the fill table's book age (engine book_age_h)
GRID = 0.5 / 24           # the book is sampled every 30 min
BAND = (0.86, 1.00)       # 'around our price' for the empirical hazard (price / fair)
SOLD = ('sold', 'partial', 'relisted_then_sold')
NOT_SOLD = ('still_listed', 'relisted_same_price', 'repriced_down', 'repriced_up')
WHITELIST = ('attack', 'main stat', 'pet')
FILL = os.path.join(REPO, 'research', 'optimize', 'fill_table_T-12h.json')


def our_price(fair):
    return np.array([store_price(f, LOC) if np.isfinite(f) else np.nan for f in np.atleast_1d(fair)], float)


def tier_of(name):
    return name.split(':')[-1].strip() if ':' in name else ''


def harmonic(n):
    return sum(1.0 / j for j in range(1, n + 1))


def p_of_k(table, k):
    bins = table['bins']
    p = table['p_by_group']['Etc/Use/Setup']
    return p[int(np.searchsorted(bins, k, side='right')) - 1]


def book_stats(q, grid, fair_fn):
    """Per grid time: units live at <= our price (6 h book), listings live strictly below it (3 h book), all units
    live, live sellers and live sellers at <= our price."""
    t, vu = q.t.values, np.where(np.isnan(q.valid_until.values), np.inf, q.valid_until.values)
    pe, qty, lin, who = q.price_each.values, q.qty_items.values.astype(float), q.lineage_id.values, q.who.values
    ours = our_price(fair_fn(grid))
    out = []
    for tau, op in zip(grid, ours):
        lo, hi = np.searchsorted(t, tau - BOOK_AGE, side='right'), np.searchsorted(t, tau, side='left')
        if hi <= lo:
            out.append((tau, op, 0.0, 0, 0.0, 0, 0))
            continue
        idx = np.arange(lo, hi)[::-1]
        _, first = np.unique(lin[idx], return_index=True)
        idx = idx[first]                                   # each lineage's latest reading before tau
        idx = idx[vu[idx] > tau]
        idx3 = idx[t[idx] > tau - K_AGE]
        le = pe[idx] <= op if np.isfinite(op) else np.zeros(len(idx), bool)
        k = int((pe[idx3] < op).sum()) if np.isfinite(op) else 0
        out.append((tau, op, float(qty[idx][le].sum()), k, float(qty[idx].sum()), len(set(who[idx])),
                    len(set(who[idx][le]))))
    return pd.DataFrame(out, columns=['tau', 'ours', 'C', 'k', 'book_units', 'sellers_live', 'sellers_le'])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv')
    args = ap.parse_args(argv)
    db = sqlite3.connect(f"file:{os.path.join(REPO, 'central', 'research.db')}?mode=ro", uri=True)

    def jd(s):
        return float(db.execute('SELECT julianday(?)', (s,)).fetchone()[0])
    W0, W1 = jd('2026-10-10T00:00:00-06:00'), jd('2026-10-12T00:00:00-06:00')
    E0, E1, V0, V1 = W0, jd('2026-10-11T00:00:00-06:00'), jd('2026-10-11T00:00:00-06:00'), T_END
    periods = {'W': (W0, W1), 'E': (E0, E1), 'V': (V0, V1)}
    names = dict(db.execute('SELECT item_id, name FROM game_items WHERE item_id BETWEEN ? AND ?', (LO, HI)))
    listed_ids = [r[0] for r in db.execute('SELECT DISTINCT item_id FROM listings WHERE item_id BETWEEN ? AND ?',
                                           (LO, HI))]
    table = json.load(open(FILL))

    ev = fair_v3.item_events(load_events(index=False))
    keys = [str(i) for i in listed_ids]
    m = FS.FairModel({k: FS.SCROLLS for k in keys}, None).prepare(ev)

    def fair_fn_of(key):
        st = m._state(key)
        return (lambda times: np.full(len(np.atleast_1d(times)), np.nan)) if st is None else \
            (lambda times: 10 ** m._smoothed(st, np.atleast_1d(np.asarray(times, float))))

    # ------------------------------------------------------------------ sales
    s = ev.sales[(ev.sales.item_id >= LO) & (ev.sales.item_id <= HI)].copy()
    s['seen'] = s.kind.isin(['sold', 'partial'])
    bounded = s[(s.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))) & s.t_after.notna() & (s.t_known >= W0) & (s.t_known < W1)]
    hw = float(((bounded.t_known - bounded.t_after) / 2).median())
    s['t_est'] = np.where(s.t_after.notna(), (s.t_after + s.t_known) / 2, s.t_known - hw)
    s['fair'] = np.nan
    for key, g in s.groupby('key'):
        s.loc[g.index, 'fair'] = fair_fn_of(key)(g.t_est.values)
    s['ours'] = our_price(s.fair.values)
    s['at_ours'] = s.price_each >= s.ours
    s['u'] = s.quantity.astype(float)
    s['mesos_ours'] = np.where(s.at_ours, s.u * s.ours, 0.0)      # what our store would take for those units
    print(f'first-visit SOFS dated seen_at - {hw * 24:.1f} h (median half-window of bounded SOFS in W)')
    sw = s[(s.t_known >= W0) & (s.t_known < W1)]
    okf = sw.fair.notna()
    print(f'W: {len(sw):,} scroll sales ({sw.u.sum():,.0f} units), {okf.mean():.1%} with a fair; at >= our price: '
          f'{sw[okf].at_ours.mean():.1%} of sales, {sw[okf & sw.at_ours].u.sum() / sw[okf].u.sum():.1%} of units; '
          f'watched {sw[okf & sw.seen].at_ours.mean():.1%}, SOFS {sw[okf & ~sw.seen].at_ours.mean():.1%}')
    print(f'our price / fair (rounding): median {np.nanmedian(s.ours / s.fair):.3f}, '
          f'min {np.nanmin(s.ours / s.fair):.3f}')

    # ------------------------------------------------------------------ quotes
    sys.path.insert(0, os.path.join(REPO, 'research', 'deepdive', 'quotes'))
    import quote_book
    q = quote_book.read_events()
    q = q[(q.item_id >= LO) & (q.item_id <= HI) & (q.liftable == 1) & (q.price_bundle < 10_000_000)]
    q = q[['item_id', 't', 'valid_until', 'price_each', 'qty_items', 'lineage_id', 'who', 'outcome', 'next_t',
           'next_qty_items']].sort_values('t').copy()
    q['key'] = q.item_id.astype(int).astype(str)
    q['fair'] = np.nan
    for key, g in q.groupby('key'):
        q.loc[g.index, 'fair'] = fair_fn_of(key)(g.t.values)
    q['r'] = q.price_each / q.fair
    q['sold_units'] = np.select([q.outcome.isin(['sold', 'relisted_then_sold']), q.outcome == 'partial'],
                                [q.qty_items, q.qty_items - q.next_qty_items.fillna(q.qty_items)], 0.0)

    grid = np.arange(W0 + GRID / 2, V1, GRID)
    rows, books = [], []
    for iid in sorted(listed_ids):
        key = str(iid)
        name = names.get(iid) or key
        ff = fair_fn_of(key)
        qi = q[q.key == key]
        b = book_stats(qi, grid, ff).assign(key=key)
        books.append(b)
        si = s[s.key == key]
        r = {'item_id': iid, 'name': name, 'group': group_of(name), 'tier': tier_of(name)}
        fnow = ff(np.array([T_END]))[0]
        r['fair_end'] = round(fnow) if np.isfinite(fnow) else np.nan
        for p, (a, z) in periods.items():
            days = z - a
            x = si[(si.t_known >= a) & (si.t_known < z)]
            bp = b[(b.tau >= a) & (b.tau < z)]
            r[f'sales_{p}'] = len(x)
            r[f'Dany_{p}'] = x.u.sum() / days                               # every price
            r[f'D_{p}'] = x[x.at_ours].u.sum() / days                        # at >= our price, every kind
            r[f'Dw_{p}'] = x[x.at_ours & x.seen].u.sum() / days               # ... watched only
            r[f'Nw_{p}'] = (x.at_ours & x.seen).sum() / days
            r[f'mesos_{p}'] = x.mesos_ours.sum() / days
            r[f'mesos_w_{p}'] = x[x.seen].mesos_ours.sum() / days
            r[f'C_{p}'] = bp.C.mean() if len(bp) else np.nan
            r[f'k_{p}'] = bp.k.mean() if len(bp) else np.nan
            r[f'pk_{p}'] = np.mean([p_of_k(table, k) for k in bp.k]) if len(bp) else np.nan
            # empirical hazard around our price
            iv = qi[(qi.t >= a) & (qi.t < z) & qi.outcome.isin(SOLD + NOT_SOLD) & qi.r.between(*BAND)]
            expo = (iv.next_t - iv.t).sum()
            r[f'iv_{p}'] = len(iv)
            r[f'ev_{p}'] = int(iv.outcome.isin(SOLD).sum())
            r[f'haz_{p}'] = r[f'ev_{p}'] / expo if expo > 0 else np.nan
            # wider band (0.80-1.05 x fair) for the out-of-sample outcome: covers the slow items too
            iv2 = qi[(qi.t >= a) & (qi.t < z) & qi.outcome.isin(SOLD + NOT_SOLD) & qi.r.between(0.80, 1.05)]
            r[f'expo2_{p}'] = (iv2.next_t - iv2.t).sum()
            r[f'haz2_{p}'] = iv2.outcome.isin(SOLD).sum() / r[f'expo2_{p}'] if r[f'expo2_{p}'] > 0 else np.nan
            r[f'fair0_{p}'] = ff(np.array([a]))[0]
            r[f'fair1_{p}'] = ff(np.array([min(z, T_END)]))[0]
        bw = b[(b.tau >= W0) & (b.tau < W1)]
        r['book_units_W'] = bw.book_units.mean()
        r['sellers_live_W'] = bw.sellers_live.mean()
        r['sellers_le_W'] = bw.sellers_le.mean()
        qw = qi[(qi.t >= W0) & (qi.t < W1)]
        r['sellers_W'] = qw.who.nunique()
        lin = qw.groupby('lineage_id').agg(off=('qty_items', 'max'), sold=('sold_units', 'sum'))
        r['listings_W'] = len(lin)
        r['st_listings'] = (lin.sold > 0).mean() if len(lin) else np.nan
        r['st_units'] = lin.sold.sum() / lin.off.sum() if len(lin) else np.nan
        r['units_offered_W'] = lin.off.sum()
        rows.append(r)
    d = pd.DataFrame(rows)

    # ------------------------------------------------------------------ days to sell n units
    for p in periods:
        D, C = d[f'D_{p}'], d[f'C_{p}'].fillna(0)
        rate_fill = d[f'pk_{p}'] * d[f'Nw_{p}']      # (the table's p is per qualifying sale, fitted on counts)
        for n in (1, 3, 10):
            d[f'T{n}_simple_{p}'] = np.where(D > 0, (n + C * harmonic(n)) / D.replace(0, np.nan), np.inf)
            d[f'T{n}_fill_{p}'] = np.where(rate_fill > 0, n / rate_fill.replace(0, np.nan), np.inf)
        d[f'T1_emp_{p}'] = np.where(d[f'haz_{p}'] > 0, 1 / d[f'haz_{p}'], np.inf)
        d[f'per_day_fill_{p}'] = rate_fill
    # what one store slot of it earns per day (fill model): units/day x margin at the buy cap (price 0.75 x fair:
    # 0.97 x our price - 0.75 x fair = ~0.16 x our price); deeper buys earn more, this is to rank the scrolls
    d['our_price_avg'] = d.mesos_W / d.D_W.replace(0, np.nan)
    d['slot_margin_day'] = d.per_day_fill_W.fillna(0) * (0.97 - 0.75 / 0.928) * d.our_price_avg.fillna(0)
    # holding capacity: the most units we could list and still sell out within 1 day (and 3 days)
    for days in (1, 3):
        d[f'cap{days}_fill'] = np.floor(d.per_day_fill_W.fillna(0) * days)
        d[f'cap{days}_simple'] = [max([n for n in range(0, 500) if n == 0 or (n + c * harmonic(n)) <= D_ * days])
                                  for D_, c in zip(d.D_W, d.C_W.fillna(0))]
    if args.csv:
        d.to_csv(args.csv, index=False)

    # ------------------------------------------------------------------ report
    show = d.sort_values('T1_fill_W')
    cols = ['item_id', 'name', 'group', 'fair_end', 'sales_W', 'Dany_W', 'D_W', 'Dw_W', 'mesos_W', 'C_W', 'k_W',
            'sellers_W', 'sellers_live_W', 'sellers_le_W', 'st_listings', 'st_units', 'T1_simple_W', 'T3_simple_W',
            'T10_simple_W', 'T1_fill_W', 'T3_fill_W', 'T10_fill_W', 'iv_W', 'ev_W', 'T1_emp_W']
    print(f'\n=== per scroll, W = 10-10 00:00 -> 10-12 00:00 ({W1 - W0:.2f} d); D = units/day at >= our price '
          '(all kinds), Dw watched only; C = avg units live at <= our price; T = days to sell n units')
    print(show[cols].round(2).to_string(index=False))

    # group demand
    print('\n=== stat groups, W: demand at our price (units/day, mesos/day at our price), share of scroll total')
    gr = d.groupby('group').agg(scrolls=('item_id', 'size'), with_sales=('sales_W', lambda x: int((x > 0).sum())),
                                units_any=('Dany_W', 'sum'), units_ours=('D_W', 'sum'), units_ours_watched=('Dw_W', 'sum'),
                                mesos_ours=('mesos_W', 'sum'), mesos_ours_watched=('mesos_w_W', 'sum'),
                                C=('C_W', 'sum'), fast_fill=('T1_fill_W', lambda x: int((x <= 1).sum())),
                                fast_simple=('T1_simple_W', lambda x: int((x <= 1).sum())))
    gr['share_units'] = gr.units_ours / gr.units_ours.sum()
    gr['share_mesos'] = gr.mesos_ours / gr.mesos_ours.sum()
    gr['mesos_per_unit'] = gr.mesos_ours / gr.units_ours
    print(gr.sort_values('mesos_ours', ascending=False).round(3).to_string())
    print('total', {c: round(gr[c].sum(), 1) for c in ('units_any', 'units_ours', 'units_ours_watched', 'mesos_ours')})
    print('holding capacity (units we could list and sell out within 1 / 3 days), summed per group:')
    print(d.groupby('group')[['cap1_fill', 'cap3_fill', 'cap1_simple', 'cap3_simple']].sum().astype(int).to_string())
    f = d[d.T1_fill_W <= 1]
    print(f'fill-fast set: {len(f)} scrolls, {f.D_W.sum() / d.D_W.sum():.1%} of units/day at our price, '
          f'{f.mesos_W.sum() / d.mesos_W.sum():.1%} of mesos/day; min D_W in it {f.D_W.min():.1f}, '
          f'max D_W outside it {d[d.T1_fill_W > 1].D_W.max():.1f}; it sells ~{f.per_day_fill_W.sum():.0f} units/day '
          f'(fill model, one listing each)')
    print('\nby tier:')
    tr = d.groupby('tier').agg(scrolls=('item_id', 'size'), units_ours=('D_W', 'sum'), mesos_ours=('mesos_W', 'sum'),
                               fast_fill=('T1_fill_W', lambda x: int((x <= 1).sum())))
    print(tr.round(1).to_string())

    print('\nmargin one slot earns per day (fill model, buy at the 0.75 x fair cap), per group: sum / max / scrolls >= 5k')
    print(d.groupby('group').slot_margin_day.agg(['sum', 'max', lambda x: int((x >= 5000).sum())]).round(0).to_string())
    print('top 18 by slot margin/day:', '; '.join(f'{n.replace(" Scroll", "")} {v:,.0f}' for n, v in
                                                  d.nlargest(18, 'slot_margin_day')[['name', 'slot_margin_day']].values))
    # our real scroll buys (logs/buys.jsonl, this PC) by speed class
    try:
        bl = pd.DataFrame([json.loads(x) for x in open(os.path.join(REPO, 'logs', 'buys.jsonl'), encoding='utf-8')
                           if x.strip()])
        bl = bl[bl.skipped.isna() & bl.units.fillna(0).gt(0) & bl.item_id.between(LO, HI)]
        t1 = d.set_index('item_id').T1_fill_W
        bl['cls'] = [('<=1 d' if t1.get(i, np.inf) <= 1 else '1-3 d' if t1.get(i, np.inf) <= 3 else '>3 d / never')
                     for i in bl.item_id]
        print(f'\nour scroll buys (logs/buys.jsonl, {bl["at"].min()[:16]} -> {bl["at"].max()[:16]}) by fill-model T1:')
        print(bl.groupby('cls').agg(buys=('units', 'size'), units=('units', 'sum'), cost=('cost', 'sum')).to_string())
    except (OSError, KeyError, AttributeError) as e:
        print('(no buys log here:', e, ')')
    n_snap = dict(db.execute('SELECT item_id, COUNT(*) FROM sales WHERE item_id BETWEEN ? AND ? GROUP BY item_id', (LO, HI)))
    slow = d[~(d.T1_fill_W <= 1)]
    print(f'not-fast scrolls (T1_fill > 1 d) with >= 10 sales in the snapshot (pass the buyer\'s min_sales gate): '
          f'{sum(n_snap.get(i, 0) >= 10 for i in slow.item_id)} of {len(slow)}')

    # group-level empirical hazard around our price (pooled)
    print('\n=== empirical hazard of real listings at 0.86-1.00 x fair, W, pooled per group (known next look only)')
    qq = q[(q.t >= W0) & (q.t < W1) & q.r.between(*BAND)].copy()
    qq['group'] = [group_of(names.get(int(i), '')) for i in qq.item_id]
    known = qq[qq.outcome.isin(SOLD + NOT_SOLD)]
    hz = known.assign(e=known.outcome.isin(SOLD), x=known.next_t - known.t).groupby('group').agg(
        intervals=('e', 'size'), sales=('e', 'sum'), listing_days=('x', 'sum'))
    hz['per_listing_day'] = hz.sales / hz.listing_days
    hz['T1_days'] = 1 / hz.per_listing_day
    allq = qq.groupby('group').outcome.apply(lambda o: o.isin(['withdrawn', 'shop_gone']).mean())
    hz['dropped_withdrawn_or_gone'] = allq
    print(hz.round(3).to_string())
    print('outcomes of all scroll readings at 0.86-1.00 x fair in W:', qq.outcome.value_counts().to_dict())

    # ------------------------------------------------------------------ model agreement
    v = d[(d.sales_W > 0)]
    fin = lambda x: np.where(np.isfinite(x), x, 99)  # noqa: E731
    from scipy.stats import spearmanr
    for a_, b_ in (('T1_simple_W', 'T1_fill_W'), ('T1_fill_W', 'T1_emp_W'), ('T1_simple_W', 'T1_emp_W')):
        ok = v[f'iv_W'] >= 10 if 'emp' in a_ + b_ else np.ones(len(v), bool)
        rho = spearmanr(fin(v[a_][ok]), fin(v[b_][ok])).correlation
        print(f'Spearman {a_} vs {b_}: {rho:.2f} (n={int(np.sum(ok))})')
    print('fast (T1 <= 1 d) counts: simple', int((d.T1_simple_W <= 1).sum()), ' fill', int((d.T1_fill_W <= 1).sum()),
          ' empirical (>= 10 intervals)', int(((d.T1_emp_W <= 1) & (d.iv_W >= 10)).sum()), 'of', int((d.iv_W >= 10).sum()))

    # ------------------------------------------------------------------ rule test: rules from E, outcome on V
    print('\n=== rule test: features from 10-10 (E), outcomes on 10-11 00:00 -> snapshot end (V)')
    d['wl'] = d.group.isin(WHITELIST)
    outcomes = {
        'V fill model T1<=1d': d.T1_fill_V <= 1,
        'V simple model T1<=1d': d.T1_simple_V <= 1,
        'V empirical T1<=1d (>=8 iv)': np.where(d.iv_V >= 8, d.T1_emp_V <= 1, np.nan),
        'V listings 0.80-1.05 fair: hazard>=1/d (>=0.5 listing-d)': np.where(d.expo2_V >= 0.5, d.haz2_V >= 1, np.nan),
        'V listings 0.80-1.05 fair: hazard>=1/d, or no listing & no sale = 0': np.where(
            d.expo2_V >= 0.5, d.haz2_V >= 1, np.where(d.sales_V == 0, 0.0, np.nan)),
    }
    rules = {f'D_E >= {t}': d.D_E >= t for t in (1, 2, 3, 5, 10)}
    rules['tier Intermediate'] = d.tier == 'Intermediate'
    rules.update({f'Dw_E >= {t}': d.Dw_E >= t for t in (1, 2, 3)})
    rules['whitelist (attack/main/pet)'] = d.wl
    rules['whitelist & D_E >= 3'] = d.wl & (d.D_E >= 3)
    rules['whitelist & D_E >= 1'] = d.wl & (d.D_E >= 1)
    out = []
    for on, y in outcomes.items():
        y = pd.Series(y, index=d.index)
        ok = y.notna()
        yy = y[ok].astype(bool)
        for rn, rr in rules.items():
            pr = pd.Series(rr, index=d.index)[ok].astype(bool)
            tp, fp, fn, tn = (pr & yy).sum(), (pr & ~yy).sum(), (~pr & yy).sum(), (~pr & ~yy).sum()
            mesos_cov = d.loc[ok & pd.Series(rr, index=d.index).astype(bool), 'mesos_V'].sum() / d.loc[ok, 'mesos_V'].sum()
            out.append({'outcome': on, 'rule': rn, 'n': int(ok.sum()), 'positives': int(yy.sum()), 'picked': int(pr.sum()),
                        'TP': int(tp), 'FP': int(fp), 'FN': int(fn), 'TN': int(tn),
                        'precision': tp / max(tp + fp, 1), 'recall': tp / max(tp + fn, 1),
                        'accuracy': (tp + tn) / len(yy), 'V_mesos_at_ours_covered': mesos_cov})
    print(pd.DataFrame(out).round(3).to_string(index=False))
    # AUC of D_E vs the whitelist indicator
    from scipy.stats import rankdata

    def roc_auc_score(y, x):
        """AUC = P(score of a positive > score of a negative), ties half (Mann-Whitney)."""
        y, rk = np.asarray(y, bool), rankdata(np.asarray(x, float))
        n1, n0 = y.sum(), (~y).sum()
        return (rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    for on, y in outcomes.items():
        y = pd.Series(y, index=d.index)
        ok = y.notna()
        yy = y[ok].astype(bool)
        if yy.nunique() == 2:
            print(f'AUC on "{on}": D_E {roc_auc_score(yy, d.D_E[ok]):.3f}, Dw_E {roc_auc_score(yy, d.Dw_E[ok]):.3f}, '
                  f'whitelist {roc_auc_score(yy, d.wl[ok].astype(float)):.3f}')
    # value drift per group: fair at the end of V vs at the start of W (the same model), and demand E -> V
    d['drift'] = d.fair1_V / d.fair0_W
    d['D_ratio'] = d.D_V / d.D_E.replace(0, np.nan)
    act = d[d.sales_W >= 20]
    print('\nper group (scrolls with >= 20 sales in W): median fair(end) / fair(10-10 00:00) over 2.44 d, '
          'units-at-our-price D_V / D_E, share of book units priced at or below our price')
    act = act.assign(c_share=act.C_W / act.book_units_W)
    print(act.groupby('group').agg(n=('item_id', 'size'), fair_drift=('drift', 'median'),
                                   demand_V_over_E=('D_ratio', 'median'), C_share_of_book=('c_share', 'median'))
          .round(3).to_string())
    print('by tier:', act.groupby('tier').drift.median().round(3).to_dict())
    print(f'C / book units, median over active scrolls: {act.c_share.median():.3f}')
    # persistence of demand
    both = d[(d.D_E > 0) | (d.D_V > 0)]
    print(f'demand persistence: Spearman D_E vs D_V {spearmanr(both.D_E, both.D_V).correlation:.2f} (n={len(both)}); '
          f'items D_E >= 3 that had D_V >= 3: {int(((d.D_E >= 3) & (d.D_V >= 3)).sum())} of {int((d.D_E >= 3).sum())}')
    # within whitelist: how much spread
    for g in WHITELIST + ('accuracy', 'defence', 'speed/jump', 'hp/mp', 'evasion', 'crit'):
        x = d[d.group == g]
        print(f'{g:11} {len(x):>3} scrolls: T1_fill_W <= 1 d: {int((x.T1_fill_W <= 1).sum()):>2}, <= 3 d: '
              f'{int((x.T1_fill_W <= 3).sum()):>2}; D_W >= 3/day: {int((x.D_W >= 3).sum()):>2}; '
              f'no sale in W: {int((x.sales_W == 0).sum())}')
    return d


if __name__ == '__main__':
    main()
