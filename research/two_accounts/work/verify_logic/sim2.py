"""Evaluator's two-account replay (traded set only).

DEAL FLOW: the real traded deals (deals.pkl: each listing's first reading <= 0.80 x fair; >= 10 known sales) of one time
segment IN TIME ORDER, on a timeline made of the clock hours in which at least one PC scraped (hours with nobody
scraping are cut out: the scenario has its scrapers running all the time). Each hour's deals are rescaled from the PCs
that really scraped it (n_hist) to the scenario's s scrapers by coverage c(n): a deal is kept with probability
c(s)/c(n_hist); when that is above 1 a second copy (a twin listing of the same deal at a random minute of the same hour)
is added with probability c(s)/c(n_hist) - 1. c(1) = 1, c(2) = 1.72 (measured: 33.67 vs 19.55 traded deals per clock hour
with 2 vs 1 PCs scraping), c(3) = 2.2. With s = 2 a kept deal is the buyer's own find with probability 1/c(2), else an
extra-scraper (Mac) order, which is still there with p_avail 0.89 when the buyer arrives. The segment is replayed
n_loops times back to back (fresh thinning draws each pass); pass 0 is the warm start and is not scored.

VALUE: a unit sells at 0.97 x store_price(F x ratio), ratio = the item's real fair path from its buy to its listing,
divided by its group's traded-only index (market drift removed, as mesos_filter's deflator), times an optional haircut.

ACCOUNTS: one SHOP (store open, <= slots lots listed at opening, fixed until the next swap, no refill) and one BUYER
(cash, buys, holds what it bought unlisted). Swap requested when buyer cash <= 25,000 or an extra-scraper order can't be
afforded; it starts at max(request, last swap + cooldown); `down` hours with the store closed and no buying (deals
arriving then are lost); then all items go to the buyer, which opens its store listing the `slots` lots with the most
mesos back if all sell (store.plan); the old shop becomes the buyer with the store's cash. A sale returns its cost to
the shop's cash, the profit is set aside (M constant). Sales: an NX piece after an exponential time with mean h_piece;
a scroll stack gets purchase events at st_rate per hour, each taking 1 + Binomial(s - 1, kq[s]) units (R(s) law).
"""
import heapq, math, os, sys
sys.dont_write_bytecode = True
import numpy as np, pandas as pd

E = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'evaluate')
FEE = 0.03
COV = {0: 0.0, 1: 1.0, 2: 1.72, 3: 2.2}


def store_price(fair, loc=0.94):
    p = int(fair * loc)
    nines = len(str(p)) - 2
    if nines < 1:
        return max(1, p)
    step = 10 ** nines
    return (p + 1) // step * step - 1


_PREP = None


def prep():
    global _PREP
    if _PREP is None:
        _PREP = pd.read_pickle(E + '/prep.pkl')
        d = _PREP['deals']
        _PREP['F'] = d.fair.values.astype(float)
        _PREP['p'] = d.price_each.values.astype(float)
        _PREP['q'] = d.qty_items.values.astype(int)
        _PREP['key'] = d.key.values
        _PREP['kind'] = d.kind.values
        lag = pd.read_pickle(E + '/lag_speed.pkl')        # trailing-24h speed a live PC could know (lag_speed.py)
        _PREP['h_nx_lag'] = d.hour.map(lag.h_nx).fillna(_PREP['phys']['pooled']['h_piece']).values.astype(float)
        _PREP['h_sc_lag'] = d.hour.map(lag.h_sc1).fillna(_PREP['phys']['pooled']['h_sc1']).values.astype(float)
    return _PREP


SEGS = {'A': ('2026-10-10T06:00Z', '2026-10-12T04:00Z'), 'B': ('2026-10-12T04:00Z', '2026-10-15T00:00Z'),
        'AB': ('2026-10-10T06:00Z', '2026-10-15T00:00Z'),
        'D1': ('2026-10-10T06:00Z', '2026-10-11T06:00Z'), 'D2': ('2026-10-11T06:00Z', '2026-10-12T06:00Z'),
        'D3': ('2026-10-12T06:00Z', '2026-10-13T06:00Z'), 'D4': ('2026-10-13T06:00Z', '2026-10-15T00:00Z')}
SEGCODE = {'A': 65, 'B': 66, 'AB': 131, 'D1': 1, 'D2': 2, 'D3': 3, 'D4': 4}


def arrivals(seg, s, seed, n_loops=4, cov=None):
    """[(t_virtual_h, src 'b'|'o', deal j, avail uniform)] time-ordered; identical for every rule (seed, s, seg)."""
    P = prep(); d = P['deals']; cov = {**COV, **(cov or {})}
    a, b = pd.Timestamp(SEGS[seg][0]), pd.Timestamp(SEGS[seg][1])
    hrs = P['hours']
    hrs = hrs[(hrs.index >= a) & (hrs.index < b) & (hrs >= 1)]
    vpos = {h: i for i, h in enumerate(hrs.index)}
    vmap = d.hour.map(vpos)
    m = vmap.notna().values & (d.ts >= a).values & (d.ts < b).values
    js = np.where(m)[0]
    js = js[np.argsort(d.ts.values[js], kind='stable')]
    vh = vmap.values[js].astype(float)
    frac = ((d.ts.values[js] - d.hour.values[js]) / np.timedelta64(1, 'h')).astype(float)
    w = np.array([cov[s] / cov[int(n)] for n in d.n_hist.values[js]])
    Hseg = float(len(hrs))
    out = []
    for L in range(n_loops):
        rng = np.random.default_rng([seed, s, L, SEGCODE[seg], 11])
        u1 = rng.random(len(js)); u2 = rng.random(len(js)); tw = rng.random(len(js))
        us = rng.random((len(js), 2)); av = rng.random((len(js), 2))
        for i, j in enumerate(js):
            copies = []
            if u1[i] < min(w[i], 1.0): copies.append(frac[i])
            if u2[i] < max(w[i] - 1.0, 0.0): copies.append(tw[i])
            for c, fr in enumerate(copies):
                src = 'b' if (s == 1 or us[i, c] < 1.0 / cov[s]) else 'o'
                out.append((L * Hseg + vh[i] + fr, src, int(j), float(av[i, c])))
    out.sort(key=lambda x: x[0])
    return out, Hseg


def simulate(rule, M, s, seg, phys, seed=0, n_loops=4, slots=18, swap_cash=25000, cooldown=1.0, down=0.15,
             p_avail=0.89, haircut=None, cov=None, arr=None, ctx_extra=None, fail_p=0.0, fail_down=1.0, drift=0.0):
    P = prep()
    if arr is None:
        arr, Hseg = arrivals(seg, s, seed, n_loops, cov)
    else:
        arr, Hseg = arr
    t_score = Hseg                       # pass 0 = warm start
    T = n_loops * Hseg
    hc = haircut or {'nx': 1.0, 'scroll': 1.0}
    ratio, Fv, pv, qv, keyv, kindv = P['ratio'], P['F'], P['p'], P['q'], P['key'], P['kind']
    ctx = dict(M=M, s=s, h_nx=phys['h_piece'], h_sc=phys['h_sc1'], two_stores=slots > 18)
    ctx.update(ctx_extra or {})
    srng = np.random.default_rng([seed, 2, s, SEGCODE[seg]])
    acct = [{'cash': float(M), 'hold': {}}, {'cash': 0.0, 'hold': {}}]
    role = {'B': 0, 'S': 1}
    listed = {}
    heap = []; sid = [0]; session = [0]
    st = dict(profit=0.0, prof_nx=0.0, prof_sc=0.0, spend=0.0, units_nx=0, units_sc=0, buys=0, swaps=0, broke_h=0.0,
              lost_cash_order=0, lost_cash_own=0, lost_gone=0, lost_down=0, slot_h=0.0, units_h=0.0, stock_h=0.0,
              sold_units=0, sold_value=0.0, offers_ok=0)
    by_pass = np.zeros(n_loops); stock_end = []
    last_t = [0.0]; last_swap = [-1e9]; pending = [None]; in_down = [None]

    def stock_units():
        n = sum(len(L['units']) for L in listed.values())
        for a_ in acct:
            n += sum(len(h['units']) for h in a_['hold'].values())
        return n

    def acc(t):
        if t > last_t[0]:
            lo = max(last_t[0], t_score)
            if t > lo:
                dt = t - lo
                st['slot_h'] += len(listed) * dt
                if acct[role['B']]['cash'] <= swap_cash: st['broke_h'] += dt
                st['units_h'] += stock_units() * dt
                st['stock_h'] += (M - acct[0]['cash'] - acct[1]['cash']) * dt
            last_t[0] = t

    def value(j, dt_h):
        i = min(int(max(dt_h, 0.0) / 0.5), ratio.shape[1] - 1)
        return (1 - FEE) * store_price(Fv[j] * ratio[j, i]) * hc[kindv[j]]

    def schedule(sl, t):
        L = listed[sl]
        if L['kind'] == 'nx':
            heapq.heappush(heap, (t + srng.exponential(phys['h_piece']), session[0], sl))
        else:
            heapq.heappush(heap, (t + srng.exponential(1.0 / phys['st_rate']), session[0], sl))

    def open_store(t):
        session[0] += 1
        hold = acct[role['S']]['hold']
        lots = []
        for key, h in hold.items():
            u = h['units']
            if h['kind'] == 'nx':
                for x in u: lots.append((key, 'nx', [x]))
            else:
                for i in range(0, len(u), 100): lots.append((key, 'scroll', u[i:i + 100]))
        vals = []
        for key, kind, u in lots:
            vv = [(c, value(j, t - tb)) for c, j, tb in u]
            vals.append((sum(v for _, v in vv), key, kind, u, vv))
        vals.sort(key=lambda x: -x[0])
        listed.clear()
        for _, key, kind, u, vv in vals[:slots]:
            sid[0] += 1
            listed[sid[0]] = {'key': key, 'kind': kind, 'units': list(zip(vv, u))}
            ids = set(map(id, u))
            hold[key]['units'] = [x for x in hold[key]['units'] if id(x) not in ids]
        for key in [k for k, h in hold.items() if not h['units']]: del hold[key]
        for sl in list(listed): schedule(sl, t)

    def close_store(t):
        session[0] += 1
        hold = acct[role['S']]['hold']
        for L in listed.values():
            h = hold.setdefault(L['key'], {'kind': L['kind'], 'units': []})
            h['units'] += [x for _, x in L['units']]
        listed.clear()

    def run_sales(t):
        while heap and heap[0][0] <= t:
            te, ses, sl = heapq.heappop(heap)
            if ses != session[0] or sl not in listed: continue
            acc(te)
            L = listed[sl]
            n = len(L['units'])
            take = 1 if L['kind'] == 'nx' or n == 1 else 1 + int(srng.binomial(n - 1, phys['kq'][min(n, 100)]))
            for _ in range(min(take, n)):
                (c, v), _x = L['units'].pop(0)
                v = v * math.exp(drift * (te - _x[2]) / 24.0)
                acct[role['S']]['cash'] += c
                pp = min(int(te // Hseg), n_loops - 1); by_pass[pp] += v - c
                if te >= t_score:
                    st['profit'] += v - c; st['sold_value'] += v; st['sold_units'] += 1
                    st['prof_nx' if L['kind'] == 'nx' else 'prof_sc'] += v - c
            if L['units']: schedule(sl, te)
            else: del listed[sl]

    def step_swaps(t):
        """process swap starts/ends up to time t"""
        while True:
            cand = []
            if pending[0] is not None and in_down[0] is None:
                cand.append(('start', max(pending[0], last_swap[0] + cooldown)))
            if in_down[0] is not None:
                cand.append(('end', in_down[0]))
            cand = [c for c in cand if c[1] <= t]
            if not cand: return
            kind, x = min(cand, key=lambda c: c[1])
            run_sales(x); acc(x)
            if kind == 'start':
                close_store(x); in_down[0] = x + (fail_down if (fail_p > 0 and srng.random() < fail_p) else down); pending[0] = None; last_swap[0] = x
            else:
                hb = acct[role['B']]['hold']
                for key, h in acct[role['S']]['hold'].items():
                    hb.setdefault(key, {'kind': h['kind'], 'units': []})['units'] += h['units']
                acct[role['S']]['hold'] = {}
                role['B'], role['S'] = role['S'], role['B']
                if x >= t_score: st['swaps'] += 1
                in_down[0] = None
                open_store(x)
                if acct[role['B']]['cash'] <= swap_cash and pending[0] is None: pending[0] = x

    open_store(0.0)
    for (t, src, j, a) in arr:
        while len(stock_end) < min(int(t // Hseg), n_loops):
            stock_end.append(M - acct[0]['cash'] - acct[1]['cash'])
        step_swaps(t)
        run_sales(t); acc(t)
        scored = t >= t_score
        if in_down[0] is not None:
            if scored: st['lost_down'] += 1
            continue
        kind = kindv[j]
        F, p, q = Fv[j], pv[j], qv[j]
        ctx['h_nx_lag'] = P['h_nx_lag'][j]; ctx['h_sc_lag'] = P['h_sc_lag'][j]
        u = rule(kind, F, p, q, ctx)
        if u <= 0: continue
        if scored: st['offers_ok'] += 1
        if src == 'o' and a > p_avail:
            if scored: st['lost_gone'] += 1
            continue
        B = role['B']
        cash = acct[B]['cash']
        ua = min(int(u), int(cash // p))
        if ua <= 0:
            if scored: st['lost_cash_order' if src == 'o' else 'lost_cash_own'] += 1
            if src == 'o' and pending[0] is None: pending[0] = t
            continue
        acct[B]['cash'] -= ua * p
        h = acct[B]['hold'].setdefault(keyv[j], {'kind': kind, 'units': []})
        h['units'] += [(p, j, t) for _ in range(ua)]
        if scored:
            st['spend'] += ua * p; st['buys'] += 1
            st['units_nx' if kind == 'nx' else 'units_sc'] += ua
        if acct[B]['cash'] <= swap_cash and pending[0] is None: pending[0] = t
    step_swaps(T); run_sales(T); acc(T)
    hours = T - t_score
    D = hours / 24.0
    out = {k: v / D for k, v in st.items() if k not in ('broke_h', 'slot_h', 'units_h', 'stock_h')}
    out.update(broke_frac=st['broke_h'] / hours, slots_used=st['slot_h'] / hours, units_held=st['units_h'] / hours,
               stock_cost=st['stock_h'] / hours, turnover_day=st['spend'] / D / M, scored_days=D,
               profit_by_pass=(by_pass / (Hseg / 24)).round(0).tolist(), stock_at_pass_end=[round(x) for x in stock_end])
    return out
