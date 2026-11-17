"""Round two of the equipment fair price (owner, 2026-11-16 night: "run the second round on slots-left copies and
unpriced items"), on top of cells.py's combination (round one: identical earlier sales and live asks first, the capped
ladder moved by the nearest match for the gaps, never above a strictly better live copy).

  1. scrolled copies with slots left
     a. the local tree (the owner's arbitrage idea used directly): one scroll ahead from REAL prices,
            value = max( as it is,  best scroll kind of  d x [p x price(success cell) + (1-p) x price(failure cell)] - the scroll's fair price )
        a cell's price = its earlier identical sales and live asks (as cells.py), else the formula there; "as it is" =
        the same stats with no slot left. And the same relation backwards as a ceiling: a copy can't be worth more
        than what makes scrolling its parent cell (one slot more, priced by the lookup) a fair bet.
     b. the per-item fitted tree (tree.py) for the slots-left gaps
     c. why identical slots-left copies sell 28% apart (printed: who, when, against the live asks)
     d. one margin number d on the bet
  2. sales with no price at all (no clean price for the item yet): fallback clean prices, simplest first:
     1-2 earlier clean normal sales; the lowest 10% of the item's live clean normal asks; the exported fair line;
     similar items' clean price (same type, required level within 10) moved by how the item's other sales sold.
  3. why clean normal copies lean high (sold above the price, price-weighted).

Every choice is checked as in round one (report.check): held-out items, and picked on the earlier half of the sales
-> scored on the later half. A change is kept only when it holds in both.

Kept (2026-11-16, 28,225 sales; README.md has every number):
  * the strictly-better-copy ceiling lowers the gap price only, never a price real identical sales or asks give
    (CEILING "gap"): 21.2% -> 20.5%
  * a clean price from any earlier clean normal sale, 1 or 2 too (KEEP2): 93% -> 97% of the mesos priced; what it
    adds misses by 37% (low confidence)
  * a scrolled copy with a slot left, as the gap price (KEEP1): half [the formula counting the copy as it is plus half
    of what it could still become, moved by the nearest match] + half [tree.py's per-item fitted tree]: 44% -> 41%
Lost: the local tree (1a) and its ceiling, a margin on the bet, the comparables used differently for slots-left
copies, the fair line / similar items / the nearest sales as they are as fallbacks.

    python research/equip_scrolled/round2.py data.pkl [central/central.db]     # round one's printout, then round two (~20 min)
    python research/equip_scrolled/round2.py                                   # the self-check alone
"""
import collections
import math
import os
import sqlite3
import statistics
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cells  # noqa: E402
import ov  # noqa: E402
import ov2  # noqa: E402
import report  # noqa: E402
from build import ARMOR_PREFIX, ROOT, load_scrolls  # noqa: E402
from report import FORMULA, check, mix, wm  # noqa: E402

pct = ov.pct
H = cells.H


def tables(D, kinds):
    """What round two needs on top of cells.Data: each cell's index by its stats and slots, each cell's sales in time
    order, and the scroll kinds of each equipment type {type: [(scroll id, success rate, {stat: gain}, share of the
    failures the copy survives)]}."""
    D.cell_of = {item: {(tuple(sorted(f.items())), L): c for c, (f, L) in enumerate(cs)} for item, cs in D.finals.items()}
    by = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        by[(D.rows[i]["item"], D.rows[i]["cell"])].append(i)
    D.cell_sales = {k: (D.t[np.array(g)], D.y[np.array(g)]) for k, g in by.items()}
    D.kinds = kinds
    if not hasattr(D, "aw"):
        D.aw = 2.0


def scroll_kinds(db, types):
    scrolls = load_scrolls(db)
    out = {}
    for typ in types:
        pre = ARMOR_PREFIX.get(typ, typ.lower())
        out[typ] = [(sid, p, gains, 0.5 if tier == "Chaos" else 1.0) for fam, sid, tier, p, gains in scrolls
                    if fam.startswith(pre + " ") and gains]
    return out


def look(D, i, cell, live):
    """(log10 price, weight) of a cell of sale i's item when the sale was seen: the median of the cell's earlier sales
    (each weighs 1) and the 10th percentile of its live asks (weighs D.aw), as cells.py; (nan, 0) with neither."""
    num = den = 0.0
    g = D.cell_sales.get((D.rows[i]["item"], cell)) if cell is not None else None
    if g is not None:
        n = int(np.searchsorted(g[0], D.t[i]))            # (strictly earlier)
        if n:
            num, den = n * float(np.median(g[1][:n])), float(n)
    P, _, C = live
    a = P[C == cell] if cell is not None else P[:0]
    if len(a):
        num, den = num + D.aw * float(np.percentile(a, 10)), den + D.aw
    return (num / den, den) if den else (math.nan, 0.0)


def moved(final, gains, sign=1):
    out = dict(final)
    for s, g in gains.items():
        out[s] = out.get(s, 0) + sign * g
    return out


class Local:
    """The local tree's nodes for the sales idx (copies with a slot left): per sale, the price of "as it is" (the same
    stats, no slot left), of the failure cell (the same stats, one slot fewer) and, per scroll kind with a fair price,
    of the success cell: each from the lookup (None without one) and from the formula."""

    def __init__(self, D, idx, **formula):
        self.D, self.idx = D, list(idx)
        synth, self.nodes = [], []
        for i in self.idx:
            r = D.rows[i]
            live, cells_ = D.live(i), D.cell_of[r["item"]]

            def node(final, L):
                synth.append(dict(r, final=final, L=L, k=None))
                return [look(D, i, cells_.get((tuple(sorted(final.items())), L)), live)[0], len(synth) - 1]
            asis, fail = node(r["final"], 0), node(r["final"], r["L"] - 1)
            kinds = [(p, surv, r["scroll"][sid], node(moved(r["final"], gains), r["L"] - 1))
                     for sid, p, gains, surv in D.kinds.get(r["type"], ()) if r["scroll"].get(sid)]
            self.nodes.append((asis, fail, kinds))
        self.F = ov2.Pairs2(D.d, synth, **formula).value() if synth else np.zeros(0)

    def value(self, d=1.0, market=True, shift=None, floor=True, real_only=False):
        """log10 value per sale of D (nan elsewhere). market False: every node from the formula (the formula's own
        tree, one scroll ahead: a consistency check). shift: log10 added to every formula price of a sale's nodes (the
        sale's nearest-match move). floor False: without "as it is" (the bet alone). real_only: only scroll kinds
        whose success and failure cells both have a real price (no formula anywhere)."""
        out = np.full(self.D.n, np.nan)
        for n, (i, (asis, fail, kinds)) in enumerate(zip(self.idx, self.nodes)):
            sh = 0.0 if shift is None or not np.isfinite(shift[i]) else shift[i]

            def price(nd):
                v = nd[0] if market and np.isfinite(nd[0]) else math.nan if real_only else self.F[nd[1]] + sh
                return 10 ** v if np.isfinite(v) else math.nan
            a, f = price(asis), price(fail)
            best = a if floor and np.isfinite(a) else 0.0
            for p, surv, cost, succ in kinds:
                s = price(succ)
                if np.isfinite(s) and (np.isfinite(f) or (p == 1.0 and not real_only)):
                    best = max(best, d * (p * s + (1 - p) * surv * (f if np.isfinite(f) else 0.0)) - cost)
            if best > 0:
                out[i] = math.log10(best)
        return out

    def asis(self):
        """Per sale of D: the formula's log10 value of the copy as it is (the same stats, no slot left)."""
        out = np.full(self.D.n, np.nan)
        for i, (asis, _, _) in zip(self.idx, self.nodes):
            out[i] = self.F[asis[1]]
        return out

    def known(self):
        """Per sale of D: how many of its nodes have a real price (the lookup's)."""
        out = np.zeros(self.D.n, int)
        for i, (asis, fail, kinds) in zip(self.idx, self.nodes):
            out[i] = sum(np.isfinite(x[0]) for x in [asis, fail] + [k[3] for k in kinds])
        return out


def ceiling(D, idx, **formula):
    """The local tree backwards, as a ceiling per sale (log10; inf without one): where the parent cell (one slot more)
    has a lookup price, scrolling it must not be free money:
        as the success cell of a scroll kind:  value <= (parent + scroll - (1-p) x surv x failure cell) / p
        as the failure cell:                   value <= (parent + scroll - p x success cell) / ((1-p) x surv)
    the sibling cell from the lookup, else the formula. The lowest over the scroll kinds."""
    synth, cand = [], []
    for i in idx:
        r = D.rows[i]
        if r["L"] >= r["N"]:
            continue
        live, cells_ = D.live(i), D.cell_of[r["item"]]

        def lk(final, L):
            return look(D, i, cells_.get((tuple(sorted(final.items())), L)), live)[0]

        def sib(final, L):
            synth.append(dict(r, final=final, L=L, k=None))
            return lk(final, L), len(synth) - 1
        up = lk(r["final"], r["L"] + 1)                    # the parent this copy is the failure of
        for sid, p, gains, surv in D.kinds.get(r["type"], ()):
            cost = r["scroll"].get(sid)
            if not cost:
                continue
            if np.isfinite(up) and p < 1:
                cand.append((i, 10 ** up, cost, p, (1 - p) * surv, sib(moved(r["final"], gains), r["L"])))
            before = moved(r["final"], gains, -1)
            if min(before.values(), default=0) < 0:
                continue
            par = lk(before, r["L"] + 1)                   # the parent this copy is the success of
            if np.isfinite(par):
                cand.append((i, 10 ** par, cost, (1 - p) * surv, p, sib(before, r["L"])))
    F = ov2.Pairs2(D.d, synth, **formula).value() if synth else np.zeros(0)
    out = np.full(D.n, np.inf)
    for i, parent, cost, w_sib, w_me, (lv, j) in cand:
        v = lv if np.isfinite(lv) else F[j]
        if np.isfinite(v) and w_me > 0:
            bound = (parent + cost - w_sib * 10 ** v) / w_me
            if bound > 0:
                out[i] = min(out[i], math.log10(bound))
    return out


def nearest(D, F):
    """Round one's gap price: F moved half-way by the 3 nearest earlier sales of the item (by stats, within 0.5)."""
    v = report.near_sales(D, F, 3, "stats", max_d=0.5)
    return np.where(np.isfinite(v), F + 0.5 * (v - F), F)


CEILING = "gap"    # round one's strictly-better-copy ceiling: "all" on the final price (round one), "gap" on the gap
#                    price only, before it is mixed with the identical sales and asks (kept in round two: better_copy())


def combo(D, G, extra=(), parts=None, gw=0.5, ceiling=None):
    """The combination with the gap price G: the identical earlier sales and live asks (parts), G beside them
    weighing gw, G alone where there are none; extra: more comparables [(log10 prices, weights)]."""
    parts = [(D.S, D.ns), (D.A, D.aw)] if parts is None else parts
    if (ceiling or CEILING) == "gap":
        G = np.minimum(G, D.cap)
        return mix(D, parts + [(G, gw)] + list(extra), G)
    return np.minimum(mix(D, parts + [(G, gw)] + list(extra), G), D.cap)


# ---- 1. scrolled copies with slots left -------------------------------------------------------------------------
def spread(D):
    """1c: why identical slots-left copies sell far apart."""
    print("\n== 1c. identical copies that sold apart: the spread inside a cell (sales against their cell's other sales)")
    S2, n2 = D.sales_comp(seller=False, serial=False)
    res = D.y - S2
    has = np.isfinite(res)
    rows = D.rows
    fs = np.array([r.get("first_sight", False) for r in rows])
    L = np.array([r["L"] for r in rows])
    fails = np.array([ov2.failed_slots(D.d, r) for r in rows])
    for s, name in enumerate(D.segs):
        m = has & (D.seg == s)
        if m.sum() < 5:
            continue
        a = np.abs(res[m])
        print(f"  {name:30s} {m.sum():5d} sales with another seller's earlier identical sale: miss {D.score(S2, m)[1]:5.1f}%, each sale equal "
              f"{pct(a.mean()):5.1f}%, median {pct(np.median(a)):5.1f}%, 90th percentile {pct(np.percentile(a, 90)):6.1f}%; "
              f"within 5%: {np.mean(a < math.log10(1.05)):.0%}, over 2x apart: {np.mean(a > math.log10(2)):.0%}")
    m3 = has & (D.seg == 3)
    print("  the slots-left copies, split:")
    for label, g in (("seen sold at the shop's first visit", fs), ("seen listed first, then sold", ~fs),
                     ("no failed slot", fails == 0), ("a failed slot", fails > 0), ("1 slot left", L == 1), ("2+ slots left", L >= 2),
                     ("under 1M", D.y < 6), ("1M and over", D.y >= 6)):
        mm = m3 & g
        if mm.sum() >= 5:
            print("  " + D.line(f"  {label} ({mm.sum()})", S2, mm))
    a10, na = D.ask_comp(10)
    a0, _ = D.ask_comp(0)
    for s in (2, 3):
        m = (D.seg == s) & np.isfinite(a10)
        print(f"  {D.segs[s]}: sold against their identical live asks ({m.sum()} sales): against the lowest ask "
              f"{pct(np.median((D.y - a0)[m])):+.1f}% (median), against the 10th percentile {pct(np.median((D.y - a10)[m])):+.1f}%; "
              f"sold under the lowest ask: {np.mean((D.y - a0)[m] < -1e-9):.0%}, under half of it: {np.mean((D.y - a0)[m] < -math.log10(2)):.0%}")
    # how far the cell's live asks themselves are apart (highest / lowest), and how a cell's sales move in time
    for s in (2, 3):
        sp = []
        for i in np.where(D.seg == s)[0]:
            p = D.ak[i][0]
            if len(p) >= 2:
                sp.append(p.max() - p.min())
        if sp:
            print(f"  {D.segs[s]}: the identical live asks of one cell, highest / lowest: median x{10 ** np.median(sp):.2f}, "
                  f"a quarter over x{10 ** np.percentile(sp, 75):.2f} ({len(sp)} sales with 2+ live asks)")
    worst = np.argsort(-(D.w * np.where(m3, np.abs(res), 0)))[:8]
    print("  the slots-left sales that weigh most in that miss (sold; the other sellers' earlier identical sales' median; how many):")
    for i in worst:
        r = rows[i]
        print(f"    {r['name'][:28]:28s} {dict(r['final'])} left {r['L']}/{r['N']}: sold {r['price']:>12,} vs {10 ** S2[i]:>12,.0f} ({n2[i]} earlier), "
              f"{'first sight' if fs[i] else 'seen listed'}")


def slots_left(D):
    print("\n== 1. scrolled copies with slots left")
    rows = D.rows
    part = np.array([0 < r["L"] < r["N"] for r in rows])
    seg3 = D.seg == 3
    fin1 = combo(D, D.G)
    print(f"  scrolled copies with a slot left: {part.sum()} sales ({seg3.sum()} with points: {D.w[seg3].sum() / D.w.sum():.1%} of the mesos)")
    print("  " + D.line("round one's final, slots left with points", np.minimum(D.P3, D.cap), seg3))
    print("  " + D.line("the same with the better-copy ceiling on the gap price only (the base below)", fin1, seg3))
    T = Local(D, np.where(part)[0], **FORMULA)
    move = D.G - D.F1
    V = {"the formula (capped ladder)": D.F1, "round one's gap price (formula, nearest match)": D.G,
         "local tree, formula prices only (check)": T.value(market=False),
         "local tree, real prices where known": T.value(),
         "local tree, real prices, the formula moved by the nearest match": T.value(shift=move)}
    for dd in (0.97, 0.94, 0.9, 0.85, 0.8):
        V[f"local tree, moved, margin d {dd:g}"] = T.value(d=dd, shift=move)
    known = T.known()
    gap = ~np.isfinite(D.S) & ~np.isfinite(D.A)
    print(f"  a real price for one or more of the copy's next cells: {(seg3 & (known > 0)).sum()} of {seg3.sum()} "
          f"({D.w[seg3 & (known > 0)].sum() / D.w[seg3].sum():.0%} of their mesos); in the gaps {(seg3 & gap & (known > 0)).sum()} of {(seg3 & gap).sum()}")
    cons = np.isfinite(V["local tree, formula prices only (check)"]) & np.isfinite(D.F1) & part
    dif = (V["local tree, formula prices only (check)"] - D.F1)[cons]
    print(f"  check: one scroll ahead on the formula's own prices against the formula: median {pct(np.median(dif)):+.1f}%, "
          f"within 10% on {np.mean(np.abs(dif) < math.log10(1.1)):.0%} of {cons.sum()} copies (the formula keeps one scroll kind to the end; "
          "one scroll ahead may switch kind, so it can sit above)")
    cols = (("slots left, points", seg3), ("...with a real next price", seg3 & (known > 0)), ("...in the gaps", seg3 & gap),
            ("...gaps, real next price", seg3 & gap & (known > 0)))
    print(f"  alone, price-weighted miss / each sale equal / lean:{'':10s}" + "".join(f"{n:>30s}" for n, _ in cols))
    for k, v in V.items():
        print(f"    {k:62s}" + "".join(f"{D.score(v, m)[1]:10.1f}% {D.score(v, m)[2]:6.0f}% {D.score(v, m)[3]:+7.0f}%" for _, m in cols))
    D.LT = V
    real = T.value(floor=False, real_only=True)
    m = part & np.isfinite(real)
    if m.sum() >= 5:
        r_ = (D.y - real)[m]
        print(f"  the bet from real prices only (success and failure cells both sold or listed before; no formula): {m.sum()} copies with a slot left; "
              f"they sold at x{10 ** np.median(r_):.2f} of the bet's value (median; a quarter under x{10 ** np.percentile(r_, 25):.2f}, a quarter over "
              f"x{10 ** np.percentile(r_, 75):.2f}); sold under it: {np.mean(r_ < 0):.0%}")
        for label, g in (("with points", seg3), ("without points", D.seg == 4)):
            if (m & g).sum() >= 5:
                print(f"    {label}: {(m & g).sum()} copies, sold at x{10 ** np.median((D.y - real)[m & g]):.2f} of the bet's value (median)")
    check(D, "the local tree alone, slots left with points", V, seg3)
    check(D, "the local tree alone, slots left with points, in the gaps", V, seg3 & gap)
    # 1b and the combination
    print("  inside the combination (identical sales and asks first), slots left with points; overall in brackets:")
    lt = V["local tree, real prices, the formula moved by the nearest match"]
    lt_d = V["local tree, moved, margin d 0.9"]
    use = lambda v: np.where(seg3 & np.isfinite(v), v, D.G)
    C = {"round one (formula, nearest match)": fin1,
         "1a. local tree as the gap price": combo(D, use(lt)),
         "1a. local tree, d 0.9, as the gap price": combo(D, use(lt_d)),
         "1a. local tree only where a next cell has a real price": combo(D, np.where(known > 0, use(lt), D.G)),
         "1b. fitted tree (tree.py, per item) as the gap price": combo(D, use(D.T)),
         "1b. fitted tree and round one's gap price, half each": combo(D, np.where(seg3 & np.isfinite(D.T), (D.T + D.G) / 2, D.G)),
         "1a. local tree and round one's gap price, half each": combo(D, np.where(seg3 & np.isfinite(lt), (lt + D.G) / 2, D.G))}
    for c in (1, 2, 4):
        C[f"1a. local tree also beside the comparables, weight {c}"] = combo(D, D.G, [(np.where(seg3, lt, np.nan), c)])
    # 1c's simple fixes: the comparables used differently for this segment
    A0 = D.ask_comp(0)[0]
    for name, kw in (("1c. slots left: asks' weight 0 (sales only)", {"parts": [(D.S, D.ns)]}),
                     ("1c. slots left: the lowest ask instead of the 10th percentile", {"parts": [(D.S, D.ns), (A0, D.aw)]}),
                     ("1c. slots left: the gap price weighs 2 beside the comparables", {"gw": 2}),
                     ("1c. slots left: the gap price weighs 4 beside the comparables", {"gw": 4}),
                     ("1c. slots left: the last 3 identical sales only", {"parts": [(D.sales_comp(last=3)[0], np.minimum(D.ns, 3)), (D.A, D.aw)]})):
        C[name] = np.where(seg3, combo(D, D.G, **kw), fin1)
    # 1d the other way: buyers pay for the copy as it is plus only a part lam of what it could still become
    asis = T.asis()
    both = part & np.isfinite(asis) & np.isfinite(D.F1)
    for lam in (0.0, 0.25, 0.5, 0.75):
        Fl = D.F1.copy()
        Fl[both] = np.log10(10 ** asis[both] + lam * np.maximum(10 ** D.F1[both] - 10 ** asis[both], 0))
        Gl = np.where(part, nearest(D, Fl), D.G)
        V[f"as it is + {lam:g} of the rest (formula)"] = Fl
        C[f"1d. as it is + {lam:g} of what it could become, nearest match"] = combo(D, Gl)
        C[f"1d. as it is + {lam:g}, and the fitted tree, half each"] = combo(D, np.where(seg3 & np.isfinite(D.T), (D.T + Gl) / 2, Gl))
    print("  the formula with only a part of what the copy could still become, alone (slots left with points): "
          + ", ".join(f"{lam:g}: {D.score(V[f'as it is + {lam:g} of the rest (formula)'], seg3)[1]:.1f}% (lean {D.score(V[f'as it is + {lam:g} of the rest (formula)'], seg3)[3]:+.0f}%)"
                      for lam in (0.0, 0.25, 0.5, 0.75)) + f", 1 (the formula): {D.score(D.F1, seg3)[1]:.1f}% (lean {D.score(D.F1, seg3)[3]:+.0f}%)")
    for k, v in C.items():
        print("  " + D.line(f"  {k}", v, seg3) + f"   [{D.score(v)[1]:.1f}%; slots left, no points {D.score(v, (D.seg == 4) & part)[1]:.1f}%]")
    ok = seg3 & np.isfinite(D.F0)
    D.best1 = check(D, "the slots-left price in the combination", C, ok)
    check(D, "the same, in the gaps only", C, ok & gap)
    check(D, "the same, every scrolled copy with a slot left (with or without points)", C, part & np.isfinite(D.F0))
    kept = {k: C[k] for k in ("round one (formula, nearest match)", "1b. fitted tree and round one's gap price, half each", KEEP1)}
    check(D, "round one / the fitted tree's half / the kept price, slots left with points", kept, ok)
    late = D.t >= np.median(D.t[ok])
    for k, v in kept.items():
        print("  " + D.line(f"  the later half of them: {k}", v, ok & late))
    D.C1 = C
    # the ceiling from the parent cell
    print("  the local tree backwards: a ceiling from the parent cell's real price")
    sc = np.where(np.array([r["L"] < r["N"] for r in rows]))[0]
    cap = ceiling(D, sc, **FORMULA)
    hit = np.isfinite(cap)
    above = hit & (D.y > cap)
    low = hit & (fin1 > cap)
    print(f"    a ceiling exists for {hit.sum()} scrolled sales ({D.w[hit].sum() / D.w.sum():.1%} of the mesos); sold above it anyway: "
          f"{above.sum()} ({above.sum() / max(hit.sum(), 1):.0%}); round one's price is above it for {low.sum()}")
    capped = np.minimum(fin1, cap)
    if low.any():
        print("  " + D.line("  on the lowered prices: before", fin1, low))
        print("  " + D.line("  on the lowered prices: after", capped, low))
    print("  " + D.line("  overall with the ceiling", capped) + f"   (without: {D.score(fin1)[1]:.1f}%)")
    check(D, "the parent-cell ceiling", {"without": fin1, "with": capped}, hit)
    D.ceil = cap


# ---- 2. sales with no price ---------------------------------------------------------------------------------------
def near_raw(D, idx, K=3, max_d=0.5):
    """For the sales idx: the median sold price of the K nearest earlier sales of the same item (by stats and slots,
    each stat over its spread in the item, no further than max_d), as they are: no clean price, no formula."""
    out = np.full(D.n, np.nan)
    cell = np.array([r["cell"] for r in D.rows])
    by = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        by[D.items[i]].append(i)
    for i in idx:
        g = np.array(by[D.items[i]])
        e = g[D.t[g] < D.t[i]]
        if not len(e):
            continue
        V = D.vec[D.items[i]]
        dist = (np.abs(V[cell[e]] - V[cell[i]]) / np.maximum(V.max(0) - V.min(0), 1)).sum(1)
        o = np.lexsort((-np.arange(len(e)), dist))[:K]
        o = o[dist[o] <= max_d]
        if len(o):
            out[i] = np.median(D.y[e[o]])
    return out


def no_price(D, level):
    """Fallback clean prices where ov.base_price has none. level {item: required level}."""
    print("\n== 2. sales with no price: a clean price for items that have none yet")
    rows, n = D.rows, D.n
    fin1 = combo(D, D.G)
    base = np.array([ov.base_price(r) for r in rows])
    nob, un = ~np.isfinite(base), ~np.isfinite(fin1)
    print(f"  no clean price (fewer than 3 earlier clean normal sales and fewer than 3 live clean normal asks): {nob.sum()} sales, "
          f"{D.w[nob].sum() / D.w.sum():.1%} of the mesos; of those priced anyway by identical sales or asks: {(nob & ~un).sum()} "
          f"({D.w[nob & ~un].sum() / D.w.sum():.1%}); with no price at all: {un.sum()} sales, {D.w[un].sum() / D.w.sum():.1%}: "
          + ", ".join(f"{nm} {(un & (D.seg == s)).sum()}" for s, nm in enumerate(D.segs)))
    # the candidates, each causal, log10 (nan without)
    hist = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        if D.seg[i] == 0:
            hist[rows[i]["item"]].append(i)
    normal = {}     # item -> its clean normal cells
    typ, fams = D.d["typ"], D.d["fams"]
    for item, cs in D.finals.items():
        r0 = next(r for r in rows if r["item"] == item)
        touched = {f["stat"] for f in fams[r0["type"]]}
        normal[item] = np.array([L == r0["N"] and all(f.get(s, 0) == typ[item].get(s, 0) for s in touched) for f, L in cs])
    few, asks, fs, nask = (np.full(n, np.nan) for _ in range(4))
    for i, r in enumerate(rows):
        g = np.array(hist.get(r["item"], []), int)
        e = g[D.t[g] < D.t[i]] if len(g) else g
        if len(e):
            few[i] = np.median(D.y[e])
        if nob[i] or D.seg[i] == 0:
            P, _, C = D.live(i)
            a = P[normal[r["item"]][C]] if len(P) else P
            if len(a):
                asks[i], nask[i] = np.percentile(a, 10), len(a)
        v = r["B"].get("FS")
        if v and v == v and v > 0:
            fs[i] = math.log10(v)
    # as a clean price: how each candidate prices the clean normal sales themselves
    seg0 = D.seg == 0
    lb = np.log10(np.where(np.isfinite(base), base, 1))
    print("  each candidate as a clean price, scored on the clean normal sales (where it and round one's clean price both exist / where only it exists):")
    for name, v in (("1-2 earlier clean normal sales (their median)", few), ("the lowest 10% of the live clean normal asks", asks),
                    ("the exported fair line (every copy mixed)", fs)):
        m, m2 = seg0 & np.isfinite(v) & ~nob, seg0 & np.isfinite(v) & nob
        print(f"    {name:48s} both: {m.sum():5d} sales, miss {D.score(v, m)[1]:5.1f}% (round one's clean price there {pct(wm(D, lb, m)):.1f}%), lean "
              f"{D.score(v, m)[3]:+.1f}% | only it: {m2.sum():4d} sales, miss {D.score(v, m2)[1]:5.1f}%, each sale equal {D.score(v, m2)[2]:5.1f}%, lean {D.score(v, m2)[3]:+.1f}%")
    for a, b in ((1, 1), (2, 2), (3, 10 ** 9)):
        m = seg0 & nob & (nask >= a) & (nask <= b)
        if m.sum() >= 5:
            print("  " + D.line(f"    live asks, {a}{'' if a == b else '+'} of them, no clean price yet", asks, m))
    # similar items: same type, required level within 10; their clean prices' median (each item's latest clean price before t)
    by_type = collections.defaultdict(list)
    for i in np.argsort(D.t, kind="stable"):
        if np.isfinite(base[i]):
            by_type[rows[i]["type"]].append(i)
    sim = np.full(n, np.nan)
    for i in np.where(nob)[0]:
        r = rows[i]
        g = np.array(by_type.get(r["type"], []), int)
        g = g[D.t[g] < D.t[i]] if len(g) else g
        latest = {}
        for j in g:
            if rows[j]["item"] != r["item"] and abs(level.get(rows[j]["item"], -99) - level.get(r["item"], 99)) <= 10:
                latest[rows[j]["item"]] = base[j]
        if len(latest) >= 3:
            sim[i] = math.log10(statistics.median(latest.values()))
    cands = {"1-2 earlier clean normal sales": few, "live clean normal asks, lowest 10%": asks, "the fair line": fs, "similar items": sim}

    def priced(order, scale=False):
        """Round one's final with the clean price filled, where missing, from the candidates in this order."""
        b = np.full(n, np.nan)
        for k in order:
            b = np.where(np.isfinite(b), b, cands[k])
        fill = nob & np.isfinite(b)
        idx = np.where(fill)[0]
        F = D.F1.copy()
        bf = lambda r: r["_b"]
        sub = [dict(rows[i], _b=10 ** b[i]) for i in idx]
        if sub:
            F[idx] = ov2.Pairs2(D.d, sub, bfun=bf, **FORMULA).value()
            if scale:      # the borrowed clean price moved by how the item's earlier sales sold against the formula on it
                mv = report.near_sales(D, np.where(fill, F, np.nan), 0)
                ok = np.isfinite(mv)
                b2 = np.where(ok, b + (mv - F), b)
                sub = [dict(rows[i], _b=10 ** b2[i]) for i in idx]
                F[idx] = ov2.Pairs2(D.d, sub, bfun=bf, **FORMULA).value()
        return combo(D, nearest(D, F)), fill
    print("  round one's final with the missing clean price filled (on the sales that had no price at all; and overall):")
    V = {"round one (no fallback)": fin1}
    for name, order, scale in (("1-2 earlier clean normal sales", ["1-2 earlier clean normal sales"], False),
                               ("live clean normal asks", ["live clean normal asks, lowest 10%"], False),
                               ("the fair line", ["the fair line"], False), ("similar items", ["similar items"], False),
                               ("similar items, moved by the item's other sales", ["similar items"], True),
                               ("sales, then asks", ["1-2 earlier clean normal sales", "live clean normal asks, lowest 10%"], False),
                               ("asks, then sales", ["live clean normal asks, lowest 10%", "1-2 earlier clean normal sales"], False),
                               ("sales, asks, the fair line", ["1-2 earlier clean normal sales", "live clean normal asks, lowest 10%", "the fair line"], False),
                               ("sales, asks, the fair line, similar items", list(cands), False),
                               ("sales, asks, the fair line, similar items moved", list(cands), True)):
        v, fill = priced(order, scale)
        V[name] = v
        new = un & np.isfinite(v)
        c, a, bq, lean = D.score(v, new)
        print(f"    {name:48s} newly priced {new.sum():5d} sales ({D.w[new].sum() / D.w.sum():5.1%} of all the mesos): miss {a:6.1f}%, each sale equal "
              f"{bq:6.1f}%, lean {lean:+6.1f}% | overall priced {D.score(v)[0]:.1%}, miss {D.score(v)[1]:.1f}%, each sale equal {D.score(v)[2]:.1f}%")
    # the choice among orders, on the sales the fullest version newly prices (each version scored where it has a price is
    # not comparable; so: on the sales all of the listed versions price)
    for a, b in (("sales, then asks", "asks, then sales"),):
        check(D, f"order: {a} / {b}", {a: V[a], b: V[b]}, un)
    kept = V[KEEP2]
    new = un & np.isfinite(kept)
    print(f"  kept: {KEEP2}. What it newly prices, by kind:")
    for sg, nm in enumerate(D.segs):
        if (new & (D.seg == sg)).sum():
            print("  " + D.line(f"  {nm} ({(new & (D.seg == sg)).sum()} sales)", kept, new & (D.seg == sg)))
    mid = np.median(D.t[new])
    print("  " + D.line("  the earlier half of them", kept, new & (D.t < mid)))
    print("  " + D.line("  the later half of them (rarer items)", kept, new & (D.t >= mid)))
    # still without a price: the item's nearest earlier sales as they are
    raw = near_raw(D, np.where(un)[0])
    both, only = new & np.isfinite(raw), un & ~np.isfinite(kept) & np.isfinite(raw)
    print(f"  the item's 3 nearest earlier sales as they are (no clean price, no formula): where the kept fallback also prices ({both.sum()} sales): "
          f"{D.score(raw, both)[1]:.1f}% against {D.score(kept, both)[1]:.1f}%; where nothing else does: {only.sum()} sales, "
          f"{D.w[only].sum() / D.w.sum():.1%} of the mesos, miss {D.score(raw, only)[1]:.1f}%, each sale equal {D.score(raw, only)[2]:.1f}%, lean {D.score(raw, only)[3]:+.1f}%")
    V["the kept fallback, then the nearest earlier sales as they are"] = np.where(np.isfinite(kept), kept, raw)
    check(D, "the kept fallback / the nearest sales as they are, where both price", {"fallback": kept, "nearest as they are": raw}, both)
    left = un & ~np.isfinite(V["the kept fallback, then the nearest earlier sales as they are"])
    print(f"  with neither: {left.sum()} sales, {D.w[left].sum() / D.w.sum():.1%} of the mesos (items never sold clean normal before, and no sale near enough)")
    check(D, "similar items: moved or not", {"plain": V["similar items"], "moved": V["similar items, moved by the item's other sales"]}, un)
    D.V2 = V
    return V


def better_copy(D):
    """Round one's last step again: "never above a strictly better live copy" lowered the main miss on round one's data
    (22.8% -> 22.5%); checked again here, and narrower versions."""
    print("\n== the strictly-better-copy ceiling of round one, checked again")
    P3 = D.P3
    comp = np.isfinite(D.S) | np.isfinite(D.A)
    V = {"without": P3, "with (round one's final)": np.minimum(P3, D.cap),
         "only where the price is the formula's (no identical sale or ask)": np.where(comp, P3, np.minimum(P3, D.cap)),
         "only on the gap price before it is mixed in": mix(D, [(D.S, D.ns), (D.A, D.aw), (np.minimum(D.G, D.cap), 0.5)], np.minimum(D.G, D.cap))}
    for k, v in V.items():
        print(D.line(f"  {k}", v) + "   clean normal: " + " / ".join(f"{x:.1f}%" for x in D.score(v, D.seg == 0)[1:3])
              + f", lean {D.score(v, D.seg == 0)[3]:+.1f}%")
    check(D, "the strictly-better-copy ceiling", V, np.isfinite(D.F0))
    check(D, "the same, each sale equal in mind: on the sales under 100k", V, np.isfinite(D.F0) & (D.y < 5))


# ---- 3. the clean normal lean -------------------------------------------------------------------------------------
def lean(D):
    print("\n== 3. why clean normal copies lean high (sold above the price, price-weighted)")
    fin1 = np.minimum(D.P3, D.cap)
    m = (D.seg == 0) & np.isfinite(fin1)
    res = D.y - fin1
    w_model = 10 ** fin1
    print(f"  {m.sum()} clean normal sales with a price: lean weighted by the SOLD price {pct(np.average(res[m], weights=D.w[m])):+.1f}%, "
          f"weighted by the MODEL's price {pct(np.average(res[m], weights=w_model[m])):+.1f}%, each sale equal {pct(res[m].mean()):+.1f}%, "
          f"the middle sale {pct(np.median(res[m])):+.1f}%")
    sd = res[m].std()
    print(f"  a price that is right in the middle still leans when each sale is weighted by its own sold price: with this spread "
          f"(sd {sd:.3f} in log10) a bell-shaped miss alone gives about {pct(sd ** 2 * math.log(10)):+.1f}%")
    rows = D.rows
    fs = np.array([r.get("first_sight", False) for r in rows])
    early = D.t < np.median(D.t[m])
    for label, g in (("seen sold at the shop's first visit", fs), ("seen listed first, then sold", ~fs),
                     ("the earlier half", early), ("the later half", ~early),
                     ("priced from identical sales or asks", np.isfinite(D.S) | np.isfinite(D.A)),
                     ("priced by the formula (the clean price)", ~(np.isfinite(D.S) | np.isfinite(D.A)))):
        mm = m & g
        if mm.sum() >= 5:
            print(f"    {label:42s} {mm.sum():5d} sales: lean by sold price {pct(np.average(res[mm], weights=D.w[mm])):+6.1f}%, by the model's price "
                  f"{pct(np.average(res[mm], weights=w_model[mm])):+6.1f}%, middle sale {pct(np.median(res[mm])):+6.1f}%")
    # do a few items carry it? and is "normal" hiding a stat (several clean normal cells of one item at different prices)?
    by = collections.defaultdict(float)
    tot = (D.w[m] * res[m]).sum()
    for i in np.where(m)[0]:
        by[rows[i]["name"]] += D.w[i] * res[i]
    top = sorted(by.items(), key=lambda kv: -kv[1])[:8]
    print("  the items that carry most of the lean (share of the price-weighted sum): " + ", ".join(f"{k} {v / tot:.0%}" for k, v in top))
    cells_n, multi = collections.defaultdict(set), 0
    for i in np.where(D.seg == 0)[0]:
        cells_n[rows[i]["item"]].add(rows[i]["cell"])
    med = collections.defaultdict(list)
    for i in np.where(D.seg == 0)[0]:
        med[(rows[i]["item"], rows[i]["cell"])].append(D.y[i])
    apart = []
    for item, cs in cells_n.items():
        v = [np.median(med[(item, c)]) for c in cs if len(med[(item, c)]) >= 5]
        if len(v) >= 2:
            multi += 1
            apart.append(max(v) - min(v))
    print(f"  'normal' = the stats a scroll of the type can raise equal the item's usual clean values; other stats may differ: "
          f"{multi} items have 2+ clean normal cells with 5+ sales each; their cells' middle prices are x{10 ** np.median(apart) if apart else 1:.2f} "
          f"apart (median), x{10 ** np.percentile(apart, 90) if apart else 1:.2f} at the 90th percentile")
    big = m & (res > math.log10(2))
    print(f"  sales over 2x the price: {big.sum()} ({big.sum() / m.sum():.1%} of the sales) carry {(D.w[big] * res[big]).sum() / tot:.0%} of the lean; "
          f"without them the lean by sold price is {pct(np.average(res[m & ~big], weights=D.w[m & ~big])):+.1f}%")


def final(D, V2, keep1, keep2):
    print("\n== round two's final against round one's (refreshed data)")
    fin1 = np.minimum(D.P3, D.cap)
    part = np.array([0 < r["L"] < r["N"] for r in D.rows])
    step1 = combo(D, D.G)
    fin2 = V2[keep2].copy() if keep2 else step1.copy()
    step2 = fin2.copy()
    if keep1:
        c = D.C1[keep1]
        fin2 = np.where(part & np.isfinite(c), c, fin2)
    steps = (("round one's final", fin1), ("+ the better-copy ceiling on the gap price only", step1),
             (f"+ the missing clean price ({keep2})", step2), (f"+ a slot left: {keep1}", fin2))
    for name, P in steps:
        print(D.line(name, P))
    D.table("ROUND ONE FINAL", fin1)
    D.table("ROUND TWO FINAL", fin2)
    print("  round one -> round two, per segment (price-weighted miss; each sale equal; lean; share of the mesos priced):")
    for s, name in list(enumerate(D.segs)) + [(None, "all")]:
        m = np.ones(D.n, bool) if s is None else D.seg == s
        a, b = D.score(fin1, m), D.score(fin2, m)
        print(f"    {name:30s} {a[1]:6.1f}% -> {b[1]:5.1f}%   {a[2]:6.1f}% -> {b[2]:5.1f}%   {a[3]:+6.1f}% -> {b[3]:+5.1f}%   {a[0]:4.0%} -> {b[0]:4.0%}")
    both = np.isfinite(fin1)
    print("  the same on the sales round one priced (like for like):")
    for s, name in list(enumerate(D.segs)) + [(None, "all")]:
        m = both if s is None else both & (D.seg == s)
        a, b = D.score(fin1, m), D.score(fin2, m)
        print(f"    {name:30s} {a[1]:6.1f}% -> {b[1]:5.1f}%   {a[2]:6.1f}% -> {b[2]:5.1f}%   {a[3]:+6.1f}% -> {b[3]:+5.1f}%")
    new = ~both & np.isfinite(fin2)
    print(D.line("the sales only round two prices", fin2, new))
    late = D.t >= np.median(D.t)
    print(D.line("the later half of the sales: round one", fin1, late))
    print(D.line("the later half of the sales: round two", fin2, late))
    print("  by fifth of the items, on the sales round one priced: round one "
          + ", ".join(f"{D.score(fin1, both & (D.fold == f))[1]:.1f}%" for f in range(5))
          + " | round two " + ", ".join(f"{D.score(fin2, both & (D.fold == f))[1]:.1f}%" for f in range(5)))
    print(D.line("the later half, on the sales round one priced: round one", fin1, both & late))
    print(D.line("the later half, on the sales round one priced: round two", fin2, both & late))
    un = ~np.isfinite(fin2)
    print(f"  still no price: {un.sum()} sales, {D.w[un].sum() / D.w.sum():.1%} of the mesos: "
          + ", ".join(f"{n} {(un & (D.seg == s)).sum()}" for s, n in enumerate(D.segs)))
    return fin2


KEEP1 = "1d. as it is + 0.5, and the fitted tree, half each"      # the price kept for scrolled copies with a slot left (a key of slots_left()'s C)
KEEP2 = "1-2 earlier clean normal sales"                          # the fallback clean price kept (a key of no_price()'s V)


def main(D, db):
    days = sorted({int(t // (24 * H)) for t in D.t})
    stats = np.array([r["k"] is not None for r in D.rows])
    print(f"round two: {D.n} equipment sales over {len(days)} days ({(D.t.max() - D.t.min()) / (24 * H):.1f} days end to end); "
          f"{stats.sum()} of them read from the game server's data (since {(D.t[stats].min() - D.t.min()) / (24 * H):.1f} days in)\n")
    report.main(D)
    tables(D, scroll_kinds(db, {r["type"] for r in D.rows}))
    level = dict(db.execute("SELECT item_id, req_level FROM game_items WHERE req_level IS NOT NULL"))
    better_copy(D)
    spread(D)
    slots_left(D)
    V2 = no_price(D, level)
    lean(D)
    final(D, V2, KEEP1, KEEP2)


def self_check():
    """A made-up glove: the local tree's value from real cell prices, and the ceiling from the parent cell."""
    import json
    st = lambda a, left: json.dumps({"Weapon Attack": {"value": a}, "Remaining Enhancements": {"value": left}})
    row = lambda i, t, price, a, left: {
        "id": i, "item": 1, "name": "x", "type": "Gloves", "t": t * H, "price": price, "N": 5, "L": left, "k": None,
        "final": {"WATK": a}, "typical": int(a == 0 and left == 5), "B": {"n_prior": 0, "nA": 0}, "scroll": {"60": 100.0}}
    d = {"rows": [row(1, 10, 1000, 2, 0), row(2, 11, 400, 0, 0), row(3, 12, 300, 0, 0), row(4, 20, 500, 0, 1), row(5, 21, 1000, 2, 0)],
         "typ": {1: {"WATK": 0}}, "fams": {"Gloves": []}}
    keys = {i: (f"s{i}", f"c{i}") for i in range(1, 6)}
    D = cells.Data(d, [], keys, {})
    tables(D, {"Gloves": [("60", 0.6, {"WATK": 2}, 1.0)]})
    T = Local(D, [3])
    T.F = np.full(len(T.F), np.nan)          # (no formula here: the made-up item has no scroll family)
    v = T.value()
    # sale 4 (+0, 1 slot left) at 20 h: success cell (+2, 0 left) sold 1000; failure cell (+0, 0 left) sold 400 and 300:
    # their median in log10, f
    f = math.sqrt(400 * 300)
    assert abs(10 ** v[3] - (0.6 * 1000 + 0.4 * f - 100)) < 1e-6, 10 ** v[3]
    assert abs(10 ** Local(D, [3]).value(d=0.5)[3] - f) < 1e-6, "below the bet, the copy is worth what it is"
    # sale 5 (+2 finished) at 21 h is the success of the parent cell (+0, 1 left), sold 500; its failure sibling f
    c = ceiling(D, [4])
    assert abs(10 ** c[4] - (500 + 100 - 0.4 * f) / 0.6) < 1e-6, 10 ** c[4]
    assert math.isnan(look(D, 0, None, D.live(0))[0]), "a cell never seen has no price"
    # the better-copy ceiling on the gap price only: a real identical sale is never lowered, the gap price is
    D.S, D.ns, D.A, D.cap = np.array([2.0] + [np.nan] * 4), np.array([1, 0, 0, 0, 0]), np.full(5, np.nan), np.full(5, 1.0)
    g = combo(D, np.full(5, 3.0), ceiling="gap")
    assert g[1] == 1.0 and abs(g[0] - (2.0 + 0.5 * 1.0) / 1.5) < 1e-9 and combo(D, np.full(5, 3.0), ceiling="all")[0] == 1.0
    assert near_raw(D, [4])[4] == D.y[0], "the nearest earlier sale as it is: the same cell's"
    print("round2 self-check ok")


if __name__ == "__main__":
    self_check()
    if len(sys.argv) > 1:
        path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "central", "central.db")
        main(cells.load(sys.argv[1], path), sqlite3.connect(f"file:{path}?mode=ro", uri=True))
