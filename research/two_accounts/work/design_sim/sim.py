"""Two-account replay simulation (design_sim). Traded set only (136 buy-list stat scrolls + tradable buy-list NX).
Deal stream: Poisson arrivals at the measured traded-deal rate per scraper count, each arrival a bootstrap draw of a
real traded deal (10-10 06:00Z .. end, >= 10 known sales), carrying its real fair path (deflated by the traded-set
group index) for its value at listing time.
Accounts: one SHOP (store open, <= SLOTS listings fixed at opening, no refill unless refill=True) and one BUYER (cash,
scrapes, buys, holds what it bought unlisted). Swap when buyer cash <= swap_cash or an unaffordable order, >= cooldown
hours after the last swap; swap downtime `down` hours (no buying, store closed). At a swap all items go to the
buyer, which opens its store with the SLOTS lots bringing the most mesos back; the old shop becomes the buyer with the
store's cash. Profit set aside: a sale returns its cost (M constant)."""
import heapq, math, os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

FEE = 0.03
def store_price(fair, loc=0.94):
    p = int(fair * loc)
    nines = len(str(p)) - 2
    if nines < 1: return max(1, p)
    step = 10 ** nines
    return (p + 1) // step * step - 1

GRID_DH = 0.5   # ratio table step (hours)
NR = 145        # 0 .. 72 h

def load_pool(t_from='2026-10-10T06:00Z', t_to=None):
    sc, nx = traded()
    d = pd.read_pickle(O + 'deals.pkl')
    d = d[d.key.isin(sc | nx) & (d.n_sales >= 10)].copy()
    d['ts'] = jd2ts(d.t.values)
    d = d[d.ts >= t_from]
    if t_to is not None: d = d[d.ts < t_to]
    d['kind'] = np.where(d.key.isin(sc), 'scroll', 'nx')
    fg = pd.read_pickle(O + 'fair_grid.pkl')
    grid, F = fg['grid'], fg['fair']
    keys = [k for k in F if k in sc | nx]
    def index_of(ks):
        L = np.vstack([F[k] - F[k][-1] for k in ks])
        with np.errstate(all='ignore'): ix = np.nanmean(L, axis=0)
        first = int(np.argmax(np.isfinite(ix))); ix[:first] = ix[first]
        return pd.Series(ix).ffill().values
    idx = {'scroll': index_of([k for k in keys if k in sc]), 'nx': index_of([k for k in keys if k in nx])}
    ratio = np.ones((len(d), NR))
    for j, r in enumerate(d.itertuples()):
        f = F[r.key]; ix = idx[r.kind]
        i0 = min(max(int(np.searchsorted(grid, r.t, side='right')) - 1, 0), len(grid) - 1)
        ii = np.minimum(i0 + np.arange(NR), len(grid) - 1)       # 30-min grid == GRID_DH
        lr = (f[ii] - f[i0]) - (ix[ii] - ix[i0])
        lr = np.where(np.isfinite(lr), lr, 0.0)
        ratio[j] = 10 ** lr
    pool = {}
    for k in ('scroll', 'nx'):
        m = (d.kind == k).values
        pool[k] = dict(F=d.fair.values[m].astype(float), p=d.price_each.values[m].astype(float),
                       q=d.qty_items.values[m].astype(int), key=d.key.values[m], ratio=ratio[m], r=d.r.values[m])
    return pool

class Phys:
    def __init__(self, h_piece, st_rate, kq):
        self.h_piece, self.st_rate, self.kq = h_piece, st_rate, kq

def simulate(pool, phys, rule, M=1e6, lam_b=(11.86, 7.69), lam_o=(0.0, 0.0), slots=18, days=16, burn=2.0, seed=0,
             swap_cash=25000, cooldown=1.0, down=0.2, refill=False, p_avail=0.89, loc=0.94, unaff_find_trigger=False,
             stack_cap=100, list_rank='proceeds'):
    """lam_b: (scroll, NX) deals/h the buyer finds itself; lam_o: (scroll, NX) deals/h found by the extra scraper (orders)."""
    T = days * 24.0
    rng = np.random.default_rng([seed, 1])
    # ---- arrivals (identical across rules for one seed)
    arr = []
    for src, lam in (('b', lam_b), ('o', lam_o)):
        for ki, kind in enumerate(('scroll', 'nx')):
            if lam[ki] <= 0: continue
            n = rng.poisson(lam[ki] * T)
            ts = np.sort(rng.random(n) * T)
            js = rng.integers(0, len(pool[kind]['F']), n)
            av = rng.random(n)
            arr += [(t, src, kind, j, a) for t, j, a in zip(ts, js, av)]
    arr.sort(key=lambda x: x[0])
    srng = np.random.default_rng([seed, 2])
    # ---- state. lots: dict key -> {'kind', 'units': [ (cost, j, t_buy) ... ]}
    acct = [{'cash': float(M), 'hold': {}}, {'cash': 0.0, 'hold': {}}]
    B, Sh = 0, 1                      # buyer index, shop index
    listed = {}                        # slot id -> {'key','kind','units':[(cost,value)], }
    store_open = [True]
    heap = []; sid = [0]; session = [0]
    st = dict(over_cost=0.0, profit=0.0, prof_nx=0.0, prof_sc=0.0, spend=0.0, units=0, buys=0, swaps=0, broke_h=0.0, lost_cash=0,
              lost_order_gone=0, lost_down=0, slot_h=0.0, sold_value=0.0, buys_nx=0, buys_sc=0, tied=0.0, cash_b=0.0)
    last_t = [0.0]; last_swap = [-1e9]; pending = [None]; in_down = [None]
    def acc(t):
        if t > last_t[0]:
            dt = t - last_t[0]
            if last_t[0] >= burn * 24:
                st['slot_h'] += len(listed) * dt
                if acct[B]['cash'] < 25000: st['broke_h'] += dt
                st['cash_b'] += acct[B]['cash'] * dt
                st['over_cost'] += (M - acct[0]['cash'] - acct[1]['cash'] - sum(c for L in listed.values() for (c, _v), _x in L['units'])) * dt
            last_t[0] = t
    def value_at(j, kind, t_buy, t_list):
        i = min(int((t_list - t_buy) / GRID_DH), NR - 1)
        return (1 - FEE) * store_price(pool[kind]['F'][j] * pool[kind]['ratio'][j][i], loc)
    def schedule(s, t):
        L = listed[s]
        if L['kind'] == 'nx':
            heapq.heappush(heap, (t + srng.exponential(phys.h_piece), session[0], s))
        else:
            heapq.heappush(heap, (t + srng.exponential(1 / phys.st_rate), session[0], s))
    def open_store(t):
        session[0] += 1
        hold = acct[Sh]['hold']
        lots = []
        for key, h in hold.items():
            u = h['units']
            # inventory slots of up to stack_cap units (scrolls); NX: one per unit
            if h['kind'] == 'nx':
                for x in u: lots.append((key, 'nx', [x]))
            else:
                for i in range(0, len(u), 100): lots.append((key, 'scroll', u[i:i + 100]))
        vals = []
        for key, kind, u in lots:
            vv = [(c, value_at(j, kind, tb, t)) for c, j, tb in u]
            if list_rank == 'proceeds': sc_ = sum(v for _, v in vv)
            elif list_rank == 'profit': sc_ = sum(v - c for c, v in vv)
            else:   # profit per expected slot-hour
                n_ = len(vv); hrs = phys.h_piece if kind == 'nx' else 24.0 * n_ / (phys.st_rate * 24 * (1 + (n_ - 1) * phys.kq[min(n_, 100)]))
                sc_ = sum(v - c for c, v in vv) / hrs
            vals.append((sc_, key, kind, u, vv))
        vals.sort(key=lambda x: -x[0])
        listed.clear()
        for proceeds, key, kind, u, vv in vals[:slots]:
            sid[0] += 1
            listed[sid[0]] = {'key': key, 'kind': kind, 'units': list(zip(vv, u))}
            for x in u: hold[key]['units'].remove(x)
        for key in [k for k, h in hold.items() if not h['units']]: del hold[key]
        for s in list(listed): schedule(s, t)
        store_open[0] = True
    def close_store(t):
        session[0] += 1
        hold = acct[Sh]['hold']
        for s, L in listed.items():
            h = hold.setdefault(L['key'], {'kind': L['kind'], 'units': []})
            h['units'] += [x for _, x in L['units']]
        listed.clear(); store_open[0] = False
    def refill_one(t):
        hold = acct[Sh]['hold']
        if not hold: return
        best = None
        for key, h in hold.items():
            u = h['units'][:1] if h['kind'] == 'nx' else h['units'][:100]
            v = sum(value_at(j, h['kind'], tb, t) for c, j, tb in u)
            if best is None or v > best[0]: best = (v, key, h['kind'], u)
        v, key, kind, u = best
        sid[0] += 1
        listed[sid[0]] = {'key': key, 'kind': kind, 'units': [((c, value_at(j, kind, tb, t)), (c, j, tb)) for c, j, tb in u]}
        for x in u: hold[key]['units'].remove(x)
        if not hold[key]['units']: del hold[key]
        schedule(sid[0], t)
    def run_sales(t):
        while heap and heap[0][0] <= t:
            te, ses, s = heapq.heappop(heap)
            if ses != session[0] or s not in listed: continue
            acc(te)
            L = listed[s]
            n = len(L['units'])
            take = 1 if L['kind'] == 'nx' or n == 1 else 1 + int(srng.binomial(n - 1, phys.kq[min(n, 100)]))
            for _ in range(min(take, n)):
                (c, v), _x = L['units'].pop(0)
                acct[Sh]['cash'] += c
                if te >= burn * 24:
                    st['profit'] += v - c; st['sold_value'] += v
                    if L['kind'] == 'nx': st['prof_nx'] += v - c
                    else: st['prof_sc'] += v - c
            if L['units']: schedule(s, te)
            else:
                del listed[s]
                if refill: refill_one(te)
    def try_swap(t):
        nonlocal B, Sh
        if pending[0] is None or in_down[0] is not None: return
        ts_ = max(pending[0], last_swap[0] + cooldown)
        if ts_ <= t:
            run_sales(ts_); acc(ts_)
            close_store(ts_)
            in_down[0] = ts_ + down
            pending[0] = None
            last_swap[0] = ts_
    def finish_swap(t):
        nonlocal B, Sh
        if in_down[0] is not None and in_down[0] <= t:
            te = in_down[0]; acc(te)
            # items: shop -> buyer; roles swap
            hb = acct[B]['hold']
            for key, h in acct[Sh]['hold'].items():
                hb.setdefault(key, {'kind': h['kind'], 'units': []})['units'] += h['units']
            acct[Sh]['hold'] = {}
            B, Sh = Sh, B
            if te >= burn * 24: st['swaps'] += 1
            in_down[0] = None
            open_store(te)
            if acct[B]['cash'] <= swap_cash and pending[0] is None: pending[0] = te
    open_store(0.0)
    for (t, src, kind, j, a) in arr:
        # advance: sales, swaps
        while True:
            nxt = []
            if pending[0] is not None and in_down[0] is None: nxt.append(max(pending[0], last_swap[0] + cooldown))
            if in_down[0] is not None: nxt.append(in_down[0])
            nxt = [x for x in nxt if x <= t]
            if not nxt: break
            x = min(nxt); run_sales(x); acc(x); try_swap(x); finish_swap(x)
        run_sales(t); acc(t)
        if t >= T: break
        if in_down[0] is not None:
            if t >= burn * 24: st['lost_down'] += 1
            continue
        P = pool[kind]
        F, p, q = P['F'][j], P['p'][j], P['q'][j]
        u = rule(kind, F, p, q)
        if u <= 0: continue
        if src == 'o' and a > p_avail:
            if t >= burn * 24: st['lost_order_gone'] += 1
            continue
        cash = acct[B]['cash']
        ua = min(u, int(cash // p))
        if ua <= 0:
            if t >= burn * 24: st['lost_cash'] += 1
            if (src == 'o' or unaff_find_trigger) and pending[0] is None: pending[0] = t
            continue
        acct[B]['cash'] -= ua * p
        h = acct[B]['hold'].setdefault(P['key'][j], {'kind': kind, 'units': []})
        h['units'] += [(p, j, t)] * ua
        if t >= burn * 24:
            st['spend'] += ua * p; st['units'] += ua; st['buys'] += 1
            st['buys_nx' if kind == 'nx' else 'buys_sc'] += 1
        if acct[B]['cash'] <= swap_cash and pending[0] is None: pending[0] = t
    acc(T)
    D = days - burn
    return {k: (v / D if k not in ('broke_h', 'slot_h', 'cash_b', 'over_cost') else v / (D * 24)) for k, v in st.items()} | {
        'slot_util': st['slot_h'] / (D * 24) / slots}

# ------------------------------------------------------------------ rules
def rule_disc(c_sc, c_nx):
    def r(kind, F, p, q):
        if kind == 'nx': return 1 if p <= c_nx * F else 0
        return int(q) if p <= c_sc * F else 0
    return r

def rule_floor(k, A_nx, A_sc, cap=0.75, loc=0.94):
    """buy iff m >= A_kind + k p, m = 0.97 store_price(F) - p; and p <= cap F"""
    def r(kind, F, p, q):
        if p > cap * F: return 0
        m = (1 - FEE) * store_price(F, loc) - p
        A = A_nx if kind == 'nx' else A_sc
        if m < A + k * p: return 0
        return 1 if kind == 'nx' else int(q)
    return r

def rule_current(M, h_piece, H, theta=dict(mu_hi=2114.0, M_half=964622.0, nu_ref=0.0295, alpha=0.609), D=1.0, cap=0.75, loc=0.94):
    Mc = min(max(M, 1.0), 3e6)
    mu = theta['mu_hi'] * Mc / (Mc + theta['M_half']); nu = theta['nu_ref'] * (1e6 / Mc) ** theta['alpha']
    def r(kind, F, p, q):
        if p > cap * F: return 0
        m = (1 - FEE) * store_price(F, loc) - p
        if m <= 0: return 0
        if kind == 'nx': return 1 if m >= (mu + nu * p) * (D + h_piece) else 0
        v = m - mu * (H[4] - H[3]) - nu * p * (D + H[4])
        return int(q) if v > 0 else 0
    return r
