# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""The scroller's ledger, second version. By kind of copy:
  finished (no slot left, with points):  W(E) = plain + m (g^E - 1),  m from a fair bet on a clean copy (closed form)
  slots left (with points):              today's tree (best scroll at each step)
  scrolled, nothing gained:              plain + lam4 x (scrolling the open slots, if worth it)
  clean with an unusual roll:            wearer's bid  B x (per-stat multiplier)^points, blended on scrolled items with
                                         the scroller's bid  B + theta (g^x - 1) x min(ledger M, cap x the item's typical
                                         scrolled copy's value)  [x > 0]   or   B x g_dn^x  [x < 0]
                                         by w = 0..1 from the share of the item's copies the market has scrolled
"""
import numpy as np

from ledger import C, W, family, level, steps, std

N_PARAMS = 1 + 12 + 1 + 5 + 18
DESCRIPTION = "ledger for finished copies, today's tree for open slots, two bids for clean rolls"
G_ = 1.5
_usage = {}


def ledger_W(T, st, g=G_):
    B, u0, N = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float)
    unit, c, p, a = family(T, st)
    E = steps(T, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    return E, m, G, c, W(E, u0, m, g)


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
    w = cat(lambda t: ledger_W(t, np.where(t.dom >= 0, t.dom, np.nan).astype(float))[4])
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
        ev = np.where(s & np.isfinite(w[g]))[0]                 # positions (time order) of the scrolled copies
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


def parts(T, g=G_):
    nb, ns, mainstat, val = usage(T)
    B, u0, N, L = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.L.astype(float)
    E, m, G, c, w = ledger_W(T, np.where(T.seg != 1, T.tree_stat, np.nan))
    out = {"share": ns / (nb + 10), "B": B, "W": w, "C": C(E, L, u0, m, g, G, c), "val": val}
    st1 = np.where((T.seg == 1) & (mainstat >= 0), mainstat, np.nan)
    x, m1, G1, c1, _ = ledger_W(T, st1)
    mk = ((B - u0)[:, None] + N[:, None] * c1) / (G1 ** N[:, None] - 1)
    k = np.argmin(np.where(np.isfinite(mk), mk, np.inf), 1)
    out["x"], out["M"] = x, m1 * G1[np.arange(T.n), k] ** N
    return out


def loss(T, pred, mask):
    res = np.abs(T.y - pred)[mask]
    return np.average(res, weights=T.price[mask]) + np.mean(res)


GRID = {"lam4": (0.0, 0.2, 0.5, 1.0), "s_lo": (0.02, 0.04, 0.06, 0.08), "s_hi": (0.1, 0.15, 0.2, 0.3), "theta": (0.5, 0.75, 1.0, 1.5),
        "cap": (2.0, 4.0, 8.0, 1e9), "g_dn": (1.2, 1.4, 1.6, 1.8)}


def fit(T, train):
    P = parts(T)
    ok = train & T.ok & np.isfinite(T.y)
    table = {}
    for wpn in (True, False):
        m = ok & (T.seg == 1) & (P["share"] < 0.03) & (T.weapon == wpn)
        cols = [j for j in range(16) if (T.x[m][:, j] != 0).sum() >= 25]
        table[wpn] = np.zeros(16)
        table[wpn][cols] = lad(T.x[m][:, cols], (T.y - T.b)[m])
    par = {"table": table, "lam4": 0.2, "s_lo": 0.04, "s_hi": 0.2, "theta": 1.0, "cap": 4.0, "g_dn": 1.5}
    for _ in range(2):                                    # coordinate search, twice round
        for k, mask in (("lam4", ok & (T.seg == 4)),) + tuple((k, ok & (T.seg == 1)) for k in ("s_lo", "s_hi", "theta", "cap", "g_dn")):
            par[k] = min(GRID[k], key=lambda v: loss(T, predict(T, dict(par, **{k: v}), P), mask))
    return par


def predict(T, par, P=None):
    P = parts(T) if P is None else P
    with np.errstate(all="ignore"):
        finished = np.log10(P["W"])
        nothing = np.log10(P["W"] + par["lam4"] * np.maximum(P["C"] - P["W"], 0))
        roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
        wearer = T.b + (T.x * roll).sum(1)
        w = np.clip((P["share"] - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1)
        x = np.where(np.isfinite(P["x"]), P["x"], 0)
        M = np.minimum(np.where(np.isfinite(P["M"]), P["M"], 0), par["cap"] * np.where(np.isfinite(P["val"]), P["val"], np.inf))
        up = np.log10(P["B"] + par["theta"] * (G_ ** x - 1) * M)
        scroller = np.where(x >= 0, up, T.b + x * np.log10(par["g_dn"]))
        clean = np.where(x >= 0, np.maximum(wearer, (1 - w) * wearer + w * scroller), (1 - w) * wearer + w * np.minimum(scroller, wearer))
    out = np.where(T.seg == 0, T.b, np.where(T.seg == 1, clean, np.where(T.seg == 2, finished, np.where(T.seg == 3, T.F_tree, nothing))))
    return np.where(np.isfinite(out), out, np.where(np.isfinite(T.F_tree), T.F_tree, T.b))
