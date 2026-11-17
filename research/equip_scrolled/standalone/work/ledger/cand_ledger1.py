# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""The scroller's ledger (closed form) with a wearer's bid for clean rolls.

Scrolled copy (slots used):   W(E) = plain + m (g^E - 1);  price = W + lam x max(C - W, 0),  C = scrolling the open slots
   m = min over scroll kinds of (B - plain + N c) / (G^N - 1),  G = (1 - p) + p g^steps      (a fair bet on a clean copy)
Clean copy with a roll:       the higher of two bids:
   wearer:   B x product over stats of (roll multiplier per point)^points                     (measured table)
   scroller: B + w x theta x (g^x - 1) x m G^N      x = the roll in steps of the stat the market scrolls the item in,
             w = 0 .. 1 by the share of the item's copies the market has scrolled (s_lo .. s_hi)
"""
import numpy as np

from ledger import C, W, family, level, steps, std

N_PARAMS = 1 + 1 + 12 + 3 + 18
DESCRIPTION = "closed-form ledger (one scroll kind, fair bet) + clean rolls: the higher of a wearer's and a scroller's bid"
G_ = 1.5
_usage = {}


def usage(T):
    """Per row of T, from the copies of its item seen BEFORE it (sales and listed): how many, how many truly scrolled
    (a stat beyond what a clean roll gives), and the stat most of those were scrolled in (-1: none)."""
    if T.kind in _usage:
        return _usage[T.kind]
    tabs = {k: (T if k == T.kind else std.load(k)) for k in ("sales", "quotes")}
    item = np.concatenate([t.item_ix for t in tabs.values()])
    tm = np.concatenate([t.t for t in tabs.values()])
    dom = np.concatenate([t.dom for t in tabs.values()])
    d = np.maximum(dom, 0)
    fin = np.concatenate([t.final[np.arange(t.n), np.maximum(t.dom, 0)] for t in tabs.values()])
    p95 = np.concatenate([t.ITEM["roll_p95"][t.item_ix, np.maximum(t.dom, 0)] for t in tabs.values()])
    seg = np.concatenate([t.seg for t in tabs.values()])
    scr = np.isin(seg, (2, 3)) & (dom >= 0) & (fin > p95 + 0.5)
    out = {}
    o = np.lexsort((tm, item))
    cut = np.flatnonzero(np.diff(item[o])) + 1
    nb, ns, mainstat, nmain = (np.zeros(len(item)) for _ in range(4))
    mainstat -= 1
    for g in np.split(o, cut):
        t = tm[g]
        k = np.searchsorted(t, t)                       # rows strictly before (same time: not before)
        nb[g] = k
        cum = np.zeros((len(g) + 1, 16))
        s = scr[g]
        cum[1:][s, d[g][s]] = 1
        cum = np.cumsum(cum, 0)[k]
        ns[g] = cum.sum(1)
        nmain[g] = cum.max(1)
        mainstat[g] = np.where(cum.max(1) > 0, cum.argmax(1), -1)
    at = 0
    for kind, t in tabs.items():
        sl = slice(at, at + t.n)
        _usage[kind] = (nb[sl], ns[sl], mainstat[sl], nmain[sl])
        at += t.n
    return _usage[T.kind]


def lad(A, y):
    w = np.ones(len(y))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(y - A @ beta), 0.02))
    return beta


def parts(T, g=G_):
    """Everything that needs no fitted number."""
    nb, ns, mainstat, nmain = usage(T)
    share = ns / (nb + 10)
    B, u0, N, L = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.L.astype(float)
    out = {"share": share, "B": B}
    # scrolled copies: the family their points are in (the tree's pick for copies without points)
    st = np.where(T.seg != 1, T.tree_stat, np.nan)
    unit, c, p, a = family(T, st)
    E = steps(T, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    w = W(E, u0, m, g)
    out["W"], out["C"] = w, C(E, L, u0, m, g, G, c)
    # clean copies: the roll as a head start in the stat the market scrolls the item in
    st1 = np.where((T.seg == 1) & (mainstat >= 0), mainstat, np.nan)
    unit, c, p, a = family(T, st1)
    x = steps(T, st1, unit, g)
    m1, G1 = level(B, u0, N, c, p, a, g)
    mk = ((B - u0)[:, None] + N[:, None] * c) / (G1 ** N[:, None] - 1)
    k = np.argmin(np.where(np.isfinite(mk), mk, np.inf), 1)
    out["head"] = (g ** x - 1) * m1 * G1[np.arange(T.n), k] ** N          # the scroller's value of the roll (nan: no stat)
    return out


def fit(T, train):
    P = parts(T)
    ok = train & T.ok & np.isfinite(T.y)
    y = T.y
    # the wearer's table: clean rolls on items the market hardly scrolls
    table = {}
    for wpn in (True, False):
        m = ok & (T.seg == 1) & (P["share"] < 0.05) & (T.weapon == wpn)
        cols = [j for j in range(16) if (T.x[m][:, j] != 0).sum() >= 25]
        table[wpn] = np.zeros(16)
        table[wpn][cols] = lad(T.x[m][:, cols], (y - T.b)[m])
    par = {"table": table, "lam": 1.0, "s_lo": 0.05, "s_hi": 0.2, "theta": 1.0}

    def loss(par, mask):
        res = np.abs(y - predict(T, par, P))[mask]
        return np.average(res, weights=T.price[mask]) + np.mean(res)
    m3 = ok & (T.seg == 3)
    par["lam"] = min((0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0), key=lambda v: loss(dict(par, lam=v), m3))
    m1 = ok & (T.seg == 1)
    best = min(((lo, hi, th) for lo in (0.03, 0.05, 0.08) for hi in (0.15, 0.2, 0.3, 0.4) for th in (0.6, 0.8, 1.0, 1.2, 1.5)),
               key=lambda v: loss(dict(par, s_lo=v[0], s_hi=v[1], theta=v[2]), m1))
    par["s_lo"], par["s_hi"], par["theta"] = best
    return par


def predict(T, par, P=None):
    P = parts(T) if P is None else P
    with np.errstate(all="ignore"):
        scrolled = np.log10(P["W"] + par["lam"] * np.maximum(P["C"] - P["W"], 0))
        roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
        wearer = T.b + (T.x * roll).sum(1)
        w = np.clip((P["share"] - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1)
        bid = P["B"] + w * par["theta"] * np.where(np.isfinite(P["head"]), P["head"], 0)
        scroller = np.log10(np.maximum(bid, 1.0))
    out = np.where(T.seg == 0, T.b, np.where(T.seg == 1, np.maximum(wearer, scroller), scrolled))
    return np.where(np.isfinite(out), out, np.where(np.isfinite(T.F_tree), T.F_tree, T.b))
