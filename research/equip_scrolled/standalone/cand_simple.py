"""The ledger, simpler (2026-11-17, after FORMULA.md): one growth number, a plain fair bet, fewer tables.

  growth       g = P^(1 / 2N): a perfect copy (every slot's 60% scroll passed: 2N steps) is worth P x the ladder's unit
  ladder       G = (1 - p) + p g^steps;  m = the lowest, over the scroll kinds, of (B - plain + N c) / (G^N - 1)
               (no scroll kind makes scrolling a clean copy pay)
  finished     plain + m (g^E - 1); an item with 10 slots: today's tree.   slots left: today's tree.
  nothing gained   plain
  clean roll   x = the roll in steps (the stat the market scrolls the item in; else the stat the roll is in)
               scroller  B + (g^x - 1) m G^N   (x < 0: B g^x)
               wearer    OPT["wearer"]: "table" a multiplier per point of each stat | "q" B q^x | "head" B + smin x the
                         scroller's premium | "none" B
               price     the wearer's bid, moved to the scroller's as the scrolled share of the item's copies goes s_lo -> s_hi
  other stats' points   OPT["steps"]: "ratio" (a point of stat j = ppp_j / the main stat's mesos per step) | "log" (FORMULA.md's)
  share        OPT["share"]: "causal" (copies seen before the copy) | "item" (every copy of the item in the data: what a
               site with a long history knows)
"""
import numpy as np

import ledger
from ledger import W, level, std
import cand_ledger as c3

DESCRIPTION = "ledger, simpler: one growth number, a plain fair bet, a short wearer's rule"
OPT = {"steps": "ratio", "wearer": "none", "share": "causal", "trim": 1.05, "blend": "log", "pin": {"s_lo": 0.0}}      # the proposal
DEF = {"P": 110.0, "kw": 0.5, "s_lo": 0.02, "s_hi": 0.15, "q": 1.1, "smin": 0.0}
GRID = {"P": (40.0, 60.0, 80.0, 110.0, 150.0), "kw": (0.5, 0.74), "s_lo": (0.0, 0.02, 0.04, 0.06), "s_hi": (0.1, 0.15, 0.2, 0.3),
        "q": (1.0, 1.05, 1.1, 1.15, 1.2, 1.3, 1.5, 2.0), "smin": (0.0, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05)}
N_PARAMS = 3 + 7      # P, the weapons' plain share, the share at which the scroller's bid is full; the plain share by type
_item = {}


def steps(T, stat, unit, g):
    if OPT["steps"] == "log":
        return ledger.steps(T, stat, unit, g)
    ix = np.arange(T.n)
    si = np.where(np.isfinite(stat), stat, 0).astype(int)
    up = T.ppp[ix, si] * unit
    ratio = np.where(np.isfinite(T.ppp), T.ppp, 0) / np.where(np.isfinite(up) & (up > 0), up, np.inf)[:, None]
    ratio[ix, si] = 0
    return T.x[ix, si] / unit + (T.x * ratio).sum(1)


def ladder(T, key, st, par):
    N = T.N.astype(float)
    g = par["P"] ** (1.0 / (2.0 * np.maximum(N, 1)))
    B = 10 ** T.b
    u0 = np.where(T.weapon, par["kw"] * B, 10 ** T.u0_type)
    unit, c, p, a = c3.fam(T, key, st)
    E = steps(T, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    mk = ((B - u0)[:, None] + N[:, None] * c) / (G ** N[:, None] - 1)
    k = np.argmin(np.where(np.isfinite(mk), mk, np.inf), 1)
    return {"g": g, "u0": u0, "E": E, "m": m, "W": W(E, u0, m, g), "M": m * G[np.arange(T.n), k] ** N}


def usage(T):
    """(share, main stat) per row: causal, or the item's over every copy in the data."""
    nb, ns, mainstat, val = c3.usage(T)
    if OPT["share"] == "causal":
        return ns / (nb + 10), mainstat
    if not _item:
        tabs = {k: (T if k == T.kind else std.load(k)) for k in ("sales", "quotes")}
        cat = lambda i: np.concatenate([c3.usage(t)[i] for t in tabs.values()])
        item = np.concatenate([t.item_ix for t in tabs.values()])
        n = len(T.ITEM["id"])
        o = np.argsort(cat(0), kind="stable")      # (the item's latest copy last: its counts are the item's totals)
        for name, i in (("nb", 0), ("ns", 1), ("ms", 2)):
            a = np.full(n, 0.0 if i < 2 else -1.0)
            a[item[o]] = cat(i)[o]
            _item[name] = a
    return _item["ns"][T.item_ix] / (_item["nb"][T.item_ix] + 10), _item["ms"][T.item_ix]


def pieces(T, par):
    """What layer 2 needs: the scrolled copies' ladder, and for clean copies the roll x, the scroller's premium and
    whether the item has a scroller's bid."""
    share, mainstat = usage(T)
    s = ladder(T, "scrolled", np.where(T.seg != 1, T.tree_stat, np.nan), par)
    own = OPT["wearer"] in ("q", "head")       # (those wearer's rules need the roll in steps on every item)
    st = np.where(T.seg == 1, np.where(mainstat >= 0, mainstat, np.where((T.dom >= 0) & own, T.dom, np.nan)), np.nan).astype(float)
    c1 = ladder(T, f"clean-{OPT['share']}-{own}", st, par)
    x = np.where(np.isfinite(c1["E"]) & np.isfinite(st), c1["E"], 0.0)
    M = np.where(np.isfinite(c1["M"]), c1["M"], 0.0)
    with np.errstate(all="ignore"):
        head = (c1["g"] ** x - 1) * M
    has = (mainstat >= 0) & np.isfinite(c1["M"])
    w = np.where(has, np.clip((share - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1), 0.0)
    return {"s": s, "x": x, "head": head, "g": c1["g"], "share": share, "has": has, "w": w}


def loss(T, pred, mask):
    res = np.abs(T.y - pred)[mask]
    return np.average(res, weights=T.price[mask]) + np.mean(res)


def fit(T, train):
    ok = train & T.ok & np.isfinite(T.y)
    par = dict(DEF)
    if OPT["wearer"] == "table":
        nb, ns, mainstat, val = c3.usage(T)
        table = {}
        for wpn in (True, False):
            m = ok & (T.seg == 1) & (ns / (nb + 10) < 0.03) & (T.weapon == wpn)
            cols = [j for j in range(16) if (T.x[m][:, j] != 0).sum() >= 25]
            table[wpn] = np.zeros(16)
            table[wpn][cols] = c3.lad(T.x[m][:, cols], (T.y - T.b)[m])
            table[wpn] = np.where(np.abs(table[wpn]) >= np.log10(OPT["trim"]), table[wpn], 0.0)
        par["table"] = table
    order = [("P", 2), ("kw", 2), ("s_lo", 1), ("s_hi", 1)] + {"q": [("q", 1)], "head": [("smin", 1)]}.get(OPT["wearer"], [])
    for _ in range(2):
        for k, seg in order:
            if k in OPT.get("pin", {}):
                par[k] = OPT["pin"][k]
                continue
            par[k] = min(GRID[k], key=lambda v: loss(T, predict(T, dict(par, **{k: v})), ok & (T.seg == seg)))
    return par


def predict(T, par):
    pc = pieces(T, par)
    B, x, g = 10 ** T.b, pc["x"], pc["g"]
    with np.errstate(all="ignore"):
        finished = np.log10(pc["s"]["W"])
        nothing = T.u0_type                  # the type's plain value (weapons too: their type's measured share)
        if OPT["wearer"] == "table":
            roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
            wearer = T.b + (T.x * roll).sum(1)
        elif OPT["wearer"] == "q":
            wearer = T.b + x * np.log10(par["q"])
        elif OPT["wearer"] == "head":
            wearer = np.log10(np.maximum(B + par["smin"] * pc["head"], 0.2 * B))
        else:
            wearer = T.b.copy()
        w = np.where(pc["has"], np.clip((pc["share"] - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1), 0.0)
        scroller = np.where(x >= 0, np.log10(B + pc["head"]), T.b + x * np.log10(g))
        clean = np.where(x >= 0, np.maximum(wearer, (1 - w) * wearer + w * scroller), (1 - w) * wearer + w * np.minimum(scroller, wearer))
        if OPT.get("blend") == "share":      # the market pays the share w of the scroller's premium (the wearer's bid: B)
            clean = np.where(x >= 0, np.log10(B + w * pc["head"]), T.b + w * x * np.log10(g))
    finished = np.where(T.N >= 10, T.F_tree, finished)
    out = np.where(T.seg == 0, T.b, np.where(T.seg == 1, clean, np.where(T.seg == 2, finished, np.where(T.seg == 3, T.F_tree, nothing))))
    return np.where(np.isfinite(out), out, np.where(np.isfinite(T.F_tree), T.F_tree, T.b))
