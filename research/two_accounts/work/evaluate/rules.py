"""The rules scored, each as rule(kind, F, p, q, ctx) -> units wanted (before the buyer's cash).
ctx: M (trading mesos), s (scraping PCs: 1 or 2), h_nx / h_sc (the replay's own mean hours for an NX piece / a single
scroll unit to sell), two_stores (36-slot variant). Every rule: traded set and >= 10 known sales (pool filter), cap
0.75 x fair, NX 1 unit, scrolls the whole offer."""
import sys, json, math, copy
sys.dont_write_bytecode = True
sys.path.insert(0, '/Users/sallyliu/MapleMarket')
import buy_rule  # noqa  (the live code, imported read-only; no bytecode written)
from sim import store_price

MF_LIVE = json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))   # live feed 2026-10-13 20:55


def mf_traded(phys_pooled):
    mf = copy.deepcopy(MF_LIVE)
    mf['h_piece'] = phys_pooled['h_piece']
    mf['H'] = [phys_pooled['H'][s] if s else 0.0 for s in range(0, mf['s_max'] + 1)]
    return mf


def cur(mf, M_fixed=None):
    def r(kind, F, p, q, ctx):
        M = M_fixed if M_fixed is not None else ctx['M']
        return buy_rule.units_trigger(mf, kind == 'scroll', int(q), F, p, M)
    return r


def _floor(kind, F, p, q, A, k):
    if F <= 0 or p <= 0 or p > 0.75 * F:
        return 0
    m = 0.97 * store_price(F, 0.94) - p
    if m <= 0 or m < A + k * p:
        return 0
    return 1 if kind == 'nx' else int(q)


def _h(ctx, src):
    """(h_nx, h_sc) a rule sees: 'oracle' = the replay's own segment speeds, 'lag' = the trailing-24h estimate at the
    deal's real hour (what a live PC could measure), 'pooled' = all-days traded value (no speed information)."""
    if src == 'oracle': return ctx['h_nx'], ctx['h_sc']
    if src == 'lag': return ctx['h_nx_lag'], ctx['h_sc_lag']
    return 6.93, 5.83


def p1(use_h=True):
    """Proposal 1 (shadow): k = clip(0.25 + 0.125(s-1) - 0.08 log2(M/1M) + 0.10 log2(h/6.9), .15, .5); A_NX 12k (0 with
    two stores), A_scroll 0."""
    def r(kind, F, p, q, ctx):
        h = _h(ctx, use_h)[0] if use_h else 6.9
        k = 0.25 + 0.125 * (ctx['s'] - 1) - 0.08 * math.log2(ctx['M'] / 1e6) + 0.10 * math.log2(h / 6.9)
        k = min(max(k, 0.15), 0.50)
        A = (0.0 if ctx['two_stores'] else 12000.0) if kind == 'nx' else 0.0
        return _floor(kind, F, p, q, A, k)
    return r


def p2(speed=False):
    """Proposal 2 (sim): k = 0.175 (S 1M / Mc)^0.6, S 1 / 1.72, Mc = M clipped to [250k, 3M]; A 9,000 NX / 2,000 scroll.
    36 slots: k_ref 0.115 with the 2 accounts only (spec: '(a') k about 0.115'), unchanged with the extra scraper."""
    def r(kind, F, p, q, ctx):
        S = 1.0 if ctx['s'] == 1 else 1.72
        Mc = min(max(ctx['M'], 250000.0), 3e6)
        kref = 0.115 if (ctx['two_stores'] and ctx['s'] == 1) else 0.175
        k = kref * (S * 1e6 / Mc) ** 0.6
        if speed:
            k *= (_h(ctx, speed)[0] / 6.93) ** 0.6
        A = 9000.0 if kind == 'nx' else 2000.0
        return _floor(kind, F, p, q, A, k)
    return r


def p3(fixed=False, src='oracle'):
    """Proposal 3 (bottleneck): MU = MU1 min(1, M/1M), k = max(0, k1 - 0.15 log2(M/1M)); MU1/k1 600/0.15 (2 accounts),
    500/0.25 (extra scraper); 36 slots 300/0.20 (2 accounts), 500/0.25 with scraper. A_NX = MU (H_NX + L/2), L = 3;
    A_SC = MU H_SC; H = the replay's own mean times (fixed: Tuesday 8.14 / 6.69 h)."""
    def r(kind, F, p, q, ctx):
        ex = ctx['s'] >= 2
        if ctx['two_stores']:
            MU1, k1 = (500.0, 0.25) if ex else (300.0, 0.20)
        else:
            MU1, k1 = (500.0, 0.25) if ex else (600.0, 0.15)
        MU = MU1 * min(1.0, ctx['M'] / 1e6)
        k = max(0.0, k1 - 0.15 * math.log2(ctx['M'] / 1e6))
        hn, hs = (8.14, 6.69) if fixed else _h(ctx, src)
        A = MU * (hn + 1.5) if kind == 'nx' else MU * hs
        return _floor(kind, F, p, q, A, k)
    return r


def all_rules(phys_pooled):
    mft = mf_traded(phys_pooled)
    return {
        'CUR_live(M=500k)': cur(MF_LIVE, 500000.0),
        'CUR_realM': cur(MF_LIVE),
        'CUR_realM_traded': cur(mft),
        'P1_shadow': p1('lag'),
        'P1_shadow[oracle]': p1('oracle'),
        'P1_noSpeed': p1(False),
        'P2_sim': p2(False),
        'P2_speed': p2('lag'),
        'P2_speed[oracle]': p2('oracle'),
        'P3_bottleneck': p3(False, 'lag'),
        'P3_bottleneck[oracle]': p3(False, 'oracle'),
        'P3_fixedH': p3(True),
    }
