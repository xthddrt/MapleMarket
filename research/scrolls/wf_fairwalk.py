"""Walk-forward bias of fair_simple vs the sales that FOLLOW it (stat scrolls by stat group, NX), with the ask weight
and the trend smoothing varied. Read-only on the harness events of central/research.db; analysis only.

    .venv-research/Scripts/python.exe research/scrolls/wf_fairwalk.py

At every whole hour t and for every traded item with >= 10 sales known before t, fair(t) is computed exactly as
fair_simple (S, A, raw, 15-minute Holt ticks; only data strictly before t; checked against FairModel.predict), and
compared with each sale of that item that FOLLOWS t within 24 h:
    strict: the sale surely happened after t (sold_after >= t) and is known by t + 24 h (sold, partial, and
            sold_on_first_sight whose shop was seen before);
    loose:  the sale is known in (t, t + 24 h] (adds first-visit sold_on_first_sight, whose sale time is unknown).
e = log10(sale price each) - fair(t); 'ratio' = 10^median(e) (sale / fair); 'mean%' = 10^mean(e) - 1.
Negative = fair ABOVE the sales. Each (hour, sale) pair counts once (a sale is met by up to 24 hours before it).
Variants: ASK_W in {0, .2, .4, .6, .8, 1}; trend on (BETA 0.05, as live), off (BETA 0: level smoothing only),
and the raw blend (no smoothing).
"""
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
import mm_paths  # noqa: E402
from data import load_events, T_END  # noqa: E402
from scroll_demand import group_of  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 200)

HOUR = 1.0 / 24
HORIZON = 1.0          # days after t
WS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
LIVE = 'w0.6_trend'


def pct(x):
    return 100 * (10 ** x - 1)


def s_and_a(st, times):
    """S and A (NaN when < MIN_ASKS live asks) at times, exactly as fair_simple.FairModel._fair."""
    ts, lp, u = st['ts'], st['lp'], st['u']
    qt, qlp, qvu, qlin = st['qt'], st['qlp'], st['qvu'], st['qlin']
    S, A = np.full(len(times), np.nan), np.full(len(times), np.nan)
    for i, t in enumerate(times):
        k = np.searchsorted(ts, t, side='left')
        if k == 0:
            continue
        S[i] = FS._wmed(lp[max(0, k - FS.N_SALES):k], u[max(0, k - FS.N_SALES):k])
        lo, hi = np.searchsorted(qt, t - FS.AGE_CAP, side='right'), np.searchsorted(qt, t, side='left')
        if hi - lo >= FS.MIN_ASKS:
            lin = qlin[lo:hi][::-1]
            _, first = np.unique(lin, return_index=True)
            idx = lo + (hi - lo - 1 - first)
            x = np.sort(qlp[idx[qvu[idx] > t]])
            if len(x) >= FS.MIN_ASKS:
                A[i] = x[min(int(FS.ASK_Q * len(x)), len(x) - 1)]
    return S, A


def blend(S, A, w):
    return np.where(np.isfinite(A), (1 - w) * S + w * A, S + FS.THIN_BOOK)


def holt(raw, beta):
    L, T = np.empty(len(raw)), np.empty(len(raw))
    lv, tr = raw[0], 0.0
    for i, x in enumerate(raw):
        if i:
            e = x - (lv + tr)
            lv, tr = lv + tr + FS.ALPHA * e, tr + beta * FS.ALPHA * e
        L[i], T[i] = lv, tr
    return L, T


def smoothed(ticks, L, T, times):
    j = np.searchsorted(ticks, times, side='left') - 1
    jj = np.maximum(j, 0)
    return np.where(j >= 0, L[jj] + T[jj] * (times - ticks[jj]) / FS.TICK, np.nan)


def item_frames(ev, key):
    """(grid frame: fair variants at whole hours, sales frame) for one item; None without sales."""
    a, q = ev.sales_arrays(key), ev.quotes_arrays(key)
    if not len(a.get('t_known', ())):
        return None
    vu = q['valid_until'].astype(float)
    st = {'ts': a['t_known'].astype(float), 'lp': a['lp'].astype(float), 'u': a['quantity'].astype(float),
          'qt': q['t'].astype(float), 'qlp': q['lp'].astype(float),
          'qvu': np.where(np.isnan(vu), np.inf, vu), 'qlin': pd.factorize(q['lineage_id'])[0]}
    end = max(st['ts'][-1], st['qt'][-1] if len(st['qt']) else st['ts'][-1], ev.t_known_max or T_END) + FS.TICK
    ticks = np.arange(np.floor(st['ts'][0] / FS.TICK) + 1, np.floor(end / FS.TICK) + 2) * FS.TICK
    grid = np.arange(np.ceil(st['ts'][0] / HOUR), np.floor(T_END / HOUR) + 1) * HOUR
    grid = grid[grid > ticks[0]]
    if not len(grid):
        return None
    St, At = s_and_a(st, ticks)
    Sg, Ag = s_and_a(st, grid)
    g = pd.DataFrame({'key': key, 't': grid, 'n_before': np.searchsorted(st['ts'], grid, side='left'),
                      'S': Sg, 'A': Ag})
    for w in WS:
        rt = blend(St, At, w)
        g[f'w{w:.1f}_raw'] = blend(Sg, Ag, w)
        for lab, beta in (('trend', FS.BETA), ('notrend', 0.0)):
            L, T = holt(rt, beta)
            g[f'w{w:.1f}_{lab}'] = smoothed(ticks, L, T, grid)
            if w == FS.ASK_W and lab == 'trend':
                g['slope_d'] = np.where(np.searchsorted(ticks, grid) > 0,
                                        T[np.maximum(np.searchsorted(ticks, grid) - 1, 0)] / FS.TICK, np.nan)
    s = pd.DataFrame({'key': key, 'sale_id': a['sale_id'].astype(int), 't_known': st['ts'],
                      't_after': a['t_after'].astype(float), 'lp': st['lp'], 'u': st['u'], 'kind': a['kind']})
    lt = {}
    for w in WS:
        rt = blend(St, At, w)
        for lab, beta in (('trend', FS.BETA), ('notrend', 0.0)):
            lt[f'w{w:.1f}_{lab}'] = holt(rt, beta)
    return g, s, {'st': st, 'ticks': ticks, 'LT': lt}


def variants_at(state, times):
    """Every fair variant (and S, A) of one item at arbitrary times (data strictly before each)."""
    S, A = s_and_a(state['st'], times)
    out = {'S': S, 'A': A}
    for w in WS:
        out[f'w{w:.1f}_raw'] = blend(S, A, w)
        for lab in ('trend', 'notrend'):
            L, T = state['LT'][f'w{w:.1f}_{lab}']
            out[f'w{w:.1f}_{lab}'] = smoothed(state['ticks'], L, T, times)
    out['n_before'] = np.searchsorted(state['st']['ts'], times, side='left')
    return out


def pairs(grid, sales, strict):
    """(grid row, sale row) index pairs: sales following each grid time within HORIZON."""
    gi, si = [], []
    for key, gg in grid.groupby('key', sort=False):
        ss = sales[sales.key == key]
        if not len(ss):
            continue
        gt = gg.t.values
        lo_t = ss.t_known.values - HORIZON                      # t >= t_known - H  (known by t + H)
        if strict:
            hi_t = ss.t_after.values                            # t <= sold_after (happened after t)
            hi = np.searchsorted(gt, hi_t, side='right')
        else:
            hi = np.searchsorted(gt, ss.t_known.values, side='left')   # t < t_known
        lo = np.searchsorted(gt, lo_t, side='left')
        n = np.maximum(hi - lo, 0)
        n[np.isnan(ss.t_after.values) & strict] = 0
        if n.sum() == 0:
            continue
        rep = np.repeat(np.arange(len(ss)), n)
        off = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        gi.append(gg.index.values[np.repeat(lo, n) + off])
        si.append(ss.index.values[rep])
    return np.concatenate(gi), np.concatenate(si)


def stats(e, key=None, ok_store=None):
    e = np.asarray(e, float)
    m = np.isfinite(e)
    e = e[m]
    if not len(e):
        return {}
    out = {'n': len(e), 'ratio': round(10 ** np.median(e), 3), 'mean%': round(pct(e.mean()), 1)}
    if key is not None:
        k = np.asarray(key)[m]
        out['items'] = len(np.unique(k))
        out['item_eq%'] = round(pct(pd.Series(e).groupby(k).mean().mean()), 1)
    out['>=.94fair%'] = round(100 * (e >= np.log10(0.94)).mean(), 1)
    return out


def main():
    ev = fair_v3.item_events(load_events(index=False))
    groups = FS.traded_groups()
    names = ev.keys.set_index('key').item_name.to_dict()
    G, S, STATE = [], [], {}
    for key in groups:
        r = item_frames(ev, key)
        if r is not None:
            G.append(r[0])
            S.append(r[1])
            STATE[key] = r[2]
    grid = pd.concat(G, ignore_index=True)
    sales = pd.concat(S, ignore_index=True)
    for d in (grid, sales):
        d['grp'] = d.key.map(groups)
        d['sgrp'] = [group_of(names.get(k) or '') if groups[k] == FS.SCROLLS else 'NX' for k in d.key]

    # ---- faithfulness: my live variant == fair_simple's own predict
    m = FS.FairModel(groups, None).prepare(ev)
    dif = []
    for key in list(grid.key.unique())[::7]:
        gg = grid[grid.key == key]
        f, _ = m.predict(key, gg.t.values)
        dif.append(np.nanmax(np.abs(f - gg[LIVE].values)))
    print(f'check vs FairModel.predict on {len(dif)} items: max |diff| = {max(dif):.2e} log10')

    # ---- sale attributes: listing age (watched sales), link to the listing first sighting
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    link = pd.read_sql('SELECT id sale_id, prev_listing_id FROM sales', db)
    db.close()
    sales = sales.merge(link, on='sale_id', how='left')
    q = ev.quotes[['obs_id', 'quote_id', 't']]
    first = q.groupby('quote_id').t.min()
    qid = q.set_index('obs_id').quote_id
    sales['first_seen'] = sales.prev_listing_id.map(qid).map(first)
    sales['age_h'] = (sales.t_after - sales.first_seen) * 24        # min time on the market at this price, seen
    sales['win_h'] = (sales.t_known - sales.t_after) * 24
    watched = sales.kind.isin(['sold', 'partial'])
    sales['speed'] = np.select(
        [~watched & sales.t_after.isna(), ~watched & (sales.win_h <= 12), ~watched,
         watched & (sales.age_h <= 0.01), watched & (sales.age_h <= 6), watched & (sales.age_h <= 24), watched],
        ['1 SOFS first visit (age ?)', '2 SOFS, shop seen <=12h before', '3 SOFS, shop seen >12h before',
         '4 watched, seen once unsold', '5 watched, unsold <=6h', '6 watched, unsold 6-24h', '7 watched, unsold >24h'],
        'x')
    print('speed classes (scroll sales):', sales[sales.grp == FS.SCROLLS].speed.value_counts().sort_index().to_dict())
    print('linked watched sales with a first sighting:', round(sales[watched].first_seen.notna().mean(), 3))

    elig = grid.n_before >= 10
    grid = grid[elig & np.isfinite(grid[LIVE])].copy()
    grid['tier'] = pd.cut(10 ** grid[LIVE], [0, 5e3, 1.5e4, 1e12], labels=['<5k', '5-15k', '>15k'])
    print(f'grid points (item-hours, >= 10 sales known): {len(grid):,}; items {grid.key.nunique()}')

    out = {}
    for mode in ('strict', 'loose'):
        gi, si = pairs(grid, sales, strict=(mode == 'strict'))
        p = grid.loc[gi].reset_index(drop=True)
        sx = sales.loc[si].reset_index(drop=True)
        p['lp'], p['kind'], p['speed'], p['sale_id'] = sx.lp.values, sx.kind.values, sx.speed.values, sx.sale_id.values
        mid = np.where(np.isfinite(sx.t_after), (sx.t_after + sx.t_known) / 2, sx.t_known)
        p['h'] = (mid - p.t.values) * 24
        p['hb'] = pd.cut(p.h, [-1e9, 3, 6, 12, 1e9], labels=['0-3h', '3-6h', '6-12h', '12-24h'])
        p['watched'] = p.kind.isin(['sold', 'partial'])
        out[mode] = p
        print(f'\n{mode}: {len(p):,} (hour, sale) pairs, {p.sale_id.nunique():,} distinct sales')

    # ================= 1. the live model, by group / tier / horizon
    for mode, sub_lab, filt in (('strict', '(b) watched only (sold/partial), surely after t', lambda p: p.watched),
                                ('strict', '(a1) all sales surely after t (incl. SOFS of shops seen before)', lambda p: p.watched | True),
                                ('loose', '(a2) all sales known in (t, t+24h] (incl. first-visit SOFS)', lambda p: p.watched | True)):
        p = out[mode]
        p = p[filt(p)]
        print(f'\n===== LIVE fair (ASK_W 0.6, trend on) vs following sales: {sub_lab}')
        rows = []
        for grp in (FS.SCROLLS, FS.NX):
            x = p[p.grp == grp]
            e = x.lp - x[LIVE]
            rows.append({'cut': grp, 'level': 'all', **stats(e, x.key), 'sales': x.sale_id.nunique()})
            for c in ('sgrp', 'tier', 'hb'):
                if c == 'sgrp' and grp == FS.NX:
                    continue
                for k, xx in x.groupby(c, observed=True):
                    if len(xx) < 50:
                        continue
                    rows.append({'cut': f'{grp}: {c}', 'level': k, **stats(xx.lp - xx[LIVE], xx.key),
                                 'sales': xx.sale_id.nunique()})
        print(pd.DataFrame(rows).to_string(index=False))

    # ================= 2. decomposition: ASK_W x smoothing
    print('\n===== decomposition: mean% (and ratio) of following sales vs fair variant; scrolls and NX; 0-24 h and 0-6 h')
    for grp in (FS.SCROLLS, FS.NX):
        rows = []
        for w in WS:
            for lab in ('trend', 'notrend', 'raw'):
                col = f'w{w:.1f}_{lab}'
                r = {'ASK_W': w, 'smooth': lab}
                for mode, nm, filt in (('strict', 'watched', lambda p: p.watched), ('strict', 'all_strict', lambda p: p.watched | True),
                                       ('loose', 'all_loose', lambda p: p.watched | True)):
                    p = out[mode]
                    x = p[filt(p) & (p.grp == grp)]
                    e = x.lp - x[col]
                    r[f'{nm} mean%'] = round(pct(np.nanmean(e)), 1)
                    r[f'{nm} ratio'] = round(10 ** np.nanmedian(e), 3)
                    xs = x[x.h <= 6]
                    r[f'{nm} <=6h mean%'] = round(pct(np.nanmean(xs.lp - xs[col])), 1)
                rows.append(r)
        print(f'--- {grp}')
        print(pd.DataFrame(rows).to_string(index=False))
    # component-only references
    for grp in (FS.SCROLLS, FS.NX):
        for mode, nm, filt in (('strict', 'watched', lambda p: p.watched), ('loose', 'all_loose', lambda p: p.watched | True)):
            p = out[mode]
            x = p[filt(p) & (p.grp == grp)]
            print(f'{grp} {nm}: S alone mean {pct(np.nanmean(x.lp - x.S)):+.1f}% ratio {10 ** np.nanmedian(x.lp - x.S):.3f}; '
                  f'A alone mean {pct(np.nanmean(x.lp - x.A)):+.1f}% ratio {10 ** np.nanmedian(x.lp - x.A):.3f}; '
                  f'trend effect (live - notrend) mean {pct(np.nanmean(x[LIVE] - x["w0.6_notrend"])):+.1f}%; '
                  f'live - raw {pct(np.nanmean(x[LIVE] - x["w0.6_raw"])):+.1f}%; slope median {pct(np.nanmedian(x.slope_d)):+.0f}%/day')

    # ================= 3. by stat group: which ASK_W is unbiased (watched vs all)
    print('\n===== by stat group, scrolls: mean% for ASK_W 0 / 0.4 / 0.6 (live) / 1, trend on; watched strict and all loose')
    rows = []
    for mode, nm, filt in (('strict', 'watched', lambda p: p.watched), ('loose', 'all_loose', lambda p: p.watched | True)):
        p = out[mode]
        x = p[filt(p) & (p.grp == FS.SCROLLS)]
        for k, xx in list(x.groupby('sgrp')) + list(x.groupby('tier', observed=True)):
            if xx.sale_id.nunique() < 30:
                continue
            r = {'set': nm, 'cut': k, 'sales': xx.sale_id.nunique(), 'items': xx.key.nunique()}
            for w in (0.0, 0.4, 0.6, 1.0):
                r[f'w{w}'] = round(pct(np.nanmean(xx.lp - xx[f'w{w:.1f}_trend'])), 1)
            r['live ratio'] = round(10 ** np.nanmedian(xx.lp - xx[LIVE]), 3)
            r['S ratio'] = round(10 ** np.nanmedian(xx.lp - xx.S), 3)
            r['A ratio'] = round(10 ** np.nanmedian(xx.lp - xx.A), 3)
            r['trend eff%'] = round(pct(np.nanmean(xx[LIVE] - xx['w0.6_notrend'])), 1)
            rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False))

    # ================= 4. speed
    print('\n===== speed: live fair vs following sales by how fast the listing sold (loose pairs, every kind)')
    p = out['loose']
    rows = []
    for grp in (FS.SCROLLS, FS.NX):
        x = p[p.grp == grp]
        for k, xx in x.groupby('speed'):
            rows.append({'grp': grp, 'speed': k, **stats(xx.lp - xx[LIVE], xx.key), 'sales': xx.sale_id.nunique(),
                         'S ratio': round(10 ** np.nanmedian(xx.lp - xx.S), 3)})
    print(pd.DataFrame(rows).to_string(index=False))

    # per sale once: fair at the start of its window (sold_after; first-visit SOFS: seen_at - 1 s)
    print('\n===== per sale once: live fair at the moment the sale window opened (sold_after), by speed and stat group')
    ms = FS.FairModel(groups, None).prepare(ev)
    rows = []
    sales['t_eval'] = np.where(np.isfinite(sales.t_after), sales.t_after, sales.t_known - 1.0 / 86400)
    sales['fair0'] = np.nan
    sales['nb'] = 0
    for key, ss in sales.groupby('key'):
        f, _ = ms.predict(key, ss.t_eval.values)
        sales.loc[ss.index, 'fair0'] = f
        sales.loc[ss.index, 'nb'] = np.searchsorted(np.sort(ss.t_known.values), ss.t_eval.values, side='left')
    se = sales[(sales.nb >= 10) & np.isfinite(sales.fair0)]
    for grp in (FS.SCROLLS, FS.NX):
        x = se[se.grp == grp]
        for k, xx in x.groupby('speed'):
            rows.append({'grp': grp, 'cut': k, **stats(xx.lp - xx.fair0, xx.key)})
        if grp == FS.SCROLLS:
            for k, xx in x[~x.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))].groupby('sgrp'):
                if len(xx) >= 30:
                    rows.append({'grp': grp, 'cut': f'watched: {k}', **stats(xx.lp - xx.fair0, xx.key)})
            for k, xx in x.groupby('sgrp'):
                if len(xx) >= 30:
                    rows.append({'grp': grp, 'cut': f'all: {k}', **stats(xx.lp - xx.fair0, xx.key)})
    print(pd.DataFrame(rows).to_string(index=False))

    # watched sales: the listing's own price vs fair when first seen, by age class (cheap listings go fast?)
    w_ = se[se.kind.isin(['sold', 'partial']) & se.first_seen.notna()].copy()
    ff = np.full(len(w_), np.nan)
    for key, ss in w_.groupby('key'):
        f, _ = ms.predict(key, ss.first_seen.values)
        ff[w_.index.get_indexer(ss.index)] = f
    w_['fair_first'] = ff
    print('\nwatched sales: listing price vs fair when the listing was first seen, by age class')
    rows = []
    for grp in (FS.SCROLLS, FS.NX):
        x = w_[w_.grp == grp]
        for k, xx in x.groupby('speed'):
            rows.append({'grp': grp, 'speed': k, **stats(xx.lp - xx.fair_first, xx.key), 'median age h': round(xx.age_h.median(), 1)})
    print(pd.DataFrame(rows).to_string(index=False))

    # ================= 5. the owner's reading: past watched sales vs the CURRENT fair
    print('\n===== the owner\'s view: watched sales of each day vs fair at the END of the snapshot (live), scrolls')
    fe = {k: ms.predict(k, np.array([T_END + 1.0 / 86400]))[0][0] for k in sales.key.unique()}
    x = sales[sales.kind.isin(['sold', 'partial']) & (sales.grp == FS.SCROLLS)].copy()
    x['e_end'] = x.lp - x.key.map(fe)
    x['day'] = pd.to_datetime((x.t_known - 2440587.5) * 86400 - 6 * 3600, unit='s').dt.strftime('%m-%d')
    rows = [{'day': k, **stats(xx.e_end, xx.key)} for k, xx in x.groupby('day')]
    rows.append({'day': 'all', **stats(x.e_end, x.key)})
    rows += [{'day': f'last 24h: {k}', **stats(xx.e_end, xx.key)} for k, xx in x[x.t_known > T_END - 1].groupby('sgrp')
             if len(xx) >= 30]
    print(pd.DataFrame(rows).to_string(index=False))

    # ================= 6. contemporaneous: fair at the MIDDLE of a short sale window (the trend mostly cancels)
    contemporaneous(sales, STATE)
    # ================= 7. sell-through: listings by their price vs fair when first seen
    sell_through(ev, sales, STATE)


def room_bounds(sales):
    """For first-visit SOFS: the start of the latest CLEAN crawl (finished, every shop found was logged, none failed)
    of the same channel/room before the sale's crawl: a shop absent then opened after it, so the sale is later."""
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    c = pd.read_sql('SELECT id, julianday(started_at) st, channel, room, shops_found, shops_logged, shops_failed, '
                    'finished_all FROM crawls', db)
    sx = pd.read_sql('SELECT id sale_id, crawl_id, seller_verified FROM sales WHERE kind IN ("sold_on_first_sight", "partial_on_first_sight") '
                     'AND prev_scan_id IS NULL', db)
    db.close()
    c['clean'] = (c.finished_all == 1) & (c.shops_failed.fillna(0) == 0) & (c.shops_logged == c.shops_found)
    c = c.sort_values('st')
    cc = c[c.clean]
    me = sx.merge(c[['id', 'st', 'channel', 'room']].rename(columns={'id': 'crawl_id', 'st': 'c_st'}), on='crawl_id')
    out = []
    for (ch, rm), x in me.groupby(['channel', 'room']):
        cl = cc[(cc.channel == ch) & (cc.room == rm)].st.values
        j = np.searchsorted(cl, x.c_st.values, side='left') - 1
        out.append(pd.Series(np.where(j >= 0, cl[np.maximum(j, 0)], np.nan), index=x.sale_id.values))
    rb = pd.concat(out)
    return rb, sx.set_index('sale_id').seller_verified


def contemporaneous(sales, STATE):
    rb, sv = room_bounds(sales)
    x = sales.copy()
    fv = (x.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))) & x.t_after.isna()
    x['lo'] = np.where(fv, x.sale_id.map(rb), x.t_after)
    x['win_h'] = (x.t_known - x.lo) * 24
    x['cls'] = np.where(x.kind.isin(['sold', 'partial']), 'watched',
                        np.where(fv, 'SOFS first visit (room bound)', 'SOFS shop seen before'))
    sel = x[(x.win_h <= 6) & (x.win_h > 0)].copy()
    sel = sel[~((sel.cls == 'SOFS first visit (room bound)') & (sel.sale_id.map(sv) != 1))]
    fvs = x[fv & (x.grp == FS.SCROLLS)]
    print('\n===== contemporaneous: fair at the middle of the sale window, windows <= 6 h; first-visit SOFS bounded by '
          'the last clean crawl of the room (seller name verified)')
    print(f'scroll first-visit SOFS: {len(fvs)}; with a clean-crawl room bound: {fvs.lo.notna().sum()}; window <= 6 h: '
          f'{((fvs.win_h <= 6) & (fvs.win_h > 0)).sum()} (median window {fvs.win_h.median():.1f} h)')
    parts = []
    for key, ss in sel.groupby('key'):
        if key not in STATE:
            continue
        tm = ((ss.lo + ss.t_known) / 2).values
        v = variants_at(STATE[key], tm)
        d = ss.copy()
        for k_, a_ in v.items():
            d[k_] = a_
        parts.append(d)
    d = pd.concat(parts)
    d = d[(d.n_before >= 10) & np.isfinite(d[LIVE])]
    d['tier'] = pd.cut(10 ** d[LIVE], [0, 5e3, 1.5e4, 1e12], labels=['<5k', '5-15k', '>15k'])
    rows = []
    for grp in (FS.SCROLLS, FS.NX):
        g = d[d.grp == grp]
        for cls_lab, gg in [('all three', g)] + list(g.groupby('cls')):
            r = {'grp': grp, 'set': cls_lab, **stats(gg.lp - gg[LIVE], gg.key), 'win_h': round(gg.win_h.median(), 1)}
            for w in WS:
                r[f'w{w}'] = round(pct(np.nanmean(gg.lp - gg[f'w{w:.1f}_trend'])), 1)
            r['w0.6 notrend'] = round(pct(np.nanmean(gg.lp - gg['w0.6_notrend'])), 1)
            r['S med'] = round(10 ** np.nanmedian(gg.lp - gg.S), 3)
            r['A med'] = round(10 ** np.nanmedian(gg.lp - gg.A), 3)
            rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False))
    rows = []
    g = d[d.grp == FS.SCROLLS]
    for set_lab, gs in (('watched', g[g.cls == 'watched']), ('all three', g)):
        for c_ in ('sgrp', 'tier'):
            for k, gg in gs.groupby(c_, observed=True):
                if len(gg) < 30:
                    continue
                r = {'set': set_lab, 'cut': k, **stats(gg.lp - gg[LIVE], gg.key)}
                for w in (0.0, 0.4, 0.6, 0.8, 1.0):
                    r[f'w{w}'] = round(pct(np.nanmean(gg.lp - gg[f'w{w:.1f}_trend'])), 1)
                r['S med'] = round(10 ** np.nanmedian(gg.lp - gg.S), 3)
                r['A med'] = round(10 ** np.nanmedian(gg.lp - gg.A), 3)
                rows.append(r)
    print('scrolls by stat group / tier (mean% for ASK_W 0..1, trend on)')
    print(pd.DataFrame(rows).to_string(index=False))
    # by day (is the bias stable?)
    g = d[d.grp == FS.SCROLLS].copy()
    g['day'] = pd.to_datetime((g.t_known - 2440587.5) * 86400 - 6 * 3600, unit='s').dt.strftime('%m-%d')
    print('scrolls by local day (all three classes):',
          {k: (len(gg), round(10 ** np.median(gg.lp - gg[LIVE]), 3), round(pct(np.mean(gg.lp - gg[LIVE])), 1))
           for k, gg in g.groupby('day')})


def sell_through(ev, sales, STATE):
    """Each listing (quote_id: one shop session's slot at one price) first seen at t0 <= T_END - 24 h: its price vs
    the live fair at t0, and whether it was SEEN sold (sold / partial) within 24 h. 'followed' = its shop session was
    scanned again within 24 h (else its fate is unknown); the sold share among followed listings is the cleaner rate.
    A listing that sold unseen (shop closed or relisted first) counts as not sold: a lower bound."""
    q = ev.quotes[['obs_id', 'key', 't', 'lp', 'quote_id', 'shop_session']]
    q = q[q.key.isin(list(STATE))]
    sess_t = ev.quotes.groupby('shop_session').t.apply(np.sort)
    ws = sales[sales.kind.isin(['sold', 'partial']) & sales.prev_listing_id.notna()]
    q_of = q.set_index('obs_id').quote_id
    first_sale = ws.assign(quote_id=ws.prev_listing_id.map(q_of)).groupby('quote_id').t_known.min()
    li = q.sort_values('t').groupby('quote_id').agg(key=('key', 'first'), t0=('t', 'first'), lp0=('lp', 'first'),
                                                     sess=('shop_session', 'first')).reset_index()
    li = li[li.t0 <= T_END - 1].copy()
    li['t_sold'] = li.quote_id.map(first_sale)
    li['sold24'] = (li.t_sold - li.t0 <= 1).fillna(False).astype(bool)
    nxt = []
    for se, t0 in zip(li.sess.values, li.t0.values):
        ts = sess_t.get(se)
        j = np.searchsorted(ts, t0, side='right') if ts is not None else 0
        nxt.append(ts[j] if ts is not None and j < len(ts) else np.nan)
    li['followed'] = li.sold24 | ((np.asarray(nxt) - li.t0.values) <= 1)
    f = np.full(len(li), np.nan)
    nb = np.zeros(len(li))
    for key, x in li.groupby('key'):
        stt = STATE[key]
        L, T = stt['LT'][LIVE]
        idx = li.index.get_indexer(x.index)
        f[idx] = smoothed(stt['ticks'], L, T, x.t0.values)
        nb[idx] = np.searchsorted(stt['st']['ts'], x.t0.values, side='left')
    li['r'] = 10 ** (li.lp0 - f)
    li = li[(nb >= 10) & np.isfinite(li.r)]
    li['bin'] = pd.cut(li.r, [0, 0.8, 0.9, 0.94, 1.0, 1.1, 1.25, 1.5, 1e9],
                       labels=['<0.80', '0.80-0.90', '0.90-0.94', '0.94-1.00', '1.00-1.10', '1.10-1.25', '1.25-1.50', '>1.50'])
    li['grp'] = li.key.map(sales.drop_duplicates('key').set_index('key').grp)
    li['sgrp'] = li.key.map(sales.drop_duplicates('key').set_index('key').sgrp)
    print('\n===== sell-through: listings first seen <= T_END - 24 h, by price / live fair at first sighting')
    for grp in (FS.SCROLLS, FS.NX):
        x = li[li.grp == grp]
        r = x.groupby('bin', observed=True).agg(listings=('sold24', 'size'), sold24=('sold24', 'mean'),
                                                followed=('followed', 'mean'))
        r['sold24 | followed'] = x[x.followed].groupby('bin', observed=True).sold24.mean()
        r['median h to sale'] = ((x.t_sold - x.t0) * 24)[x.sold24].groupby(x.bin[x.sold24], observed=True).median()
        print(f'--- {grp}: {len(x):,} listings, {x.key.nunique()} items; median price/fair {x.r.median():.3f}')
        print(r.round(3).to_string())
    x = li[li.grp == FS.SCROLLS]
    x = x.assign(b2=pd.cut(x.r, [0, 0.94, 1.1, 1e9], labels=['<=0.94', '0.94-1.10', '>1.10']))
    t = x[x.followed].groupby(['sgrp', 'b2'], observed=True).sold24.agg(['size', 'mean']).unstack()
    print('scrolls, sold within 24 h among followed listings, by stat group and price / fair:')
    print(t.round(3).to_string())


if __name__ == '__main__':
    main()
