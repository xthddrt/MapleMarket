# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""The scroller's ledger, third version. One formula per kind of copy (B clean price, N slots, E the copy's points in
Lesser steps, c / p / steps a scroll kind's price / success rate / steps):

  ladder:      G = (1 - p) + p g^steps;   m = h x min over scroll kinds of (B - plain + N c) / (G^N - 1)
               (scrolling a clean copy with one kind of scroll returns h of what is put in; g = growth per step)
  finished:    plain + m (g^E - 1)
  slots left:  today's tree (best scroll at each step)
  nothing gained: plain + lam4 x (scrolling the open slots with one kind, if worth it)
  clean roll:  wearer's bid B x (multiplier per point of each stat)^points; on items the market scrolls blended (w = 0..1
               by the scrolled share of the item's copies) with the scroller's bid:
               roll above normal: B + theta (g^x - 1) x min(m G^N, cap x the item's typical scrolled copy's value)
               roll below normal: B x g_dn^x          (x = the roll in steps of the stat the market scrolls the item in)
  plain value: weapons kw x B; other types the measured share of B by type
"""
import numpy as np

from ledger import C, W, family, level, steps, std

N_PARAMS = 3 + 9 + 1 + 5 + 18 + 2
DESCRIPTION = "ledger (closed form) for finished copies, today's tree for open slots, two bids for clean rolls"
_usage, _fam = {}, {}
DEF = {"K": 60.0, "h": 1.0, "kw": 0.74, "lam4": 0.2, "s_lo": 0.04, "s_hi": 0.2, "theta": 1.0, "cap": 4.0, "g_dn": 1.5}
GRID = {"K": (40.0, 60.0, 80.0, 110.0, 150.0, 200.0), "h": (0.8, 0.85, 0.9, 0.95, 1.0), "kw": (0.5, 0.74),
        "lam4": (0.0, 0.2, 0.5, 1.0), "s_lo": (0.02, 0.04, 0.06, 0.08), "s_hi": (0.1, 0.15, 0.2, 0.3), "theta": (0.5, 0.75, 1.0, 1.5),
        "cap": (2.0, 4.0, 8.0, 1e9), "g_dn": (1.2, 1.4, 1.6, 1.8)}


def fam(T, key, st):
    if (T.kind, key) not in _fam:
        _fam[(T.kind, key)] = family(T, st)
    return _fam[(T.kind, key)]


def ladder(T, key, st, par):
    B, N = 10 ** T.b, T.N.astype(float)
    g = par["K"] ** (1 / (2 * N))          # a perfect copy (every slot a 60% pass, 2 steps) is K rungs up, whatever the slots
    u0 = np.where(T.weapon, par["kw"] * B, 10 ** T.u0_type)
    unit, c, p, a = fam(T, key, st)
    E = steps(T, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    mk = ((B - u0)[:, None] + N[:, None] * c) / (G ** N[:, None] - 1)
    k = np.argmin(np.where(np.isfinite(mk), mk, np.inf), 1)
    m = par["h"] * m
    return {"g": g, "u0": u0, "E": E, "m": m, "G": G, "c": c, "W": W(E, u0, m, g), "M": m * G[np.arange(T.n), k] ** N}


def usage(T):
    """Per row, from the copies of its item seen BEFORE it (sales and listed): how many; how many truly scrolled (a stat
    beyond what a clean roll gives); the stat most of those were scrolled in (-1: none); the median ledger value of
    those scrolled in that stat (nan: under 3)."""
    if T.kind in _usage:
        return _usage[T.kind]
    tabs = {k: (T if k == T.kind else std.load(k)) for k in ("sales", "quotes")}
    cat = lambda f: np.concatenate([f(t) for t in tabs.values()])
    item, tm, dom, seg = cat(lambda t: t.item_ix), cat(lambda t: t.t), cat(lambda t: t.dom), cat(lambda t: t.seg)
    d = np.maximum(dom, 0)
    fin = cat(lambda t: t.final[np.arange(t.n), np.maximum(t.dom, 0)])
    p95 = cat(lambda t: t.ITEM["roll_p95"][t.item_ix, np.maximum(t.dom, 0)])
    w = cat(lambda t: ladder(t, "dom", np.where(t.dom >= 0, t.dom, np.nan).astype(float), DEF)["W"])
    scr = np.isin(seg, (2, 3)) & (dom >= 0) & (fin > p95 + 0.5)
    nb, ns, mainstat, val = np.zeros(len(item)), np.zeros(len(item)), np.full(len(item), -1.0), np.full(len(item), np.nan)
    o = np.lexsort((tm, item))
    for g in np.split(o, np.flatnonzero(np.diff(item[o])) + 1):
        t = tm[g]
        k = np.searchsorted(t, t)
        nb[g] = k
        one = np.zeros((len(g) + 1, 16))
        s = scr[g]
        one[1:][s, d[g][s]] = 1
        cum = np.cumsum(one, 0)[k]
        ns[g] = cum.sum(1)
        mainstat[g] = np.where(cum.max(1) > 0, cum.argmax(1), -1)
        ev = np.where(s & np.isfinite(w[g]))[0]
        if len(ev) >= 3:
            for j in range(len(g)):
                e = ev[ev < k[j]]
                e = e[d[g][e] == mainstat[g][j]]
                if len(e) >= 3:
                    val[g[j]] = np.median(w[g][e])
    at = 0
    for kind, t in tabs.items():
        _usage[kind] = tuple(v[at:at + t.n] for v in (nb, ns, mainstat, val))
        at += t.n
    return _usage[T.kind]


def lad(A, y):
    w = np.ones(len(y))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(y - A @ beta), 0.02))
    return beta


def loss(T, pred, mask):
    res = np.abs(T.y - pred)[mask]
    return np.average(res, weights=T.price[mask]) + np.mean(res)


def fit(T, train):
    nb, ns, mainstat, val = usage(T)
    ok = train & T.ok & np.isfinite(T.y)
    table = {}
    for wpn in (True, False):
        m = ok & (T.seg == 1) & (ns / (nb + 10) < 0.03) & (T.weapon == wpn)
        cols = [j for j in range(16) if (T.x[m][:, j] != 0).sum() >= 25]
        table[wpn] = np.zeros(16)
        table[wpn][cols] = lad(T.x[m][:, cols], (T.y - T.b)[m])
    par = dict(DEF, table=table)
    order = (("K", 2), ("h", 2), ("kw", 2), ("lam4", 4), ("s_lo", 1), ("s_hi", 1), ("theta", 1), ("cap", 1), ("g_dn", 1))
    for _ in range(2):
        for k, seg in order:
            par[k] = min(GRID[k], key=lambda v: loss(T, predict(T, dict(par, **{k: v})), ok & (T.seg == seg)))
    return par


def predict(T, par):
    nb, ns, mainstat, val = usage(T)
    share = ns / (nb + 10)
    B, L = 10 ** T.b, T.L.astype(float)
    s = ladder(T, "scrolled", np.where(T.seg != 1, T.tree_stat, np.nan), par)
    c1 = ladder(T, "clean", np.where((T.seg == 1) & (mainstat >= 0), mainstat, np.nan), par)
    with np.errstate(all="ignore"):
        finished = np.log10(s["W"])
        n4 = ladder(T, "scrolled", np.where(T.seg != 1, T.tree_stat, np.nan), dict(par, kw=0.74))     # (a used-up weapon: the types' usual share)
        nothing = np.log10(n4["W"] + par["lam4"] * np.maximum(C(n4["E"], L, n4["u0"], n4["m"], n4["g"], n4["G"], n4["c"]) - n4["W"], 0))
        roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
        wearer = T.b + (T.x * roll).sum(1)
        w = np.clip((share - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1)
        x = np.where(np.isfinite(c1["E"]), c1["E"], 0)
        M = np.minimum(np.where(np.isfinite(c1["M"]), c1["M"], 0), par["cap"] * np.where(np.isfinite(val), val, np.inf))
        scroller = np.where(x >= 0, np.log10(B + par["theta"] * (c1["g"] ** x - 1) * M), T.b + x * np.log10(par["g_dn"]))
        clean = np.where(x >= 0, np.maximum(wearer, (1 - w) * wearer + w * scroller), (1 - w) * wearer + w * np.minimum(scroller, wearer))
    out = np.where(T.seg == 0, T.b, np.where(T.seg == 1, clean, np.where(T.seg == 2, finished, np.where(T.seg == 3, T.F_tree, nothing))))
    return np.where(np.isfinite(out), out, np.where(np.isfinite(T.F_tree), T.F_tree, T.b))
